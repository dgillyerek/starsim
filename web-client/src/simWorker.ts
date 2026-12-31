/// <reference lib="webworker" />

import {
  EVENT_STRIDE,
  SimBridge,
} from './simBridge';

const TICK_SEC = 1 / 60;

let sim: SimBridge | null = null;
let paused = true;
let simSpeed = 1.0;
let fogEnabled = false;
let accumulator = 0;
let lastLoopMs = performance.now();
let loopTimer: number | null = null;
let lastSimMs = 0;
let lastFogTick = -1;
const pendingEvents: number[] = [];

function copyF32(src: Float32Array): Float32Array {
  return new Float32Array(src);
}

function copyU8(src: Uint8Array): Uint8Array {
  return new Uint8Array(src);
}

function postStatic(): void {
  if (!sim) return;
  const obs = sim.getObstaclesView();
  const props = sim.getPropsView();
  const mapCells = copyF32(sim.getMapCellsView());
  const obsCopy = copyF32(obs.data);
  const propsCopy = copyF32(props.data);
  self.postMessage(
    {
      type: 'static',
      arenaBounds: sim.getArenaBounds(),
      mapMeta: sim.getMapMeta(),
      mapCells,
      obstacles: obsCopy,
      obstaclesCount: obs.count,
      props: propsCopy,
      propsCount: props.count,
      catalogJson: sim.getCatalogJson(),
    },
    [mapCells.buffer, obsCopy.buffer, propsCopy.buffer],
  );
}

function postSnapshot(forceFog = false): void {
  if (!sim) return;
  const units = sim.getUnitsView();
  const projs = sim.getProjectilesView();
  const zones = sim.getZonesView();
  const links = sim.getLinksView();
  const resources = sim.getResourcesView();
  const buildings = sim.getBuildingsView();
  const orders = sim.getOrderQueueView();
  const stats = sim.getStats();

  const uBuf = copyF32(units.data);
  const pBuf = copyF32(projs.data);
  const zBuf = copyF32(zones.data);
  const lBuf = copyF32(links.data);
  const rBuf = copyF32(resources.data);
  const bBuf = copyF32(buildings.data);
  const oBuf = copyF32(orders.data);
  const eBuf = new Float32Array(pendingEvents);
  pendingEvents.length = 0;

  const transfer: Transferable[] = [
    uBuf.buffer,
    pBuf.buffer,
    zBuf.buffer,
    lBuf.buffer,
    rBuf.buffer,
    bBuf.buffer,
    oBuf.buffer,
    eBuf.buffer,
  ];

  let fogBuf: Uint8Array | null = null;
  if (forceFog || (fogEnabled && stats.tick !== lastFogTick && (stats.tick % 6 === 1 || stats.tick <= 1))) {
    fogBuf = copyU8(sim.getFogView());
    transfer.push(fogBuf.buffer);
    lastFogTick = stats.tick;
  }

  self.postMessage(
    {
      type: 'snapshot',
      units: uBuf,
      unitsCount: units.count,
      projs: pBuf,
      projsCount: projs.count,
      zones: zBuf,
      zonesCount: zones.count,
      links: lBuf,
      linksCount: links.count,
      resources: rBuf,
      resourcesCount: resources.count,
      buildings: bBuf,
      buildingsCount: buildings.count,
      orders: oBuf,
      ordersCount: orders.count,
      events: eBuf,
      eventsCount: Math.floor(eBuf.length / EVENT_STRIDE),
      eco0: sim.getEconomy(0),
      eco1: sim.getEconomy(1),
      stats,
      fog: fogBuf,
      banner: sim.getBannerText(),
      simMs: lastSimMs,
      timestamp: performance.now(),
    },
    transfer,
  );
}

function appendCurrentEvents(): void {
  if (!sim) return;
  const ev = sim.getEventsView();
  if (ev.count <= 0) return;
  for (let i = 0; i < ev.data.length; i++) {
    pendingEvents.push(ev.data[i]);
  }
}

function startLoop(): void {
  if (loopTimer !== null) return;
  lastLoopMs = performance.now();
  loopTimer = self.setInterval(() => {
    const now = performance.now();
    const dt = Math.min((now - lastLoopMs) / 1000, 0.1);
    lastLoopMs = now;
    if (!sim || paused) return;

    accumulator = Math.min(accumulator + dt * simSpeed, TICK_SEC * 4);
    let steps = 0;
    const t0 = performance.now();
    while (accumulator >= TICK_SEC && steps < 4) {
      sim.step();
      appendCurrentEvents();
      accumulator -= TICK_SEC;
      steps++;
    }
    if (steps > 0) {
      lastSimMs = performance.now() - t0;
      postSnapshot();
    }
  }, 16);
}

