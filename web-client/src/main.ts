import './style.css';
import { SoundEngine } from './audio';
import { MapModEditor } from './editor';
import { HudController } from './hud';
import { RtsInput } from './input';
import { TacticalMinimap } from './minimap';
import { RtsRenderer } from './renderer';
import { EVENT_STRIDE, Faction, SimBridge, SimEventKind } from './simBridge';

const TICK_SEC = 1 / 60;

async function bootstrap(): Promise<void> {
  const canvas = document.getElementById('viewport') as HTMLCanvasElement;
  const hpLayer = document.getElementById('hp-layer') as HTMLDivElement;
  const selBox = document.getElementById('selection-box') as HTMLDivElement;
  const hudRoot = document.getElementById('hud') as HTMLDivElement;

  const sim = await SimBridge.load('/sim_core.wasm');
  const renderer = new RtsRenderer(canvas, hpLayer);
  await renderer.loadAssets();
  const audio = new SoundEngine();

  let playerFaction: number = Faction.Vanguard;
  let enemyFaction: number = Faction.Xenovir;
  let paused = false;
  let simSpeed = 1.0;
  let alwaysShowHp = false;
  let accumulator = 0;
  let lastSimMs = 0;
  let fpsCounter = 0;
  let fpsDisplay = 60;
  let fpsTimer = performance.now();

  const bounds = sim.getArenaBounds();
  renderer.setArenaBounds(bounds);
  renderer.updateProceduralGrid(sim.getMapMeta(), sim.getMapCellsView());

  let fogEnabled = false;
  let lastBanner = '';
  let showToast: (msg: string) => void = () => {};

  const loadMatchup = (pf: number, ef: number) => {
    playerFaction = pf;
    enemyFaction = ef;
    sim.initMatchup(pf, ef, 1337);
    const obs = sim.getObstaclesView();
    renderer.setObstacles(obs.data, obs.count);
    renderer.clearTransientState();
    input.selectedIds.clear();
    input.selectedBuildingId = null;
    input.cancelPlacement();
    renderer.centerCamera(-46, 0);
    accumulator = 0;

    const units = sim.getUnitsView();
    const projs = sim.getProjectilesView();
    const zones = sim.getZonesView();
    const links = sim.getLinksView();
    const resources = sim.getResourcesView();
    const buildings = sim.getBuildingsView();
    const orders = sim.getOrderQueueView();

    renderer.updateFogOverlay(fogEnabled, sim.getMapMeta(), sim.getFogView());
    const banner = sim.getBannerText();
    if (banner && banner !== lastBanner) {
      lastBanner = banner;
      showToast(banner);
    }
    renderer.renderFrame(
      units.data,
      units.count,
      projs.data,
      projs.count,
      zones.data,
      zones.count,
      links.data,
      links.count,
      resources.data,
      resources.count,
      buildings.data,
      buildings.count,
      input.selectedIds,
      1,
      0,
      0,
      input.selectedBuildingId,
      orders.data,
      orders.count,
    );
  };

  const togglePause = () => {
    paused = !paused;
    hud.setPaused(paused);
  };

  const toggleHp = () => {
    alwaysShowHp = !alwaysShowHp;
    renderer.setAlwaysShowHp(alwaysShowHp);
    hud.setAlwaysHp(alwaysShowHp);
  };

  const input = new RtsInput(
    canvas,
    selBox,
    sim,
    renderer,
    audio,
    () => loadMatchup(playerFaction, enemyFaction),
    togglePause,
    toggleHp,
    (unitKind) => {
      const bid = input.selectedBuildingId;
      const ok = bid !== null ? sim.cmdTrainAt(unitKind, bid, 0) : sim.cmdTrain(unitKind, 0);
      if (ok) audio.playCommand('move');
    },
  );

  const hud = new HudController(hudRoot, {
    onMatchupChange: (pf, ef) => loadMatchup(pf, ef),
    onRestart: () => loadMatchup(playerFaction, enemyFaction),
    onTogglePause: togglePause,
    onSpeedChange: (spd) => {
      simSpeed = spd;
    },
    onToggleMute: () => {
      audio.setMuted(!audio.isMuted());
      hud.setMuted(audio.isMuted());
    },
    onToggleHp: toggleHp,
    onToggleShowcaseCam: () => input.toggleShowcaseOnSelection(),
    onToggleEdgePan: (en) => {
      input.edgePanEnabled = en;
    },
    onTuningChange: (paramId, val) => {
      sim.setTuning(paramId, val);
    },
    onSelectAll: () => input.selectAllPlayerUnits(),
    onSelectHarvesters: () => input.selectHarvesters(true),
    onFocusHq: () => input.centerCameraOnHq(),
    onTriggerAbility: () => input.triggerSelectedAbility(),
    onCommandMode: (mode) => input.enterCommandMode(mode),
    onStopCommand: () => input.issueStop(),
    onHoldCommand: () => input.issueHold(),
    onTrainUnit: (unitKind) => {
      const bid = input.selectedBuildingId;
      const ok = bid !== null ? sim.cmdTrainAt(unitKind, bid, 0) : sim.cmdTrain(unitKind, 0);
      if (ok) audio.playCommand('move');
      else if (sim.getEconomy(0).supplyUsed >= sim.getEconomy(0).supplyCap) audio.playCommand('attack');
    },
    onBuyUpgrade: (upgradeId) => {
      if (sim.cmdUpgrade(upgradeId, 0)) audio.playCommand('ability');
    },
    onSelectBuilding: (buildingId) => input.selectBuilding(buildingId),
    onBeginBuild: (buildingKind) => input.beginPlacement(buildingKind),
    onCancelQueueSlot: (buildingId, slot) => {
      if (sim.cmdCancelTrain(buildingId, slot, 0)) audio.playCommand('move');
    },
    onCancelBuild: (buildingId) => {
      if (sim.cmdCancelBuild(buildingId, 0)) audio.playCommand('move');
    },
  });

  const minimap = new TacticalMinimap(hud.minimapCanvas, {
    onCameraPan: (wx, wy) => renderer.centerCamera(wx, wy),
    onMoveCommand: (wx, wy) => input.issueMoveToWorld(wx, wy),
    onAttackMoveCommand: (wx, wy) => input.issueAttackMoveToWorld(wx, wy),
    onPatrolCommand: (wx, wy) => input.issuePatrolToWorld(wx, wy),
    getCursorMode: () => input.cursorMode,
    clearCursorMode: () => input.enterCommandMode('normal'),
  });
  minimap.setBounds(bounds);

  // Mount after HudController so buildDom()'s innerHTML assignment doesn't wipe them.
  const toastEl = document.createElement('div');
  toastEl.className = 'sim-toast';
  hudRoot.appendChild(toastEl);
  let toastTimer: number | undefined;
  showToast = (msg: string) => {
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    if (toastTimer !== undefined) window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toastEl.classList.remove('show'), 2600);
  };

  const editor = new MapModEditor(hudRoot, sim, {
    onMapEdited: () => renderer.updateProceduralGrid(sim.getMapMeta(), sim.getMapCellsView()),
    onToggleProceduralGrid: (show) => renderer.setProceduralGridVisible(show),
    onTestPlay: () => {
      paused = false;
      hud.setPaused(false);
    },
    onToast: showToast,
  });

  const quickbar = document.createElement('div');
  quickbar.className = 'mod-quickbar';
  quickbar.innerHTML = `
    <button id="qb-editor" class="hud-btn accent">Editor [M]</button>
    <button id="qb-fog" class="hud-btn">Fog: Off</button>
  `;
  hudRoot.appendChild(quickbar);
  const fogBtn = quickbar.querySelector('#qb-fog') as HTMLButtonElement;
  quickbar.querySelector('#qb-editor')!.addEventListener('click', () => editor.toggle());
  fogBtn.addEventListener('click', () => {
    fogEnabled = !fogEnabled;
    sim.setFogEnabled(fogEnabled);
    fogBtn.textContent = fogEnabled ? 'Fog: On' : 'Fog: Off';
    fogBtn.classList.toggle('active', fogEnabled);
    showToast(fogEnabled ? 'Fog of War enabled' : 'Fog of War disabled');
  });

  window.addEventListener('keydown', (e) => {
    const tag = (e.target as HTMLElement | null)?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    if (e.key === 'm' || e.key === 'M') {
      editor.toggle();
    }
  });

  let paintingTerrain = false;
  const tryPaintAtEvent = (e: PointerEvent) => {
    if (!editor.isOpen() || !e.shiftKey) return;
    const hit = renderer.screenToGround(e.clientX, e.clientY);
    if (hit) editor.paintWorld(hit.x, hit.y);
  };
  canvas.addEventListener('pointerdown', (e) => {
    if (editor.isOpen() && e.shiftKey && e.button === 0) {
      paintingTerrain = true;
      tryPaintAtEvent(e);
      e.stopPropagation();
    }
  });
  canvas.addEventListener('pointermove', (e) => {
    if (paintingTerrain) {
      tryPaintAtEvent(e);
    }
  });
  window.addEventListener('pointerup', () => {
    paintingTerrain = false;
  });

  window.addEventListener('resize', () => {
    renderer.resize(window.innerWidth, window.innerHeight);
  });

  loadMatchup(playerFaction, enemyFaction);

  let prevTime = performance.now();
  const loop = (now: number) => {
    requestAnimationFrame(loop);
    const frameDt = Math.min((now - prevTime) / 1000, 0.1);
    prevTime = now;

    input.updateCameraPan(frameDt);

    if (!paused) {
      accumulator += frameDt * simSpeed;
      let steps = 0;
      const t0 = performance.now();
      while (accumulator >= TICK_SEC && steps < 4) {
        sim.step();
        const ev = sim.getEventsView();
        renderer.ingestSimEvents(ev.data, ev.count, (x, y) => sim.getTerrainHeight(x, y));
        for (let i = 0; i < ev.count; i++) {
          const off = i * EVENT_STRIDE;
          const evKind = Math.round(ev.data[off]);
          audio.playSimEvent(evKind, ev.data[off + 6]);
          if (
            evKind === SimEventKind.SplashExplosion ||
            evKind === SimEventKind.EmpPulse ||
            evKind === SimEventKind.BioNova
          ) {
            minimap.addPing(ev.data[off + 2], ev.data[off + 3], '#ffae38');
          }
        }
        accumulator -= TICK_SEC;
        steps++;
      }
      if (steps > 0) {
        lastSimMs = performance.now() - t0;
      }
    }

    const alpha = paused ? 1.0 : Math.min(1.0, accumulator / TICK_SEC);
    const units = sim.getUnitsView();
    const projs = sim.getProjectilesView();
    const zones = sim.getZonesView();
    const links = sim.getLinksView();
    const resources = sim.getResourcesView();
    const buildings = sim.getBuildingsView();
    const orders = sim.getOrderQueueView();

    renderer.updateFogOverlay(fogEnabled, sim.getMapMeta(), sim.getFogView());
    const banner = sim.getBannerText();
    if (banner && banner !== lastBanner) {
      lastBanner = banner;
      showToast(banner);
    }

    renderer.renderFrame(
      units.data,
      units.count,
      projs.data,
      projs.count,
      zones.data,
      zones.count,
      links.data,
      links.count,
      resources.data,
      resources.count,
      buildings.data,
      buildings.count,
      input.selectedIds,
      alpha,
      frameDt,
      now / 1000,
      input.selectedBuildingId,
      orders.data,
      orders.count,
    );
    input.pruneDeadSelections();

    minimap.render(
      renderer.lastRenderedUnits,
      renderer.lastObstacles,
      renderer.lastZones,
      renderer.lastResources,
      renderer.lastBuildings,
      input.selectedIds,
      renderer.getViewportGroundBounds(),
      frameDt,
      input.selectedBuildingId,
    );

    fpsCounter++;
    if (now - fpsTimer >= 250) {
      fpsDisplay = Math.round((fpsCounter * 1000) / (now - fpsTimer));
      fpsCounter = 0;
      fpsTimer = now;
      hud.update(
        sim.getStats(),
        sim.getEconomy(0),
        renderer.lastBuildings,
        fpsDisplay,
        lastSimMs,
        input.getApm(),
        input.selectedIds,
        renderer.lastRenderedUnits,
        input.cursorMode,
        input.selectedBuildingId,
      );
    }
  };

  requestAnimationFrame(loop);
}

bootstrap().catch((err) => {
  const hud = document.getElementById('hud');
  if (hud) {
    hud.innerHTML = `<div style="padding:24px;color:#ff6b78;font-family:monospace">Failed to initialize StarSim: ${String(err)}</div>`;
  }
  console.error(err);
});
