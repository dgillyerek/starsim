import {
  EVENT_STRIDE,
  type ArenaBounds,
  type SimStats,
  type TeamEconomy,
  type WasmLoadProgress,
} from './simBridge';

const EMPTY_F32 = new Float32Array(0);
const EMPTY_U8 = new Uint8Array(0);
const EMPTY_ECO: TeamEconomy = {
  alloy: 0,
  flux: 0,
  resonance: 0,
  weaponLevel: 0,
  armorLevel: 0,
  overdriveLevel: 0,
  harvesters: 0,
  extractors: 0,
  supplyUsed: 0,
  supplyCap: 0,
};
const EMPTY_STATS: SimStats = {
  tick: 0,
  p0Alive: 0,
  p1Alive: 0,
  p0Kills: 0,
  p1Kills: 0,
  hashHex: '0x0000000000000000',
  scenarioState: 0,
};

/**
 * Off-main-thread SimBridge running `sim_core.wasm` inside a dedicated Web Worker.
 * Exposes the same synchronous snapshot getters as `SimBridge` so rendering stays
 * locked at 60–144 FPS even during heavy simulation ticks.
 */
export class SimWorkerBridge {
  private readonly worker: Worker;
  private reqCounter = 1;
  private readonly pendingRpc = new Map<number, (result: any) => void>();

  private arenaBounds: ArenaBounds = {
    halfW: 60,
    halfH: 42,
    basinEdgeX: 20,
    plateauEdgeX: 32,
    rampYMin: 14,
    rampYMax: 24,
  };
  private mapMeta = { width: 60, height: 42, cellSize: 2, originX: -60, originY: -42 };
  private mapCells: Float32Array = EMPTY_F32;
  private obstacles: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private props: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private propsVersion = 0;
  private catalogJson = '{}';

  private units: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private projs: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private zones: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private links: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private resources: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private buildings: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private orders: { data: Float32Array; count: number } = { data: EMPTY_F32, count: 0 };
  private eco0: TeamEconomy = EMPTY_ECO;
  private eco1: TeamEconomy = EMPTY_ECO;
  private stats: SimStats = EMPTY_STATS;
  private fog: Uint8Array = EMPTY_U8;
  private fogVersion = 0;
  private banner = '';
  private simMs = 0;
  private lastSnapshotTime = performance.now();
  private queuedEvents: Float32Array[] = [];

  private constructor(worker: Worker) {
    this.worker = worker;
    this.worker.addEventListener('message', (ev: MessageEvent) => this.handleMessage(ev.data));
  }

  static load(url = '/sim_core.wasm', onProgress?: WasmLoadProgress): Promise<SimWorkerBridge> {
    return new Promise((resolve, reject) => {
      const worker = new Worker(new URL('./simWorker.ts', import.meta.url), { type: 'module' });
      const bridge = new SimWorkerBridge(worker);
      const onInit = (ev: MessageEvent) => {
        const msg = ev.data as Record<string, any>;
        if (!msg) return;
        if (msg.type === 'progress') {
          onProgress?.(msg.loaded, msg.total);
        } else if (msg.type === 'ready') {
          worker.removeEventListener('message', onInit);
          resolve(bridge);
        } else if (msg.type === 'error') {
          worker.removeEventListener('message', onInit);
          reject(new Error(msg.message || 'Failed to initialize sim worker'));
        }
      };
      worker.addEventListener('message', onInit);
      worker.addEventListener('error', (err) => reject(err));
      worker.postMessage({ type: 'init', url });
    });
  }

