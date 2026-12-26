import { CursorCommandMode, describeSelection } from './input';
import { RenderedBuildingInfo, RenderedUnitInfo } from './renderer';
import {
  BuildingKind,
  Faction,
  FACTION_ROSTERS,
  buildingDisplayName,
  buildingTrainsUnit,
  constructableBuildingsForFaction,
  isProductionBuilding,
  producerKindForUnit,
  ScenarioState,
  SimStats,
  TeamEconomy,
  UnitKind,
} from './simBridge';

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
  onSelectHarvesters: () => void;
  onFocusHq: () => void;
  onTriggerAbility: () => void;
  onCommandMode: (mode: CursorCommandMode) => void;
  onStopCommand: () => void;
  onHoldCommand: () => void;
  onTrainUnit: (unitKind: number) => void;
  onBuyUpgrade: (upgradeId: number) => void;
  onSelectBuilding: (buildingId: number) => void;
  onBeginBuild: (buildingKind: number) => void;
  onCancelQueueSlot: (buildingId: number, slot: number) => void;
  onCancelBuild: (buildingId: number) => void;
  onLaunchEnemyAttack: () => void;
}

const FACTIONS = [
  { id: Faction.Vanguard, name: 'Vanguard (Humans)' },
  { id: Faction.Axiom, name: 'Axiom (AI Robots)' },
  { id: Faction.Xenovir, name: 'Xenovir (Aliens)' },
];

const HARVEST_STYLE_BADGES: Record<number, string> = {
  [Faction.Vanguard]: 'Modular Rigs',
  [Faction.Axiom]: 'Field Extractors',
  [Faction.Xenovir]: 'Bio-Foragers',
};

const UNIT_NAMES: Record<number, string> = {
  [UnitKind.Ranger]: 'Ranger',
  [UnitKind.Aegis]: 'Aegis Enforcer',
  [UnitKind.Valkyrie]: 'Valkyrie Walker',
  [UnitKind.Vulcan]: 'Vulcan Siege Strider',
  [UnitKind.Argus]: 'Argus Faraday Strider',
  [UnitKind.VectorDrone]: 'Vector Drone',
  [UnitKind.Tessera]: 'Tessera',
  [UnitKind.NaniteWeaver]: 'Nanite Weaver',
  [UnitKind.PrismObelisk]: 'Prism Obelisk',
  [UnitKind.SanctumWarden]: 'Sanctum Warden',
  [UnitKind.RazorMite]: 'Razor-Mite',
  [UnitKind.NyxLasher]: 'Nyx Lasher',
  [UnitKind.VesperSlinger]: 'Vesper Slinger',
  [UnitKind.MawLeviathan]: 'Maw Leviathan',
  [UnitKind.VeilCantor]: 'Veil Cantor',
  [UnitKind.UmbraBombard]: 'Umbra Bombard',
  [UnitKind.ScavengerRig]: 'Scavenger Rig',
  [UnitKind.FabricatorDrone]: 'Fabricator Drone',
  [UnitKind.SporeForager]: 'Spore Forager',
};

function unitSupplyCost(kind: number): number {
  if (kind === UnitKind.Aegis || kind === UnitKind.Tessera || kind === UnitKind.VesperSlinger) return 2;
  if (
    kind === UnitKind.Valkyrie ||
    kind === UnitKind.Vulcan ||
    kind === UnitKind.Argus ||
    kind === UnitKind.NaniteWeaver ||
    kind === UnitKind.PrismObelisk ||
    kind === UnitKind.SanctumWarden ||
    kind === UnitKind.MawLeviathan ||
    kind === UnitKind.VeilCantor ||
    kind === UnitKind.UmbraBombard
  ) {
    return 4;
  }
  return 1;
}

const UPGRADE_META = [
  { id: 0, name: 'Weapons', bonus: '+15% DMG', icon: '/assets/icons/upg_weapons.png' },
  { id: 1, name: 'Armor', bonus: '+1 Armor', icon: '/assets/icons/upg_armor.png' },
  { id: 2, name: 'Overdrive', bonus: '+10% Spd', icon: '/assets/icons/upg_overdrive.png' },
];

const ABILITY_ICON_BY_KIND: Record<number, string> = {
  [UnitKind.Ranger]: '/assets/icons/ab_ranger.png',
  [UnitKind.Aegis]: '/assets/icons/ab_aegis.png',
  [UnitKind.Valkyrie]: '/assets/icons/ab_valkyrie.png',
  [UnitKind.Vulcan]: '/assets/icons/ab_vulcan.png',
  [UnitKind.Argus]: '/assets/icons/ab_argus.png',
  [UnitKind.VectorDrone]: '/assets/icons/ab_vector.png',
  [UnitKind.Tessera]: '/assets/icons/ab_tessera.png',
  [UnitKind.NaniteWeaver]: '/assets/icons/ab_weaver.png',
  [UnitKind.PrismObelisk]: '/assets/icons/ab_obelisk.png',
  [UnitKind.SanctumWarden]: '/assets/icons/ab_warden.png',
  [UnitKind.NyxLasher]: '/assets/icons/ab_nyx.png',
  [UnitKind.VesperSlinger]: '/assets/icons/ab_vesper.png',
  [UnitKind.MawLeviathan]: '/assets/icons/ab_maw.png',
  [UnitKind.VeilCantor]: '/assets/icons/ab_cantor.png',
  [UnitKind.UmbraBombard]: '/assets/icons/ab_bombard.png',
};

