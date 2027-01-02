import { ControlGroupEntry, CursorCommandMode, getAbilityLabel } from './input';
import type { RenderedBuildingInfo, RenderedUnitInfo } from './renderer/types';
import {
  BuildingKind,
  Faction,
  FACTION_ROSTERS,
  buildingDisplayName,
  buildingTrainsUnit,
  constructableBuildingsForFaction,
  turretTechRequirement,
  isHarvesterKind,
  isProductionBuilding,
  producerKindForUnit,
  ScenarioState,
  SimStats,
  TeamEconomy,
  UnitKind,
} from './simBridge';
import { applyHudChrome, initHudChrome } from './ui/hudChrome';
import { applyOutcomeScreen, hideOutcomeScreen, outcomeMarkup } from './ui/outcomeScreen';

export interface HudCallbacks {
  onMatchupChange: (playerFaction: number, enemyFaction: number) => void;
  onRestart: () => void;
  onReturnToMenu: () => void;
  onTogglePause: () => void;
  onSpeedChange: (speed: number) => void;
  onToggleMute: () => void;
  onToggleHp: () => void;
  onToggleFog: () => void;
  onToggleEditor: () => void;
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
  onSelectBuilding: (buildingId: number, additive?: boolean) => void;
  onSelectBuildingKind: (buildingKind: number) => void;
  onRecallControlGroup: (slot: number, forceCenter: boolean) => void;
  onSaveControlGroup: (slot: number) => void;
  onClearControlGroup: (slot: number) => void;
  onSelectSubgroup: (kind: number, isolate: boolean) => void;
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

const SHORT_UNIT_NAMES: Record<number, string> = {
  [UnitKind.Ranger]: 'Ranger',
  [UnitKind.Aegis]: 'Aegis',
  [UnitKind.Valkyrie]: 'Valkyrie',
  [UnitKind.Vulcan]: 'Vulcan',
  [UnitKind.Argus]: 'Argus',
  [UnitKind.VectorDrone]: 'Vector',
  [UnitKind.Tessera]: 'Tessera',
  [UnitKind.NaniteWeaver]: 'Weaver',
  [UnitKind.PrismObelisk]: 'Obelisk',
  [UnitKind.SanctumWarden]: 'Warden',
  [UnitKind.RazorMite]: 'Mite',
  [UnitKind.NyxLasher]: 'Nyx',
  [UnitKind.VesperSlinger]: 'Vesper',
  [UnitKind.MawLeviathan]: 'Maw',
  [UnitKind.VeilCantor]: 'Cantor',
  [UnitKind.UmbraBombard]: 'Bombard',
  [UnitKind.ScavengerRig]: 'Rig',
  [UnitKind.FabricatorDrone]: 'Fab',
  [UnitKind.SporeForager]: 'Forager',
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
  if (kind === BuildingKind.AxiomSentinel) return '/assets/concept/ui/hud/bldg_axiom_sentinel.png';
  if (kind === BuildingKind.VanguardBastion) return '/assets/concept/ui/hud/bldg_vanguard_bastion.png';
  if (kind === BuildingKind.XenovirSpine) return '/assets/concept/ui/hud/bldg_xenovir_spine.png';
  if (kind === BuildingKind.VanguardSupplyDepot) return '/assets/icons/bldg_supply_depot.png';
  if (kind === BuildingKind.AxiomSupplyCapacitor) return '/assets/concept/ui/hud/bldg_axiom_supply_capacitor.png';
  if (kind === BuildingKind.XenovirSupplyNode) return '/assets/concept/ui/hud/bldg_xenovir_supply_node.png';
  if (faction === Faction.Axiom) return '/assets/concept/ui/hud/bldg_axiom_supply_capacitor.png';
  if (faction === Faction.Xenovir) return '/assets/concept/ui/hud/bldg_xenovir_supply_node.png';
  return '/assets/concept/ui/hud/vanguard_supply_depot.webp';
}

function supplyIconSrc(faction: number): string {
  if (faction === Faction.Axiom) return '/assets/concept/ui/hud/bldg_axiom_supply_capacitor.png';
  if (faction === Faction.Xenovir) return '/assets/concept/ui/hud/bldg_xenovir_supply_node.png';
  return '/assets/concept/ui/hud/vanguard_supply_depot.webp';
}

function supplyBuildingTip(faction: number): string {
  if (faction === Faction.Axiom) {
    return 'Axiom Supply Capacitor — expands Mesh-Link build field & raises supply by 8. Fabricator Drone seeds beacon, then self-compiles.';
  }
  if (faction === Faction.Xenovir) {
    return 'Xenovir Supply Node — brood sac cluster that emits permanent BioBloom & raises supply by 8. Sprouts on BioBloom (no worker needed).';
  }
  return 'Vanguard Supply Depot — armored stores that raise supply by 8. Orbital Drop-In anywhere in active vision (no worker needed).';
}

function defenseBuildTip(kind: number, name: string, hotkey?: string): string {
  const key = hotkey ? ` [${hotkey}]` : '';
  if (kind === BuildingKind.VanguardBastion) {
    return `Vanguard Bastion${key} — armored splash cannon bunker. Orbital Drop-In anywhere in active vision (no worker needed).`;
  }
  if (kind === BuildingKind.AxiomSentinel) {
    return `Axiom Sentinel${key} — gold-and-obsidian beam spire. Seeded by a Fabricator Drone inside Mesh-Link field, then self-compiles.`;
  }
  if (kind === BuildingKind.XenovirSpine) {
    return `Xenovir Spine${key} — bio-plasma turret that slows and burns. Sprouts directly from friendly BioBloom (no worker needed).`;
  }
  if (kind === BuildingKind.VanguardSupplyDepot) {
    return `Vanguard Supply Depot${key} — armored stores that raise supply by 8. Orbital Drop-In anywhere in active vision (no worker needed).`;
  }
  if (kind === BuildingKind.AxiomSupplyCapacitor) {
    return `Axiom Supply Capacitor${key} — expands Mesh-Link build field & raises supply by 8. Seeded by a Fabricator Drone anywhere, then self-compiles.`;
  }
  if (kind === BuildingKind.XenovirSupplyNode) {
    return `Xenovir Supply Node${key} — emits permanent BioBloom & raises supply by 8. Sprouts directly from friendly BioBloom (no worker needed).`;
  }
  return `Build ${name}${key}`;
}

function hudIconImg(src: string | undefined, className: string): string {
  return src ? `<img class="${className}" src="${src}" alt="" />` : '';
}

function shortBuildingName(kind: number, faction: number): string {
  const full = buildingDisplayName(kind, faction);
  if (full === 'Command HQ') return 'HQ';
  if (full === 'Consensus Spire') return 'Spire';
  if (full === 'Brood-Ark Heart') return 'Ark';
  if (full === 'Drop Armory') return 'Armory';
  if (full === 'Strider Gantry') return 'Gantry';
  if (full === 'Chassis Compiler') return 'Compiler';
  if (full === 'Singularity Forge') return 'Forge';
  if (full === 'Gestation Polyp') return 'Polyp';
  if (full === 'Chrysalis Pit') return 'Pit';
  if (full === 'Axiom Sentinel') return 'Sentinel';
  if (full === 'Vanguard Bastion') return 'Bastion';
  if (full === 'Xenovir Spine') return 'Spine';
  if (full === 'Vanguard Supply Depot') return 'Depot';
  if (full === 'Axiom Supply Capacitor') return 'Capacitor';
  if (full === 'Xenovir Supply Node') return 'Node';
  return full;
}

export class HudController {
  private playerFactionSel!: HTMLSelectElement;
  private enemyFactionSel!: HTMLSelectElement;
  private pauseBtn!: HTMLButtonElement;
  private speedCycleBtn!: HTMLButtonElement;
  private muteBtn!: HTMLButtonElement;
  private hpBtn!: HTMLButtonElement;
  private fogBtn!: HTMLButtonElement;
  private statsToggleBtn!: HTMLButtonElement;
  private speedBtns: HTMLButtonElement[] = [];

  private matchClockEl!: HTMLSpanElement;
  private telemetryEl!: HTMLDivElement;
  private modeBadgeEl!: HTMLSpanElement;
  private bannerEl!: HTMLDivElement;

  private toolsDrawer!: HTMLDivElement;
  private toolsToggleBtn!: HTMLButtonElement;
  private resStripEl!: HTMLDivElement;
  private currentSpeed = 1;
  private statsVisible = false;

  private controlGroupsEl!: HTMLDivElement;
  private consolePortraitEl!: HTMLDivElement;
  private consoleTitleEl!: HTMLSpanElement;
  private consoleMetaEl!: HTMLSpanElement;
  private consoleBodyEl!: HTMLDivElement;

  private ctxPortraitEl!: HTMLImageElement;
  private ctxTitleEl!: HTMLSpanElement;
  private ctxSubtitleEl!: HTMLSpanElement;
  private ctxBodyEl!: HTMLDivElement;

  private currentFaction: number = Faction.Vanguard;
  private lastBuildingMap: ReadonlyMap<number, RenderedBuildingInfo> = new Map();
  private lastGroupsKey = '';
  private lastConsoleKey = '';
  private lastCtxKey = '';

  minimapCanvas!: HTMLCanvasElement;

  constructor(private root: HTMLElement, private cb: HudCallbacks) {
    this.buildDom();
    initHudChrome(this.root, this.currentFaction);
  }

