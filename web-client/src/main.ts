import './style.css';
import './ui/hudChrome.css';
import './ui/mainMenu.css';
import './ui/conceptScreens.css';
import { SoundEngine } from './audio';
import { MapModEditor } from './editor';
import { HudController } from './hud';
import { RtsInput } from './input';
import { LoadingScreen } from './loadingScreen';
import { TacticalMinimap } from './minimap';
import { RtsRenderer } from './renderer/RtsRenderer';
import type { AssetLoadTick } from './renderer/types';
import { EVENT_STRIDE, Faction, SimEventKind, type SimBridge } from './simBridge';
import { SimWorkerBridge } from './simWorkerBridge';
import { MainMenu } from './ui/mainMenu';
import { parseBiomeId, type BiomeId } from './ui/biomes';
import { mountConceptPreview, parseConceptPreview } from './ui/conceptPreview';
import { mountCursorsPreview } from './cursorsPreview';

const TICK_SEC = 1 / 60;
const loadingScreen = new LoadingScreen();

function assetRatio(tick: AssetLoadTick): number {
  if (tick.bytesTotal > 0) return Math.min(1, tick.bytesLoaded / tick.bytesTotal);
  if (tick.filesTotal > 0) return tick.filesLoaded / tick.filesTotal;
  return 0;
}

function nextFrame(): Promise<void> {
  return new Promise((resolve) => requestAnimationFrame(() => resolve()));
}

