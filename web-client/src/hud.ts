import { CursorCommandMode, describeSelection } from './input';
import { RenderedUnitInfo } from './renderer';
import { Faction, ScenarioState, SimStats, UnitKind } from './simBridge';

export interface HudCallbacks {
  onMatchupChange: (playerFaction: number, enemyFaction: number) => void;
  onRestart: () => void;
  onTogglePause: () => void;
  onSpeedChange: (speed: number) => void;
  onToggleMute: () => void;
  onToggleHp: () => void;
  onToggleShowcaseCam: () => void;
  onToggleEdgePan: (enabled: boolean) => void;
  onTuningChange: (paramId: number, value: number) => void;
  onSelectAll: () => void;
  onTriggerAbility: () => void;
  onCommandMode: (mode: CursorCommandMode) => void;
  onStopCommand: () => void;
  onHoldCommand: () => void;
}

const FACTIONS = [
  { id: Faction.Vanguard, name: 'Vanguard (Humans)' },
  { id: Faction.Axiom, name: 'Axiom (AI Robots)' },
  { id: Faction.Xenovir, name: 'Xenovir (Aliens)' },
];

const UNIT_NAMES: Record<number, string> = {
  [UnitKind.Ranger]: 'Ranger',
  [UnitKind.Aegis]: 'Aegis Enforcer',
  [UnitKind.Valkyrie]: 'Valkyrie Walker',
  [UnitKind.VectorDrone]: 'Vector Drone',
  [UnitKind.Tessera]: 'Tessera',
  [UnitKind.NaniteWeaver]: 'Nanite Weaver',
  [UnitKind.RazorMite]: 'Razor-Mite',
  [UnitKind.NyxLasher]: 'Nyx Lasher',
  [UnitKind.VesperSlinger]: 'Vesper Slinger',
  [UnitKind.MawLeviathan]: 'Maw Leviathan',
};

export class HudController {
  private playerFactionSel!: HTMLSelectElement;
  private enemyFactionSel!: HTMLSelectElement;
  private pauseBtn!: HTMLButtonElement;
  private muteBtn!: HTMLButtonElement;
  private hpBtn!: HTMLButtonElement;
  private speedBtns: HTMLButtonElement[] = [];

  private telemetryEl!: HTMLDivElement;
  private squadPillsEl!: HTMLDivElement;
  private squadHpBarEl!: HTMLDivElement;
  private modeBadgeEl!: HTMLSpanElement;
  private abilityBtn!: HTMLButtonElement;
  private attackCmdBtn!: HTMLButtonElement;
  private patrolCmdBtn!: HTMLButtonElement;
  private bannerEl!: HTMLDivElement;
  private bannerTitleEl!: HTMLDivElement;
  private bannerSubEl!: HTMLDivElement;

  private feelDrawer!: HTMLDivElement;
  private feelToggleBtn!: HTMLButtonElement;
  minimapCanvas!: HTMLCanvasElement;

  constructor(private root: HTMLElement, private cb: HudCallbacks) {
    this.buildDom();
  }