  private handleMessage(msg: Record<string, any>): void {
    if (!msg || !msg.type) return;
    if (msg.type === 'static') {
      this.arenaBounds = msg.arenaBounds;
      this.mapMeta = msg.mapMeta;
      this.mapCells = msg.mapCells;
      this.obstacles = { data: msg.obstacles, count: msg.obstaclesCount };
      this.props = { data: msg.props, count: msg.propsCount };
      this.propsVersion++;
      this.catalogJson = msg.catalogJson;
      return;
    }
    if (msg.type === 'snapshot') {
      this.units = { data: msg.units, count: msg.unitsCount };
      this.projs = { data: msg.projs, count: msg.projsCount };
      this.zones = { data: msg.zones, count: msg.zonesCount };
      this.links = { data: msg.links, count: msg.linksCount };
      this.resources = { data: msg.resources, count: msg.resourcesCount };
      this.buildings = { data: msg.buildings, count: msg.buildingsCount };
      this.orders = { data: msg.orders, count: msg.ordersCount };
      this.eco0 = msg.eco0;
      this.eco1 = msg.eco1;
      this.stats = msg.stats;
      if (msg.fog) {
        this.fog = msg.fog;
        this.fogVersion++;
      }
      this.banner = msg.banner || '';
      this.simMs = msg.simMs || 0;
      this.lastSnapshotTime = performance.now();
      if (msg.eventsCount > 0 && msg.events instanceof Float32Array) {
        this.queuedEvents.push(msg.events);
      }
      return;
    }
    if (msg.type === 'rpc') {
      const cb = this.pendingRpc.get(msg.reqId);
      if (cb) {
        this.pendingRpc.delete(msg.reqId);
        cb(msg.result);
      }
    }
  }

  private rpc<T>(type: string, extra?: Record<string, any>): Promise<T> {
    const reqId = this.reqCounter++;
    return new Promise((resolve) => {
      this.pendingRpc.set(reqId, resolve);
      this.worker.postMessage({ type, reqId, ...extra });
    });
  }

  // Worker scheduling controls
  setPaused(paused: boolean): void {
    this.worker.postMessage({ type: 'setPaused', paused });
  }

  setSimSpeed(simSpeed: number): void {
    this.worker.postMessage({ type: 'setSimSpeed', simSpeed });
  }

  getLastSimMs(): number {
    return this.simMs;
  }

  getLastSnapshotTime(): number {
    return this.lastSnapshotTime;
  }

  getPropsVersion(): number {
    return this.propsVersion;
  }

  getFogVersion(): number {
    return this.fogVersion;
  }

  drainEvents(): Array<{ data: Float32Array; count: number }> {
    if (this.queuedEvents.length === 0) return [];
    const out = this.queuedEvents.map((data) => ({
      data,
      count: Math.floor(data.length / EVENT_STRIDE),
    }));
    this.queuedEvents.length = 0;
    return out;
  }

  // Compatible SimBridge API
  initMatchup(playerFaction: number, enemyFaction: number, seed = 1337): void {
    this.queuedEvents.length = 0;
    this.worker.postMessage({ type: 'initMatchup', playerFaction, enemyFaction, seed });
  }

  initMatchupAsync(playerFaction: number, enemyFaction: number, seed = 1337): Promise<boolean> {
    this.queuedEvents.length = 0;
    return this.rpc<boolean>('initMatchup', { playerFaction, enemyFaction, seed });
  }

  step(): void {
    // Worker drives simulation ticks asynchronously.
  }

  getTerrainHeight(x: number, y: number): number {
    const m = this.mapMeta;
    const cells = this.mapCells;
    if (cells.length < m.width * m.height * 5 || m.width <= 0 || m.height <= 0) return 0;
    const gx = (x - m.originX) / m.cellSize - 0.5;
    const gy = (y - m.originY) / m.cellSize - 0.5;
    const x0 = Math.max(0, Math.min(m.width - 1, Math.floor(gx)));
    const y0 = Math.max(0, Math.min(m.height - 1, Math.floor(gy)));
    const x1 = Math.min(m.width - 1, x0 + 1);
    const y1 = Math.min(m.height - 1, y0 + 1);
    const fx = Math.max(0, Math.min(1, gx - x0));
    const fy = Math.max(0, Math.min(1, gy - y0));
    const h00 = cells[(y0 * m.width + x0) * 5];
    const h10 = cells[(y0 * m.width + x1) * 5];
    const h01 = cells[(y1 * m.width + x0) * 5];
    const h11 = cells[(y1 * m.width + x1) * 5];
    const ix0 = h00 + (h10 - h00) * fx;
    const ix1 = h01 + (h11 - h01) * fx;
    return ix0 + (ix1 - ix0) * fy;
  }