async function bootstrap(): Promise<void> {
  const canvas = document.getElementById('viewport') as HTMLCanvasElement;
  const hpLayer = document.getElementById('hp-layer') as HTMLDivElement;
  const selBox = document.getElementById('selection-box') as HTMLDivElement;
  const hudRoot = document.getElementById('hud') as HTMLDivElement;

  loadingScreen.setProgress(0.04, 'Booting StarSim…');

  let playerFaction: number = Faction.Vanguard;
  let enemyFaction: number = Faction.Xenovir;
  const bootQuery = new URLSearchParams(window.location.search);
  let biome: BiomeId = parseBiomeId(bootQuery.get('biome'));
  const conceptPreview = parseConceptPreview(bootQuery);
  if ((bootQuery.get('cursorsPreview') || '').toLowerCase() === '1') {
    mountCursorsPreview(document.body);
    await loadingScreen.hide();
    return;
  }
  if (conceptPreview && conceptPreview.kind !== 'sky') {
    mountConceptPreview(conceptPreview);
    await loadingScreen.hide();
    return;
  }

  const wasmPromise = SimWorkerBridge.load('/sim_core.wasm', (loaded, total) => {
    const ratio = total > 0 ? loaded / total : 0;
    loadingScreen.setProgress(0.05 + ratio * 0.11, 'Initializing simulation WASM');
  });

  const renderer = new RtsRenderer(canvas, hpLayer);
  loadingScreen.setProgress(0.16, 'Loading map & catalog');

  const assetsPromise = renderer.loadMatchupAssets(playerFaction, enemyFaction, (tick) => {
    const ratio = assetRatio(tick);
    if (tick.phase === 'map') {
      loadingScreen.setProgress(0.16 + ratio * 0.30, 'Loading map & catalog');
    } else {
      const loaded = tick.modelFilesLoaded;
      const total = Math.max(tick.modelFilesTotal, loaded);
      loadingScreen.setProgress(
        0.46 + ratio * 0.42,
        total > 0 ? `Loading 3D assets ${loaded} / ${total}` : 'Loading 3D assets',
      );
    }
  });

  const sim = await wasmPromise;
  const simAsBridge = sim as unknown as SimBridge;
  void sim.getCatalogJson();
  void sim.getMapMeta();
  loadingScreen.setProgress(0.18, 'Loading map & catalog');
  await assetsPromise;
  const audio = new SoundEngine();

  let paused = true;
  let matchStarted = false;
  let simSpeed = 1.0;
  let alwaysShowHp = false;
  let lastSimMs = 0;
  let fpsCounter = 0;
  let fpsDisplay = 60;
  let fpsTimer = performance.now();
  let hudTimer = performance.now();

  const bounds = sim.getArenaBounds();
  renderer.setArenaBounds(bounds);
  renderer.updateProceduralGrid(sim.getMapMeta(), sim.getMapCellsView());

  let fogEnabled = false;
  let lastBanner = '';
  let showToast: (msg: string) => void = () => {};
  let sceneReady = false;
  let matchupLoadToken = 0;

  const loadMatchup = async (pf: number, ef: number) => {
    const token = ++matchupLoadToken;
    playerFaction = pf;
    enemyFaction = ef;

    if (!renderer.hasMatchupAssets(pf, ef)) {
      sceneReady = false;
      loadingScreen.show('Loading 3D assets');
      try {
        await renderer.loadMatchupAssets(pf, ef, (tick) => {
          const loaded = tick.modelFilesLoaded;
          const total = Math.max(tick.modelFilesTotal, loaded, 1);
          loadingScreen.setProgress(
            Math.min(0.92, loaded / total),
            `Loading 3D assets ${loaded} / ${total}`,
          );
        });
      } catch (err) {
        loadingScreen.fail(`Failed to load faction assets: ${String(err)}`);
        throw err;
      }
      if (token !== matchupLoadToken) return;
    }

    await sim.initMatchupAsync(pf, ef, 1337);
    renderer.setMatchupFactions(pf, ef);
    const obs = sim.getObstaclesView();
    renderer.setObstacles(obs.data, obs.count);
    const props = sim.getPropsView();
    renderer.syncProps(props.data, props.count, (x, y) => sim.getTerrainHeight(x, y));
    renderer.clearTransientState();
    input.selectedIds.clear();
    input.selectedBuildingId = null;
    input.cancelPlacement();
    renderer.centerCamera(-46, 0);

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
    if (!sceneReady) {
      loadingScreen.setProgress(0.94, 'Compiling scene');
      renderer.compileScene();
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

    if (!sceneReady && token === matchupLoadToken) {
      await nextFrame();
      await loadingScreen.hide();
      sceneReady = true;
    }
    void renderer.loadWreckAssets(pf, ef);
  };

  const startMatch = async (pf: number, ef: number, nextBiome: BiomeId = biome) => {
    playerFaction = pf;
    enemyFaction = ef;
    biome = nextBiome;
    hud.setMatchupSelectors(pf, ef);
    await renderer.applyBiome(biome);
    await loadMatchup(pf, ef);
    renderer.restoreGameplayCamera();
    matchStarted = true;
    paused = false;
    hud.setPaused(false);
    hudRoot.classList.remove('is-prematch');
    menu.hide();
    sim.setPaused(true);
    await renderer.startMatchIntro(biome);
    sim.setPaused(renderer.isMatchIntro());
  };

  const togglePause = () => {
    paused = !paused;
    sim.setPaused(paused);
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
    simAsBridge,
    renderer,
    audio,
    () => {
      void loadMatchup(playerFaction, enemyFaction);
    },
    togglePause,
    toggleHp,
  );

  const hud = new HudController(hudRoot, {
    onMatchupChange: (pf, ef) => {
      void loadMatchup(pf, ef);
    },
    onRestart: () => {
      void loadMatchup(playerFaction, enemyFaction);
    },
    onReturnToMenu: () => {
      paused = true;
      matchStarted = false;
      sim.setPaused(true);
      hud.hideOutcome();
      hud.setPaused(true);
      hudRoot.classList.add('is-prematch');
      menu.show();
    },
    onTogglePause: togglePause,
    onSpeedChange: (spd) => {
      simSpeed = spd;
      sim.setSimSpeed(spd);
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
      const bid =
        input.selectedBuildingIds.size > 0
          ? input.findBestSelectedProducerFor(unitKind, playerFaction)
          : null;
      const ok = bid !== null ? sim.cmdTrainAt(unitKind, bid, 0) : sim.cmdTrain(unitKind, 0);
      if (ok) audio.playCommand('move');
      else if (sim.getEconomy(0).supplyUsed >= sim.getEconomy(0).supplyCap) audio.playCommand('attack');
    },
    onBuyUpgrade: (upgradeId) => {
      if (sim.cmdUpgrade(upgradeId, 0)) audio.playCommand('ability');
    },
    onSelectBuilding: (buildingId, additive) => input.selectBuilding(buildingId, additive),
    onSelectBuildingKind: (buildingKind) => input.selectBuildingsByKind(buildingKind),
    onRecallControlGroup: (slot, forceCenter) => {
      if (input.recallControlGroup(slot, true, forceCenter)) {
        audio.playCommand('move');
      }
    },
    onSaveControlGroup: (slot) => {
      if (input.saveControlGroup(slot)) {
        audio.playCommand('move');
        showToast(`Saved to group [${slot}]`);
      }
    },
    onClearControlGroup: (slot) => {
      input.clearControlGroup(slot);
    },
    onSelectSubgroup: (kind, isolate) => {
      if (isolate) input.isolateSubgroupKind(kind);
      else input.setActiveSubgroupKind(kind);
    },
    onBeginBuild: (buildingKind) => input.beginPlacement(buildingKind),
    onCancelQueueSlot: (buildingId, slot) => {
      if (sim.cmdCancelTrain(buildingId, slot, 0)) audio.playCommand('move');
    },
    onCancelBuild: (buildingId) => {
      if (sim.cmdCancelBuild(buildingId, 0)) audio.playCommand('move');
    },
    onLaunchEnemyAttack: () => {
      const ordered = sim.cmdLaunchEnemyAttack();
      if (ordered > 0) {
        audio.playCommand('attack');
        showToast(`Enemy attack wave launched (${ordered} units)`);
      } else {
        showToast('No enemy combat units available to attack');
      }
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

  const editor = new MapModEditor(hudRoot, simAsBridge, {
    onMapEdited: () => {
      renderer.updateProceduralGrid(sim.getMapMeta(), sim.getMapCellsView());
      const placed = sim.getPropsView();
      renderer.syncProps(placed.data, placed.count, (x, y) => sim.getTerrainHeight(x, y));
    },
    onToggleProceduralGrid: (show) => renderer.setProceduralGridVisible(show),
    onPaintModeChange: (active) => {
      input.editorCaptureLeftClick = active;
      renderer.setGridWireframeVisible(active && editor.isPainting());
      if (active) canvas.style.cursor = 'crosshair';
      else input.refreshCursor();
      if (!active) {
        renderer.setBrushCursor(false, 0, 0, 1, 0);
        renderer.clearPropGhost();
      }
    },
    onPropGhost: (defId, x, y, yaw) => {
      if (defId === null) {
        renderer.clearPropGhost();
        return;
      }
      renderer.setPropGhost(defId, x, y, sim.getTerrainHeight(x, y), yaw);
    },
    onTestPlay: () => {
      paused = false;
      sim.setPaused(false);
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
    if ((e.key === 'r' || e.key === 'R') && editor.isPlacingProps()) {
      editor.rotateProp();
    }
  });

  let paintingTerrain = false;
  const tryPaintAtEvent = (e: PointerEvent) => {
    if (!editor.isPainting()) return;
    const hit = renderer.screenToGround(e.clientX, e.clientY);
    if (hit) editor.paintWorld(hit.x, hit.y);
  };
  canvas.addEventListener('pointerdown', (e) => {
    if (editor.isPainting() && e.button === 0) {
      paintingTerrain = true;
      tryPaintAtEvent(e);
      e.stopPropagation();
    } else if (editor.isPlacingProps() && e.button === 0) {
      const hit = renderer.screenToGround(e.clientX, e.clientY);
      if (hit) editor.clickWorld(hit.x, hit.y);
      e.stopPropagation();
    }
  });
  canvas.addEventListener('pointermove', (e) => {
    if (editor.isPlacingProps()) {
      renderer.setBrushCursor(false, 0, 0, 1, 0);
      const hit = renderer.screenToGround(e.clientX, e.clientY);
      if (hit) editor.hoverWorld(hit.x, hit.y);
      return;
    }
    if (!editor.isPainting()) {
      renderer.setBrushCursor(false, 0, 0, 1, 0);
      return;
    }
    const hit = renderer.screenToGround(e.clientX, e.clientY);
    if (hit) {
      const h = sim.getTerrainHeight(hit.x, hit.y);
      const radiusWorld = Math.max(1.2, (editor.brushRadius - 0.5) * sim.getMapMeta().cellSize);
      renderer.setBrushCursor(true, hit.x, hit.y, radiusWorld, h);
      if (paintingTerrain) {
        editor.paintWorld(hit.x, hit.y);
      }
    }
  });
  window.addEventListener('pointerup', () => {
    paintingTerrain = false;
  });

  const fitOutcomePlate = () => {
    const scale = Math.min(window.innerWidth / 1344, window.innerHeight / 756);
    hudRoot.style.setProperty('--plate-scale', String(scale));
  };
  fitOutcomePlate();
  window.addEventListener('resize', () => {
    renderer.resize(window.innerWidth, window.innerHeight);
    fitOutcomePlate();
  });

  // Preserve existing query-string labs; the menu never rewrites location.search.
  const query = new URLSearchParams(window.location.search);
  const chromePreview = (query.get('chromePreview') || '').toLowerCase();
  const previewFaction =
    chromePreview === 'axiom'
      ? Faction.Axiom
      : chromePreview === 'xenovir'
        ? Faction.Xenovir
        : chromePreview === 'vanguard' || chromePreview === '1'
          ? Faction.Vanguard
          : null;

  const menu = new MainMenu({
    onDeploy: (setup) => {
      void startMatch(setup.playerFaction, setup.enemyFaction, setup.biome);
    },
    onOpenEditor: () => {
      window.setTimeout(() => editor.toggle(true), 50);
    },
  });
  window.addEventListener('starsim-menu-mute', ((e: CustomEvent<boolean>) => {
    audio.setMuted(Boolean(e.detail));
    hud.setMuted(audio.isMuted());
    menu.setMuted(audio.isMuted());
  }) as EventListener);

  loadingScreen.setProgress(0.90, 'Compiling scene');
  if (bootQuery.get('biome')) menu.setBiome(biome, true);
  await renderer.applyBiome(biome);
  await loadMatchup(playerFaction, enemyFaction);
  paused = true;
  hud.setPaused(true);
  if (conceptPreview) {
    mountConceptPreview(conceptPreview);
    if (conceptPreview.kind === 'sky') {
      const skyBiome = conceptPreview.biome === 'sector09' ? 'mars' : conceptPreview.biome;
      await renderer.applyBiome(skyBiome);
      renderer.enterSkyPreview(skyBiome);
      matchStarted = true;
    }
    await loadingScreen.hide();
  } else if (previewFaction !== null) {
    document.body.classList.add('chrome-preview');
    document.body.dataset.faction =
      previewFaction === Faction.Axiom ? 'axiom' : previewFaction === Faction.Xenovir ? 'xenovir' : 'vanguard';
    if (previewFaction === Faction.Xenovir && !document.getElementById('xv-full-chrome')) {
      const overlay = document.createElement('img');
      overlay.id = 'xv-full-chrome';
      overlay.src = '/assets/concept/ui/chrome/xv_full.png';
      overlay.alt = '';
      document.body.appendChild(overlay);
    }
    await startMatch(previewFaction, enemyFaction);
  } else {
    menu.show();
  }
  const skipIntro = (e: Event) => {
    if (!renderer.isMatchIntro()) return;
    renderer.skipMatchIntro();
    sim.setPaused(paused);
    e.stopPropagation();
    if (e.cancelable) e.preventDefault();
  };
  window.addEventListener('pointerdown', skipIntro, true);
  window.addEventListener('keydown', skipIntro, true);
  window.addEventListener('wheel', skipIntro, { capture: true, passive: false });

  let introWasActive = false;
  let prevTime = performance.now();
  let minimapAccum = 1;
  let wasFogOn = false;
  let lastPropsVersion = -1;
  let lastFogVersion = -1;
  const getTerrainZ = (x: number, y: number) => sim.getTerrainHeight(x, y);
  renderer.setTerrainHeightFn(getTerrainZ);
  const loop = (now: number) => {
    requestAnimationFrame(loop);
    const frameDt = Math.min((now - prevTime) / 1000, 0.1);
    prevTime = now;

    if (!sceneReady) return;

    if (!matchStarted) {
      renderer.renderFrame(
        sim.getUnitsView().data,
        sim.getUnitsView().count,
        sim.getProjectilesView().data,
        sim.getProjectilesView().count,
        sim.getZonesView().data,
        sim.getZonesView().count,
        sim.getLinksView().data,
        sim.getLinksView().count,
        sim.getResourcesView().data,
        sim.getResourcesView().count,
        sim.getBuildingsView().data,
        sim.getBuildingsView().count,
        input.selectedIds,
        1,
        frameDt,
        now / 1000,
        input.selectedBuildingId,
        sim.getOrderQueueView().data,
        sim.getOrderQueueView().count,
      );
      return;
    }

    if (renderer.isMatchIntro()) {
      sim.setPaused(true);
    } else if (introWasActive) {
      sim.setPaused(paused);
    }
    introWasActive = renderer.isMatchIntro();

    if (!renderer.isMatchIntro()) input.updateCameraPan(frameDt);

    // Drain events produced asynchronously by the simulation worker
    const eventBatches = sim.drainEvents();
    for (const ev of eventBatches) {
      renderer.ingestSimEvents(ev.data, ev.count, getTerrainZ);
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
    }
    lastSimMs = sim.getLastSimMs();

    const tickMs = (TICK_SEC * 1000) / Math.max(0.25, simSpeed);
    const alpha = paused
      ? 1.0
      : Math.min(1.0, Math.max(0, (now - sim.getLastSnapshotTime()) / tickMs));
    const units = sim.getUnitsView();
    const projs = sim.getProjectilesView();
    const zones = sim.getZonesView();
    const links = sim.getLinksView();
    const resources = sim.getResourcesView();
    const buildings = sim.getBuildingsView();
    const orders = sim.getOrderQueueView();
    const propsVer = sim.getPropsVersion();
    if (propsVer !== lastPropsVersion) {
      lastPropsVersion = propsVer;
      const placedProps = sim.getPropsView();
      renderer.syncProps(placedProps.data, placedProps.count, getTerrainZ);
    }

    if (fogEnabled) {
      const fogVer = sim.getFogVersion();
      if (fogVer !== lastFogVersion || !wasFogOn) {
        lastFogVersion = fogVer;
        renderer.updateFogOverlay(true, sim.getMapMeta(), sim.getFogView());
        wasFogOn = true;
      }
    } else if (wasFogOn) {
      renderer.updateFogOverlay(false, sim.getMapMeta(), sim.getFogView());
      wasFogOn = false;
    }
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

    minimapAccum += frameDt;
    if (minimapAccum >= 0.066) {
      minimapAccum = 0;
      minimap.render(
        renderer.lastRenderedUnits,
        renderer.lastObstacles,
        renderer.lastZones,
        renderer.lastResources,
        renderer.lastBuildings,
        input.selectedIds,
        renderer.getViewportGroundBounds(),
        0.066,
        input.selectedBuildingId,
      );
    }

    fpsCounter++;
    if (now - fpsTimer >= 250) {
      fpsDisplay = Math.round((fpsCounter * 1000) / (now - fpsTimer));
      fpsCounter = 0;
      fpsTimer = now;
    }
    if (now - hudTimer >= 80) {
      hudTimer = now;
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
        input.selectedBuildingIds,
        input.getControlGroups(),
        input.activeSubgroupKind,
      );
    }
  };

  requestAnimationFrame(loop);
}

bootstrap().catch((err) => {
  loadingScreen.fail(String(err instanceof Error ? err.message : err));
  console.error(err);
});
