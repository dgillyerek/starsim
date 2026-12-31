export const UNIT_STRIDE = 22;
export const PROJ_STRIDE = 10;
export const EVENT_STRIDE = 8;
export const OBSTACLE_STRIDE = 4;
export const PROP_STRIDE = 5;

export interface PropCatalogEntry {
  id: number;
  slug: string;
  name: string;
  biome: 'cryo' | 'rift' | 'mars' | 'preserve' | 'trench';
  model: string;
  thumb: string;
}

export const PROP_CATALOG: PropCatalogEntry[] = [
  { id: 0, slug: 'env_cryo_outpost_bunker', name: 'Outpost Bunker', biome: 'cryo', model: '/assets/models/env_cryo_outpost_bunker.glb', thumb: '/assets/concept/env/env_cryo_outpost_bunker.jpg' },
  { id: 1, slug: 'env_cryo_dish_ruin', name: 'Dish Ruin', biome: 'cryo', model: '/assets/models/env_cryo_dish_ruin.glb', thumb: '/assets/concept/env/env_cryo_dish_ruin.jpg' },
  { id: 2, slug: 'env_cryo_bridge_and_cliff', name: 'Bridge and Cliff', biome: 'cryo', model: '/assets/models/env_cryo_bridge_and_cliff.glb', thumb: '/assets/concept/env/env_cryo_bridge_and_cliff.jpg' },
  { id: 3, slug: 'env_rift_bio_spire', name: 'Bio Spire', biome: 'rift', model: '/assets/models/env_rift_bio_spire.glb', thumb: '/assets/concept/env/env_rift_bio_spire.jpg' },
  { id: 4, slug: 'env_rift_chasm_bridge', name: 'Chasm Bridge', biome: 'rift', model: '/assets/models/env_rift_chasm_bridge.glb', thumb: '/assets/concept/env/env_rift_chasm_bridge.jpg' },
  { id: 5, slug: 'env_rift_chitin_arch', name: 'Chitin Arch', biome: 'rift', model: '/assets/models/env_rift_chitin_arch.glb', thumb: '/assets/concept/env/env_rift_chitin_arch.jpg' },
  { id: 6, slug: 'env_mars_launch_gantry', name: 'Launch Gantry', biome: 'mars', model: '/assets/models/env_mars_launch_gantry.glb', thumb: '/assets/concept/env/env_mars_launch_gantry.jpg' },
  { id: 7, slug: 'env_mars_airlock_dome', name: 'Airlock Dome', biome: 'mars', model: '/assets/models/env_mars_airlock_dome.glb', thumb: '/assets/concept/env/env_mars_airlock_dome.jpg' },
  { id: 8, slug: 'env_preserve_axiom_spire', name: 'Axiom Spire', biome: 'preserve', model: '/assets/models/env_preserve_axiom_spire.glb', thumb: '/assets/concept/env/env_preserve_axiom_spire.jpg' },
  { id: 9, slug: 'env_preserve_dome_and_gate', name: 'Dome and Gate', biome: 'preserve', model: '/assets/models/env_preserve_dome_and_gate.glb', thumb: '/assets/concept/env/env_preserve_dome_and_gate.jpg' },
  { id: 10, slug: 'env_trench_chitin_ribs', name: 'Chitin Ribs', biome: 'trench', model: '/assets/models/env_trench_chitin_ribs.glb', thumb: '/assets/concept/env/env_trench_chitin_ribs.jpg' },
  { id: 11, slug: 'env_trench_spore_pillar', name: 'Spore Pillar', biome: 'trench', model: '/assets/models/env_trench_spore_pillar.glb', thumb: '/assets/concept/env/env_trench_spore_pillar.jpg' },
];
export const ZONE_STRIDE = 6;
export const LINK_STRIDE = 7;
export const RESOURCE_STRIDE = 8;
export const BUILDING_STRIDE = 28;
export const TRAIN_QUEUE_CAP = 6;
export const ORDER_QUEUE_STRIDE = 6;
export const ECONOMY_LEN = 20;

export const Faction = {
  Vanguard: 0,
  Axiom: 1,
  Xenovir: 2,
} as const;

export const UnitKind = {
  Ranger: 0,
  Aegis: 1,
  Valkyrie: 2,
  Vulcan: 13,
  Argus: 14,
  VectorDrone: 3,
  Tessera: 4,
  NaniteWeaver: 5,
  RazorMite: 6,
  PrismObelisk: 15,
  SanctumWarden: 16,
  NyxLasher: 7,
  VesperSlinger: 8,
  MawLeviathan: 9,
  VeilCantor: 17,
  UmbraBombard: 18,
  ScavengerRig: 10,
  FabricatorDrone: 11,
  SporeForager: 12,
} as const;