const ABILITY_TOOLTIP_BY_KIND: Record<number, string> = {
  [UnitKind.Ranger]: 'Thruster Dash [E] — burst leap and fire-rate overdrive',
  [UnitKind.Aegis]: 'Lock Phalanx [E] — brace and project a damage-reduction aura',
  [UnitKind.Valkyrie]: 'Overcharge Rail [E] — instantly reset the piercing rail',
  [UnitKind.Vulcan]: 'Anchor Barrage [E] — lock spades and fire mortar for effect',
  [UnitKind.Argus]: 'Faraday Overdrive [E] — EMP buffer aura and Mesh-Link disrupt',
  [UnitKind.VectorDrone]: 'Overclock Sync [E] — restore shields and surge cadence',
  [UnitKind.Tessera]: 'Form Shift [E] — toggle Skirmish and Relay forms',
  [UnitKind.NaniteWeaver]: 'EMP Pulse [E] — strip shields and silence abilities',
  [UnitKind.PrismObelisk]: 'Refraction Beam [E] — escalating anti-armor focus',
  [UnitKind.SanctumWarden]: 'Harmonic Sanctuary [E] — absorb fire and share shields',
  [UnitKind.NyxLasher]: 'Shadow Pounce [E] — leap over cliffs into the backline',
  [UnitKind.VesperSlinger]: 'Spore Surge [E] — seed a distant BioBloom pool',
  [UnitKind.MawLeviathan]: 'Bio-Nova [E] — radial shockwave and BioBloom crater',
  [UnitKind.VeilCantor]: 'Choir Resonance [E] — restorative BioBloom, regen, Mesh-Link disrupt',
  [UnitKind.UmbraBombard]: 'Cauterize Volley [E] — brace, melt armor and shields, flood BioBloom',
};

const UNIT_ICON_BY_KIND: Record<number, string> = {
  [UnitKind.ScavengerRig]: '/assets/icons/unit_scavenger.png',
  [UnitKind.Ranger]: '/assets/icons/unit_ranger.png',
  [UnitKind.Aegis]: '/assets/icons/unit_aegis.png',
  [UnitKind.Valkyrie]: '/assets/icons/unit_valkyrie.png',
  [UnitKind.Vulcan]: '/assets/icons/unit_vulcan.png',
  [UnitKind.Argus]: '/assets/icons/unit_argus.png',
  [UnitKind.FabricatorDrone]: '/assets/icons/unit_fabricator.png',
  [UnitKind.VectorDrone]: '/assets/icons/unit_vector.png',
  [UnitKind.Tessera]: '/assets/icons/unit_tessera.png',
  [UnitKind.NaniteWeaver]: '/assets/icons/unit_weaver.png',
  [UnitKind.PrismObelisk]: '/assets/icons/unit_obelisk.png',
  [UnitKind.SanctumWarden]: '/assets/icons/unit_warden.png',
  [UnitKind.SporeForager]: '/assets/icons/unit_forager.png',
  [UnitKind.NyxLasher]: '/assets/icons/unit_nyx.png',
  [UnitKind.VesperSlinger]: '/assets/icons/unit_vesper.png',
  [UnitKind.MawLeviathan]: '/assets/icons/unit_maw.png',
  [UnitKind.VeilCantor]: '/assets/icons/unit_cantor.png',
  [UnitKind.UmbraBombard]: '/assets/icons/unit_bombard.png',
};

function unitIconSrc(kind: number): string | undefined {
  return UNIT_ICON_BY_KIND[kind];
}

function buildingIconSrc(kind: number, faction: number): string {
  if (kind === BuildingKind.CommandHQ) {
    if (faction === Faction.Axiom) return '/assets/icons/bldg_axiom_hq.png';
    if (faction === Faction.Xenovir) return '/assets/icons/bldg_xenovir_hq.png';
    return '/assets/icons/bldg_vanguard_hq.png';
  }
  if (kind === BuildingKind.DropArmory) return '/assets/icons/bldg_drop_armory.png';
  if (kind === BuildingKind.StriderGantry) return '/assets/icons/bldg_strider_gantry.png';
  if (kind === BuildingKind.ChassisCompiler) return '/assets/icons/bldg_chassis_compiler.png';
  if (kind === BuildingKind.SingularityForge) return '/assets/icons/bldg_singularity_forge.png';
  if (kind === BuildingKind.SiphonPylon) return '/assets/icons/bldg_siphon_pylon.png';
  if (kind === BuildingKind.GestationPolyp) return '/assets/icons/bldg_gestation_polyp.png';
  if (kind === BuildingKind.ChrysalisPit) return '/assets/icons/bldg_chrysalis_pit.png';
  if (kind === BuildingKind.BloomTendril) return '/assets/icons/bldg_bloom_tendril.png';
  return '/assets/icons/bldg_supply_depot.png';
}