  private buildDom(): void {
    this.root.innerHTML = `
      <div class="hud-topbar">
        <div class="brand">
          <span class="brand-dot"></span>
          <span class="brand-title">STARSIM</span>
          <span class="brand-sub">Sector 09 · 3 Races</span>
        </div>

        <div class="toolbar-group">
          <span class="vs-label">You</span>
          <select id="player-faction" class="hud-select">
            ${FACTIONS.map((f) => `<option value="${f.id}">${f.name}</option>`).join('')}
          </select>
          <span class="vs-label">vs</span>
          <select id="enemy-faction" class="hud-select">
            ${FACTIONS.map((f) => `<option value="${f.id}" ${f.id === 2 ? 'selected' : ''}>${f.name}</option>`).join('')}
          </select>
          <button id="restart-btn" class="hud-btn primary" title="Space">Restart [Space]</button>
          <button id="pause-btn" class="hud-btn">Pause</button>
          <div class="speed-group">
            <button class="hud-btn speed-btn" data-speed="0.7">0.7x</button>
            <button class="hud-btn speed-btn active" data-speed="1">1.0x</button>
            <button class="hud-btn speed-btn" data-speed="1.3">1.3x</button>
          </div>
          <button id="cam-btn" class="hud-btn" title="Zoom Close [Z]">Cam [Z]</button>
          <button id="hp-btn" class="hud-btn" title="Alt">HP: Auto</button>
          <button id="mute-btn" class="hud-btn">SFX: On</button>
          <button id="feel-toggle" class="hud-btn accent">Feel Lab</button>
        </div>

        <div id="telemetry-pill" class="telemetry-pill">Loading Sector 09...</div>
      </div>

      <aside id="feel-drawer" class="feel-drawer">
        <div class="drawer-header">
          <span>SC2 Feel Lab (Live Sim Tuning)</span>
          <label class="mini-check">
            <input type="checkbox" id="edge-pan-chk" />
            Edge Pan
          </label>
        </div>

        <div class="tuning-row">
          <div class="tuning-label">
            <span>Move Speed</span>
            <span id="val-speed">1.00x</span>
          </div>
          <input type="range" id="tune-speed" min="0.5" max="2.0" step="0.05" value="1.0" />
        </div>

        <div class="tuning-row">
          <div class="tuning-label">
            <span>Backswing Cancel (Stutter-Step)</span>
            <input type="checkbox" id="tune-backswing" checked />
          </div>
        </div>

        <div class="tuning-row">
          <div class="tuning-label">
            <span>Accel Snappiness</span>
            <span id="val-accel">1.00x</span>
          </div>
          <input type="range" id="tune-accel" min="0.15" max="1.5" step="0.05" value="1.0" />
        </div>

        <div class="tuning-row">
          <div class="tuning-label">
            <span>Damage Point Windup</span>
            <span id="val-dp">1.00x</span>
          </div>
          <input type="range" id="tune-dp" min="0.5" max="3.0" step="0.1" value="1.0" />
        </div>

        <div class="tuning-row">
          <div class="tuning-label">
            <span>Boid Separation Force</span>
            <span id="val-sep">1.00x</span>
          </div>
          <input type="range" id="tune-sep" min="0.2" max="2.0" step="0.1" value="1.0" />
        </div>

        <div class="tuning-row">
          <div class="tuning-label">
            <span>AI Swarm Aggression</span>
            <span id="val-ai">1.00x</span>
          </div>
          <input type="range" id="tune-ai" min="0.0" max="1.5" step="0.1" value="1.0" />
        </div>
      </aside>

      <div class="hud-bottom">
        <div class="minimap-panel">
          <canvas id="minimap-canvas" width="196" height="148"></canvas>
          <div class="minimap-caption">Sector 09 · L-Click Cam · R-Click Move</div>
        </div>

        <div class="squad-panel">
          <div class="squad-header">
            <span class="squad-title">SQUAD SELECTION</span>
            <span id="mode-badge" class="mode-badge" style="display:none"></span>
            <button id="select-all-btn" class="hud-btn small">Select All [Q]</button>
          </div>
          <div id="squad-pills" class="squad-pills">No units selected</div>
          <div class="squad-hp-track">
            <div id="squad-hp-fill" class="squad-hp-fill"></div>
          </div>
        </div>

        <div class="command-card">
          <button id="cmd-attack" class="cmd-btn" title="Attack-Move [A]">
            <span class="cmd-name">Attack</span>
            <span class="cmd-key">A</span>
          </button>
          <button id="cmd-stop" class="cmd-btn" title="Stop [S]">
            <span class="cmd-name">Stop</span>
            <span class="cmd-key">S</span>
          </button>
          <button id="cmd-hold" class="cmd-btn" title="Hold Position [H]">
            <span class="cmd-name">Hold</span>
            <span class="cmd-key">H</span>
          </button>
          <button id="cmd-patrol" class="cmd-btn" title="Patrol [P]">
            <span class="cmd-name">Patrol</span>
            <span class="cmd-key">P</span>
          </button>
          <button id="ability-btn" class="cmd-btn ability" title="Trigger Race Ability [E]" style="display:none">
            <span class="cmd-name">Ability</span>
            <span class="cmd-key">E</span>
          </button>
        </div>
      </div>

      <div id="outcome-banner" class="outcome-banner" style="display:none">
        <div id="banner-title" class="banner-title">VICTORY</div>
        <div id="banner-sub" class="banner-sub"></div>
        <button id="banner-restart" class="hud-btn primary large">Play Again [Space]</button>
      </div>
    `;

    this.playerFactionSel = this.root.querySelector('#player-faction')!;
    this.enemyFactionSel = this.root.querySelector('#enemy-faction')!;
    this.pauseBtn = this.root.querySelector('#pause-btn')!;
    this.muteBtn = this.root.querySelector('#mute-btn')!;
    this.hpBtn = this.root.querySelector('#hp-btn')!;
    this.telemetryEl = this.root.querySelector('#telemetry-pill')!;
    this.squadPillsEl = this.root.querySelector('#squad-pills')!;
    this.squadHpBarEl = this.root.querySelector('#squad-hp-fill')!;
    this.modeBadgeEl = this.root.querySelector('#mode-badge')!;
    this.abilityBtn = this.root.querySelector('#ability-btn')!;
    this.attackCmdBtn = this.root.querySelector('#cmd-attack')!;
    this.patrolCmdBtn = this.root.querySelector('#cmd-patrol')!;
    this.bannerEl = this.root.querySelector('#outcome-banner')!;
    this.bannerTitleEl = this.root.querySelector('#banner-title')!;
    this.bannerSubEl = this.root.querySelector('#banner-sub')!;
    this.feelDrawer = this.root.querySelector('#feel-drawer')!;
    this.feelToggleBtn = this.root.querySelector('#feel-toggle')!;
    this.minimapCanvas = this.root.querySelector('#minimap-canvas')!;
    this.speedBtns = Array.from(this.root.querySelectorAll('.speed-btn'));

    const emitMatchup = () => {
      this.cb.onMatchupChange(
        Number(this.playerFactionSel.value),
        Number(this.enemyFactionSel.value),
      );
      this.playerFactionSel.blur();
      this.enemyFactionSel.blur();
    };
    this.playerFactionSel.addEventListener('change', emitMatchup);
    this.enemyFactionSel.addEventListener('change', emitMatchup);

    this.root.querySelector('#restart-btn')!.addEventListener('click', () => this.cb.onRestart());
    this.root.querySelector('#banner-restart')!.addEventListener('click', () => this.cb.onRestart());
    this.pauseBtn.addEventListener('click', () => this.cb.onTogglePause());
    this.muteBtn.addEventListener('click', () => this.cb.onToggleMute());
    this.hpBtn.addEventListener('click', () => this.cb.onToggleHp());
    this.root.querySelector('#cam-btn')!.addEventListener('click', () => this.cb.onToggleShowcaseCam());
    this.root.querySelector('#select-all-btn')!.addEventListener('click', () => this.cb.onSelectAll());
    this.abilityBtn.addEventListener('click', () => this.cb.onTriggerAbility());
    this.attackCmdBtn.addEventListener('click', () => this.cb.onCommandMode('attack'));
    this.patrolCmdBtn.addEventListener('click', () => this.cb.onCommandMode('patrol'));
    this.root.querySelector('#cmd-stop')!.addEventListener('click', () => this.cb.onStopCommand());
    this.root.querySelector('#cmd-hold')!.addEventListener('click', () => this.cb.onHoldCommand());

    this.feelToggleBtn.addEventListener('click', () => {
      const open = this.feelDrawer.classList.toggle('open');
      this.feelToggleBtn.classList.toggle('active', open);
    });

    for (const btn of this.speedBtns) {
      btn.addEventListener('click', () => {
        for (const b of this.speedBtns) b.classList.remove('active');
        btn.classList.add('active');
        this.cb.onSpeedChange(Number(btn.dataset.speed));
      });
    }

    const edgeChk = this.root.querySelector('#edge-pan-chk') as HTMLInputElement;
    edgeChk.addEventListener('change', () => this.cb.onToggleEdgePan(edgeChk.checked));

    const bindSlider = (id: string, valId: string, paramId: number) => {
      const inp = this.root.querySelector(id) as HTMLInputElement;
      const lbl = this.root.querySelector(valId)!;
      inp.addEventListener('input', () => {
        const v = Number(inp.value);
        lbl.textContent = `${v.toFixed(2)}x`;
        this.cb.onTuningChange(paramId, v);
      });
    };
    bindSlider('#tune-speed', '#val-speed', 5);
    bindSlider('#tune-accel', '#val-accel', 0);
    bindSlider('#tune-dp', '#val-dp', 1);
    bindSlider('#tune-sep', '#val-sep', 3);
    bindSlider('#tune-ai', '#val-ai', 4);

    const bsChk = this.root.querySelector('#tune-backswing') as HTMLInputElement;
    bsChk.addEventListener('change', () => {
      this.cb.onTuningChange(2, bsChk.checked ? 1.0 : 0.0);
    });
  }