  setTuning(paramId: number, value: number): void {
    this.worker.postMessage({ type: 'setTuning', paramId, value });
  }

  cmdMove(unitIds: readonly number[], x: number, y: number, team = 0, queued = false): void {
    this.worker.postMessage({ type: 'cmdMove', unitIds: Array.from(unitIds), x, y, team, queued });
  }

  cmdAttackMove(unitIds: readonly number[], x: number, y: number, team = 0, queued = false): void {
    this.worker.postMessage({ type: 'cmdAttackMove', unitIds: Array.from(unitIds), x, y, team, queued });
  }

  cmdAttackTarget(unitIds: readonly number[], targetId: number, team = 0, queued = false): void {
    this.worker.postMessage({ type: 'cmdAttackTarget', unitIds: Array.from(unitIds), targetId, team, queued });
  }

  cmdStop(unitIds: readonly number[], team = 0): void {
    this.worker.postMessage({ type: 'cmdStop', unitIds: Array.from(unitIds), team });
  }

  cmdHold(unitIds: readonly number[], team = 0): void {
    this.worker.postMessage({ type: 'cmdHold', unitIds: Array.from(unitIds), team });
  }

  cmdPatrol(unitIds: readonly number[], x: number, y: number, team = 0): void {
    this.worker.postMessage({ type: 'cmdPatrol', unitIds: Array.from(unitIds), x, y, team });
  }

  cmdAbility(unitIds: readonly number[], x: number, y: number, team = 0): void {
    this.worker.postMessage({ type: 'cmdAbility', unitIds: Array.from(unitIds), x, y, team });
  }

  cmdGather(unitIds: readonly number[], nodeId: number, team = 0, queued = false): void {
    this.worker.postMessage({ type: 'cmdGather', unitIds: Array.from(unitIds), nodeId, team, queued });
  }

  cmdAttackBuilding(unitIds: readonly number[], buildingId: number, team = 0, queued = false): void {
    this.worker.postMessage({ type: 'cmdAttackBuilding', unitIds: Array.from(unitIds), buildingId, team, queued });
  }

  cmdTrain(unitKind: number, team = 0): boolean {
    this.worker.postMessage({ type: 'cmdTrain', unitKind, team });
    return true;
  }

  cmdTrainAt(unitKind: number, buildingId: number, team = 0): boolean {
    this.worker.postMessage({ type: 'cmdTrainAt', unitKind, buildingId, team });
    return true;
  }

  cmdCancelTrain(buildingId: number, slot: number, team = 0): boolean {
    this.worker.postMessage({ type: 'cmdCancelTrain', buildingId, slot, team });
    return true;
  }

  cmdBuild(buildingKind: number, x: number, y: number, team = 0, workerIds: readonly number[] = []): boolean {
    this.worker.postMessage({ type: 'cmdBuild', buildingKind, x, y, team, workerIds: Array.from(workerIds) });
    return true;
  }

  cmdCancelBuild(buildingId: number, team = 0): boolean {
    this.worker.postMessage({ type: 'cmdCancelBuild', buildingId, team });
    return true;
  }

  cmdResumeBuild(unitIds: readonly number[], buildingId: number, team = 0, queued = false): boolean {
    if (unitIds.length === 0) return false;
    this.worker.postMessage({ type: 'cmdResumeBuild', unitIds: Array.from(unitIds), buildingId, team, queued });
    return true;
  }