export const ResourceKind = {
  Alloy: 0,
  Flux: 1,
  Resonance: 2,
} as const;

export const BuildingKind = {
  CommandHQ: 0,
  SiphonPylon: 1,
  BloomTendril: 2,
  DropArmory: 3,
  StriderGantry: 4,
  ChassisCompiler: 5,
  SingularityForge: 6,
  GestationPolyp: 7,
  ChrysalisPit: 8,
  AxiomSentinel: 9,
  VanguardBastion: 10,
  XenovirSpine: 11,
  VanguardSupplyDepot: 12,
  AxiomSupplyCapacitor: 13,
  XenovirSupplyNode: 14,
} as const;

export const TURRET_SHOT_SENTINEL = 209;
export const TURRET_SHOT_BASTION = 210;
export const TURRET_SHOT_SPINE = 211;

export function isTurretBuilding(kind: number): boolean {
  return (
    kind === BuildingKind.AxiomSentinel ||
    kind === BuildingKind.VanguardBastion ||
    kind === BuildingKind.XenovirSpine
  );
}

export function turretKindForFaction(faction: number): number {
  if (faction === Faction.Axiom) return BuildingKind.AxiomSentinel;
  if (faction === Faction.Xenovir) return BuildingKind.XenovirSpine;
  return BuildingKind.VanguardBastion;
}

export function turretTechRequirement(kind: number): number | null {
  if (kind === BuildingKind.AxiomSentinel) return BuildingKind.ChassisCompiler;
  if (kind === BuildingKind.VanguardBastion) return BuildingKind.DropArmory;
  if (kind === BuildingKind.XenovirSpine) return BuildingKind.GestationPolyp;
  return null;
}

export function isProductionBuilding(kind: number): boolean {
  return (
    kind === BuildingKind.CommandHQ ||
    kind === BuildingKind.DropArmory ||
    kind === BuildingKind.StriderGantry ||
    kind === BuildingKind.ChassisCompiler ||
    kind === BuildingKind.SingularityForge ||
    kind === BuildingKind.GestationPolyp ||
    kind === BuildingKind.ChrysalisPit
  );
}

export function producerKindForUnit(faction: number, unitKind: number): number {
  if (isHarvesterKind(unitKind)) return BuildingKind.CommandHQ;
  if (faction === Faction.Vanguard) {
    return unitKind === UnitKind.Valkyrie || unitKind === UnitKind.Vulcan || unitKind === UnitKind.Argus
      ? BuildingKind.StriderGantry
      : BuildingKind.DropArmory;
  }
  if (faction === Faction.Axiom) {
    return unitKind === UnitKind.NaniteWeaver || unitKind === UnitKind.PrismObelisk || unitKind === UnitKind.SanctumWarden
      ? BuildingKind.SingularityForge
      : BuildingKind.ChassisCompiler;
  }
  return unitKind === UnitKind.MawLeviathan || unitKind === UnitKind.VeilCantor || unitKind === UnitKind.UmbraBombard
    ? BuildingKind.ChrysalisPit
    : BuildingKind.GestationPolyp;
}

export function isConstructableBuilding(kind: number): boolean {
  return (
    kind === BuildingKind.DropArmory ||
    kind === BuildingKind.StriderGantry ||
    kind === BuildingKind.ChassisCompiler ||
    kind === BuildingKind.SingularityForge ||
    kind === BuildingKind.GestationPolyp ||
    kind === BuildingKind.ChrysalisPit ||
    kind === BuildingKind.AxiomSentinel ||
    kind === BuildingKind.VanguardBastion ||
    kind === BuildingKind.XenovirSpine ||
    kind === BuildingKind.VanguardSupplyDepot ||
    kind === BuildingKind.AxiomSupplyCapacitor ||
    kind === BuildingKind.XenovirSupplyNode
  );
}

