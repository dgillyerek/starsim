import { createZipBundle, downloadBytes, readZipBundle } from './bundle';
import { PROP_CATALOG, SimBridge } from './simBridge';

export type TerrainBrush = 'plateau' | 'basin' | 'chasm' | 'ramp';

export interface EditorCallbacks {
  onMapEdited: () => void;
  onToggleProceduralGrid: (show: boolean) => void;
  onPaintModeChange: (active: boolean) => void;
  onTestPlay: () => void;
  onToast: (msg: string) => void;
  onPropGhost: (defId: number | null, x: number, y: number, yaw: number) => void;
}

const DEFAULT_TRIGGERS_JSON = JSON.stringify(
  {
    triggers: [
      {
        id: 1,
        name: 'Opening Bonus',
        enabled: true,
        repeat: false,
        event: { type: 'OnTickInterval', ticks: 60 },
        conditions: [{ type: 'TickAtLeast', tick: 60 }],
        actions: [
          { type: 'ModifyResource', team: 0, kind: 0, delta: 100 },
          { type: 'DisplayBanner', text: 'Custom Trigger Active: +100 Alloy!' },
        ],
      },
    ],
  },
  null,
  2,
);

const DEFAULT_SCRIPT = `// Deterministic fuel-metered StarSim script
// Builtins: tick(), get_var(slot), set_var(slot, val), spawn(team, def_id, x10, y10), add_res(team, kind, amt), victory(team)
if tick() % 600 == 0 {
  add_res(0, 0, 50);
  set_var(0, get_var(0) + 1);
}
`;

export class MapModEditor {
  private root: HTMLElement;
  private open = false;
  private paintMode = false;
  private gridVisible = false;
  private activeTab: 'terrain' | 'props' | 'data' | 'triggers' | 'bundle' = 'terrain';
  private selectedPropId: number | null = null;
  private propRemoveMode = false;
  public propYaw = 0;
  public brush: TerrainBrush = 'plateau';
  public brushRadius = 2;
  private selectedUnitId = 0;
  private catalogUnits: any[] = [];
  private lastOverrideJson = '{}';
  private lastTriggersJson = DEFAULT_TRIGGERS_JSON;
  private lastScript = DEFAULT_SCRIPT;
  private statusEl!: HTMLDivElement;

  constructor(parent: HTMLElement, private sim: SimBridge, private cb: EditorCallbacks) {
    this.root = document.createElement('aside');
    this.root.className = 'editor-drawer';
    parent.appendChild(this.root);
    this.render();
  }

  isOpen(): boolean {
    return this.open;
  }

  isPainting(): boolean {
    return this.open && this.activeTab === 'terrain' && this.paintMode;
  }

  isPlacingProps(): boolean {
    return this.open && this.activeTab === 'props';
  }

  capturesPointer(): boolean {
    return this.isPainting() || this.isPlacingProps();
  }

  toggle(force?: boolean): void {
    this.open = force ?? !this.open;
    this.root.classList.toggle('open', this.open);
    if (this.open) {
      this.refreshCatalog();
      if (this.activeTab === 'terrain') {
        this.setGridVisible(true);
        this.setPaintMode(true);
      } else {
        this.cb.onPaintModeChange(this.capturesPointer());
      }
      this.render();
    } else {
      this.setPaintMode(false);
      this.cb.onPropGhost(null, 0, 0, 0);
    }
  }

  private setPaintMode(active: boolean): void {
    this.paintMode = active;
    this.cb.onPaintModeChange(this.capturesPointer());
  }

  private setGridVisible(visible: boolean): void {
    this.gridVisible = visible;
    this.cb.onToggleProceduralGrid(visible);
  }

  private refreshCatalog(): void {
    try {
      const parsed = JSON.parse(this.sim.getCatalogJson());
      this.catalogUnits = parsed.units ?? [];
    } catch {
      this.catalogUnits = [];
    }
  }