  cmdSetRally(buildingId: number, x: number, y: number, nodeId = 0, team = 0): boolean {
    this.worker.postMessage({ type: 'cmdSetRally', buildingId, x, y, nodeId, team });
    return true;
  }

  cmdUpgrade(upgradeId: number, team = 0): boolean {
    this.worker.postMessage({ type: 'cmdUpgrade', upgradeId, team });
    return true;
  }

  cmdLaunchEnemyAttack(): number {
    this.worker.postMessage({ type: 'cmdLaunchEnemyAttack' });
    return 1;
  }

  getArenaBounds(): ArenaBounds { return this.arenaBounds; }
  getResourcesView(): { data: Float32Array; count: number } { return this.resources; }
  getBuildingsView(): { data: Float32Array; count: number } { return this.buildings; }
  getEconomy(team = 0): TeamEconomy { return team === 0 ? this.eco0 : this.eco1; }
  getOrderQueueView(): { data: Float32Array; count: number } { return this.orders; }
  getUnitsView(): { data: Float32Array; count: number } { return this.units; }
  getProjectilesView(): { data: Float32Array; count: number } { return this.projs; }
  getEventsView(): { data: Float32Array; count: number } { return { data: EMPTY_F32, count: 0 }; }
  getObstaclesView(): { data: Float32Array; count: number } { return this.obstacles; }
  getPropsView(): { data: Float32Array; count: number } { return this.props; }
  getZonesView(): { data: Float32Array; count: number } { return this.zones; }
  getLinksView(): { data: Float32Array; count: number } { return this.links; }
  getStats(): SimStats { return this.stats; }
  getCatalogJson(): string { return this.catalogJson; }
  getMapMeta() { return this.mapMeta; }
  getMapCellsView(): Float32Array { return this.mapCells; }
  getBannerText(): string { return this.banner; }
  getFogView(): Uint8Array { return this.fog; }

  placeProp(defId: number, x: number, y: number, yaw: number): boolean {
    this.worker.postMessage({ type: 'placeProp', defId, x, y, yaw });
    return true;
  }

  removePropAt(x: number, y: number): boolean {
    this.worker.postMessage({ type: 'removePropAt', x, y });
    return true;
  }

  setMapCell(gx: number, gy: number, height: number, cliffLevel: number, walkable: number, buildable: number, terrainType: number): void {
    const idx = (gy * this.mapMeta.width + gx) * 5;
    if (idx >= 0 && idx + 4 < this.mapCells.length) {
      this.mapCells[idx] = height;
      this.mapCells[idx + 1] = cliffLevel;
      this.mapCells[idx + 2] = walkable;
      this.mapCells[idx + 3] = buildable;
      this.mapCells[idx + 4] = terrainType;
    }
    this.worker.postMessage({ type: 'setMapCell', gx, gy, height, cliffLevel, walkable, buildable, terrainType });
  }

  loadMapJson(json: string): boolean {
    this.worker.postMessage({ type: 'loadMapJson', json });
    return true;
  }

  exportMapJson(): string { return ''; }
  exportMapJsonAsync(): Promise<string> { return this.rpc<string>('rpc_exportMapJson'); }

  applyCatalogOverride(json: string): boolean {
    this.worker.postMessage({ type: 'applyCatalogOverride', json });
    return true;
  }

  loadTriggersJson(json: string): boolean {
    this.worker.postMessage({ type: 'loadTriggersJson', json });
    return true;
  }

  setFogEnabled(enabled: boolean): void {
    this.worker.postMessage({ type: 'setFogEnabled', enabled });
  }

  setViewerTeam(team: number): void {
    this.worker.postMessage({ type: 'setViewerTeam', team });
  }

  getReplayJson(): string { return ''; }
  getReplayJsonAsync(): Promise<string> { return this.rpc<string>('rpc_getReplayJson'); }

  setAlliance(a: number, b: number, allied: boolean): void {
    this.worker.postMessage({ type: 'setAlliance', a, b, allied });
  }
}