  setPaused(paused: boolean): void {
    this.pauseBtn.textContent = paused ? 'Resume' : 'Pause';
    this.pauseBtn.classList.toggle('active', paused);
  }

  setMuted(muted: boolean): void {
    this.muteBtn.textContent = muted ? 'SFX: Off' : 'SFX: On';
  }

  setAlwaysHp(always: boolean): void {
    this.hpBtn.textContent = always ? 'HP: Always' : 'HP: Auto';
  }

  update(
    stats: SimStats,
    fps: number,
    simMs: number,
    apm: number,
    selectedIds: ReadonlySet<number>,
    units: ReadonlyMap<number, RenderedUnitInfo>,
    cursorMode: CursorCommandMode,
  ): void {
    this.telemetryEl.innerHTML = `
      <span><b>${fps}</b> FPS</span>
      <span>Sim <b>${simMs.toFixed(2)}</b>ms</span>
      <span class="blue">You <b>${stats.p0Alive}</b></span>
      <span class="red">Enemy <b>${stats.p1Alive}</b></span>
      <span>Kills <b>${stats.p0Kills}</b></span>
      <span>APM <b>${apm}</b></span>
      <span class="hash" title="Deterministic state hash">T${stats.tick} ${stats.hashHex.slice(0, 10)}</span>
    `;

    this.attackCmdBtn.classList.toggle('armed', cursorMode === 'attack');
    this.patrolCmdBtn.classList.toggle('armed', cursorMode === 'patrol');
    if (cursorMode === 'attack') {
      this.modeBadgeEl.style.display = 'inline-block';
      this.modeBadgeEl.className = 'mode-badge attack';
      this.modeBadgeEl.textContent = 'ATTACK-MOVE: L-CLICK';
    } else if (cursorMode === 'patrol') {
      this.modeBadgeEl.style.display = 'inline-block';
      this.modeBadgeEl.className = 'mode-badge patrol';
      this.modeBadgeEl.textContent = 'PATROL: L-CLICK';
    } else {
      this.modeBadgeEl.style.display = 'none';
    }

    const sel = describeSelection(selectedIds, units);
    if (sel.total === 0) {
      this.squadPillsEl.innerHTML = '<span class="muted-hint">Drag box or press [Q] to select</span>';
      this.squadHpBarEl.style.width = '0%';
      this.abilityBtn.style.display = 'none';
    } else {
      this.squadPillsEl.innerHTML = Object.entries(sel.counts)
        .map(
          ([k, c]) =>
            `<span class="unit-pill kind-${k}"><b>${c}×</b> ${UNIT_NAMES[Number(k)] ?? 'Unit'}</span>`,
        )
        .join('');
      this.squadHpBarEl.style.width = `${Math.round(sel.avgHp * 100)}%`;

      if (sel.abilityLabel) {
        this.abilityBtn.style.display = 'flex';
        const nameEl = this.abilityBtn.querySelector('.cmd-name')!;
        nameEl.textContent = sel.abilityLabel;
        this.abilityBtn.classList.toggle('active-buff', sel.buffActive || sel.abilityReady);
      } else {
        this.abilityBtn.style.display = 'none';
      }
    }

    if (stats.scenarioState === ScenarioState.Victory) {
      this.bannerEl.style.display = 'flex';
      this.bannerEl.className = 'outcome-banner victory';
      this.bannerTitleEl.textContent = 'SECTOR SECURED';
      this.bannerSubEl.textContent = `Cleared in ${(stats.tick / 60).toFixed(1)}s · ${stats.p0Alive} survivors · ${stats.p0Kills} kills`;
    } else if (stats.scenarioState === ScenarioState.Defeat) {
      this.bannerEl.style.display = 'flex';
      this.bannerEl.className = 'outcome-banner defeat';
      this.bannerTitleEl.textContent = 'FORCE WIPED';
      this.bannerSubEl.textContent = `Lasted ${(stats.tick / 60).toFixed(1)}s · ${stats.p0Kills} kills · Try high-ground ramps & abilities!`;
    } else {
      this.bannerEl.style.display = 'none';
    }
  }
}