  paintWorld(wx: number, wy: number): void {
    const meta = this.sim.getMapMeta();
    const gx0 = Math.floor((wx - meta.originX) / meta.cellSize);
    const gy0 = Math.floor((wy - meta.originY) / meta.cellSize);
    const r = this.brushRadius - 1;
    let h = 3.2;
    let cliff = 2;
    let walk = 1;
    let build = 1;
    let tt = 3;
    if (this.brush === 'basin') {
      h = 0.0;
      cliff = 1;
      walk = 1;
      build = 1;
      tt = 0;
    } else if (this.brush === 'chasm') {
      h = -6.0;
      cliff = 0;
      walk = 0;
      build = 0;
      tt = 1;
    } else if (this.brush === 'ramp') {
      h = 1.6;
      cliff = 1;
      walk = 1;
      build = 0;
      tt = 2;
    }
    for (let dy = -r; dy <= r; dy++) {
      for (let dx = -r; dx <= r; dx++) {
        if (dx * dx + dy * dy > r * r + 1) continue;
        const gx = gx0 + dx;
        const gy = gy0 + dy;
        if (gx >= 0 && gy >= 0 && gx < meta.width && gy < meta.height) {
          this.sim.setMapCell(gx, gy, h, cliff, walk, build, tt);
        }
      }
    }
    this.cb.onMapEdited();
  }

  private setStatus(msg: string): void {
    if (this.statusEl) this.statusEl.textContent = msg;
    this.cb.onToast(msg);
  }