export function constructableBuildingsForFaction(faction: number): { kind: number; name: string; alloy: number; flux: number; resonance: number; hotkey?: string }[] {
  if (faction === Faction.Vanguard) {
    return [
      { kind: BuildingKind.VanguardSupplyDepot, name: 'Supply Depot', alloy: 100, flux: 0, resonance: 0 },
      { kind: BuildingKind.DropArmory, name: 'Drop Armory', alloy: 150, flux: 40, resonance: 0 },
      { kind: BuildingKind.StriderGantry, name: 'Strider Gantry', alloy: 200, flux: 80, resonance: 40 },
      { kind: BuildingKind.VanguardBastion, name: 'Vanguard Bastion', alloy: 150, flux: 40, resonance: 0, hotkey: 'D' },
    ];
  }
  if (faction === Faction.Axiom) {
    return [
      { kind: BuildingKind.AxiomSupplyCapacitor, name: 'Supply Capacitor', alloy: 100, flux: 0, resonance: 0 },
      { kind: BuildingKind.ChassisCompiler, name: 'Chassis Compiler', alloy: 150, flux: 40, resonance: 0 },
      { kind: BuildingKind.SingularityForge, name: 'Singularity Forge', alloy: 200, flux: 80, resonance: 40 },
      { kind: BuildingKind.AxiomSentinel, name: 'Axiom Sentinel', alloy: 125, flux: 55, resonance: 0, hotkey: 'D' },
    ];
  }
  return [
    { kind: BuildingKind.XenovirSupplyNode, name: 'Supply Node', alloy: 100, flux: 0, resonance: 0 },
    { kind: BuildingKind.GestationPolyp, name: 'Gestation Polyp', alloy: 150, flux: 40, resonance: 0 },
    { kind: BuildingKind.ChrysalisPit, name: 'Chrysalis Pit', alloy: 200, flux: 80, resonance: 40 },
    { kind: BuildingKind.XenovirSpine, name: 'Xenovir Spine', alloy: 110, flux: 35, resonance: 0, hotkey: 'D' },
  ];
}

export function buildingDisplayName(kind: number, faction: number): string {
  if (kind === BuildingKind.CommandHQ) {
    if (faction === Faction.Axiom) return 'Consensus Spire';
    if (faction === Faction.Xenovir) return 'Brood-Ark Heart';
    return 'Command HQ';
  }
  if (kind === BuildingKind.DropArmory) return 'Drop Armory';
  if (kind === BuildingKind.StriderGantry) return 'Strider Gantry';
  if (kind === BuildingKind.ChassisCompiler) return 'Chassis Compiler';
  if (kind === BuildingKind.SingularityForge) return 'Singularity Forge';
  if (kind === BuildingKind.GestationPolyp) return 'Gestation Polyp';
  if (kind === BuildingKind.ChrysalisPit) return 'Chrysalis Pit';
  if (kind === BuildingKind.SiphonPylon) return 'Siphon Pylon';
  if (kind === BuildingKind.BloomTendril) return 'Bloom Tendril';
  if (kind === BuildingKind.AxiomSentinel) return 'Axiom Sentinel';
  if (kind === BuildingKind.VanguardBastion) return 'Vanguard Bastion';
  if (kind === BuildingKind.XenovirSpine) return 'Xenovir Spine';
  if (kind === BuildingKind.VanguardSupplyDepot) return 'Vanguard Supply Depot';
  if (kind === BuildingKind.AxiomSupplyCapacitor) return 'Axiom Supply Capacitor';
  if (kind === BuildingKind.XenovirSupplyNode) return 'Xenovir Supply Node';
  return 'Building';
}

export function buildingTrainsUnit(buildingKind: number, faction: number, unitKind: number, producerAlive: boolean): boolean {
  if (isHarvesterKind(unitKind)) return buildingKind === BuildingKind.CommandHQ;
  const producer = producerKindForUnit(faction, unitKind);
  if (buildingKind === producer) return true;
  return buildingKind === BuildingKind.CommandHQ && !producerAlive;
}

export function isHarvesterKind(kind: number): boolean {
  return (
    kind === UnitKind.ScavengerRig ||
    kind === UnitKind.FabricatorDrone ||
    kind === UnitKind.SporeForager
  );
}

export interface TrainOption {
  kind: number;
  name: string;
  hotkey: string;
  alloy: number;
  flux: number;
  resonance: number;
}

