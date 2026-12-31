import { Faction } from '../simBridge';
import { emblemImg } from './factionAssets';
import { BIOME_ORDER, BIOMES, biomeForFaction, type BiomeId } from './biomes';
import { factionSelectPlate } from './conceptPreview';
import { CODEX_FACTIONS, LOADING_PLATES } from './storyContent';

export interface MatchSetup {
  playerFaction: number;
  enemyFaction: number;
  biome: BiomeId;
}

export interface MainMenuCallbacks {
  onDeploy: (setup: MatchSetup) => void;
  onOpenEditor?: () => void;
}

type MenuView = 'home' | 'setup' | 'codex' | 'settings';

const FACTION_ORDER = [Faction.Vanguard, Faction.Axiom, Faction.Xenovir];

export class MainMenu {
  readonly root: HTMLElement;
  private view: MenuView = 'home';
  private playerFaction: number = Faction.Vanguard;
  private enemyFaction: number = Faction.Xenovir;
  private biome: BiomeId = 'sector09';
  private biomeLocked = false;
  private muted = false;

  constructor(private cb: MainMenuCallbacks) {
    let root = document.getElementById('main-menu');
    if (!root) {
      root = document.createElement('div');
      root.id = 'main-menu';
      document.body.appendChild(root);
    }
    this.root = root;
    this.root.setAttribute('aria-label', 'StarSim main menu');
    this.render();
    this.bind();
    this.fitPlate();
    window.addEventListener('resize', () => this.fitPlate());
  }

  private fitPlate(): void {
    const scale = Math.min(window.innerWidth / 1344, window.innerHeight / 756);
    this.root.style.setProperty('--plate-scale', String(scale));
  }

  show(view: MenuView = 'home'): void {
    this.view = view;
    this.root.classList.add('is-open');
    this.root.hidden = false;
    this.syncView();
  }

  hide(): void {
    this.root.classList.remove('is-open');
    this.root.hidden = true;
  }

  getSetup(): MatchSetup {
    return { playerFaction: this.playerFaction, enemyFaction: this.enemyFaction, biome: this.biome };
  }

  setBiome(biome: BiomeId, locked = false): void {
    this.biome = biome;
    this.biomeLocked = locked;
    this.syncPicks();
  }

  setMuted(muted: boolean): void {
    this.muted = muted;
    const btn = this.root.querySelector('#menu-mute') as HTMLButtonElement | null;
    if (btn) btn.textContent = muted ? 'SFX: Off' : 'SFX: On';
  }

  private render(): void {
    this.root.innerHTML = `
      <img class="menu-cover" src="/assets/concept/ui/main_menu_concept.jpg" alt="" />
      <div class="menu-shell">
        <aside class="menu-rail">
          <div class="menu-title-plate">
            <img class="menu-plate-art" src="/assets/concept/ui/chrome/menu_title.png" alt="" />
            <div class="menu-kicker">SECTOR 09 · 2089</div>
            <h1 class="menu-title">STARSIM</h1>
            <p class="menu-sub">Three-way war for the Orbital Relay Basin</p>
          </div>

          <div class="menu-view is-active" data-view="home">
            <nav class="menu-nav">
              <button type="button" class="menu-btn" data-menu="setup"><img class="menu-plate-art" src="/assets/concept/ui/chrome/menu_btn.png" alt="" />Skirmish</button>
              <button type="button" class="menu-btn" data-menu="codex"><img class="menu-plate-art" src="/assets/concept/ui/chrome/menu_btn.png" alt="" />Codex</button>
              <button type="button" class="menu-btn" data-menu="settings"><img class="menu-plate-art" src="/assets/concept/ui/chrome/menu_btn.png" alt="" />Settings</button>
              <button type="button" class="menu-btn" data-menu="editor"><img class="menu-plate-art" src="/assets/concept/ui/chrome/menu_btn.png" alt="" />Editor</button>
            </nav>
          </div>

          <div class="menu-view" data-view="setup">
            <button type="button" class="menu-btn" data-menu="home">Back</button>
          </div>
          <div class="menu-view" data-view="codex">
            <button type="button" class="menu-btn" data-menu="home">Back</button>
          </div>
          <div class="menu-view" data-view="settings">
            <button type="button" class="menu-btn" data-menu="home">Back</button>
          </div>

          <div class="menu-foot">
            <img class="menu-plate-art" src="/assets/concept/ui/chrome/menu_foot.png" alt="" />
            <span>Vanguard · Axiom · Xenovir</span>
            <span>Air-gapped RTS</span>
          </div>
        </aside>

        <section class="menu-stage">
          <div class="menu-view" data-stage="setup">
            <div class="faction-select-stage">
              <img class="faction-select-art" id="faction-select-art" src="${factionSelectPlate(this.playerFaction)}" alt="" />
              <div class="faction-select-ui">
                <h2>FACTION SELECT</h2>
                <p class="menu-sub">Choose your faction and the opposing matchup. Existing in-match faction selectors remain available after deploy.</p>
                <aside class="faction-frost-panel">
                  <button type="button" class="menu-btn faction-back" data-menu="home">Back</button>
                  <div class="faction-panel-kicker">You</div>
                  <div class="faction-hero-row" id="pick-player" aria-label="Your faction">
                    ${FACTION_ORDER.map((id) => this.factionHeroHtml(id, 'player')).join('')}
                  </div>
                  <div class="faction-panel-kicker">Opponent</div>
                  <div class="faction-pick-row" id="pick-enemy" aria-label="Opponent faction">
                    ${FACTION_ORDER.map((id) => this.factionPickHtml(id, 'enemy')).join('')}
                  </div>
                  <div class="faction-panel-kicker">Biome</div>
                  <div class="biome-pick-row" id="pick-biome" aria-label="Biome sky">
                    ${BIOME_ORDER.map(
                      (id) => `
                      <button type="button" class="biome-pick" data-biome="${id}">
                        <span>${BIOMES[id].label}</span>
                      </button>`,
                    ).join('')}
                  </div>
                  <div class="setup-actions">
                    <button type="button" class="menu-btn" id="menu-deploy">Deploy</button>
                  </div>
                </aside>
              </div>
            </div>
          </div>

          <div class="menu-view" data-stage="codex">
            <div class="menu-card">
              <h2>CODEX</h2>
              <p class="menu-sub">Story stills and biome key art from the war for Sector 09.</p>
            </div>
            <div class="codex-grid">
              ${CODEX_FACTIONS.map(
                (f) => `
                <article class="codex-plate">
                  <div class="codex-copy">
                    <div class="kicker">${f.creed}</div>
                    <h2>${f.title}</h2>
                    <p>${f.body}</p>
                  </div>
                </article>`,
              ).join('')}
              ${LOADING_PLATES.map(
                (p) => `
                <article class="codex-plate">
                  <img src="${p.src}" alt="${p.title}" />
                  <div class="codex-copy">
                    <div class="kicker">${p.kicker}</div>
                    <h2>${p.title}</h2>
                    <p>${p.caption}</p>
                  </div>
                </article>`,
              ).join('')}
            </div>
          </div>

          <div class="menu-view" data-stage="settings">
            <div class="setup-plate">
              <h2>SETTINGS</h2>
              <div class="settings-list">
                <button type="button" class="menu-btn" id="menu-mute">SFX: On</button>
                <p>Feel Lab tuning, fog, HP bars, camera, and the map editor remain available in-match. Query-string labs keep working because the menu never rewrites the current URL.</p>
              </div>
            </div>
          </div>
        </section>
      </div>
    `;
    this.syncPicks();
  }