  private buildDom(): void {
    this.root.innerHTML = `
      <div id="telemetry-pill" class="telemetry-pill" hidden>Loading Sector 09...</div>

      <div id="resource-strip" class="resource-strip">
        <span class="res-item alloy" title="Ferrite Alloy — Base Matter"><span class="res-well"><img class="res-icon" src="/assets/icons/res_alloy.png" alt="" /></span><span class="res-track"><span class="res-label">Alloy</span><b id="res-alloy">2000</b></span></span>
        <span class="res-item flux" title="Plasma Flux — High-Energy Fuel"><span class="res-well"><img class="res-icon" src="/assets/icons/res_flux.png" alt="" /></span><span class="res-track"><span class="res-label">Flux</span><b id="res-flux">800</b></span></span>
        <span class="res-item resonance" title="Resonance Crystal — Relay Catalyst"><span class="res-well"><img class="res-icon" src="/assets/icons/res_resonance.png" alt="" /></span><span class="res-track"><span class="res-label">Res</span><b id="res-res">400</b></span></span>
        <div class="res-meta-bar">
          <span class="res-meta" id="res-workers" title="Modular Rigs">3 Workers</span>
          <span class="res-meta" id="res-supply" title="Supply used / supply cap"><img class="res-supply-icon" id="res-supply-icon" src="/assets/concept/ui/hud/vanguard_supply_depot.webp" alt="" />0/0</span>
        </div>
      </div>

      <div class="hud-top-actions">
        <span id="match-clock" class="match-clock" title="Match Time">00:00</span>
        <button id="pause-btn" class="hud-btn compact" title="Pause / Resume [K]">Pause</button>
        <button id="speed-cycle-btn" class="hud-btn compact" title="Cycle Simulation Speed">1.0x</button>
        <button id="mute-btn" class="hud-btn compact" title="Toggle Sound Effects">SFX</button>
        <button id="tools-toggle" class="hud-btn compact accent" title="Match Options, Sandbox &amp; Feel Lab">Menu &#x25BE;</button>
      </div>

      <aside id="tools-drawer" class="tools-drawer" aria-label="Match Options and Feel Lab">
        <div class="tools-drawer-header">
          <div class="tools-tabs" role="tablist">
            <button type="button" class="tools-tab-btn active" data-drawer-tab="match" role="tab" aria-selected="true">Match</button>
            <button type="button" class="tools-tab-btn" data-drawer-tab="feel" role="tab" aria-selected="false">Feel Lab</button>
          </div>
          <button type="button" id="tools-close" class="tools-close-btn" title="Close Menu">&times;</button>
        </div>

        <div id="tools-tab-match" class="tools-tab-pane active" role="tabpanel">
          <div class="tools-section-label">Matchup</div>
          <div class="tools-matchup-row">
            <span class="vs-label">You</span>
            <select id="player-faction" class="hud-select">
              ${FACTIONS.map((f) => `<option value="${f.id}">${f.name}</option>`).join('')}
            </select>
          </div>
          <div class="tools-matchup-row">
            <span class="vs-label">vs</span>
            <select id="enemy-faction" class="hud-select">
              ${FACTIONS.map((f) => `<option value="${f.id}" ${f.id === 2 ? 'selected' : ''}>${f.name}</option>`).join('')}
            </select>
          </div>

          <div class="tools-section-label">Match</div>
          <div class="tools-grid-2">
            <button id="restart-btn" class="hud-btn primary" title="Space">Restart [Space]</button>
            <button id="drawer-menu-btn" class="hud-btn">Main Menu</button>
          </div>
          <div class="tools-speed-row">
            <span class="vs-label">Speed</span>
            <div class="speed-group">
              <button class="hud-btn compact speed-btn" data-speed="0.7">0.7x</button>
              <button class="hud-btn compact speed-btn active" data-speed="1">1.0x</button>
              <button class="hud-btn compact speed-btn" data-speed="1.3">1.3x</button>
            </div>
          </div>

          <div class="tools-section-label">Display</div>
          <div class="tools-grid-2">
            <button id="cam-btn" class="hud-btn" title="Zoom Close [Z]">Cam [Z]</button>
            <button id="hp-btn" class="hud-btn" title="Alt">HP: Auto</button>
            <button id="fog-btn" class="hud-btn">Fog: Off</button>
            <button id="stats-toggle-btn" class="hud-btn">Stats: Off</button>
          </div>

          <div class="tools-section-label">Sandbox</div>
          <div class="tools-grid-2">
            <button id="launch-attack-btn" class="hud-btn warn" title="Immediately start an enemy attack wave">Launch Attack</button>
            <button id="editor-btn" class="hud-btn accent">Editor [M]</button>
          </div>
        </div>

        <div id="tools-tab-feel" class="tools-tab-pane" role="tabpanel">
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
        </div>
      </aside>

      <div class="hud-bottom">
        <div class="minimap-panel">
          <canvas id="minimap-canvas" width="196" height="148"></canvas>
          <div class="minimap-caption">Sector 09 · L-Click Cam · R-Click Move</div>
        </div>

        <div class="center-dock">
          <div class="saved-groups-bar">
            <div id="control-groups" class="control-groups"></div>
            <div class="squad-quick-btns">
              <button id="focus-hq-btn" class="hud-btn small" title="Center Camera on HQ [Home]">HQ</button>
              <button id="select-workers-btn" class="hud-btn small" title="Select Harvesters [W]">Workers</button>
              <button id="select-all-btn" class="hud-btn small" title="Select Combat Units [Q]">Army</button>
            </div>
          </div>

          <div id="selection-console" class="selection-console">
            <div id="console-portrait-slot" class="console-portrait-slot"></div>
            <div id="console-main-slot" class="console-main-slot">
              <div class="console-header">
                <span id="console-title" class="squad-title">BASE STRUCTURES</span>
                <span id="mode-badge" class="mode-badge" style="display:none"></span>
                <span id="console-meta" class="console-meta"></span>
              </div>
              <div id="console-body" class="console-body"></div>
            </div>
          </div>
        </div>

        <div id="context-menu" class="context-menu-panel">
          <div class="context-menu-header">
            <img id="ctx-portrait" class="prod-portrait" alt="" hidden />
            <div class="ctx-title-col">
              <span id="ctx-title" class="squad-title">COMMANDS</span>
              <span id="ctx-subtitle" class="ctx-subtitle">Select units or a building</span>
            </div>
          </div>
          <div id="ctx-body" class="ctx-body"></div>
        </div>
      </div>

      <div id="outcome-banner" class="outcome-banner plate-outcome" style="display:none">
        ${outcomeMarkup()}
      </div>
    `;

    this.playerFactionSel = this.root.querySelector('#player-faction')!;
    this.enemyFactionSel = this.root.querySelector('#enemy-faction')!;
    this.pauseBtn = this.root.querySelector('#pause-btn')!;
    this.speedCycleBtn = this.root.querySelector('#speed-cycle-btn')!;
    this.muteBtn = this.root.querySelector('#mute-btn')!;
    this.hpBtn = this.root.querySelector('#hp-btn')!;
    this.fogBtn = this.root.querySelector('#fog-btn')!;
    this.statsToggleBtn = this.root.querySelector('#stats-toggle-btn')!;
    this.matchClockEl = this.root.querySelector('#match-clock')!;
    this.telemetryEl = this.root.querySelector('#telemetry-pill')!;
    this.modeBadgeEl = this.root.querySelector('#mode-badge')!;
    this.bannerEl = this.root.querySelector('#outcome-banner')!;
    this.toolsDrawer = this.root.querySelector('#tools-drawer')!;
    this.toolsToggleBtn = this.root.querySelector('#tools-toggle')!;
    this.resStripEl = this.root.querySelector('#resource-strip')!;

    this.controlGroupsEl = this.root.querySelector('#control-groups')!;
    this.consolePortraitEl = this.root.querySelector('#console-portrait-slot')!;
    this.consoleTitleEl = this.root.querySelector('#console-title')!;
    this.consoleMetaEl = this.root.querySelector('#console-meta')!;
    this.consoleBodyEl = this.root.querySelector('#console-body')!;

    this.ctxPortraitEl = this.root.querySelector('#ctx-portrait')!;
    this.ctxTitleEl = this.root.querySelector('#ctx-title')!;
    this.ctxSubtitleEl = this.root.querySelector('#ctx-subtitle')!;
    this.ctxBodyEl = this.root.querySelector('#ctx-body')!;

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
    this.root.querySelector('#banner-menu')!.addEventListener('click', () => this.cb.onReturnToMenu());
    this.pauseBtn.addEventListener('click', () => this.cb.onTogglePause());
    this.muteBtn.addEventListener('click', () => this.cb.onToggleMute());
    this.hpBtn.addEventListener('click', () => this.cb.onToggleHp());
    this.root.querySelector('#cam-btn')!.addEventListener('click', () => this.cb.onToggleShowcaseCam());
    this.root.querySelector('#focus-hq-btn')!.addEventListener('click', () => this.cb.onFocusHq());
    this.root.querySelector('#select-workers-btn')!.addEventListener('click', () => this.cb.onSelectHarvesters());
    this.root.querySelector('#select-all-btn')!.addEventListener('click', () => this.cb.onSelectAll());

    // Control Groups bar delegation
    this.controlGroupsEl.addEventListener('click', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-cg-slot]') as HTMLButtonElement | null;
      if (!btn) return;
      const slot = Number(btn.dataset.cgSlot);
      const populated = btn.dataset.cgPopulated === '1';
      if (e.ctrlKey || !populated) {
        this.cb.onSaveControlGroup(slot);
      } else {
        this.cb.onRecallControlGroup(slot, false);
      }
    });
    this.controlGroupsEl.addEventListener('dblclick', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-cg-slot]') as HTMLButtonElement | null;
      if (!btn || btn.dataset.cgPopulated !== '1') return;
      this.cb.onRecallControlGroup(Number(btn.dataset.cgSlot), true);
    });
    this.controlGroupsEl.addEventListener('contextmenu', (e) => {
      const btn = (e.target as HTMLElement).closest('button[data-cg-slot]') as HTMLButtonElement | null;
      if (!btn) return;
      e.preventDefault();
      if (btn.dataset.cgPopulated === '1') {
        this.cb.onClearControlGroup(Number(btn.dataset.cgSlot));
      }
    });

    // Center Console delegation
    this.consoleBodyEl.addEventListener('click', (e) => {
      const target = e.target as HTMLElement;
      const cancelBuildBtn = target.closest('button[data-cancel-build-id]') as HTMLButtonElement | null;
      if (cancelBuildBtn) {
        this.cb.onCancelBuild(Number(cancelBuildBtn.dataset.cancelBuildId));
        return;
      }
      const cancelQueueBtn = target.closest('button[data-queue-slot]') as HTMLButtonElement | null;
      if (cancelQueueBtn) {
        this.cb.onCancelQueueSlot(Number(cancelQueueBtn.dataset.buildingId), Number(cancelQueueBtn.dataset.queueSlot));
        return;
      }
      const subgroupBtn = target.closest('button[data-subgroup-kind]') as HTMLButtonElement | null;
      if (subgroupBtn) {
        this.cb.onSelectSubgroup(Number(subgroupBtn.dataset.subgroupKind), e.shiftKey);
        return;
      }
      const bldgBtn = target.closest('button[data-building-id]') as HTMLButtonElement | null;
      if (bldgBtn) {
        this.cb.onSelectBuilding(Number(bldgBtn.dataset.buildingId), e.shiftKey);
        return;
      }
      const bldgKindBtn = target.closest('button[data-building-kind]') as HTMLButtonElement | null;
      if (bldgKindBtn) {
        this.cb.onSelectBuildingKind(Number(bldgKindBtn.dataset.buildingKind));
      }
    });
    this.consoleBodyEl.addEventListener('dblclick', (e) => {
      const subgroupBtn = (e.target as HTMLElement).closest('button[data-subgroup-kind]') as HTMLButtonElement | null;
      if (subgroupBtn) {
        this.cb.onSelectSubgroup(Number(subgroupBtn.dataset.subgroupKind), true);
      }
    });

    // Right Context Menu delegation
    this.ctxBodyEl.addEventListener('click', (e) => {
      const target = e.target as HTMLElement;
      const cmdBtn = target.closest('button[data-cmd]') as HTMLButtonElement | null;
      if (cmdBtn) {
        const cmd = cmdBtn.dataset.cmd;
        if (cmd === 'attack') this.cb.onCommandMode('attack');
        else if (cmd === 'patrol') this.cb.onCommandMode('patrol');
        else if (cmd === 'stop') this.cb.onStopCommand();
        else if (cmd === 'hold') this.cb.onHoldCommand();
        else if (cmd === 'ability') this.cb.onTriggerAbility();
        return;
      }
      const trainBtn = target.closest('button[data-train-kind]') as HTMLButtonElement | null;
      if (trainBtn && trainBtn.getAttribute('aria-disabled') !== 'true') {
        this.cb.onTrainUnit(Number(trainBtn.dataset.trainKind));
        return;
      }
      const buildBtn = target.closest('button[data-build-kind]') as HTMLButtonElement | null;
      if (buildBtn && buildBtn.getAttribute('aria-disabled') !== 'true') {
        this.cb.onBeginBuild(Number(buildBtn.dataset.buildKind));
        return;
      }
      const upgBtn = target.closest('button[data-upgrade-id]') as HTMLButtonElement | null;
      if (upgBtn && upgBtn.getAttribute('aria-disabled') !== 'true') {
        this.cb.onBuyUpgrade(Number(upgBtn.dataset.upgradeId));
        return;
      }
      const cancelBuildBtn = target.closest('button[data-cancel-build-id]') as HTMLButtonElement | null;
      if (cancelBuildBtn) {
        this.cb.onCancelBuild(Number(cancelBuildBtn.dataset.cancelBuildId));
      }
    });

    this.root.querySelector('#drawer-menu-btn')!.addEventListener('click', () => {
      this.toolsDrawer.classList.remove('open');
      this.toolsToggleBtn.classList.remove('active');
      this.cb.onReturnToMenu();
    });
    this.root.querySelector('#editor-btn')!.addEventListener('click', () => this.cb.onToggleEditor());
    this.fogBtn.addEventListener('click', () => this.cb.onToggleFog());
    this.statsToggleBtn.addEventListener('click', () => {
      this.statsVisible = !this.statsVisible;
      this.telemetryEl.hidden = !this.statsVisible;
      this.statsToggleBtn.textContent = this.statsVisible ? 'Stats: On' : 'Stats: Off';
      this.statsToggleBtn.classList.toggle('active', this.statsVisible);
    });

    this.toolsToggleBtn.addEventListener('click', () => {
      const open = this.toolsDrawer.classList.toggle('open');
      this.toolsToggleBtn.classList.toggle('active', open);
    });
    this.root.querySelector('#tools-close')!.addEventListener('click', () => {
      this.toolsDrawer.classList.remove('open');
      this.toolsToggleBtn.classList.remove('active');
    });

    const tabBtns = Array.from(this.root.querySelectorAll('.tools-tab-btn')) as HTMLButtonElement[];
    const tabMatch = this.root.querySelector('#tools-tab-match') as HTMLElement;
    const tabFeel = this.root.querySelector('#tools-tab-feel') as HTMLElement;
    for (const tb of tabBtns) {
      tb.addEventListener('click', () => {
        const target = tb.dataset.drawerTab;
        for (const b of tabBtns) {
          const isActive = b === tb;
          b.classList.toggle('active', isActive);
          b.setAttribute('aria-selected', isActive ? 'true' : 'false');
        }
        tabMatch.classList.toggle('active', target === 'match');
        tabFeel.classList.toggle('active', target === 'feel');
      });
    }

    const speeds = [0.7, 1, 1.3];
    const applySpeed = (speed: number) => {
      this.currentSpeed = speed;
      this.speedCycleBtn.textContent = `${speed.toFixed(1)}x`;
      for (const b of this.speedBtns) {
        b.classList.toggle('active', Math.abs(Number(b.dataset.speed) - speed) < 0.01);
      }
      this.cb.onSpeedChange(speed);
    };
    this.speedCycleBtn.addEventListener('click', () => {
      const idx = speeds.findIndex((s) => Math.abs(s - this.currentSpeed) < 0.01);
      applySpeed(speeds[(idx + 1) % speeds.length]);
    });
    for (const btn of this.speedBtns) {
      btn.addEventListener('click', () => applySpeed(Number(btn.dataset.speed)));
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

    this.setPlayerFaction(Faction.Vanguard);
  }

  setPaused(paused: boolean): void {
    this.pauseBtn.textContent = paused ? 'Resume' : 'Pause';
    this.pauseBtn.classList.toggle('active', paused);
  }

  setMuted(muted: boolean): void {
    this.muteBtn.textContent = muted ? 'Muted' : 'SFX';
    this.muteBtn.classList.toggle('is-muted', muted);
  }

  setFogEnabled(enabled: boolean): void {
    this.fogBtn.textContent = enabled ? 'Fog: On' : 'Fog: Off';
    this.fogBtn.classList.toggle('active', enabled);
  }

  setAlwaysHp(always: boolean): void {
    this.hpBtn.textContent = always ? 'HP: Always' : 'HP: Auto';
  }

  setPlayerFaction(faction: number): void {
    this.currentFaction = faction;
    this.lastGroupsKey = '';
    this.lastConsoleKey = '';
    this.lastCtxKey = '';
    const workersMeta = this.resStripEl.querySelector('#res-workers') as HTMLElement | null;
    if (workersMeta) {
      workersMeta.title = HARVEST_STYLE_BADGES[faction] ?? 'Harvesters';
    }
    applyHudChrome(this.root, faction);
    const supplyIcon = this.resStripEl.querySelector('#res-supply-icon') as HTMLImageElement | null;
    if (supplyIcon) supplyIcon.src = supplyIconSrc(faction);
    const supplyMeta = this.resStripEl.querySelector('#res-supply') as HTMLElement | null;
    if (supplyMeta) {
      supplyMeta.setAttribute('data-tip', supplyBuildingTip(faction));
      supplyMeta.setAttribute('data-tip-img', supplyIconSrc(faction));
    }
  }

  setMatchupSelectors(playerFaction: number, enemyFaction: number): void {
    this.playerFactionSel.value = String(playerFaction);
    this.enemyFactionSel.value = String(enemyFaction);
    this.setPlayerFaction(playerFaction);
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
    selectedBuildingIds: ReadonlySet<number>,
    controlGroups: ReadonlyMap<number, ControlGroupEntry>,
    activeSubgroupKind: number | null,
  ): void {
    this.lastBuildingMap = buildings;
    this.updateTopResourceStrip(eco);
    const totalSec = Math.floor(stats.tick / 60);
    const mins = String(Math.floor(totalSec / 60)).padStart(2, '0');
    const secs = String(totalSec % 60).padStart(2, '0');
    this.matchClockEl.textContent = `${mins}:${secs}`;
    if (this.statsVisible) {
      this.updateTelemetry(stats, fps, simMs, apm);
    }
    this.updateModeBadge(cursorMode);
    this.updateBanner(stats);

    const playerHq = this.findPlayerHq(buildings);
    const playerBuildings: RenderedBuildingInfo[] = [];
    const playerProducers: RenderedBuildingInfo[] = [];
    for (const b of buildings.values()) {
      if (b.team !== 0) continue;
      if (isProductionBuilding(b.kind)) {
        playerBuildings.push(b);
        if (b.constructProgress >= 0.999) playerProducers.push(b);
      }
    }
    playerBuildings.sort((a, b) => a.kind - b.kind || a.id - b.id);

    this.updateControlGroups(controlGroups, units, buildings, selectedIds, selectedBuildingIds);

    const selectedUnits = this.collectSelectedUnits(selectedIds, units);
    const selectedBuildings = this.collectSelectedBuildings(selectedBuildingIds, buildings);

    if (selectedUnits.length > 0) {
      const unitGroups = this.groupUnitsInOrder(selectedUnits);
      const activeKind =
        activeSubgroupKind !== null && unitGroups.some((g) => g.kind === activeSubgroupKind)
          ? activeSubgroupKind
          : unitGroups[0].kind;
      this.renderUnitsConsole(selectedUnits, unitGroups, activeKind, buildings);
      this.renderUnitContextMenu(activeKind, selectedUnits, eco, playerHq, cursorMode);
    } else if (selectedBuildings.length === 1) {
      const b = selectedBuildings[0];
      this.renderSingleBuildingConsole(b);
      this.renderBuildingContextMenu(b, eco, playerHq, playerProducers, selectedBuildings);
    } else if (selectedBuildings.length > 1) {
      const kindOrder = this.getDistinctBuildingKinds(selectedBuildings);
      const activeKind =
        activeSubgroupKind !== null && kindOrder.includes(activeSubgroupKind)
          ? activeSubgroupKind
          : kindOrder[0];
      const primaryBldg = selectedBuildings.find((b) => b.kind === activeKind) ?? selectedBuildings[0];
      this.renderBuildingGroupConsole(selectedBuildings, activeKind, kindOrder.length);
      this.renderBuildingContextMenu(primaryBldg, eco, playerHq, playerProducers, selectedBuildings);
    } else {
      this.renderIdleConsole(playerBuildings);
      this.renderIdleContextMenu();
    }
  }

  private resRefs?: { a: Element | null; f: Element | null; r: Element | null; w: Element | null; s: Element | null };
  private telRefs?: { fps: HTMLElement; sim: HTMLElement; p0: HTMLElement; p1: HTMLElement; k: HTMLElement; apm: HTMLElement; hash: HTMLElement };

  private formatResourceAmount(value: number): string {
    if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
    if (value >= 100_000) return `${Math.floor(value / 1000)}k`;
    return String(value);
  }

  private updateTopResourceStrip(eco: TeamEconomy): void {
    if (!this.resRefs) {
      this.resRefs = {
        a: this.resStripEl.querySelector('#res-alloy'),
        f: this.resStripEl.querySelector('#res-flux'),
        r: this.resStripEl.querySelector('#res-res'),
        w: this.resStripEl.querySelector('#res-workers'),
        s: this.resStripEl.querySelector('#res-supply'),
      };
    }
    const { a, f, r, w, s } = this.resRefs;
    const setRes = (el: Element | null, val: number, label: string) => {
      if (!el) return;
      el.textContent = this.formatResourceAmount(val);
      const item = el.closest('.res-item') as HTMLElement | null;
      if (item) {
        if (val >= 10_000) item.dataset.wide = '1';
        else delete item.dataset.wide;
        item.title = `${label} — ${val}`;
      }
    };
    setRes(a, eco.alloy, 'Ferrite Alloy');
    setRes(f, eco.flux, 'Plasma Flux');
    setRes(r, eco.resonance, 'Resonance Crystal');
    if (w) {
      w.textContent =
        eco.extractors > 0
          ? `${eco.harvesters} Workers · ${eco.extractors} Active Nodes`
          : `${eco.harvesters} Workers`;
    }
    if (s) {
      s.innerHTML = `<img class="res-supply-icon" id="res-supply-icon" src="${supplyIconSrc(this.currentFaction)}" alt="" />${eco.supplyUsed}/${eco.supplyCap}`;
      s.classList.toggle('supply-blocked', eco.supplyUsed >= eco.supplyCap);
    }
  }

  private updateTelemetry(stats: SimStats, fps: number, simMs: number, apm: number): void {
    if (!this.telRefs) {
      this.telemetryEl.innerHTML = `
        <span><b data-t="fps">0</b> FPS</span>
        <span>Sim <b data-t="sim">0.00</b>ms</span>
        <span class="blue">You <b data-t="p0">0</b></span>
        <span class="red">Enemy <b data-t="p1">0</b></span>
        <span>Kills <b data-t="k">0</b></span>
        <span>APM <b data-t="apm">0</b></span>
        <span class="hash" title="Deterministic state hash" data-t="hash"></span>
      `;
      const q = (k: string) => this.telemetryEl.querySelector(`[data-t="${k}"]`) as HTMLElement;
      this.telRefs = { fps: q('fps'), sim: q('sim'), p0: q('p0'), p1: q('p1'), k: q('k'), apm: q('apm'), hash: q('hash') };
    }
    const r = this.telRefs;
    r.fps.textContent = String(fps);
    r.sim.textContent = simMs.toFixed(2);
    r.p0.textContent = String(stats.p0Alive);
    r.p1.textContent = String(stats.p1Alive);
    r.k.textContent = String(stats.p0Kills);
    r.apm.textContent = String(apm);
    r.hash.textContent = `T${stats.tick} ${stats.hashHex.slice(0, 10)}`;
  }

  private updateModeBadge(cursorMode: CursorCommandMode): void {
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
  }

  hideOutcome(): void {
    hideOutcomeScreen(this.bannerEl);
  }

  private updateBanner(stats: SimStats): void {
    if (stats.scenarioState === ScenarioState.Victory) {
      applyOutcomeScreen(this.bannerEl, this.currentFaction, 'victory', {
        durationSec: stats.tick / 60,
        survivors: stats.p0Alive,
        kills: stats.p0Kills,
      });
    } else if (stats.scenarioState === ScenarioState.Defeat) {
      applyOutcomeScreen(this.bannerEl, this.currentFaction, 'defeat', {
        durationSec: stats.tick / 60,
        survivors: stats.p0Alive,
        kills: stats.p0Kills,
      });
    } else {
      hideOutcomeScreen(this.bannerEl);
    }
  }

  private findPlayerHq(buildings: ReadonlyMap<number, RenderedBuildingInfo>): RenderedBuildingInfo | undefined {
    for (const b of buildings.values()) {
      if (b.team === 0 && b.kind === BuildingKind.CommandHQ) return b;
    }
    return undefined;
  }

  private collectSelectedUnits(
    selectedIds: ReadonlySet<number>,
    units: ReadonlyMap<number, RenderedUnitInfo>,
  ): RenderedUnitInfo[] {
    const out: RenderedUnitInfo[] = [];
    for (const id of selectedIds) {
      const u = units.get(id);
      if (u) out.push(u);
    }
    return out;
  }

  private collectSelectedBuildings(
    selectedBuildingIds: ReadonlySet<number>,
    buildings: ReadonlyMap<number, RenderedBuildingInfo>,
  ): RenderedBuildingInfo[] {
    const out: RenderedBuildingInfo[] = [];
    for (const id of selectedBuildingIds) {
      const b = buildings.get(id);
      if (b && b.team === 0) out.push(b);
    }
    return out;
  }

  private groupUnitsInOrder(units: RenderedUnitInfo[]): { kind: number; units: RenderedUnitInfo[] }[] {
    const map = new Map<number, RenderedUnitInfo[]>();
    for (const u of units) {
      let arr = map.get(u.kind);
      if (!arr) {
        arr = [];
        map.set(u.kind, arr);
      }
      arr.push(u);
    }
    return Array.from(map.entries()).map(([kind, list]) => ({ kind, units: list }));
  }

  private getDistinctBuildingKinds(buildings: RenderedBuildingInfo[]): number[] {
    const seen = new Set<number>();
    const out: number[] = [];
    for (const b of buildings) {
      if (!seen.has(b.kind)) {
        seen.add(b.kind);
        out.push(b.kind);
      }
    }
    return out;
  }

  private formatShortfall(eco: TeamEconomy, alloy: number, flux: number, resonance: number) {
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
  }

  private updateControlGroups(
    controlGroups: ReadonlyMap<number, ControlGroupEntry>,
    units: ReadonlyMap<number, RenderedUnitInfo>,
    buildings: ReadonlyMap<number, RenderedBuildingInfo>,
    selectedIds: ReadonlySet<number>,
    selectedBuildingIds: ReadonlySet<number>,
  ): void {
    const slots = [1, 2, 3, 4, 5];
    const slotInfo = slots.map((slot) => {
      const grp = controlGroups.get(slot);
      if (!grp || grp.ids.length === 0) {
        return { slot, populated: false as const };
      }
      if (grp.kind === 'units') {
        const alive = grp.ids.map((id) => units.get(id)).filter((u): u is RenderedUnitInfo => Boolean(u));
        if (alive.length === 0) return { slot, populated: false as const };
        const lead = alive[0];
        const avgHp = alive.reduce((s, u) => s + u.hpRatio, 0) / alive.length;
        const isActive =
          selectedIds.size > 0 &&
          selectedIds.size === alive.length &&
          alive.every((u) => selectedIds.has(u.id));
        return {
          slot,
          populated: true as const,
          kind: 'units' as const,
          count: alive.length,
          icon: unitIconSrc(lead.kind) ?? '',
          label: `${alive.length}× ${SHORT_UNIT_NAMES[lead.kind] ?? 'Unit'}`,
          tooltip: `Group [${slot}]: ${alive.length} unit(s) · Click recall · Dbl-click center · Ctrl+Click overwrite · R-Click clear`,
          progRatio: avgHp,
          progClass: 'hp',
          isActive,
        };
      }
      const alive = grp.ids
        .map((id) => buildings.get(id))
        .filter((b): b is RenderedBuildingInfo => Boolean(b && b.team === 0));
      if (alive.length === 0) return { slot, populated: false as const };
      const lead = alive[0];
      let bestProg = 0;
      let isBusy = false;
      for (const b of alive) {
        if (b.constructProgress < 0.999) {
          isBusy = true;
          if (b.constructProgress > bestProg) bestProg = b.constructProgress;
        } else if (b.queueLen > 0) {
          isBusy = true;
          if (b.trainProgress > bestProg) bestProg = b.trainProgress;
        }
      }
      const avgHp = alive.reduce((s, b) => s + b.hpRatio, 0) / alive.length;
      const isActive =
        selectedBuildingIds.size > 0 &&
        selectedIds.size === 0 &&
        selectedBuildingIds.size === alive.length &&
        alive.every((b) => selectedBuildingIds.has(b.id));
      return {
        slot,
        populated: true as const,
        kind: 'buildings' as const,
        count: alive.length,
        icon: buildingIconSrc(lead.kind, lead.faction),
        label: alive.length > 1 ? `${alive.length}× ${shortBuildingName(lead.kind, lead.faction)}` : shortBuildingName(lead.kind, lead.faction),
        tooltip: `Group [${slot}]: ${alive.length} building(s) · Click recall · Dbl-click center · Ctrl+Click overwrite · R-Click clear`,
        progRatio: isBusy ? bestProg : avgHp,
        progClass: isBusy ? 'train' : 'hp',
        isActive,
      };
    });

    const structKey = slotInfo
      .map((s) => (s.populated ? `${s.slot}:${s.kind}:${s.count}:${s.icon}:${s.progClass}` : `${s.slot}:empty`))
      .join('|');

    if (structKey !== this.lastGroupsKey) {
      this.lastGroupsKey = structKey;
      this.controlGroupsEl.innerHTML = slotInfo
        .map((s) => {
          if (!s.populated) {
            return `
              <button class="cg-slot empty" data-cg-slot="${s.slot}" data-cg-populated="0" title="Empty slot [${s.slot}] · Click or Ctrl+${s.slot} to save selection">
                <span class="cg-key">${s.slot}</span>
                <span class="cg-plus">+</span>
              </button>
            `;
          }
          return `
            <button class="cg-slot populated${s.isActive ? ' active' : ''}" data-cg-slot="${s.slot}" data-cg-populated="1" title="${s.tooltip}">
              <span class="cg-key">${s.slot}</span>
              ${hudIconImg(s.icon, 'cg-icon')}
              <span class="cg-count">${s.count}</span>
              <span class="cg-prog-track"><span class="cg-prog-fill ${s.progClass}" data-cg-bar="${s.slot}" style="width:${Math.round(s.progRatio * 100)}%"></span></span>
            </button>
          `;
        })
        .join('');
    } else {
      for (const s of slotInfo) {
        const btn = this.controlGroupsEl.querySelector(`button[data-cg-slot="${s.slot}"]`);
        if (!btn || !s.populated) continue;
        btn.classList.toggle('active', s.isActive);
        const bar = btn.querySelector(`[data-cg-bar="${s.slot}"]`) as HTMLSpanElement | null;
        if (bar) bar.style.width = `${Math.round(s.progRatio * 100)}%`;
      }
    }
  }

  private factionEmblemSrc(faction: number): string {
    if (faction === Faction.Axiom) return '/assets/concept/ui/emblem_axiom.png';
    if (faction === Faction.Xenovir) return '/assets/concept/ui/emblem_xenovir.png';
    return '/assets/concept/ui/emblem_vanguard.png';
  }

  private renderIdleConsole(playerBuildings: RenderedBuildingInfo[]): void {
    this.consoleTitleEl.textContent = 'BASE STRUCTURES';
    this.consoleMetaEl.textContent =
      playerBuildings.length > 0 ? `${playerBuildings.length} structures` : 'None';

    const structKey = `idle:${this.currentFaction}:${playerBuildings.map((b) => `${b.id}:${b.kind}:${b.constructProgress < 0.999 ? 'c' : b.queueLen > 0 ? `t${b.activeTrainKind}` : 'i'}`).join(',')}`;
    if (structKey !== this.lastConsoleKey) {
      this.lastConsoleKey = structKey;
      this.consolePortraitEl.innerHTML = `
        <img class="portrait-emblem" src="${this.factionEmblemSrc(this.currentFaction)}" alt="" />
        <span class="portrait-count">${playerBuildings.length} BLDG</span>
      `;
      if (playerBuildings.length === 0) {
        this.consoleBodyEl.innerHTML = `<div class="console-empty">All production structures destroyed.</div>`;
        return;
      }
      const shownBuildings = playerBuildings.slice(0, 12);
      const rows = shownBuildings.length <= 3 ? 1 : 2;
      const cols = rows === 1 ? Math.max(shownBuildings.length, 1) : Math.ceil(shownBuildings.length / 2);
      this.consoleBodyEl.innerHTML = `
        <div class="idle-structures-grid${rows > 1 ? ' is-compact' : ''}" style="--grid-cols:${cols};--grid-rows:${rows}">
          ${shownBuildings
            .map((b) => {
              const constructing = b.constructProgress < 0.999;
              const training = !constructing && b.queueLen > 0;
              const pct = Math.round((constructing ? b.constructProgress : training ? b.trainProgress : 0) * 100);
              const badgeHtml = constructing
                ? `<div class="tile-next"><img class="tile-next-icon" src="${buildingIconSrc(b.kind, b.faction)}" alt="" /><div class="mini-fill-track"><div class="mini-fill-bar construct" data-bldg-bar="${b.id}" style="width:${pct}%"></div></div></div>`
                : training
                  ? `<div class="tile-next">${hudIconImg(unitIconSrc(b.activeTrainKind), 'tile-next-icon')}<div class="mini-fill-track"><div class="mini-fill-bar" data-bldg-bar="${b.id}" style="width:${pct}%"></div></div></div>`
                  : `<div class="tile-next idle-tag">Ready</div>`;
              return `
                <button class="bldg-tile" data-building-id="${b.id}" title="${buildingDisplayName(b.kind, b.faction)} · Click to select · Shift+Click multi-select">
                  <div class="bldg-tile-top">
                    <img class="bldg-tile-icon" src="${buildingIconSrc(b.kind, b.faction)}" alt="" />
                    <span class="bldg-tile-name">${shortBuildingName(b.kind, b.faction)}</span>
                    ${b.queueLen > 0 ? `<span class="tile-q-badge">Q${b.queueLen}</span>` : ''}
                  </div>
                  <div class="tile-hp-track"><div class="tile-hp-fill" data-bldg-hp="${b.id}" style="width:${Math.round(b.hpRatio * 100)}%"></div></div>
                  ${badgeHtml}
                </button>
              `;
            })
            .join('')}
        </div>
      `;
    } else {
      for (const b of playerBuildings) {
        const hpEl = this.consoleBodyEl.querySelector(`[data-bldg-hp="${b.id}"]`) as HTMLDivElement | null;
        if (hpEl) hpEl.style.width = `${Math.round(b.hpRatio * 100)}%`;
        const barEl = this.consoleBodyEl.querySelector(`[data-bldg-bar="${b.id}"]`) as HTMLDivElement | null;
        if (barEl) {
          const pct = b.constructProgress < 0.999 ? b.constructProgress : b.trainProgress;
          barEl.style.width = `${Math.round(pct * 100)}%`;
        }
      }
    }
  }

  private renderSingleBuildingConsole(b: RenderedBuildingInfo): void {
    const name = buildingDisplayName(b.kind, b.faction);
    const constructing = b.constructProgress < 0.999;
    this.consoleTitleEl.textContent = name.toUpperCase();
    this.consoleMetaEl.textContent = constructing
      ? `Constructing ${Math.round(b.constructProgress * 100)}%`
      : b.queueLen > 0
        ? `Queue ${b.queueLen}/6`
        : 'Idle';

    const structKey = `sb:${b.id}:${constructing ? 'c' : 'r'}:${b.queue.join(',')}`;
    if (structKey !== this.lastConsoleKey) {
      this.lastConsoleKey = structKey;
      const hpPct = Math.round(b.hpRatio * 100);
      const shPct = Math.round(b.shieldRatio * 100);

      let rightContent = '';
      if (constructing) {
        const pct = Math.round(b.constructProgress * 100);
        rightContent = `
          <div class="sb-construct-box">
            <div class="sb-construct-head">
              <span>Under Construction</span>
              <b data-sb-pct>${pct}%</b>
            </div>
            <div class="queue-track large"><div class="queue-fill construct-fill" data-sb-bar style="width:${pct}%"></div></div>
            <button class="hud-btn small warn-outline" data-cancel-build-id="${b.id}" title="Cancel construction (75% refund)">Cancel Construction</button>
          </div>
        `;
      } else {
        const activePct = Math.round(b.trainProgress * 100);
        const activeHtml =
          b.queueLen > 0
            ? `
              <button class="queue-active-card" data-building-id="${b.id}" data-queue-slot="0" title="Cancel ${UNIT_NAMES[b.activeTrainKind] ?? 'Unit'} (refund)">
                ${hudIconImg(unitIconSrc(b.activeTrainKind), 'qa-icon')}
                <div class="qa-info">
                  <div class="qa-top">
                    <span class="qa-name">${UNIT_NAMES[b.activeTrainKind] ?? 'Unit'}</span>
                    <b class="qa-pct" data-sb-pct>${activePct}%</b>
                  </div>
                  <div class="queue-track"><div class="queue-fill" data-sb-bar style="width:${activePct}%"></div></div>
                </div>
              </button>
            `
            : `
              <div class="queue-active-card idle">
                <div class="qa-info">
                  <span class="qa-name muted">No unit in production</span>
                  <span class="qa-hint">Use the menu on the right to train units</span>
                </div>
              </div>
            `;

        const slotsHtml = [0, 1, 2, 3, 4, 5]
          .map((slot) => {
            const kind = b.queue[slot];
            if (kind === undefined) {
              return `<div class="queue-slot empty"><span>${slot + 1}</span></div>`;
            }
            const label = UNIT_NAMES[kind] ?? 'Unit';
            return `
              <button class="queue-slot filled${slot === 0 ? ' current' : ''}" data-building-id="${b.id}" data-queue-slot="${slot}" title="Cancel ${slot + 1}. ${label} (refund)">
                ${hudIconImg(unitIconSrc(kind), 'qs-icon')}
                <span class="qs-num">${slot + 1}</span>
              </button>
            `;
          })
          .join('');

        rightContent = `
          <div class="sb-queue-col">
            ${activeHtml}
            <div class="queue-slots-row">${slotsHtml}</div>
          </div>
        `;
      }

      this.consolePortraitEl.innerHTML = `
        <img class="entity-portrait" src="${buildingIconSrc(b.kind, b.faction)}" alt="" />
        <div class="entity-bars">
          <div class="tile-hp-track"><div class="tile-hp-fill" data-sb-hp style="width:${hpPct}%"></div></div>
          ${shPct > 0 ? `<div class="tile-sh-track"><div class="tile-sh-fill" data-sb-sh style="width:${shPct}%"></div></div>` : ''}
        </div>
        <span class="entity-hp-text" data-sb-hp-txt>${hpPct}% HP</span>
      `;
      this.consoleBodyEl.innerHTML = `
        <div class="single-entity-layout">
          ${rightContent}
        </div>
      `;
    } else {
      const hpPct = Math.round(b.hpRatio * 100);
      const hpEl = this.consolePortraitEl.querySelector('[data-sb-hp]') as HTMLDivElement | null;
      if (hpEl) hpEl.style.width = `${hpPct}%`;
      const hpTxt = this.consolePortraitEl.querySelector('[data-sb-hp-txt]');
      if (hpTxt) hpTxt.textContent = `${hpPct}% HP`;
      const shEl = this.consolePortraitEl.querySelector('[data-sb-sh]') as HTMLDivElement | null;
      if (shEl) shEl.style.width = `${Math.round(b.shieldRatio * 100)}%`;
      const barEl = this.consoleBodyEl.querySelector('[data-sb-bar]') as HTMLDivElement | null;
      if (barEl) {
        const pct = Math.round((constructing ? b.constructProgress : b.trainProgress) * 100);
        barEl.style.width = `${pct}%`;
        const pctEl = this.consoleBodyEl.querySelector('[data-sb-pct]');
        if (pctEl) pctEl.textContent = `${pct}%`;
      }
    }
  }

  private renderBuildingGroupConsole(
    selectedBuildings: RenderedBuildingInfo[],
    activeKind: number,
    distinctKinds: number,
  ): void {
    this.consoleTitleEl.textContent = `SELECTED BUILDINGS (${selectedBuildings.length})`;
    this.consoleMetaEl.textContent =
      distinctKinds > 1 ? 'Tab to cycle · Click tile to inspect' : 'Click tile to inspect';

    const nextToFinish = this.findNextBuildingToFinish(selectedBuildings);
    const structKey = `bg:${activeKind}:${nextToFinish ? `${nextToFinish.id}:${nextToFinish.isConstruct ? 'c' : `t${nextToFinish.iconKind}`}` : 'none'}:${selectedBuildings
      .map((b) => `${b.id}:${b.kind}:${b.constructProgress < 0.999 ? 'c' : b.queueLen > 0 ? `t${b.activeTrainKind}` : 'i'}`)
      .join(',')}`;

    if (structKey !== this.lastConsoleKey) {
      this.lastConsoleKey = structKey;

      const nextBanner = nextToFinish
        ? `
          <div class="next-finish-pill" title="Closest to completion in selected group">
            <span class="nf-label">Next</span>
            <img class="nf-icon" src="${nextToFinish.icon}" alt="" />
            <div class="nf-track-wrap">
              <span class="nf-name">${nextToFinish.label}</span>
              <div class="mini-fill-track"><div class="mini-fill-bar${nextToFinish.isConstruct ? ' construct' : ''}" data-nf-bar style="width:${Math.round(nextToFinish.progress * 100)}%"></div></div>
            </div>
            <b class="nf-pct" data-nf-pct>${Math.round(nextToFinish.progress * 100)}%</b>
          </div>
        `
        : '';

      const shownBuildings = selectedBuildings.slice(0, 12);
      const rows = shownBuildings.length <= 3 ? 1 : 2;
      const cols = rows === 1 ? Math.max(shownBuildings.length, 1) : Math.ceil(shownBuildings.length / 2);
      const tilesHtml = shownBuildings
        .map((b) => {
          const constructing = b.constructProgress < 0.999;
          const training = !constructing && b.queueLen > 0;
          const pct = Math.round((constructing ? b.constructProgress : training ? b.trainProgress : 0) * 100);
          const isActiveKind = b.kind === activeKind;
          const nextEl = constructing
            ? `<div class="tile-next"><img class="tile-next-icon" src="${buildingIconSrc(b.kind, b.faction)}" alt="" /><div class="mini-fill-track"><div class="mini-fill-bar construct" data-bg-bar="${b.id}" style="width:${pct}%"></div></div></div>`
            : training
              ? `<div class="tile-next">${hudIconImg(unitIconSrc(b.activeTrainKind), 'tile-next-icon')}<div class="mini-fill-track"><div class="mini-fill-bar" data-bg-bar="${b.id}" style="width:${pct}%"></div></div></div>`
              : `<div class="tile-next idle-tag">Idle</div>`;
          return `
            <button class="bldg-tile${isActiveKind ? ' active-subgroup' : ''}" data-building-id="${b.id}" title="${buildingDisplayName(b.kind, b.faction)} · Click to drill in">
              <div class="bldg-tile-top">
                <img class="bldg-tile-icon" src="${buildingIconSrc(b.kind, b.faction)}" alt="" />
                <span class="bldg-tile-name">${shortBuildingName(b.kind, b.faction)}</span>
                ${b.queueLen > 0 ? `<span class="tile-q-badge">Q${b.queueLen}</span>` : ''}
              </div>
              <div class="tile-hp-track"><div class="tile-hp-fill" data-bg-hp="${b.id}" style="width:${Math.round(b.hpRatio * 100)}%"></div></div>
              ${nextEl}
            </button>
          `;
        })
        .join('');

      const leadBldg = selectedBuildings.find((b) => b.kind === activeKind) ?? selectedBuildings[0];
      const avgBgHp = Math.round(
        (selectedBuildings.reduce((s, b) => s + b.hpRatio, 0) / selectedBuildings.length) * 100,
      );
      this.consolePortraitEl.innerHTML = `
        <img class="entity-portrait" src="${buildingIconSrc(leadBldg.kind, leadBldg.faction)}" alt="" />
        <div class="entity-bars">
          <div class="tile-hp-track"><div class="tile-hp-fill" data-bg-avg-hp style="width:${avgBgHp}%"></div></div>
        </div>
        <span class="portrait-count">×${selectedBuildings.length}</span>
      `;
      this.consoleBodyEl.innerHTML = `
        <div class="group-console-layout">
          <div class="bldg-group-grid${rows > 1 ? ' is-compact' : ''}" style="--grid-cols:${cols};--grid-rows:${rows}">${tilesHtml}</div>
          ${nextBanner}
        </div>
      `;
    } else {
      const avgBgHp = Math.round(
        (selectedBuildings.reduce((s, b) => s + b.hpRatio, 0) / selectedBuildings.length) * 100,
      );
      const avgHpEl = this.consolePortraitEl.querySelector('[data-bg-avg-hp]') as HTMLDivElement | null;
      if (avgHpEl) avgHpEl.style.width = `${avgBgHp}%`;
      for (const b of selectedBuildings) {
        const hpEl = this.consoleBodyEl.querySelector(`[data-bg-hp="${b.id}"]`) as HTMLDivElement | null;
        if (hpEl) hpEl.style.width = `${Math.round(b.hpRatio * 100)}%`;
        const barEl = this.consoleBodyEl.querySelector(`[data-bg-bar="${b.id}"]`) as HTMLDivElement | null;
        if (barEl) {
          const pct = b.constructProgress < 0.999 ? b.constructProgress : b.trainProgress;
          barEl.style.width = `${Math.round(pct * 100)}%`;
        }
      }
      if (nextToFinish) {
        const pct = Math.round(nextToFinish.progress * 100);
        const nfBar = this.consoleBodyEl.querySelector('[data-nf-bar]') as HTMLDivElement | null;
        if (nfBar) nfBar.style.width = `${pct}%`;
        const nfPct = this.consoleBodyEl.querySelector('[data-nf-pct]');
        if (nfPct) nfPct.textContent = `${pct}%`;
      }
    }
  }

  private findNextBuildingToFinish(buildings: RenderedBuildingInfo[]) {
    let best: { id: number; progress: number; isConstruct: boolean; icon: string; iconKind: number; label: string } | null = null;
    for (const b of buildings) {
      if (b.constructProgress < 0.999) {
        if (!best || b.constructProgress > best.progress) {
          best = {
            id: b.id,
            progress: b.constructProgress,
            isConstruct: true,
            icon: buildingIconSrc(b.kind, b.faction),
            iconKind: b.kind,
            label: shortBuildingName(b.kind, b.faction),
          };
        }
      } else if (b.queueLen > 0) {
        if (!best || b.trainProgress > best.progress) {
          best = {
            id: b.id,
            progress: b.trainProgress,
            isConstruct: false,
            icon: unitIconSrc(b.activeTrainKind) ?? buildingIconSrc(b.kind, b.faction),
            iconKind: b.activeTrainKind,
            label: SHORT_UNIT_NAMES[b.activeTrainKind] ?? 'Unit',
          };
        }
      }
    }
    return best;
  }

  private findNextUnitProgress(
    selectedUnits: RenderedUnitInfo[],
    buildings: ReadonlyMap<number, RenderedBuildingInfo>,
  ): { key: string; icon: string; label: string; progress: number; isConstruct: boolean } | null {
    const idSet = new Set(selectedUnits.map((u) => u.id));
    let best: { key: string; icon: string; label: string; progress: number; isConstruct: boolean } | null = null;

    for (const b of buildings.values()) {
      if (b.team === 0 && b.constructProgress < 0.999 && idSet.has(b.builderId)) {
        if (!best || b.constructProgress > best.progress) {
          best = {
            key: `bc:${b.id}`,
            icon: buildingIconSrc(b.kind, b.faction),
            label: shortBuildingName(b.kind, b.faction),
            progress: b.constructProgress,
            isConstruct: true,
          };
        }
      }
    }
    if (best) return best;

    for (const u of selectedUnits) {
      if (u.abilityCdRatio > 0.02 && ABILITY_ICON_BY_KIND[u.kind]) {
        const done = Math.max(0, Math.min(1, 1 - u.abilityCdRatio));
        if (!best || done > best.progress) {
          best = {
            key: `ab:${u.kind}`,
            icon: ABILITY_ICON_BY_KIND[u.kind],
            label: getAbilityLabel(u.kind) ?? 'Ability',
            progress: done,
            isConstruct: false,
          };
        }
      }
    }
    return best;
  }

  private renderUnitsConsole(
    selectedUnits: RenderedUnitInfo[],
    unitGroups: { kind: number; units: RenderedUnitInfo[] }[],
    activeKind: number,
    buildings: ReadonlyMap<number, RenderedBuildingInfo>,
  ): void {
    const avgHp = selectedUnits.reduce((s, u) => s + u.hpRatio, 0) / selectedUnits.length;
    const nextProg = this.findNextUnitProgress(selectedUnits, buildings);

    if (selectedUnits.length === 1) {
      const u = selectedUnits[0];
      this.consoleTitleEl.textContent = (UNIT_NAMES[u.kind] ?? 'Unit').toUpperCase();
      this.consoleMetaEl.textContent = u.buffActive ? 'BUFF ACTIVE' : isHarvesterKind(u.kind) ? 'Harvester' : 'Combat Unit';
    } else {
      this.consoleTitleEl.textContent = `SELECTED UNITS (${selectedUnits.length})`;
      this.consoleMetaEl.textContent =
        unitGroups.length > 1 ? 'Tab to cycle · Click to focus · Dbl-click isolate' : UNIT_NAMES[activeKind] ?? 'Unit';
    }

    const structKey = `u:${selectedUnits.length === 1 ? `one:${selectedUnits[0].id}` : `grp:${unitGroups.map((g) => `${g.kind}x${g.units.length}`).join(',')}`}:${activeKind}:${nextProg?.key ?? 'none'}`;
    if (structKey !== this.lastConsoleKey) {
      this.lastConsoleKey = structKey;

      const nextHtml = nextProg
        ? `
          <div class="next-finish-pill" title="Next item to finish for selected units">
            <span class="nf-label">Next</span>
            <img class="nf-icon" src="${nextProg.icon}" alt="" />
            <div class="nf-track-wrap">
              <span class="nf-name">${nextProg.label}</span>
              <div class="mini-fill-track"><div class="mini-fill-bar${nextProg.isConstruct ? ' construct' : ' cooldown'}" data-nf-bar style="width:${Math.round(nextProg.progress * 100)}%"></div></div>
            </div>
            <b class="nf-pct" data-nf-pct>${Math.round(nextProg.progress * 100)}%</b>
          </div>
        `
        : '';

      if (selectedUnits.length === 1) {
        const u = selectedUnits[0];
        const hpPct = Math.round(u.hpRatio * 100);
        const shPct = Math.round(u.shieldRatio * 100);
        this.consolePortraitEl.innerHTML = `
          ${hudIconImg(unitIconSrc(u.kind), 'entity-portrait')}
          <div class="entity-bars">
            <div class="tile-hp-track"><div class="tile-hp-fill" data-su-hp style="width:${hpPct}%"></div></div>
            ${shPct > 0 ? `<div class="tile-sh-track"><div class="tile-sh-fill" data-su-sh style="width:${shPct}%"></div></div>` : ''}
          </div>
          <span class="entity-hp-text" data-su-hp-txt>${hpPct}% HP</span>
        `;
        this.consoleBodyEl.innerHTML = `
          <div class="single-entity-layout">
            <div class="single-unit-details">
              <div class="su-name">${UNIT_NAMES[u.kind] ?? 'Unit'}</div>
              <div class="su-tags">
                ${u.buffActive ? '<span class="su-tag buff">Overdrive / Active</span>' : ''}
                ${u.meshLinks > 0 ? `<span class="su-tag link">Mesh Link ×${u.meshLinks}</span>` : ''}
                ${!isHarvesterKind(u.kind) && u.formMode === 1 ? '<span class="su-tag form">Relay Form</span>' : ''}
              </div>
              ${nextHtml}
            </div>
          </div>
        `;
      } else {
        const leadUnit = selectedUnits.find((u) => u.kind === activeKind) ?? selectedUnits[0];
        this.consolePortraitEl.innerHTML = `
          ${hudIconImg(unitIconSrc(leadUnit.kind), 'entity-portrait')}
          <div class="entity-bars">
            <div class="tile-hp-track"><div class="tile-hp-fill" data-grp-hp-p style="width:${Math.round(avgHp * 100)}%"></div></div>
          </div>
          <span class="portrait-count">×${selectedUnits.length}</span>
        `;
        const shownGroups = unitGroups.slice(0, 10);
        const rows = shownGroups.length <= 4 ? 1 : 2;
        const cols = rows === 1 ? Math.max(shownGroups.length, 1) : Math.ceil(shownGroups.length / 2);
        const cardsHtml = shownGroups
          .map((g) => {
            const gAvgHp = Math.round((g.units.reduce((s, u) => s + u.hpRatio, 0) / g.units.length) * 100);
            const isActive = g.kind === activeKind;
            return `
              <button class="subgroup-card${isActive ? ' active' : ''}" data-subgroup-kind="${g.kind}" title="${UNIT_NAMES[g.kind] ?? 'Unit'} (${g.units.length}) · Click to focus menu · Dbl-click to isolate">
                ${hudIconImg(unitIconSrc(g.kind), 'sg-icon')}
                <span class="sg-count">×${g.units.length}</span>
                <span class="sg-name">${SHORT_UNIT_NAMES[g.kind] ?? 'Unit'}</span>
                <div class="tile-hp-track"><div class="tile-hp-fill" data-sg-hp="${g.kind}" style="width:${gAvgHp}%"></div></div>
              </button>
            `;
          })
          .join('');

        this.consoleBodyEl.innerHTML = `
          <div class="group-console-layout">
            <div class="subgroup-grid${rows > 1 ? ' is-compact' : ''}" style="--grid-cols:${cols};--grid-rows:${rows}">${cardsHtml}</div>
            <div class="group-side-col">
              ${nextHtml}
              <div class="group-hp-summary">
                <span>Squad HP</span>
                <div class="squad-hp-track"><div class="squad-hp-fill" data-grp-hp style="width:${Math.round(avgHp * 100)}%"></div></div>
              </div>
            </div>
          </div>
        `;
      }
    } else {
      if (selectedUnits.length === 1) {
        const u = selectedUnits[0];
        const hpPct = Math.round(u.hpRatio * 100);
        const hpEl = this.consolePortraitEl.querySelector('[data-su-hp]') as HTMLDivElement | null;
        if (hpEl) hpEl.style.width = `${hpPct}%`;
        const hpTxt = this.consolePortraitEl.querySelector('[data-su-hp-txt]');
        if (hpTxt) hpTxt.textContent = `${hpPct}% HP`;
        const shEl = this.consolePortraitEl.querySelector('[data-su-sh]') as HTMLDivElement | null;
        if (shEl) shEl.style.width = `${Math.round(u.shieldRatio * 100)}%`;
      } else {
        const hpP = this.consolePortraitEl.querySelector('[data-grp-hp-p]') as HTMLDivElement | null;
        if (hpP) hpP.style.width = `${Math.round(avgHp * 100)}%`;
        for (const g of unitGroups) {
          const gAvgHp = Math.round((g.units.reduce((s, u) => s + u.hpRatio, 0) / g.units.length) * 100);
          const hpEl = this.consoleBodyEl.querySelector(`[data-sg-hp="${g.kind}"]`) as HTMLDivElement | null;
          if (hpEl) hpEl.style.width = `${gAvgHp}%`;
        }
        const grpHp = this.consoleBodyEl.querySelector('[data-grp-hp]') as HTMLDivElement | null;
        if (grpHp) grpHp.style.width = `${Math.round(avgHp * 100)}%`;
      }
      if (nextProg) {
        const pct = Math.round(nextProg.progress * 100);
        const nfBar = this.consoleBodyEl.querySelector('[data-nf-bar]') as HTMLDivElement | null;
        if (nfBar) nfBar.style.width = `${pct}%`;
        const nfPct = this.consoleBodyEl.querySelector('[data-nf-pct]');
        if (nfPct) nfPct.textContent = `${pct}%`;
      }
    }
  }

  private emptyCommandSlot(idx: number): string {
    return `<button type="button" class="cc-slot is-empty" disabled aria-label="Empty command slot ${idx + 1}"></button>`;
  }

  private renderGrid12(cells: string[]): string {
    const out: string[] = [];
    for (let i = 0; i < 12; i++) {
      out.push(cells[i] || this.emptyCommandSlot(i));
    }
    return `<div class="ctx-cmd-grid">${out.join('')}</div>`;
  }

  private commandCell(cmd: string, icon: string, label: string, key: string, title: string): string {
    return `
      <button type="button" class="cc-slot cmd-btn" data-cmd="${cmd}" title="${title}">
        <img class="cc-icon" src="${icon}" alt="" />
        <span class="cc-key">${key}</span>
        <span class="cc-sub">${label}</span>
      </button>
    `;
  }

  private renderIdleContextMenu(): void {
    this.ctxPortraitEl.hidden = true;
    this.ctxTitleEl.textContent = 'COMMANDS & TECH';
    this.ctxSubtitleEl.textContent = 'Select a unit or building';

    const structKey = 'ctx:idle';
    if (structKey !== this.lastCtxKey) {
      this.lastCtxKey = structKey;
      this.ctxBodyEl.innerHTML = this.renderGrid12([]);
    }
  }

  private renderUnitContextMenu(
    activeKind: number,
    selectedUnits: RenderedUnitInfo[],
    eco: TeamEconomy,
    playerHq: RenderedBuildingInfo | undefined,
    cursorMode: CursorCommandMode,
  ): void {
    const isHarv = isHarvesterKind(activeKind);
    const unitName = UNIT_NAMES[activeKind] ?? 'Unit';
    const src = unitIconSrc(activeKind);
    if (src) {
      if (this.ctxPortraitEl.getAttribute('src') !== src) this.ctxPortraitEl.src = src;
      this.ctxPortraitEl.hidden = false;
    } else {
      this.ctxPortraitEl.hidden = true;
    }

    this.ctxTitleEl.textContent = unitName.toUpperCase();
    this.ctxSubtitleEl.textContent = isHarv ? 'COMMANDS & BUILD' : 'COMMANDS & ABILITY';

    const abilityLabel = getAbilityLabel(activeKind);
    const activeUnits = selectedUnits.filter((u) => u.kind === activeKind);
    const abilityReady = activeUnits.some((u) => u.abilityCdRatio <= 0.02);
    const buffActive = activeUnits.some((u) => u.buffActive || (!isHarvesterKind(u.kind) && u.formMode === 1));
    const minCd = activeUnits.reduce((m, u) => Math.min(m, u.abilityCdRatio), 1);

    const structKey = `ctx:u:${this.currentFaction}:${activeKind}:${isHarv ? 'h' : 'c'}`;
    if (structKey !== this.lastCtxKey) {
      this.lastCtxKey = structKey;
      const cells: string[] = [
        this.commandCell('attack', '/assets/icons/cmd_attack.png', 'Attack', 'A', 'Attack-Move [A]'),
        this.commandCell('stop', '/assets/icons/cmd_stop.png', 'Stop', 'S', 'Stop [S]'),
        this.commandCell('hold', '/assets/icons/upg_armor.png', 'Hold', 'H', 'Hold Position [H]'),
        this.commandCell('patrol', '/assets/icons/cmd_patrol.png', 'Patrol', 'P', 'Patrol [P]'),
      ];

      if (isHarv) {
        const builds = constructableBuildingsForFaction(this.currentFaction);
        builds.forEach((b, i) => {
          const shortName = shortBuildingName(b.kind, this.currentFaction);
          const hk = b.hotkey ? `<span class="cc-key">${b.hotkey}</span>` : '';
          cells[4 + i] = `
            <button type="button" class="cc-slot build-btn" data-build-kind="${b.kind}" data-tip="${defenseBuildTip(b.kind, b.name, b.hotkey)}" data-tip-img="${buildingIconSrc(b.kind, this.currentFaction)}">
              ${hudIconImg(buildingIconSrc(b.kind, this.currentFaction), 'cc-icon')}
              ${hk}
              <span class="cc-sub t-cost"><span class="c-a">${b.alloy}A</span>${b.flux > 0 ? ` <span class="c-f">${b.flux}F</span>` : ''}${b.resonance > 0 ? ` <span class="c-r">${b.resonance}R</span>` : ''}</span>
              <span class="btn-reason" aria-label="${shortName}"></span>
            </button>
          `;
        });
      } else if (abilityLabel) {
        const abIcon = ABILITY_ICON_BY_KIND[activeKind] ?? '/assets/icons/ab_ranger.png';
        const abTip = ABILITY_TOOLTIP_BY_KIND[activeKind] ?? 'Trigger Race Ability [E]';
        cells[4] = `
          <button type="button" class="cc-slot cmd-btn ability" data-cmd="ability" title="${abTip}">
            <img class="cc-icon" src="${abIcon}" alt="" />
            <span class="cc-key">E</span>
            <span class="cc-sub">${abilityLabel}</span>
            <span class="cc-cd-track"><span class="mini-fill-bar cooldown" data-ctx-ab-bar style="display:block;width:100%"></span></span>
          </button>
        `;
      }

      this.ctxBodyEl.innerHTML = this.renderGrid12(cells);
    }

    // Live-update command armed state, ability bar, and build shortfalls
    const atkBtn = this.ctxBodyEl.querySelector('button[data-cmd="attack"]');
    const patBtn = this.ctxBodyEl.querySelector('button[data-cmd="patrol"]');
    if (atkBtn) atkBtn.classList.toggle('armed', cursorMode === 'attack');
    if (patBtn) patBtn.classList.toggle('armed', cursorMode === 'patrol');

    const abBtn = this.ctxBodyEl.querySelector('button[data-cmd="ability"]') as HTMLButtonElement | null;
    if (abBtn) {
      abBtn.classList.toggle('active-buff', buffActive || abilityReady);
      const abBar = abBtn.querySelector('[data-ctx-ab-bar]') as HTMLElement | null;
      if (abBar) abBar.style.width = `${Math.round(Math.max(0, Math.min(1, 1 - minCd)) * 100)}%`;
    }

    if (isHarv) {
      this.updateBuildButtonsState(eco, playerHq);
    }
  }

  private renderBuildingContextMenu(
    b: RenderedBuildingInfo,
    eco: TeamEconomy,
    playerHq: RenderedBuildingInfo | undefined,
    playerProducers: RenderedBuildingInfo[],
    selectedBuildings: RenderedBuildingInfo[],
  ): void {
    const isHq = b.kind === BuildingKind.CommandHQ;
    const bName = buildingDisplayName(b.kind, b.faction);
    const src = buildingIconSrc(b.kind, b.faction);
    if (this.ctxPortraitEl.getAttribute('src') !== src) this.ctxPortraitEl.src = src;
    this.ctxPortraitEl.hidden = false;

    this.ctxTitleEl.textContent = bName.toUpperCase();
    this.ctxSubtitleEl.textContent = isHq ? 'TRAIN, BUILD & TECH' : 'TRAIN & TECH';

    const producerAlive = (unitKind: number): boolean => {
      const want = producerKindForUnit(this.currentFaction, unitKind);
      return playerProducers.some((p) => p.kind === want);
    };

    const roster = FACTION_ROSTERS[this.currentFaction] ?? FACTION_ROSTERS[Faction.Vanguard];
    const trainable = roster.filter((opt) =>
      buildingTrainsUnit(b.kind, this.currentFaction, opt.kind, producerAlive(opt.kind)),
    );

    const structKey = `ctx:b:${this.currentFaction}:${b.kind}:${isHq ? 'hq' : 'p'}:${trainable.map((t) => t.kind).join(',')}`;
    if (structKey !== this.lastCtxKey) {
      this.lastCtxKey = structKey;
      const cells: string[] = [];
      const compactLayout = trainable.length > 4;
      const hqBuilds = isHq ? constructableBuildingsForFaction(this.currentFaction) : [];
      const compactFour = compactLayout && hqBuilds.length > 3;
      const trainCap = compactFour ? 5 : 6;

      trainable.forEach((opt, i) => {
        if (i >= trainCap) return;
        cells[i] = `
          <button type="button" class="cc-slot train-btn" data-train-kind="${opt.kind}" title="Train ${opt.name}">
            ${hudIconImg(unitIconSrc(opt.kind), 'cc-icon')}
            <span class="cc-key">${opt.hotkey}</span>
            <span class="cc-sub t-cost"><span class="c-a">${opt.alloy}A</span>${opt.flux > 0 ? ` <span class="c-f">${opt.flux}F</span>` : ''}</span>
            <span class="btn-reason"></span>
          </button>
        `;
      });

      if (isHq) {
        const builds = hqBuilds;
        const buildStart = compactLayout ? (compactFour ? 5 : 6) : 4;
        builds.forEach((cb, i) => {
          const hk = cb.hotkey ? `<span class="cc-key">${cb.hotkey}</span>` : '';
          cells[buildStart + i] = `
            <button type="button" class="cc-slot build-btn" data-build-kind="${cb.kind}" data-tip="${defenseBuildTip(cb.kind, cb.name, cb.hotkey)}" data-tip-img="${buildingIconSrc(cb.kind, this.currentFaction)}" title="${defenseBuildTip(cb.kind, cb.name, cb.hotkey)}">
              ${hudIconImg(buildingIconSrc(cb.kind, this.currentFaction), 'cc-icon')}
              ${hk}
              <span class="cc-sub t-cost"><span class="c-a">${cb.alloy}A</span>${cb.flux > 0 ? ` <span class="c-f">${cb.flux}F</span>` : ''}</span>
              <span class="btn-reason"></span>
            </button>
          `;
        });
      }

      const upgStart = compactLayout ? 9 : 8;
      UPGRADE_META.forEach((u, i) => {
        cells[upgStart + i] = `
          <button type="button" class="cc-slot upg-btn" data-upgrade-id="${u.id}" title="${u.name} (${u.bonus})">
            <img class="cc-icon" src="${u.icon}" alt="" />
            <b class="u-lvl">Lv0</b>
            <span class="cc-sub u-cost">70A 45F 35R</span>
            <span class="btn-reason"></span>
          </button>
        `;
      });

      this.ctxBodyEl.innerHTML = this.renderGrid12(cells);
    }

    // Live-update train buttons
    const trainBtns = this.ctxBodyEl.querySelectorAll<HTMLButtonElement>('button[data-train-kind]');
    trainBtns.forEach((btn) => {
      const kind = Number(btn.dataset.trainKind);
      const opt = roster.find((o) => o.kind === kind);
      if (!opt) return;
      const pAlive = producerAlive(opt.kind);
      const matchingReady = selectedBuildings.filter(
        (sb) => sb.constructProgress >= 0.999 && buildingTrainsUnit(sb.kind, this.currentFaction, opt.kind, pAlive),
      );
      const openProducer = matchingReady.find((sb) => sb.queueLen < 6);
      const constructingOnly =
        matchingReady.length === 0 &&
        selectedBuildings.some((sb) => sb.constructProgress < 0.999 && sb.kind === b.kind);
      const queueFull = matchingReady.length > 0 && !openProducer;
      const supplyCost = unitSupplyCost(opt.kind);
      const supplyBlocked = eco.supplyUsed + supplyCost > eco.supplyCap;
      const { shortAlloy, shortFlux, shortRes, shortList, fullList } = this.formatShortfall(
        eco,
        opt.alloy,
        opt.flux,
        opt.resonance,
      );

      const shortReasons: string[] = [];
      const fullReasons: string[] = [];
      if (constructingOnly) {
        shortReasons.push('Constructing');
        fullReasons.push('Building still under construction');
      } else if (queueFull) {
        shortReasons.push('Queue 6/6');
        fullReasons.push('Production queue full (6/6)');
      } else if (!openProducer) {
        const wantName = buildingDisplayName(producerKindForUnit(this.currentFaction, opt.kind), this.currentFaction);
        shortReasons.push(`No ${wantName}`);
        fullReasons.push(`Requires ${wantName}`);
      }
      if (supplyBlocked) {
        shortReasons.push(`Supply`);
        fullReasons.push(`Supply cap reached (${eco.supplyUsed}/${eco.supplyCap}, needs +${supplyCost})`);
      }
      if (shortList.length > 0) {
        shortReasons.push(`Need ${shortList.join(' ')}`);
        fullReasons.push(`Need ${fullList.join(', ')}`);
      }

      const blocked = fullReasons.length > 0;
      const queued = matchingReady.reduce((sum, sb) => sum + sb.queue.filter((k) => k === opt.kind).length, 0);
      btn.classList.toggle('is-disabled', blocked);
      btn.setAttribute('aria-disabled', blocked ? 'true' : 'false');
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

    if (isHq) {
      this.updateBuildButtonsState(eco, playerHq);
    }
    this.updateUpgradeButtonsState(eco, playerHq);
  }

  private updateBuildButtonsState(eco: TeamEconomy, playerHq: RenderedBuildingInfo | undefined): void {
    const builds = constructableBuildingsForFaction(this.currentFaction);
    const buildBtns = this.ctxBodyEl.querySelectorAll<HTMLButtonElement>('button[data-build-kind]');
    buildBtns.forEach((btn) => {
      const kind = Number(btn.dataset.buildKind);
      const meta = builds.find((b) => b.kind === kind);
      if (!meta) return;
      const { shortAlloy, shortFlux, shortRes, shortList, fullList } = this.formatShortfall(
        eco,
        meta.alloy,
        meta.flux,
        meta.resonance,
      );
      const shortReasons: string[] = [];
      const fullReasons: string[] = [];
      if (!playerHq) {
        shortReasons.push('No HQ');
        fullReasons.push('Requires Command HQ');
      }
      const tech = turretTechRequirement(kind);
      if (tech !== null) {
        let hasTech = false;
        for (const b of this.lastBuildingMap.values()) {
          if (b.team === 0 && b.kind === tech && b.constructProgress >= 0.999) {
            hasTech = true;
            break;
          }
        }
        if (!hasTech) {
          shortReasons.push('Need tech');
          fullReasons.push('Requires T1/T2 production');
        }
      }
      if (shortList.length > 0) {
        shortReasons.push(`Need ${shortList.join(' ')}`);
        fullReasons.push(`Need ${fullList.join(', ')}`);
      }
      const blocked = fullReasons.length > 0;
      btn.classList.toggle('is-disabled', blocked);
      btn.setAttribute('aria-disabled', blocked ? 'true' : 'false');
      btn.querySelector('.c-a')?.classList.toggle('short', shortAlloy > 0);
      btn.querySelector('.c-f')?.classList.toggle('short', shortFlux > 0);
      btn.querySelector('.c-r')?.classList.toggle('short', shortRes > 0);
      const reasonEl = btn.querySelector('.btn-reason');
      if (reasonEl) reasonEl.textContent = shortReasons[0] ?? '';
      const readyTip = defenseBuildTip(kind, meta.name, meta.hotkey);
      btn.title = blocked ? `Cannot build ${meta.name}: ${fullReasons.join(' · ')}` : readyTip;
      btn.setAttribute('data-tip', btn.title);
      btn.setAttribute('data-tip-img', buildingIconSrc(kind, this.currentFaction));
    });
  }

  private updateUpgradeButtonsState(eco: TeamEconomy, playerHq: RenderedBuildingInfo | undefined): void {
    const levels = [eco.weaponLevel, eco.armorLevel, eco.overdriveLevel];
    const upgBtns = this.ctxBodyEl.querySelectorAll<HTMLButtonElement>('button[data-upgrade-id]');
    upgBtns.forEach((btn, idx) => {
      const meta = UPGRADE_META[idx];
      const lvl = levels[idx] ?? 0;
      const lvlEl = btn.querySelector('.u-lvl');
      const costEl = btn.querySelector('.u-cost');
      const reasonEl = btn.querySelector('.btn-reason');
      if (lvlEl) lvlEl.textContent = `Lv${lvl}/3`;
      if (lvl >= 3) {
        if (costEl && costEl.textContent !== 'MAX') costEl.textContent = 'MAX';
        if (reasonEl) reasonEl.textContent = '';
        btn.classList.add('is-disabled');
        btn.setAttribute('aria-disabled', 'true');
        btn.title = meta ? `${meta.name}: Max level (3/3)` : 'Max level';
      } else {
        const next = lvl + 1;
        const ca = 70 * next;
        const cf = 45 * next;
        const cr = 35 * next;
        const { shortAlloy, shortFlux, shortRes, shortList, fullList } = this.formatShortfall(eco, ca, cf, cr);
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
        btn.title = blocked ? `Cannot research ${label}: ${fullReasons.join(' · ')}` : meta ? `${meta.name} (${meta.bonus})` : label;
      }
    });
  }
}