export const FACTION_ROSTERS: Record<number, TrainOption[]> = {
  [Faction.Vanguard]: [
    { kind: UnitKind.ScavengerRig, name: 'Scavenger Rig', hotkey: '1', alloy: 50, flux: 0, resonance: 0 },
    { kind: UnitKind.Ranger, name: 'Ranger', hotkey: '2', alloy: 65, flux: 0, resonance: 0 },
    { kind: UnitKind.Aegis, name: 'Aegis Enforcer', hotkey: '3', alloy: 95, flux: 45, resonance: 0 },
    { kind: UnitKind.Valkyrie, name: 'Valkyrie Walker', hotkey: '4', alloy: 140, flux: 80, resonance: 55 },
    { kind: UnitKind.Vulcan, name: 'Vulcan Siege Strider', hotkey: '5', alloy: 140, flux: 80, resonance: 55 },
    { kind: UnitKind.Argus, name: 'Argus Faraday Strider', hotkey: '6', alloy: 140, flux: 80, resonance: 55 },
  ],
  [Faction.Axiom]: [
    { kind: UnitKind.FabricatorDrone, name: 'Fabricator Drone', hotkey: '1', alloy: 50, flux: 0, resonance: 0 },
    { kind: UnitKind.VectorDrone, name: 'Vector Drone', hotkey: '2', alloy: 65, flux: 0, resonance: 0 },
    { kind: UnitKind.Tessera, name: 'Tessera', hotkey: '3', alloy: 95, flux: 45, resonance: 0 },
    { kind: UnitKind.NaniteWeaver, name: 'Nanite Weaver', hotkey: '4', alloy: 140, flux: 80, resonance: 55 },
    { kind: UnitKind.PrismObelisk, name: 'Prism Obelisk', hotkey: '5', alloy: 140, flux: 80, resonance: 55 },
    { kind: UnitKind.SanctumWarden, name: 'Sanctum Warden', hotkey: '6', alloy: 140, flux: 80, resonance: 55 },
  ],
  [Faction.Xenovir]: [
    { kind: UnitKind.SporeForager, name: 'Spore Forager', hotkey: '1', alloy: 50, flux: 0, resonance: 0 },
    { kind: UnitKind.NyxLasher, name: 'Nyx Lasher', hotkey: '2', alloy: 65, flux: 0, resonance: 0 },
    { kind: UnitKind.VesperSlinger, name: 'Vesper Slinger', hotkey: '3', alloy: 95, flux: 45, resonance: 0 },
    { kind: UnitKind.MawLeviathan, name: 'Maw Leviathan', hotkey: '4', alloy: 140, flux: 80, resonance: 55 },
    { kind: UnitKind.VeilCantor, name: 'Veil Cantor', hotkey: '5', alloy: 140, flux: 80, resonance: 55 },
    { kind: UnitKind.UmbraBombard, name: 'Umbra Bombard', hotkey: '6', alloy: 140, flux: 80, resonance: 55 },
  ],
};

export const ZoneKind = {
  BioBloom: 0,
  PhalanxAura: 1,
  RelayAura: 2,
  FaradayAura: 3,
  SanctuaryAura: 4,
} as const;

export const SimEventKind = {
  ShotFired: 1,
  HitImpact: 2,
  SplashExplosion: 3,
  UnitDied: 4,
  DashOrBuff: 5,
  PounceOrShift: 6,
  RailBeam: 7,
  EmpPulse: 8,
  BioNova: 9,
  HarvestPulse: 10,
  BuildingPlaced: 11,
  UnitTrained: 12,
} as const;

export interface ArenaBounds {
  halfW: number;
  halfH: number;
  basinEdgeX: number;
  plateauEdgeX: number;
  rampYMin: number;
  rampYMax: number;
}

export interface TeamEconomy {
  alloy: number;
  flux: number;
  resonance: number;
  weaponLevel: number;
  armorLevel: number;
  overdriveLevel: number;
  harvesters: number;
  extractors: number;
  supplyUsed: number;
  supplyCap: number;
}

export const ScenarioState = {
  Playing: 0,
  Victory: 1,
  Defeat: 2,
} as const;

export interface SimStats {
  tick: number;
  p0Alive: number;
  p1Alive: number;
  p0Kills: number;
  p1Kills: number;
  hashHex: string;
  scenarioState: number;
}