self.onmessage = async (ev: MessageEvent) => {
  const msg = ev.data as Record<string, any>;
  if (!msg || !msg.type) return;

  if (msg.type === 'init') {
    try {
      sim = await SimBridge.load(msg.url || '/sim_core.wasm', (loaded, total) => {
        self.postMessage({ type: 'progress', loaded, total });
      });
      postStatic();
      postSnapshot(true);
      startLoop();
      self.postMessage({ type: 'ready' });
    } catch (err) {
      self.postMessage({ type: 'error', message: String(err) });
    }
    return;
  }

  if (!sim) return;

  switch (msg.type) {
    case 'initMatchup':
      accumulator = 0;
      pendingEvents.length = 0;
      lastFogTick = -1;
      sim.initMatchup(msg.playerFaction, msg.enemyFaction, msg.seed ?? 1337);
      postStatic();
      postSnapshot(true);
      if (msg.reqId !== undefined) self.postMessage({ type: 'rpc', reqId: msg.reqId, result: true });
      break;
    case 'setPaused':
      paused = Boolean(msg.paused);
      lastLoopMs = performance.now();
      break;
    case 'setSimSpeed':
      simSpeed = Number(msg.simSpeed) || 1.0;
      break;
    case 'setTuning':
      sim.setTuning(msg.paramId, msg.value);
      break;
    case 'cmdMove':
      sim.cmdMove(msg.unitIds, msg.x, msg.y, msg.team ?? 0, Boolean(msg.queued));
      postSnapshot();
      break;
    case 'cmdAttackMove':
      sim.cmdAttackMove(msg.unitIds, msg.x, msg.y, msg.team ?? 0, Boolean(msg.queued));
      postSnapshot();
      break;
    case 'cmdAttackTarget':
      sim.cmdAttackTarget(msg.unitIds, msg.targetId, msg.team ?? 0, Boolean(msg.queued));
      postSnapshot();
      break;
    case 'cmdStop':
      sim.cmdStop(msg.unitIds, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdHold':
      sim.cmdHold(msg.unitIds, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdPatrol':
      sim.cmdPatrol(msg.unitIds, msg.x, msg.y, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdAbility':
      sim.cmdAbility(msg.unitIds, msg.x, msg.y, msg.team ?? 0);
      appendCurrentEvents();
      postSnapshot();
      break;
    case 'cmdGather':
      sim.cmdGather(msg.unitIds, msg.nodeId, msg.team ?? 0, Boolean(msg.queued));
      postSnapshot();
      break;
    case 'cmdAttackBuilding':
      sim.cmdAttackBuilding(msg.unitIds, msg.buildingId, msg.team ?? 0, Boolean(msg.queued));
      postSnapshot();
      break;
    case 'cmdTrain':
      sim.cmdTrain(msg.unitKind, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdTrainAt':
      sim.cmdTrainAt(msg.unitKind, msg.buildingId, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdCancelTrain':
      sim.cmdCancelTrain(msg.buildingId, msg.slot, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdBuild':
      sim.cmdBuild(msg.buildingKind, msg.x, msg.y, msg.team ?? 0, msg.workerIds ?? []);
      appendCurrentEvents();
      postSnapshot();
      break;
    case 'cmdCancelBuild':
      sim.cmdCancelBuild(msg.buildingId, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdResumeBuild':
      sim.cmdResumeBuild(msg.unitIds, msg.buildingId, msg.team ?? 0, Boolean(msg.queued));
      postSnapshot();
      break;
    case 'cmdSetRally':
      sim.cmdSetRally(msg.buildingId, msg.x, msg.y, msg.nodeId ?? 0, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdUpgrade':
      sim.cmdUpgrade(msg.upgradeId, msg.team ?? 0);
      postSnapshot();
      break;
    case 'cmdLaunchEnemyAttack':
      sim.cmdLaunchEnemyAttack();
      postSnapshot();
      break;
    case 'setFogEnabled':
      fogEnabled = Boolean(msg.enabled);
      sim.setFogEnabled(fogEnabled);
      lastFogTick = -1;
      postSnapshot(true);
      break;
    case 'setViewerTeam':
      sim.setViewerTeam(msg.team);
      lastFogTick = -1;
      postSnapshot(true);
      break;
    case 'setAlliance':
      sim.setAlliance(msg.a, msg.b, Boolean(msg.allied));
      break;
    case 'placeProp':
      sim.placeProp(msg.defId, msg.x, msg.y, msg.yaw);
      postStatic();
      postSnapshot();
      break;
    case 'removePropAt':
      sim.removePropAt(msg.x, msg.y);
      postStatic();
      postSnapshot();
      break;
    case 'setMapCell':
      sim.setMapCell(msg.gx, msg.gy, msg.height, msg.cliffLevel, msg.walkable, msg.buildable, msg.terrainType);
      postStatic();
      break;
    case 'loadMapJson':
      sim.loadMapJson(msg.json);
      postStatic();
      postSnapshot(true);
      break;
    case 'applyCatalogOverride':
      sim.applyCatalogOverride(msg.json);
      postStatic();
      postSnapshot();
      break;
    case 'loadTriggersJson':
      sim.loadTriggersJson(msg.json);
      break;
    case 'rpc_exportMapJson':
      self.postMessage({ type: 'rpc', reqId: msg.reqId, result: sim.exportMapJson() });
      break;
    case 'rpc_getReplayJson':
      self.postMessage({ type: 'rpc', reqId: msg.reqId, result: sim.getReplayJson() });
      break;
  }
};
