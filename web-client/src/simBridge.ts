export const UNIT_STRIDE = 20;
export const PROJ_STRIDE = 10;
export const EVENT_STRIDE = 8;
export const OBSTACLE_STRIDE = 4;
export const ZONE_STRIDE = 6;
export const LINK_STRIDE = 7;

export const Faction = {
  Vanguard: 0,
  Axiom: 1,
  Xenovir: 2,
} as const;

export const UnitKind = {
  Ranger: 0,
  Aegis: 1,
  Valkyrie: 2,
  VectorDrone: 3,
  Tessera: 4,
  NaniteWeaver: 5,
  RazorMite: 6,
  NyxLasher: 7,
  VesperSlinger: 8,
  MawLeviathan: 9,
} as const;

export const ZoneKind = {
  BioBloom: 0,
  PhalanxAura: 1,
  RelayAura: 2,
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
} as const;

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
  sim_cmd_attack_move: (team: number, count: number, x: number, y: number) => void;
  sim_cmd_attack_target: (team: number, count: number, targetId: number) => void;
  sim_cmd_stop: (team: number, count: number) => void;
  sim_cmd_hold: (team: number, count: number) => void;
  sim_cmd_patrol: (team: number, count: number, x: number, y: number) => void;
  sim_cmd_ability: (team: number, count: number, x: number, y: number) => void;
  sim_get_units_ptr: () => number;
  sim_get_units_count: () => number;
  sim_get_projectiles_ptr: () => number;
  sim_get_projectiles_count: () => number;
  sim_get_events_ptr: () => number;
  sim_get_events_count: () => number;
  sim_get_obstacles_ptr: () => number;
  sim_get_obstacles_count: () => number;
  sim_get_zones_ptr: () => number;
  sim_get_zones_count: () => number;
  sim_get_links_ptr: () => number;
  sim_get_links_count: () => number;
  sim_get_stats_ptr: () => number;
}

export class SimBridge {
  private exports: WasmExports;

  private constructor(exports: WasmExports) {
    this.exports = exports;
  }

  static async load(url = '/sim_core.wasm'): Promise<SimBridge> {
    let instance: WebAssembly.Instance;
    const imports = {};
    try {
      const resp = await fetch(url);
      if (!resp.ok) {
        throw new Error(`Failed to fetch ${url}: ${resp.status} ${resp.statusText}`);
      }
      if ('instantiateStreaming' in WebAssembly && resp.headers.get('content-type')?.includes('wasm')) {
        const res = await WebAssembly.instantiateStreaming(resp, imports);
        instance = res.instance;
      } else {
        const bytes = await resp.arrayBuffer();
        const res = await WebAssembly.instantiate(bytes, imports);
        instance = res.instance;
      }
    } catch {
      const resp = await fetch(url);
      const bytes = await resp.arrayBuffer();
      const res = await WebAssembly.instantiate(bytes, imports);
      instance = res.instance;
    }

    const exports = instance.exports as unknown as WasmExports;
    if (!exports.memory || typeof exports.sim_step !== 'function') {
      throw new Error('WASM module missing expected sim_abi exports');
    }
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

  cmdMove(unitIds: readonly number[], x: number, y: number, team = 0): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_move(team, count, x, y);
  }

  cmdAttackMove(unitIds: readonly number[], x: number, y: number, team = 0): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_attack_move(team, count, x, y);
  }

  cmdAttackTarget(unitIds: readonly number[], targetId: number, team = 0): void {
    const count = this.writeSelectedIds(unitIds);
    if (count > 0) this.exports.sim_cmd_attack_target(team, count, targetId >>> 0);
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
}