interface WasmExports extends WebAssembly.Exports {
  memory: WebAssembly.Memory;
  sim_init: (scenarioId: number, seed: number) => void;
  sim_init_matchup: (playerFaction: number, enemyFaction: number, seed: number) => void;
  sim_step: () => void;
  sim_get_terrain_height: (x: number, y: number) => number;
  sim_set_tuning: (paramId: number, value: number) => void;
  sim_get_input_scratch_ptr: () => number;
  sim_cmd_move: (team: number, count: number, x: number, y: number) => void;
  sim_cmd_move_q: (team: number, count: number, x: number, y: number, queued: number) => void;
  sim_cmd_attack_move: (team: number, count: number, x: number, y: number) => void;
  sim_cmd_attack_move_q: (team: number, count: number, x: number, y: number, queued: number) => void;
  sim_cmd_attack_target: (team: number, count: number, targetId: number) => void;
  sim_cmd_attack_target_q: (team: number, count: number, targetId: number, queued: number) => void;
  sim_cmd_stop: (team: number, count: number) => void;
  sim_cmd_hold: (team: number, count: number) => void;
  sim_cmd_patrol: (team: number, count: number, x: number, y: number) => void;
  sim_cmd_ability: (team: number, count: number, x: number, y: number) => void;
  sim_cmd_gather: (team: number, count: number, nodeId: number) => void;
  sim_cmd_gather_q: (team: number, count: number, nodeId: number, queued: number) => void;
  sim_cmd_attack_building: (team: number, count: number, buildingId: number) => void;
  sim_cmd_attack_building_q: (team: number, count: number, buildingId: number, queued: number) => void;
  sim_cmd_train: (team: number, unitKind: number) => number;
  sim_cmd_train_at: (team: number, unitKind: number, buildingId: number) => number;
  sim_cmd_cancel_train: (team: number, buildingId: number, slot: number) => number;
  sim_cmd_build: (team: number, buildingKind: number, x: number, y: number) => number;
  sim_cmd_build_workers: (team: number, buildingKind: number, x: number, y: number, count: number) => number;
  sim_cmd_cancel_build: (team: number, buildingId: number) => number;
  sim_cmd_resume_build: (team: number, count: number, buildingId: number) => number;
  sim_cmd_resume_build_q: (team: number, count: number, buildingId: number, queued: number) => number;
  sim_cmd_set_rally: (team: number, buildingId: number, x: number, y: number, nodeId: number) => number;
  sim_cmd_upgrade: (team: number, upgradeId: number) => number;
  sim_cmd_launch_enemy_attack: () => number;
  sim_get_arena_bounds_ptr: () => number;
  sim_get_units_ptr: () => number;
  sim_get_units_count: () => number;
  sim_get_projectiles_ptr: () => number;
  sim_get_projectiles_count: () => number;
  sim_get_events_ptr: () => number;
  sim_get_events_count: () => number;
  sim_get_obstacles_ptr: () => number;
  sim_get_obstacles_count: () => number;
  sim_get_props_ptr: () => number;
  sim_get_props_count: () => number;
  sim_place_prop: (defId: number, x: number, y: number, yaw: number) => number;
  sim_remove_prop_at: (x: number, y: number) => number;
  sim_get_zones_ptr: () => number;
  sim_get_zones_count: () => number;
  sim_get_links_ptr: () => number;
  sim_get_links_count: () => number;
  sim_get_resources_ptr: () => number;
  sim_get_resources_count: () => number;
  sim_get_buildings_ptr: () => number;
  sim_get_buildings_count: () => number;
  sim_get_economy_ptr: () => number;
  sim_get_economy_len: () => number;
  sim_get_order_queue_ptr: () => number;
  sim_get_order_queue_count: () => number;
  sim_get_stats_ptr: () => number;
  sim_get_text_buf_ptr: () => number;
  sim_get_text_buf_cap: () => number;
  sim_get_catalog_json_len: () => number;
  sim_get_catalog_json_ptr: () => number;
  sim_apply_catalog_override: (len: number) => number;
  sim_get_map_meta_ptr: () => number;
  sim_get_map_cells_ptr: () => number;
  sim_get_map_cells_len: () => number;
  sim_set_map_cell: (
    gx: number,
    gy: number,
    height: number,
    cliffLevel: number,
    walkable: number,
    buildable: number,
    terrainType: number,
  ) => void;
  sim_load_map_json: (len: number) => number;
  sim_export_map_json_len: () => number;
  sim_export_map_json_ptr: () => number;
  sim_load_triggers_json: (len: number) => number;
  sim_get_banner_len: () => number;
  sim_get_banner_ptr: () => number;
  sim_set_fog_enabled: (enabled: number) => void;
  sim_set_viewer_team: (team: number) => void;
  sim_get_fog_len: () => number;
  sim_get_fog_ptr: () => number;
  sim_get_replay_json_len: () => number;
  sim_get_replay_json_ptr: () => number;
  sim_set_alliance: (a: number, b: number, allied: number) => void;
}