function hudIconImg(src: string | undefined, className: string): string {
  return src ? `<img class="${className}" src="${src}" alt="" />` : '';
}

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
  private resStripEl!: HTMLDivElement;
  private trainGridEl!: HTMLDivElement;
  private upgradeGridEl!: HTMLDivElement;
  private hqQueueEl!: HTMLDivElement;
  private buildingChipsEl!: HTMLDivElement;
  private queueTrackEl!: HTMLDivElement;
  private queueBadgesEl!: HTMLDivElement;
  private buildGridEl!: HTMLDivElement;
  private currentFaction: number = Faction.Vanguard;
  private lastTrainKey = '';
  private lastChipHtml = '';
  private lastQueueHtml = '';
  private lastBuildHtml = '';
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
          <button id="launch-attack-btn" class="hud-btn warn" title="Immediately start an enemy attack wave">Launch Attack</button>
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

      <div id="resource-strip" class="resource-strip">
        <!-- Test-mode starting stock: baseline 200/80/40 × 10. Live values overwrite these from the sim. -->
        <span class="res-item alloy" title="Ferrite Alloy — Base Matter"><img class="res-icon" src="/assets/icons/res_alloy.png" alt="" />Ferrite Alloy <b id="res-alloy">2000</b></span>
        <span class="res-item flux" title="Plasma Flux — High-Energy Fuel"><img class="res-icon" src="/assets/icons/res_flux.png" alt="" />Plasma Flux <b id="res-flux">800</b></span>
        <span class="res-item resonance" title="Resonance Crystal — Relay Catalyst"><img class="res-icon" src="/assets/icons/res_resonance.png" alt="" />Resonance Crystal <b id="res-res">400</b></span>
        <span class="res-meta" id="res-workers">3 Workers</span>
        <span class="res-meta" id="res-supply" title="Supply used / supply cap">Supply 0/0</span>
        <span class="res-style" id="res-style">Shuttle Rigs</span>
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
            <div class="squad-quick-btns">
              <button id="focus-hq-btn" class="hud-btn small" title="Center Camera on HQ [Home]">HQ [Home]</button>
              <button id="select-workers-btn" class="hud-btn small" title="Select Harvesters [W]">Workers [W]</button>
              <button id="select-all-btn" class="hud-btn small" title="Select Combat Units [Q]">Army [Q]</button>
            </div>
          </div>
          <div id="squad-pills" class="squad-pills">No units selected</div>
          <div class="squad-hp-track">
            <div id="squad-hp-fill" class="squad-hp-fill"></div>
          </div>
        </div>

        <div class="hq-panel">
          <div class="hq-header">
            <span class="prod-title-wrap">
              <img id="prod-portrait" class="prod-portrait" alt="" hidden />
              <span class="squad-title" id="prod-title">PRODUCTION · TRAIN & UPGRADE</span>
            </span>
            <span id="hq-queue-label" class="hq-queue-label">Idle</span>
          </div>
          <div id="building-chips" class="building-chips"></div>
          <div class="queue-track"><div id="queue-fill" class="queue-fill"></div></div>
          <div id="queue-badges" class="queue-badges"></div>
          <div id="train-grid" class="train-grid"></div>
          <div id="build-grid" class="build-grid"></div>
          <div id="upgrade-grid" class="upgrade-grid"></div>
          <div id="construct-panel" class="construct-panel" style="display:none">
            <div class="construct-label" id="construct-label">Constructing 0%</div>
            <div class="queue-track"><div id="construct-fill" class="queue-fill construct-fill"></div></div>
            <button id="cancel-build-btn" class="hud-btn small" title="Cancel construction (75% refund)">Cancel Construction</button>
          </div>
        </div>

        <div class="command-card">
          <button id="cmd-attack" class="cmd-btn" title="Attack-Move [A]">
            <img class="cmd-icon" src="/assets/icons/cmd_attack.png" alt="" />
            <span class="cmd-name">Attack</span>
            <span class="cmd-key">A</span>
          </button>
          <button id="cmd-stop" class="cmd-btn" title="Stop [S]">
            <img class="cmd-icon" src="/assets/icons/cmd_stop.png" alt="" />
            <span class="cmd-name">Stop</span>
            <span class="cmd-key">S</span>
          </button>
          <button id="cmd-hold" class="cmd-btn" title="Hold Position [H]">
            <img class="cmd-icon" src="/assets/icons/upg_armor.png" alt="" />
            <span class="cmd-name">Hold</span>
            <span class="cmd-key">H</span>
          </button>
          <button id="cmd-patrol" class="cmd-btn" title="Patrol [P]">
            <img class="cmd-icon" src="/assets/icons/cmd_patrol.png" alt="" />
            <span class="cmd-name">Patrol</span>
            <span class="cmd-key">P</span>
          </button>
          <button id="ability-btn" class="cmd-btn ability" title="Trigger Race Ability [E]" style="display:none">
            <img id="ability-icon" class="cmd-icon" src="/assets/icons/ab_ranger.png" alt="" />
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
    this.resStripEl = this.root.querySelector('#resource-strip')!;
    this.trainGridEl = this.root.querySelector('#train-grid')!;
    this.upgradeGridEl = this.root.querySelector('#upgrade-grid')!;
    this.hqQueueEl = this.root.querySelector('#hq-queue-label')!;
    this.buildingChipsEl = this.root.querySelector('#building-chips')!;
    this.queueTrackEl = this.root.querySelector('#queue-fill')!;
    this.queueBadgesEl = this.root.querySelector('#queue-badges')!;
    this.buildGridEl = this.root.querySelector('#build-grid')!;
    this.minimapCanvas = this.root.querySelector('#minimap-canvas')!;
    this.speedBtns = Array.from(this.root.querySelectorAll('.speed-btn'));

    const emitMatchup = () => {
      const pf = Number(this.playerFactionSel.value);
      this.setPlayerFaction(pf);
      this.cb.onMatchupChange(pf, Number(this.enemyFactionSel.value));
      this.playerFactionSel.blur();
      this.enemyFactionSel.blur();
    };
    this.playerFactionSel.addEventListener('change', emitMatchup);
    this.enemyFactionSel.addEventListener('change', emitMatchup);

    this.root.querySelector('#restart-btn')!.addEventListener('click', () => this.cb.onRestart());
    this.root.querySelector('#launch-attack-btn')!.addEventListener('click', () => this.cb.onLaunchEnemyAttack());
    this.root.querySelector('#banner-restart')!.addEventListener('click', () => this.cb.onRestart());
    this.pauseBtn.addEventListener('click', () => this.cb.onTogglePause());
    this.muteBtn.addEventListener('click', () => this.cb.onToggleMute());
    this.hpBtn.addEventListener('click', () => this.cb.onToggleHp());
    this.root.querySelector('#cam-btn')!.addEventListener('click', () => this.cb.onToggleShowcaseCam());
    this.root.querySelector('#focus-hq-btn')!.addEventListener('click', () => this.cb.onFocusHq());
    this.root.querySelector('#select-workers-btn')!.addEventListener('click', () => this.cb.onSelectHarvesters());
    this.root.querySelector('#select-all-btn')!.addEventListener('click', () => this.cb.onSelectAll());

    this.trainGridEl.addEventListener('click', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-train-kind]') as HTMLButtonElement | null;
      if (btn && btn.getAttribute('aria-disabled') !== 'true') this.cb.onTrainUnit(Number(btn.dataset.trainKind));
    });
    this.upgradeGridEl.addEventListener('click', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-upgrade-id]') as HTMLButtonElement | null;
      if (btn && btn.getAttribute('aria-disabled') !== 'true') this.cb.onBuyUpgrade(Number(btn.dataset.upgradeId));
    });
    this.buildingChipsEl.addEventListener('click', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-building-id]') as HTMLButtonElement | null;
      if (btn) this.cb.onSelectBuilding(Number(btn.dataset.buildingId));
    });
    this.buildGridEl.addEventListener('click', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-build-kind]') as HTMLButtonElement | null;
      if (btn && btn.getAttribute('aria-disabled') !== 'true') this.cb.onBeginBuild(Number(btn.dataset.buildKind));
    });
    this.queueBadgesEl.addEventListener('click', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-queue-slot]') as HTMLButtonElement | null;
      if (btn) this.cb.onCancelQueueSlot(Number(btn.dataset.buildingId), Number(btn.dataset.queueSlot));
    });
    this.root.querySelector('#cancel-build-btn')!.addEventListener('click', () => {
      const id = Number((this.root.querySelector('#cancel-build-btn') as HTMLButtonElement).dataset.buildingId);
      if (id > 0) this.cb.onCancelBuild(id);
    });
    this.setPlayerFaction(Faction.Vanguard);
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

  setPlayerFaction(faction: number): void {
    this.currentFaction = faction;
    this.lastTrainKey = '';
    const roster = FACTION_ROSTERS[faction] ?? FACTION_ROSTERS[Faction.Vanguard];
    this.trainGridEl.innerHTML = roster
      .map((opt) => {
        const costs = [
          `<span class="c-a">${opt.alloy}A</span>`,
          opt.flux > 0 ? `<span class="c-f">${opt.flux}F</span>` : '',
          opt.resonance > 0 ? `<span class="c-r">${opt.resonance}R</span>` : '',
        ]
          .filter(Boolean)
          .join(' ');
        return `
          <button class="train-btn with-icon" data-train-kind="${opt.kind}" title="Train ${opt.name} (${opt.alloy}A${opt.flux ? ` ${opt.flux}F` : ''}${opt.resonance ? ` ${opt.resonance}R` : ''})">
            ${hudIconImg(unitIconSrc(opt.kind), 'hud-icon')}
            <span class="train-copy">
              <span class="t-name">${opt.name}</span>
              <span class="t-cost">${costs}</span>
              <span class="btn-reason"></span>
            </span>
          </button>
        `;
      })
      .join('');

    this.upgradeGridEl.innerHTML = UPGRADE_META.map(
      (u) => `
        <button class="upg-btn with-icon" data-upgrade-id="${u.id}" title="${u.name} (${u.bonus})">
          <img class="upg-icon" src="${u.icon}" alt="" />
          <span class="upg-copy">
            <span class="u-name">${u.name} <b class="u-lvl" id="upg-lvl-${u.id}">Lv0</b></span>
            <span class="u-cost" id="upg-cost-${u.id}">70A 45F 35R</span>
            <span class="btn-reason"></span>
          </span>
        </button>
      `,
    ).join('');

    const styleEl = this.resStripEl.querySelector('#res-style');
    if (styleEl) {
      styleEl.textContent = HARVEST_STYLE_BADGES[faction] ?? 'Harvesters';
    }
  }

  update(
    stats: SimStats,
    eco: TeamEconomy,
    buildings: ReadonlyMap<number, RenderedBuildingInfo>,
    fps: number,
    simMs: number,
    apm: number,
    selectedIds: ReadonlySet<number>,
    units: ReadonlyMap<number, RenderedUnitInfo>,
    cursorMode: CursorCommandMode,
    selectedBuildingId: number | null = null,
  ): void {
    const elA = this.resStripEl.querySelector('#res-alloy');
    const elF = this.resStripEl.querySelector('#res-flux');
    const elR = this.resStripEl.querySelector('#res-res');
    const elW = this.resStripEl.querySelector('#res-workers');
    const elS = this.resStripEl.querySelector('#res-supply');
    if (elA) elA.textContent = String(eco.alloy);
    if (elF) elF.textContent = String(eco.flux);
    if (elR) elR.textContent = String(eco.resonance);
    if (elW) {
      elW.textContent =
        eco.extractors > 0
          ? `${eco.harvesters} Workers · ${eco.extractors} Active Nodes`
          : `${eco.harvesters} Workers`;
    }
    if (elS) {
      elS.textContent = `Supply ${eco.supplyUsed}/${eco.supplyCap}`;
      elS.classList.toggle('supply-blocked', eco.supplyUsed >= eco.supplyCap);
    }

    let playerHq: RenderedBuildingInfo | undefined;
    const playerProducers: RenderedBuildingInfo[] = [];
    const playerBuildings: RenderedBuildingInfo[] = [];
    for (const b of buildings.values()) {
      if (b.team !== 0) continue;
      if (b.kind === BuildingKind.CommandHQ) playerHq = b;
      if (isProductionBuilding(b.kind)) playerBuildings.push(b);
      if (isProductionBuilding(b.kind) && b.constructProgress >= 0.999) playerProducers.push(b);
    }

    const producerAlive = (unitKind: number): boolean => {
      const want = producerKindForUnit(this.currentFaction, unitKind);
      return playerProducers.some((b) => b.kind === want);
    };

    const findProducer = (unitKind: number): RenderedBuildingInfo | undefined => {
      const selected = selectedBuildingId !== null ? buildings.get(selectedBuildingId) : undefined;
      if (selected && selected.team === 0 && buildingTrainsUnit(selected.kind, this.currentFaction, unitKind, producerAlive(unitKind))) {
        return selected;
      }
      const want = producerKindForUnit(this.currentFaction, unitKind);
      const matches = playerProducers.filter((b) => b.kind === want && b.queueLen < 6);
      matches.sort((a, b) => a.queueLen - b.queueLen || a.id - b.id);
      return matches[0] ?? (want !== BuildingKind.CommandHQ && !producerAlive(unitKind) ? playerHq : undefined);
    };

    const selectedBldg =
      selectedBuildingId !== null ? buildings.get(selectedBuildingId) : undefined;
    const focusBldg = selectedBldg && selectedBldg.team === 0 ? selectedBldg : undefined;
    const prodTitle = this.root.querySelector('#prod-title');
    const prodPortrait = this.root.querySelector('#prod-portrait') as HTMLImageElement | null;
    if (prodTitle) {
      prodTitle.textContent = focusBldg
        ? buildingDisplayName(focusBldg.kind, focusBldg.faction).toUpperCase()
        : 'PRODUCTION · TRAIN & UPGRADE';
    }
    if (prodPortrait) {
      if (focusBldg) {
        const src = buildingIconSrc(focusBldg.kind, focusBldg.faction);
        if (prodPortrait.getAttribute('src') !== src) prodPortrait.src = src;
        prodPortrait.hidden = false;
      } else {
        prodPortrait.hidden = true;
      }
    }

    const chipHtml = playerBuildings
      .slice()
      .sort((a, b) => a.kind - b.kind || a.id - b.id)
      .map((b) => {
        const active = focusBldg?.id === b.id ? ' active' : '';
        const q = b.constructProgress < 0.999
          ? ` · ${Math.round(b.constructProgress * 100)}%`
          : b.queueLen > 0
            ? ` · Q${b.queueLen}`
            : '';
        return `<button class="bldg-chip${active}" data-building-id="${b.id}" title="Select ${buildingDisplayName(b.kind, b.faction)}">${hudIconImg(buildingIconSrc(b.kind, b.faction), 'chip-icon')}${buildingDisplayName(b.kind, b.faction)}${q}</button>`;
      })
      .join('');
    if (chipHtml !== this.lastChipHtml) {
      this.lastChipHtml = chipHtml;
      this.buildingChipsEl.innerHTML = chipHtml;
    }

    const queueSource = focusBldg ?? playerProducers.find((b) => b.queueLen > 0);
    if (!playerHq) {
      this.hqQueueEl.textContent = 'HQ Destroyed';
      this.queueTrackEl.style.width = '0%';
      if (this.lastQueueHtml !== '') {
        this.lastQueueHtml = '';
        this.queueBadgesEl.innerHTML = '';
      }
    } else if (queueSource && queueSource.queueLen > 0) {
      const unitLabel = UNIT_NAMES[queueSource.activeTrainKind] ?? 'Unit';
      this.hqQueueEl.textContent = `Training ${unitLabel} (${Math.round(queueSource.trainProgress * 100)}%) · Q:${queueSource.queueLen}`;
      this.queueTrackEl.style.width = `${Math.round(queueSource.trainProgress * 100)}%`;
      const queueHtml = queueSource.queue
        .map((kind, slot) => {
          const label = UNIT_NAMES[kind] ?? 'Unit';
          return `<button class="queue-badge" data-building-id="${queueSource.id}" data-queue-slot="${slot}" title="Cancel ${label} (refund)">${hudIconImg(unitIconSrc(kind), 'queue-icon')}${slot + 1}. ${label}</button>`;
        })
        .join('');
      if (queueHtml !== this.lastQueueHtml) {
        this.lastQueueHtml = queueHtml;
        this.queueBadgesEl.innerHTML = queueHtml;
      }
    } else {
      this.hqQueueEl.textContent = focusBldg ? `${buildingDisplayName(focusBldg.kind, focusBldg.faction)} Ready` : 'Production Ready';
      this.queueTrackEl.style.width = '0%';
      if (this.lastQueueHtml !== '') {
        this.lastQueueHtml = '';
        this.queueBadgesEl.innerHTML = '';
      }
    }

    const formatShortfall = (alloy: number, flux: number, resonance: number) => {
      const shortList: string[] = [];
      const fullList: string[] = [];
      const shortAlloy = Math.max(0, alloy - eco.alloy);
      const shortFlux = Math.max(0, flux - eco.flux);
      const shortRes = Math.max(0, resonance - eco.resonance);
      if (shortAlloy > 0) {
        shortList.push(`${shortAlloy}A`);
        fullList.push(`${shortAlloy} Alloy`);
      }
      if (shortFlux > 0) {
        shortList.push(`${shortFlux}F`);
        fullList.push(`${shortFlux} Flux`);
      }
      if (shortRes > 0) {
        shortList.push(`${shortRes}R`);
        fullList.push(`${shortRes} Resonance`);
      }
      return { shortAlloy, shortFlux, shortRes, shortList, fullList };
    };

    const roster = FACTION_ROSTERS[this.currentFaction] ?? FACTION_ROSTERS[Faction.Vanguard];
    const visibleRoster = focusBldg
      ? roster.filter((opt) => buildingTrainsUnit(focusBldg.kind, this.currentFaction, opt.kind, producerAlive(opt.kind)))
      : roster;
    const trainKey = `${this.currentFaction}:${focusBldg?.id ?? 'all'}:${visibleRoster.map((o) => o.kind).join(',')}`;
    if (trainKey !== this.lastTrainKey) {
      this.lastTrainKey = trainKey;
      this.trainGridEl.innerHTML = visibleRoster
        .map((opt, idx) => {
          const costs = [
            `<span class="c-a">${opt.alloy}A</span>`,
            opt.flux > 0 ? `<span class="c-f">${opt.flux}F</span>` : '',
            opt.resonance > 0 ? `<span class="c-r">${opt.resonance}R</span>` : '',
          ]
            .filter(Boolean)
            .join(' ');
          return `
          <button class="train-btn with-icon" data-train-kind="${opt.kind}" title="Train ${opt.name} (${opt.alloy}A${opt.flux ? ` ${opt.flux}F` : ''}${opt.resonance ? ` ${opt.resonance}R` : ''})">
            ${hudIconImg(unitIconSrc(opt.kind), 'hud-icon')}
            <span class="train-copy">
              <span class="t-name">${opt.name}</span>
              <span class="t-cost">${costs}</span>
              <span class="btn-reason"></span>
              <span class="t-key">${idx + 1}</span>
            </span>
          </button>
        `;
        })
        .join('');
    }

    const trainBtns = this.trainGridEl.querySelectorAll<HTMLButtonElement>('button[data-train-kind]');
    trainBtns.forEach((btn) => {
      const kind = Number(btn.dataset.trainKind);
      const opt = roster.find((o) => o.kind === kind);
      if (!opt) return;
      const producer = findProducer(opt.kind);
      const supplyCost = unitSupplyCost(opt.kind);
      const supplyBlocked = eco.supplyUsed + supplyCost > eco.supplyCap;
      const constructingSelected = Boolean(focusBldg && focusBldg.constructProgress < 0.999);
      const queueFull = Boolean(producer && producer.queueLen >= 6);
      const { shortAlloy, shortFlux, shortRes, shortList, fullList } = formatShortfall(
        opt.alloy,
        opt.flux,
        opt.resonance,
      );

      const shortReasons: string[] = [];
      const fullReasons: string[] = [];
      if (constructingSelected) {
        shortReasons.push('Constructing');
        fullReasons.push('Building still under construction');
      }
      if (!producer) {
        const want = producerKindForUnit(this.currentFaction, opt.kind);
        const wantName = buildingDisplayName(want, this.currentFaction);
        shortReasons.push(!playerHq && want === BuildingKind.CommandHQ ? 'No HQ' : `No ${wantName}`);
        fullReasons.push(`Requires ${wantName}`);
      }
      if (queueFull) {
        shortReasons.push('Queue 6/6');
        fullReasons.push('Production queue full (6/6)');
      }
      if (supplyBlocked) {
        shortReasons.push(`Supply ${eco.supplyUsed}/${eco.supplyCap}`);
        fullReasons.push(`Supply cap reached (${eco.supplyUsed}/${eco.supplyCap}, needs +${supplyCost})`);
      }
      if (shortList.length > 0) {
        shortReasons.push(`Need ${shortList.join(' ')}`);
        fullReasons.push(`Need ${fullList.join(', ')}`);
      }

      const blocked = fullReasons.length > 0;
      btn.classList.toggle('is-disabled', blocked);
      btn.setAttribute('aria-disabled', blocked ? 'true' : 'false');
      const queued = producer?.queue.filter((k) => k === opt.kind).length ?? 0;
      btn.classList.toggle('queued', queued > 0);
      btn.classList.toggle('supply-blocked', supplyBlocked);
      btn.querySelector('.c-a')?.classList.toggle('short', shortAlloy > 0);
      btn.querySelector('.c-f')?.classList.toggle('short', shortFlux > 0);
      btn.querySelector('.c-r')?.classList.toggle('short', shortRes > 0);
      const reasonEl = btn.querySelector('.btn-reason');
      if (reasonEl) reasonEl.textContent = shortReasons[0] ?? '';
      btn.title = blocked
        ? `Cannot train ${opt.name}: ${fullReasons.join(' · ')}`
        : queued > 0
          ? `Train ${opt.name} · ${queued} queued`
          : `Train ${opt.name}`;
    });

    const constructPanel = this.root.querySelector('#construct-panel') as HTMLDivElement | null;
    const constructLabel = this.root.querySelector('#construct-label');
    const constructFill = this.root.querySelector('#construct-fill') as HTMLDivElement | null;
    const cancelBuildBtn = this.root.querySelector('#cancel-build-btn') as HTMLButtonElement | null;
    if (constructPanel && constructLabel && constructFill && cancelBuildBtn) {
      if (focusBldg && focusBldg.constructProgress < 0.999) {
        constructPanel.style.display = 'flex';
        const pct = Math.round(focusBldg.constructProgress * 100);
        constructLabel.textContent = `Constructing ${pct}%`;
        constructFill.style.width = `${pct}%`;
        cancelBuildBtn.dataset.buildingId = String(focusBldg.id);
        this.hqQueueEl.textContent = `Under construction ${pct}%`;
        this.queueTrackEl.style.width = `${pct}%`;
      } else {
        constructPanel.style.display = 'none';
      }
    }

    const showBuild = !focusBldg || focusBldg.kind === BuildingKind.CommandHQ;
    const builds = constructableBuildingsForFaction(this.currentFaction);
    this.buildGridEl.style.display = showBuild ? 'grid' : 'none';
    const buildHtml = builds
      .map((b) => {
        const { shortAlloy, shortFlux, shortRes, shortList, fullList } = formatShortfall(
          b.alloy,
          b.flux,
          b.resonance,
        );
        const costs = [
          `<span class="c-a${shortAlloy > 0 ? ' short' : ''}">${b.alloy}A</span>`,
          b.flux > 0 ? `<span class="c-f${shortFlux > 0 ? ' short' : ''}">${b.flux}F</span>` : '',
          b.resonance > 0 ? `<span class="c-r${shortRes > 0 ? ' short' : ''}">${b.resonance}R</span>` : '',
        ]
          .filter(Boolean)
          .join(' ');
        const shortReasons: string[] = [];
        const fullReasons: string[] = [];
        if (!playerHq) {
          shortReasons.push('No HQ');
          fullReasons.push('Requires Command HQ');
        }
        if (shortList.length > 0) {
          shortReasons.push(`Need ${shortList.join(' ')}`);
          fullReasons.push(`Need ${fullList.join(', ')}`);
        }
        const blocked = fullReasons.length > 0;
        const tooltip = blocked
          ? `Cannot build ${b.name}: ${fullReasons.join(' · ')}`
          : `Build extra ${b.name}`;
        return `<button class="build-btn with-icon${blocked ? ' is-disabled' : ''}" data-build-kind="${b.kind}" aria-disabled="${blocked ? 'true' : 'false'}" title="${tooltip}">${hudIconImg(buildingIconSrc(b.kind, this.currentFaction), 'hud-icon')}<span class="train-copy"><span class="t-name">${b.name}</span><span class="t-cost">${costs}</span><span class="btn-reason">${shortReasons[0] ?? ''}</span></span></button>`;
      })
      .join('');
    if (buildHtml !== this.lastBuildHtml) {
      this.lastBuildHtml = buildHtml;
      this.buildGridEl.innerHTML = buildHtml;
    }

    const levels = [eco.weaponLevel, eco.armorLevel, eco.overdriveLevel];
    const upgBtns = this.upgradeGridEl.querySelectorAll<HTMLButtonElement>('button[data-upgrade-id]');
    upgBtns.forEach((btn, idx) => {
      const meta = UPGRADE_META[idx];
      const lvl = levels[idx] ?? 0;
      const lvlEl = btn.querySelector('.u-lvl');
      const costEl = btn.querySelector('.u-cost');
      const reasonEl = btn.querySelector('.btn-reason');
      if (lvlEl) lvlEl.textContent = `Lv${lvl}/3`;
      if (lvl >= 3) {
        if (costEl && costEl.textContent !== 'MAXED') {
          costEl.textContent = 'MAXED';
          costEl.removeAttribute('data-cost-key');
        }
        if (reasonEl) reasonEl.textContent = '';
        btn.classList.add('is-disabled');
        btn.setAttribute('aria-disabled', 'true');
        btn.title = meta ? `${meta.name}: Max level (3/3)` : 'Max level (3/3)';
      } else {
        const next = lvl + 1;
        const ca = 70 * next;
        const cf = 45 * next;
        const cr = 35 * next;
        const { shortAlloy, shortFlux, shortRes, shortList, fullList } = formatShortfall(ca, cf, cr);
        const costKey = `${ca}:${shortAlloy > 0 ? 1 : 0}|${cf}:${shortFlux > 0 ? 1 : 0}|${cr}:${shortRes > 0 ? 1 : 0}`;
        if (costEl && costEl.getAttribute('data-cost-key') !== costKey) {
          costEl.setAttribute('data-cost-key', costKey);
          costEl.innerHTML = `<span class="c-a${shortAlloy > 0 ? ' short' : ''}">${ca}A</span> <span class="c-f${shortFlux > 0 ? ' short' : ''}">${cf}F</span> <span class="c-r${shortRes > 0 ? ' short' : ''}">${cr}R</span>`;
        }
        const shortReasons: string[] = [];
        const fullReasons: string[] = [];
        if (!playerHq) {
          shortReasons.push('No HQ');
          fullReasons.push('Requires Command HQ');
        }
        if (shortList.length > 0) {
          shortReasons.push(`Need ${shortList.join(' ')}`);
          fullReasons.push(`Need ${fullList.join(', ')}`);
        }
        const blocked = fullReasons.length > 0;
        if (reasonEl) reasonEl.textContent = shortReasons[0] ?? '';
        btn.classList.toggle('is-disabled', blocked);
        btn.setAttribute('aria-disabled', blocked ? 'true' : 'false');
        const label = meta ? meta.name : 'Upgrade';
        btn.title = blocked
          ? `Cannot research ${label}: ${fullReasons.join(' · ')}`
          : meta
            ? `${meta.name} (${meta.bonus})`
            : label;
      }
    });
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
        .map(([k, c]) => {
          const kind = Number(k);
          return `<span class="unit-pill kind-${k}">${hudIconImg(unitIconSrc(kind), 'pill-icon')}<b>${c}×</b> ${UNIT_NAMES[kind] ?? 'Unit'}</span>`;
        })
        .join('');
      this.squadHpBarEl.style.width = `${Math.round(sel.avgHp * 100)}%`;

      if (sel.abilityLabel) {
        this.abilityBtn.style.display = 'flex';
        const nameEl = this.abilityBtn.querySelector('.cmd-name')!;
        nameEl.textContent = sel.abilityLabel;
        const iconEl = this.abilityBtn.querySelector('#ability-icon') as HTMLImageElement | null;
        const primaryKind = Object.keys(sel.counts).map(Number).find((k) => ABILITY_ICON_BY_KIND[k]);
        if (iconEl && primaryKind !== undefined) {
          const src = ABILITY_ICON_BY_KIND[primaryKind];
          if (iconEl.getAttribute('src') !== src) iconEl.src = src;
        }
        this.abilityBtn.classList.toggle('active-buff', sel.buffActive || sel.abilityReady);
        this.abilityBtn.title = primaryKind !== undefined && ABILITY_TOOLTIP_BY_KIND[primaryKind]
          ? ABILITY_TOOLTIP_BY_KIND[primaryKind]
          : 'Trigger Race Ability [E]';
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