  private factionHeroHtml(id: number, side: 'player' | 'enemy'): string {
    return `
      <button type="button" class="faction-hero faction-pick" data-side="${side}" data-faction="${id}">
        ${emblemImg(id)}
        <span>${id === Faction.Vanguard ? 'Vanguard' : id === Faction.Axiom ? 'Axiom' : 'Xenovir'}</span>
      </button>
    `;
  }

  private factionPickHtml(id: number, side: 'player' | 'enemy'): string {
    return `
      <button type="button" class="faction-pick" data-side="${side}" data-faction="${id}">
        ${emblemImg(id)}
        <span>${id === Faction.Vanguard ? 'Vanguard' : id === Faction.Axiom ? 'Axiom' : 'Xenovir'}</span>
      </button>
    `;
  }

  private bind(): void {
    this.root.addEventListener('click', (e) => {
      const btn = (e.target as HTMLElement).closest('button') as HTMLButtonElement | null;
      if (!btn) return;
      const menu = btn.dataset.menu;
      if (menu === 'setup' || menu === 'codex' || menu === 'settings' || menu === 'home') {
        this.view = menu;
        this.syncView();
        return;
      }
      if (menu === 'editor') {
        this.cb.onDeploy(this.getSetup());
        this.cb.onOpenEditor?.();
        return;
      }
      if (btn.id === 'menu-deploy') {
        this.cb.onDeploy(this.getSetup());
        return;
      }
      if (btn.id === 'menu-mute') {
        this.muted = !this.muted;
        this.setMuted(this.muted);
        window.dispatchEvent(new CustomEvent('starsim-menu-mute', { detail: this.muted }));
        return;
      }
      if (btn.dataset.biome) {
        this.biome = btn.dataset.biome as BiomeId;
        this.biomeLocked = true;
        this.syncPicks();
        return;
      }
      const side = btn.dataset.side as 'player' | 'enemy' | undefined;
      if (side && btn.dataset.faction) {
        const faction = Number(btn.dataset.faction);
        if (side === 'player') {
          this.playerFaction = faction;
          if (!this.biomeLocked) this.biome = biomeForFaction(faction);
        } else this.enemyFaction = faction;
        this.syncPicks();
      }
    });
  }

  private syncView(): void {
    this.root.dataset.view = this.view;
    this.root.querySelectorAll<HTMLElement>('.menu-rail .menu-view').forEach((el) => {
      el.classList.toggle('is-active', el.dataset.view === this.view);
    });
    this.root.querySelectorAll<HTMLElement>('.menu-stage .menu-view').forEach((el) => {
      el.classList.toggle('is-active', el.dataset.stage === this.view);
    });
  }

  private syncPicks(): void {
    this.root.querySelectorAll<HTMLButtonElement>('.faction-pick').forEach((btn) => {
      const side = btn.dataset.side;
      const faction = Number(btn.dataset.faction);
      const selected = side === 'player' ? faction === this.playerFaction : faction === this.enemyFaction;
      btn.classList.toggle('is-selected', selected);
    });
    this.root.querySelectorAll<HTMLButtonElement>('.biome-pick').forEach((btn) => {
      btn.classList.toggle('is-selected', btn.dataset.biome === this.biome);
    });
    const art = this.root.querySelector('#faction-select-art') as HTMLImageElement | null;
    if (art) art.src = factionSelectPlate(this.playerFaction);
    this.root.dataset.factionPlate =
      this.playerFaction === Faction.Axiom ? 'axiom' : this.playerFaction === Faction.Xenovir ? 'xenovir' : 'vanguard';
  }
}