export type WasmLoadProgress = (loaded: number, total: number) => void;

async function readWasmBytes(resp: Response, onProgress?: WasmLoadProgress): Promise<Uint8Array> {
  const total = Number(resp.headers.get('content-length') || 0);
  if (!resp.body) {
    const buf = new Uint8Array(await resp.arrayBuffer());
    onProgress?.(buf.byteLength, total || buf.byteLength);
    return buf;
  }
  const reader = resp.body.getReader();
  const chunks: Uint8Array[] = [];
  let loaded = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    if (!value) continue;
    chunks.push(value);
    loaded += value.byteLength;
    onProgress?.(loaded, total || loaded);
  }
  const out = new Uint8Array(loaded);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.byteLength;
  }
  onProgress?.(loaded, total || loaded);
  return out;
}

export class SimBridge {
  private exports: WasmExports;

  private constructor(exports: WasmExports) {
    this.exports = exports;
  }

  static async load(url = '/sim_core.wasm', onProgress?: WasmLoadProgress): Promise<SimBridge> {
    const imports = {};
    const resp = await fetch(url);
    if (!resp.ok) {
      throw new Error(`Failed to fetch ${url}: ${resp.status} ${resp.statusText}`);
    }

    const bytes = await readWasmBytes(resp, onProgress);
    let instance: WebAssembly.Instance;
    try {
      const wasmBytes = new Uint8Array(bytes.byteLength);
      wasmBytes.set(bytes);
      const module = await WebAssembly.compile(wasmBytes);
      instance = await WebAssembly.instantiate(module, imports);
    } catch (err) {
      throw new Error(`Failed to instantiate ${url}: ${String(err)}`);
    }

    const exports = instance.exports as unknown as WasmExports;
    if (!exports.memory || typeof exports.sim_step !== 'function') {
      throw new Error('WASM module missing expected sim_abi exports');
    }
    onProgress?.(bytes.byteLength, bytes.byteLength);
    return new SimBridge(exports);
  }

  initMatchup(playerFaction: number, enemyFaction: number, seed = 1337): void {
    this.exports.sim_init_matchup(playerFaction >>> 0, enemyFaction >>> 0, seed >>> 0);
  }

  step(): void {
    this.exports.sim_step();
  }

  getTerrainHeight(x: number, y: number): number {
    return this.exports.sim_get_terrain_height(x, y);
  }

  setTuning(paramId: number, value: number): void {
    this.exports.sim_set_tuning(paramId >>> 0, value);
  }

  private writeSelectedIds(unitIds: readonly number[]): number {
    const count = Math.min(unitIds.length, 1024);
    if (count === 0) return 0;
    const ptr = this.exports.sim_get_input_scratch_ptr();
    const view = new Uint32Array(this.exports.memory.buffer, ptr, count);
    for (let i = 0; i < count; i++) {
      view[i] = unitIds[i] >>> 0;
    }
    return count;
  }