  private render(): void {
    this.root.innerHTML = `
      <div class="drawer-header">
        <span>Map &amp; Mod Editor</span>
        <div style="display:flex;gap:6px">
          <button class="hud-btn primary" id="ed-hdr-play">Test Play</button>
          <button class="hud-btn" id="ed-close">Close</button>
        </div>
      </div>
      <div class="ed-tabs">
        <button class="hud-btn ${this.activeTab === 'terrain' ? 'active' : ''}" data-tab="terrain">Terrain</button>
        <button class="hud-btn ${this.activeTab === 'props' ? 'active' : ''}" data-tab="props">Props</button>
        <button class="hud-btn ${this.activeTab === 'data' ? 'active' : ''}" data-tab="data">Data/Mods</button>
        <button class="hud-btn ${this.activeTab === 'triggers' ? 'active' : ''}" data-tab="triggers">Scripts</button>
        <button class="hud-btn ${this.activeTab === 'bundle' ? 'active' : ''}" data-tab="bundle">.ssmap</button>
      </div>
      <div class="ed-body" id="ed-body"></div>
      <div class="ed-status" id="ed-status">Ready · Live WASM Core</div>
    `;

    this.statusEl = this.root.querySelector('#ed-status')!;
    this.root.querySelector('#ed-close')!.addEventListener('click', () => this.toggle(false));
    this.root.querySelector('#ed-hdr-play')!.addEventListener('click', () => {
      this.toggle(false);
      this.cb.onTestPlay();
    });
    this.root.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.activeTab = btn.dataset.tab as typeof this.activeTab;
        if (this.activeTab === 'data') this.refreshCatalog();
        if (this.activeTab === 'terrain') {
          this.setGridVisible(true);
          this.setPaintMode(true);
        } else {
          this.setPaintMode(false);
        }
        this.cb.onPaintModeChange(this.capturesPointer());
        if (this.activeTab !== 'props') this.cb.onPropGhost(null, 0, 0, 0);
        this.render();
      });
    });

    const body = this.root.querySelector('#ed-body') as HTMLDivElement;
    if (this.activeTab === 'terrain') this.renderTerrainTab(body);
    else if (this.activeTab === 'props') this.renderPropsTab(body);
    else if (this.activeTab === 'data') this.renderDataTab(body);
    else if (this.activeTab === 'triggers') this.renderTriggersTab(body);
    else this.renderBundleTab(body);
  }

  private renderTerrainTab(body: HTMLDivElement): void {
    body.innerHTML = `
      <div class="ed-row">
        <button class="hud-btn ${this.paintMode ? 'primary' : ''}" id="ed-paint-toggle">
          ${this.paintMode ? 'Paint Mode: ON (Left-Drag)' : 'Paint Mode: OFF'}
        </button>
      </div>
      <p class="ed-hint">Just <b>Left-Click &amp; Drag</b> on the map to sculpt tiles live. Switch off Paint Mode (or close Editor) to select units again.</p>
      <div class="ed-row">
        ${(['plateau', 'basin', 'chasm', 'ramp'] as TerrainBrush[])
          .map(
            (b) =>
              `<button class="hud-btn ${this.brush === b ? 'active' : ''}" data-brush="${b}">${b.toUpperCase()}</button>`,
          )
          .join('')}
      </div>
      <label class="ed-label">Brush Radius: <span id="ed-rad-val">${this.brushRadius}</span>
        <input type="range" id="ed-rad" min="1" max="4" step="1" value="${this.brushRadius}" />
      </label>
      <div class="ed-row">
        <button class="hud-btn ${this.gridVisible ? 'accent' : ''}" id="ed-grid-on">Editable Grid View</button>
        <button class="hud-btn ${!this.gridVisible ? 'accent' : ''}" id="ed-grid-off">Baked Sector 09 View</button>
      </div>
    `;
    body.querySelector('#ed-paint-toggle')!.addEventListener('click', () => {
      const next = !this.paintMode;
      this.setPaintMode(next);
      if (next && !this.gridVisible) this.setGridVisible(true);
      this.render();
      this.setStatus(next ? 'Paint Mode ON — left-drag to sculpt terrain' : 'Paint Mode OFF — unit selection restored');
    });
    body.querySelectorAll<HTMLButtonElement>('[data-brush]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.brush = btn.dataset.brush as TerrainBrush;
        if (!this.paintMode) this.setPaintMode(true);
        if (!this.gridVisible) this.setGridVisible(true);
        this.render();
      });
    });
    const rad = body.querySelector('#ed-rad') as HTMLInputElement;
    rad.addEventListener('input', () => {
      this.brushRadius = Number(rad.value);
      body.querySelector('#ed-rad-val')!.textContent = String(this.brushRadius);
    });
    body.querySelector('#ed-grid-on')!.addEventListener('click', () => {
      this.setGridVisible(true);
      this.render();
      this.setStatus('Switched to editable grid terrain view');
    });
    body.querySelector('#ed-grid-off')!.addEventListener('click', () => {
      this.setGridVisible(false);
      this.setPaintMode(false);
      this.render();
      this.setStatus('Switched back to baked Sector 09 mesh');
    });
  }

  rotateProp(): void {
    this.propYaw = (this.propYaw + Math.PI / 2) % (Math.PI * 2);
  }

  hoverWorld(wx: number, wy: number): void {
    if (!this.isPlacingProps() || this.selectedPropId === null || this.propRemoveMode) {
      this.cb.onPropGhost(null, 0, 0, 0);
      return;
    }
    this.cb.onPropGhost(this.selectedPropId, wx, wy, this.propYaw);
  }

  clickWorld(wx: number, wy: number): void {
    if (!this.isPlacingProps()) return;
    if (this.propRemoveMode) {
      const ok = this.sim.removePropAt(wx, wy);
      this.setStatus(ok ? 'Removed environment prop' : 'No prop under cursor');
      this.cb.onMapEdited();
      return;
    }
    if (this.selectedPropId === null) {
      this.setStatus('Select a prop');
      return;
    }
    const ok = this.sim.placeProp(this.selectedPropId, wx, wy, this.propYaw);
    const def = PROP_CATALOG.find((p) => p.id === this.selectedPropId);
    this.setStatus(ok ? `Placed ${def?.name ?? 'prop'}` : 'Failed to place prop');
    this.cb.onMapEdited();
  }

  private renderPropsTab(body: HTMLDivElement): void {
    const biomes: Array<{ id: 'cryo' | 'rift' | 'mars' | 'preserve' | 'trench'; label: string }> = [
      { id: 'cryo', label: 'Cryo' },
      { id: 'rift', label: 'Rift' },
      { id: 'mars', label: 'Mars' },
      { id: 'preserve', label: 'Preserve' },
      { id: 'trench', label: 'Trench' },
    ];
    body.innerHTML = `
      <p class="ed-hint">Pick a biome prop, then <b>Left-Click</b> the map to place it. Press <b>R</b> to rotate 90°. Use Remove to delete a placed prop.</p>
      <div class="ed-row">
        <button class="hud-btn ${!this.propRemoveMode ? 'primary' : ''}" id="ed-prop-place">Place</button>
        <button class="hud-btn ${this.propRemoveMode ? 'primary' : ''}" id="ed-prop-remove">Remove</button>
        <button class="hud-btn" id="ed-prop-rotate">Rotate [R]</button>
      </div>
      ${biomes
        .map((biome) => {
          const items = PROP_CATALOG.filter((p) => p.biome === biome.id)
            .map(
              (p) => `
              <button class="ed-prop-card ${this.selectedPropId === p.id ? 'active' : ''}" data-prop="${p.id}">
                <img src="${p.thumb}" alt="${p.name}" />
                <span>${p.name}</span>
              </button>`,
            )
            .join('');
          return `<div class="ed-prop-group"><div class="ed-prop-group-title">${biome.label}</div><div class="ed-prop-grid">${items}</div></div>`;
        })
        .join('')}
    `;
    body.querySelector('#ed-prop-place')!.addEventListener('click', () => {
      this.propRemoveMode = false;
      this.render();
    });
    body.querySelector('#ed-prop-remove')!.addEventListener('click', () => {
      this.propRemoveMode = true;
      this.cb.onPropGhost(null, 0, 0, 0);
      this.render();
    });
    body.querySelector('#ed-prop-rotate')!.addEventListener('click', () => {
      this.rotateProp();
      this.setStatus(`Prop yaw ${(this.propYaw * 180) / Math.PI}°`);
    });
    body.querySelectorAll<HTMLButtonElement>('[data-prop]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.selectedPropId = Number(btn.dataset.prop);
        this.propRemoveMode = false;
        this.render();
        const def = PROP_CATALOG.find((p) => p.id === this.selectedPropId);
        this.setStatus(`Selected ${def?.name ?? 'prop'} — click the map to place`);
      });
    });
  }

  private renderDataTab(body: HTMLDivElement): void {
    const unit = this.catalogUnits.find((u) => u.id === this.selectedUnitId) ?? this.catalogUnits[0];
    if (!unit) {
      body.innerHTML = '<p class="ed-hint">No catalog data loaded.</p>';
      return;
    }
    body.innerHTML = `
      <label class="ed-label">Unit Definition
        <select id="ed-unit-sel" class="hud-select">
          ${this.catalogUnits
            .map(
              (u) =>
                `<option value="${u.id}" ${u.id === unit.id ? 'selected' : ''}>#${u.id} ${u.name}</option>`,
            )
            .join('')}
        </select>
      </label>
      <div class="ed-grid2">
        <label class="ed-label">Max HP<input id="ed-hp" type="number" class="ed-input" value="${unit.max_hp}" /></label>
        <label class="ed-label">Shield<input id="ed-shd" type="number" class="ed-input" value="${unit.max_shield}" /></label>
        <label class="ed-label">Damage<input id="ed-dmg" type="number" class="ed-input" value="${unit.damage}" /></label>
        <label class="ed-label">Speed<input id="ed-spd" type="number" step="0.1" class="ed-input" value="${unit.speed}" /></label>
        <label class="ed-label">Range<input id="ed-rng" type="number" step="0.1" class="ed-input" value="${unit.range}" /></label>
        <label class="ed-label">Alloy Cost<input id="ed-cost" type="number" class="ed-input" value="${unit.cost_alloy}" /></label>
      </div>
      <button class="hud-btn primary" id="ed-apply-mod">Apply Live Override</button>
    `;
    body.querySelector('#ed-unit-sel')!.addEventListener('change', (e) => {
      this.selectedUnitId = Number((e.target as HTMLSelectElement).value);
      this.render();
    });
    body.querySelector('#ed-apply-mod')!.addEventListener('click', () => {
      const override = {
        units: [
          {
            id: unit.id,
            max_hp: Number((body.querySelector('#ed-hp') as HTMLInputElement).value),
            max_shield: Number((body.querySelector('#ed-shd') as HTMLInputElement).value),
            damage: Number((body.querySelector('#ed-dmg') as HTMLInputElement).value),
            speed: Number((body.querySelector('#ed-spd') as HTMLInputElement).value),
            range: Number((body.querySelector('#ed-rng') as HTMLInputElement).value),
            cost_alloy: Number((body.querySelector('#ed-cost') as HTMLInputElement).value),
          },
        ],
      };
      const json = JSON.stringify(override, null, 2);
      const ok = this.sim.applyCatalogOverride(json);
      if (ok) {
        this.lastOverrideJson = json;
        this.refreshCatalog();
        this.setStatus(`Patched #${unit.id} ${unit.name} live in WASM catalog`);
      } else {
        this.setStatus('Failed to apply catalog override');
      }
    });
  }

  private renderTriggersTab(body: HTMLDivElement): void {
    body.innerHTML = `
      <label class="ed-label">Tier 1 — JSON Triggers
        <textarea id="ed-trig" class="ed-textarea" rows="7">${this.lastTriggersJson}</textarea>
      </label>
      <button class="hud-btn primary" id="ed-load-trig">Load Triggers</button>
      <label class="ed-label" style="margin-top:8px">Tier 2 — Deterministic Script VM
        <textarea id="ed-script" class="ed-textarea" rows="6">${this.lastScript}</textarea>
      </label>
      <button class="hud-btn accent" id="ed-load-script">Load Script</button>
    `;
    body.querySelector('#ed-load-trig')!.addEventListener('click', () => {
      const txt = (body.querySelector('#ed-trig') as HTMLTextAreaElement).value;
      this.lastTriggersJson = txt;
      const ok = this.sim.loadTriggersJson(txt);
      this.setStatus(ok ? 'Loaded JSON triggers into sim-core' : 'Trigger JSON parse error');
    });
    body.querySelector('#ed-load-script')?.remove();
  }

  private renderBundleTab(body: HTMLDivElement): void {
    body.innerHTML = `
      <p class="ed-hint">Package your terrain, data overrides, triggers, and script into a single <code>.ssmap</code> archive (ZIP).</p>
      <div class="ed-row">
        <button class="hud-btn primary" id="ed-export-ssmap">Export .ssmap</button>
        <button class="hud-btn accent" id="ed-import-ssmap">Import .ssmap</button>
      </div>
      <div class="ed-row" style="margin-top:8px">
        <button class="hud-btn" id="ed-test-play">Test Play</button>
        <button class="hud-btn" id="ed-export-replay">Export Replay</button>
      </div>
      <input type="file" id="ed-file" accept=".ssmap,.ssmod,.zip" style="display:none" />
    `;
    body.querySelector('#ed-export-ssmap')!.addEventListener('click', async () => {
      const simAny = this.sim as unknown as { exportMapJsonAsync?: () => Promise<string>; exportMapJson: () => string };
      const mapJson = simAny.exportMapJsonAsync ? await simAny.exportMapJsonAsync() : simAny.exportMapJson();
      const manifest = JSON.stringify({ format: 'starsim-map-v1', created: new Date().toISOString() }, null, 2);
      const zip = createZipBundle([
        { name: 'manifest.json', content: manifest },
        { name: 'map.json', content: mapJson },
        { name: 'catalog.override.json', content: this.lastOverrideJson },
        { name: 'triggers.json', content: this.lastTriggersJson },
        { name: 'script.ss', content: this.lastScript },
      ]);
      downloadBytes('custom_sector.ssmap', zip);
      this.setStatus(`Exported custom_sector.ssmap (${zip.length} bytes)`);
    });
    const fileInput = body.querySelector('#ed-file') as HTMLInputElement;
    body.querySelector('#ed-import-ssmap')!.addEventListener('click', () => fileInput.click());
    fileInput.addEventListener('change', async () => {
      const f = fileInput.files?.[0];
      if (!f) return;
      const bytes = new Uint8Array(await f.arrayBuffer());
      const entries = readZipBundle(bytes);
      let loaded = 0;
      if (entries.has('map.json') && this.sim.loadMapJson(entries.get('map.json')!)) {
        this.cb.onMapEdited();
        this.setGridVisible(true);
        loaded++;
      }
      if (entries.has('catalog.override.json') && this.sim.applyCatalogOverride(entries.get('catalog.override.json')!)) {
        this.lastOverrideJson = entries.get('catalog.override.json')!;
        loaded++;
      }
      if (entries.has('triggers.json') && this.sim.loadTriggersJson(entries.get('triggers.json')!)) {
        this.lastTriggersJson = entries.get('triggers.json')!;
        loaded++;
      }

      this.setStatus(`Imported ${f.name} (${loaded} layers loaded)`);
    });
    body.querySelector('#ed-test-play')!.addEventListener('click', () => {
      this.toggle(false);
      this.cb.onTestPlay();
    });
    body.querySelector('#ed-export-replay')!.addEventListener('click', async () => {
      const simAny = this.sim as unknown as { getReplayJsonAsync?: () => Promise<string>; getReplayJson: () => string };
      const json = simAny.getReplayJsonAsync ? await simAny.getReplayJsonAsync() : simAny.getReplayJson();
      const bytes = new TextEncoder().encode(json);
      downloadBytes('starsim_replay.json', bytes, 'application/json');
      this.setStatus(`Exported replay (${bytes.length} bytes)`);
    });
  }
}