  cmdMove(unitIds: readonly number[], x: number, y: number, team = 0, queued = false): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_move_q(team, count, x, y, queued ? 1 : 0);
  }

  cmdAttackMove(unitIds: readonly number[], x: number, y: number, team = 0, queued = false): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_attack_move_q(team, count, x, y, queued ? 1 : 0);
  }

  cmdAttackTarget(unitIds: readonly number[], targetId: number, team = 0, queued = false): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_attack_target_q(team, count, targetId >>> 0, queued ? 1 : 0);
  }

  cmdStop(unitIds: readonly number[], team = 0): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_stop(team, count);
  }

  cmdHold(unitIds: readonly number[], team = 0): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_hold(team, count);
  }

  cmdPatrol(unitIds: readonly number[], x: number, y: number, team = 0): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_patrol(team, count, x, y);
  }

  cmdAbility(unitIds: readonly number[], x: number, y: number, team = 0): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_ability(team, count, x, y);
  }

  cmdGather(unitIds: readonly number[], nodeId: number, team = 0, queued = false): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_gather_q(team, count, nodeId >>> 0, queued ? 1 : 0);
  }

  cmdAttackBuilding(unitIds: readonly number[], buildingId: number, team = 0, queued = false): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_attack_building_q(team, count, buildingId >>> 0, queued ? 1 : 0);
  }

  cmdTrain(unitKind: number, team = 0): boolean {
    return this.exports.sim_cmd_train(team >>> 0, unitKind >>> 0) !== 0;
  }

  cmdTrainAt(unitKind: number, buildingId: number, team = 0): boolean {
    return this.exports.sim_cmd_train_at(team >>> 0, unitKind >>> 0, buildingId >>> 0) !== 0;
  }

  cmdCancelTrain(buildingId: number, slot: number, team = 0): boolean {
    return this.exports.sim_cmd_cancel_train(team >>> 0, buildingId >>> 0, slot >>> 0) !== 0;
  }

  cmdBuild(buildingKind: number, x: number, y: number, team = 0, workerIds: readonly number[] = []): boolean {
    const count = this.writeSelectedIds(workerIds);
    return this.exports.sim_cmd_build_workers(team >>> 0, buildingKind >>> 0, x, y, count) !== 0;
  }

  cmdCancelBuild(buildingId: number, team = 0): boolean {
    return this.exports.sim_cmd_cancel_build(team >>> 0, buildingId >>> 0) !== 0;
  }

  cmdResumeBuild(unitIds: readonly number[], buildingId: number, team = 0, queued = false): boolean {
    const count = this.writeSelectedIds(unitIds);
    if (count === 0) return false;
    return this.exports.sim_cmd_resume_build_q(team >>> 0, count, buildingId >>> 0, queued ? 1 : 0) !== 0;
  }

  cmdSetRally(buildingId: number, x: number, y: number, nodeId = 0, team = 0): boolean {
    return this.exports.sim_cmd_set_rally(team >>> 0, buildingId >>> 0, x, y, nodeId >>> 0) !== 0;
  }

  cmdUpgrade(upgradeId: number, team = 0): boolean {
    return this.exports.sim_cmd_upgrade(team >>> 0, upgradeId >>> 0) !== 0;
  }

  cmdLaunchEnemyAttack(): number {
    return this.exports.sim_cmd_launch_enemy_attack() >>> 0;
  }

  getArenaBounds(): ArenaBounds {
    const ptr = this.exports.sim_get_arena_bounds_ptr();
    const v = new Float32Array(this.exports.memory.buffer, ptr, 6);
    return {
      halfW: v[0],
      halfH: v[1],
      basinEdgeX: v[2],
      plateauEdgeX: v[3],
      rampYMin: v[4],
      rampYMax: v[5],
    };
  }

  getResourcesView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_resources_count();
    const ptr = this.exports.sim_get_resources_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * RESOURCE_STRIDE), count };
  }

  getBuildingsView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_buildings_count();
    const ptr = this.exports.sim_get_buildings_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * BUILDING_STRIDE), count };
  }

  getEconomy(team = 0): TeamEconomy {
    const ptr = this.exports.sim_get_economy_ptr();
    const v = new Int32Array(this.exports.memory.buffer, ptr, ECONOMY_LEN);
    const base = team === 0 ? 0 : 6;
    return {
      alloy: v[base],
      flux: v[base + 1],
      resonance: v[base + 2],
      weaponLevel: v[base + 3],
      armorLevel: v[base + 4],
      overdriveLevel: v[base + 5],
      harvesters: v[12 + (team === 0 ? 0 : 1)],
      extractors: v[14 + (team === 0 ? 0 : 1)],
      supplyUsed: v[16 + (team === 0 ? 0 : 1)],
      supplyCap: v[18 + (team === 0 ? 0 : 1)],
    };
  }

  getOrderQueueView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_order_queue_count();
    const ptr = this.exports.sim_get_order_queue_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * ORDER_QUEUE_STRIDE), count };
  }

  getUnitsView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_units_count();
    const ptr = this.exports.sim_get_units_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * UNIT_STRIDE), count };
  }

  getProjectilesView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_projectiles_count();
    const ptr = this.exports.sim_get_projectiles_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * PROJ_STRIDE), count };
  }

  getEventsView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_events_count();
    const ptr = this.exports.sim_get_events_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * EVENT_STRIDE), count };
  }

  getObstaclesView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_obstacles_count();
    const ptr = this.exports.sim_get_obstacles_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * OBSTACLE_STRIDE), count };
  }

  getPropsView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_props_count();
    const ptr = this.exports.sim_get_props_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * PROP_STRIDE), count };
  }

  placeProp(defId: number, x: number, y: number, yaw: number): boolean {
    return this.exports.sim_place_prop(defId >>> 0, x, y, yaw) === 1;
  }

  removePropAt(x: number, y: number): boolean {
    return this.exports.sim_remove_prop_at(x, y) === 1;
  }

  getZonesView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_zones_count();
    const ptr = this.exports.sim_get_zones_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * ZONE_STRIDE), count };
  }

  getLinksView(): { data: Float32Array; count: number } {
    const count = this.exports.sim_get_links_count();
    const ptr = this.exports.sim_get_links_ptr();
    return { data: new Float32Array(this.exports.memory.buffer, ptr, count * LINK_STRIDE), count };
  }

  getStats(): SimStats {
    const ptr = this.exports.sim_get_stats_ptr();
    const v = new Uint32Array(this.exports.memory.buffer, ptr, 8);
    const lo = (v[5] >>> 0).toString(16).padStart(8, '0');
    const hi = (v[6] >>> 0).toString(16).padStart(8, '0');
    return {
      tick: v[0],
      p0Alive: v[1],
      p1Alive: v[2],
      p0Kills: v[3],
      p1Kills: v[4],
      hashHex: `0x${hi}${lo}`,
      scenarioState: v[7],
    };
  }

  private static readonly textEncoder = new TextEncoder();
  private static readonly textDecoder = new TextDecoder();

  private writeTextInput(text: string): number {
    const bytes = SimBridge.textEncoder.encode(text);
    const cap = this.exports.sim_get_text_buf_cap();
    const len = Math.min(bytes.length, cap);
    const ptr = this.exports.sim_get_text_buf_ptr();
    new Uint8Array(this.exports.memory.buffer, ptr, len).set(bytes.subarray(0, len));
    return len;
  }

  private readUtf8(ptr: number, len: number): string {
    if (len <= 0) return '';
    return SimBridge.textDecoder.decode(new Uint8Array(this.exports.memory.buffer, ptr, len));
  }

  getCatalogJson(): string {
    const len = this.exports.sim_get_catalog_json_len();
    return this.readUtf8(this.exports.sim_get_catalog_json_ptr(), len);
  }

  applyCatalogOverride(json: string): boolean {
    const len = this.writeTextInput(json);
    return this.exports.sim_apply_catalog_override(len) > 0;
  }

  getMapMeta(): { width: number; height: number; cellSize: number; originX: number; originY: number } {
    const ptr = this.exports.sim_get_map_meta_ptr();
    const v = new Float32Array(this.exports.memory.buffer, ptr, 5);
    return {
      width: Math.round(v[0]),
      height: Math.round(v[1]),
      cellSize: v[2],
      originX: v[3],
      originY: v[4],
    };
  }

  getMapCellsView(): Float32Array {
    const len = this.exports.sim_get_map_cells_len();
    const ptr = this.exports.sim_get_map_cells_ptr();
    return new Float32Array(this.exports.memory.buffer, ptr, len);
  }

  setMapCell(
    gx: number,
    gy: number,
    height: number,
    cliffLevel: number,
    walkable: number,
    buildable: number,
    terrainType: number,
  ): void {
    this.exports.sim_set_map_cell(gx, gy, height, cliffLevel, walkable, buildable, terrainType);
  }

  loadMapJson(json: string): boolean {
    const len = this.writeTextInput(json);
    return this.exports.sim_load_map_json(len) > 0;
  }

  exportMapJson(): string {
    const len = this.exports.sim_export_map_json_len();
    return this.readUtf8(this.exports.sim_export_map_json_ptr(), len);
  }

  loadTriggersJson(json: string): boolean {
    const len = this.writeTextInput(json);
    return this.exports.sim_load_triggers_json(len) > 0;
  }

  getBannerText(): string {
    const len = this.exports.sim_get_banner_len();
    if (len <= 0) return '';
    return this.readUtf8(this.exports.sim_get_banner_ptr(), len);
  }

  setFogEnabled(enabled: boolean): void {
    this.exports.sim_set_fog_enabled(enabled ? 1 : 0);
  }

  setViewerTeam(team: number): void {
    this.exports.sim_set_viewer_team(team);
  }

  getFogView(): Uint8Array {
    const len = this.exports.sim_get_fog_len();
    const ptr = this.exports.sim_get_fog_ptr();
    return new Uint8Array(this.exports.memory.buffer, ptr, len);
  }

  getReplayJson(): string {
    const len = this.exports.sim_get_replay_json_len();
    return this.readUtf8(this.exports.sim_get_replay_json_ptr(), len);
  }

  setAlliance(a: number, b: number, allied: boolean): void {
    this.exports.sim_set_alliance(a, b, allied ? 1 : 0);
  }
}
