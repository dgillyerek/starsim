import * as THREE from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { ArenaBounds, Faction, OBSTACLE_STRIDE, ZONE_STRIDE } from '../simBridge';
import type {
  AssetLoadTick,
  RenderedBuildingInfo,
  RenderedObstacleInfo,
  RenderedResourceInfo,
  RenderedUnitInfo,
  RenderedZoneInfo,
} from './types';
import { VfxTextureCache } from './vfxTextures';
import { CameraController } from './camera';
import { EnvironmentManager, plateSkyVerticalFov } from './environment';
import { AssetLoader } from './assetLoader';
import { VfxSystem } from './vfxSystem';
import { setPlateFxView } from './plateVfx/plateFxPool';
import { ResourceManager } from './resourceVisuals';
import { BuildingManager } from './buildingVisuals';
import { UnitManager } from './unitVisuals';
import { OverlayManager } from './overlays';
import { WorldMarkerSystem, type OrderPingKind } from './worldMarkers';
import { HpBarManager } from './hpBars';
import { ProjectileManager } from './projectiles';
import { PropVisuals } from './propVisuals';
import { WreckPool } from './wreckPool';
import { BIOMES, type BiomeId } from '../ui/biomes';

export class RtsRenderer {
  readonly scene: THREE.Scene;
  readonly camera: THREE.PerspectiveCamera;
  readonly renderer: THREE.WebGLRenderer;
  private readonly composer: EffectComposer;
  private readonly bloomPass: UnrealBloomPass;

  private readonly textures: VfxTextureCache;
  private readonly cameraCtrl: CameraController;
  private readonly env: EnvironmentManager;
  private readonly assets: AssetLoader;
  private readonly vfx: VfxSystem;
  private readonly resources: ResourceManager;
  private readonly buildings: BuildingManager;
  private readonly units: UnitManager;
  private readonly projectiles: ProjectileManager;
  private readonly hpBars: HpBarManager;
  private readonly overlays: OverlayManager;
  private readonly markers: WorldMarkerSystem;
  private readonly props: PropVisuals;
  private readonly wrecks: WreckPool;
  private wreckLoadPromise: Promise<void> | null = null;

  private teamFactions: [number, number] = [Faction.Vanguard, Faction.Xenovir];
  private skyPreview = false;
  private skyPreviewPlate: THREE.Mesh | null = null;
  private shadowFrameCounter = 0;
  private matchIntro: {
    active: boolean;
    holding: boolean;
    startedAt: number;
    duration: number;
    hold: number;
    fromPos: THREE.Vector3;
    fromLook: THREE.Vector3;
    toPos: THREE.Vector3;
    toLook: THREE.Vector3;
    fromFov: number;
    hidden: THREE.Object3D[];
    clockStarted: boolean;
    lastTick: number;
    hitchRun: number;
  } | null = null;
  readonly lastObstacles: RenderedObstacleInfo[] = [];

  get lastRenderedUnits(): Map<number, RenderedUnitInfo> {
    return this.units.lastRenderedUnits;
  }
  get lastZones(): RenderedZoneInfo[] {
    return this.overlays.lastZones;
  }
  get lastResources(): Map<number, RenderedResourceInfo> {
    return this.resources.lastResources;
  }
  get lastBuildings(): Map<number, RenderedBuildingInfo> {
    return this.buildings.lastBuildings;
  }

  get camTarget(): THREE.Vector3 {
    return this.cameraCtrl.camTarget;
  }
  get camDist(): number {
    return this.cameraCtrl.camDist;
  }
  set camDist(v: number) {
    this.cameraCtrl.camDist = v;
  }
  get camYaw(): number {
    return this.cameraCtrl.camYaw;
  }
  set camYaw(v: number) {
    this.cameraCtrl.camYaw = v;
  }
  get camPitch(): number {
    return this.cameraCtrl.camPitch;
  }
  set camPitch(v: number) {
    this.cameraCtrl.camPitch = v;
  }

  constructor(canvas: HTMLCanvasElement, hpLayer: HTMLElement) {
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x161e33);
    this.scene.fog = new THREE.FogExp2(0x192238, 0.0038);

    const w = canvas.clientWidth || window.innerWidth;
    const h = canvas.clientHeight || window.innerHeight;
    this.camera = new THREE.PerspectiveCamera(38, w / h, 0.5, 520);

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      powerPreference: 'high-performance',
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    this.renderer.setSize(w, h, false);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.localClippingEnabled = true;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;

    this.textures = new VfxTextureCache();
    this.env = new EnvironmentManager(this.scene, this.renderer);
    this.assets = new AssetLoader(this.scene, this.renderer, this.camera, this.env);
    this.env.onToggleLevelGroup = (visible) => {
      this.assets.levelGroup.visible = visible;
    };

    this.cameraCtrl = new CameraController(
      this.camera,
      this.renderer,
      () => this.assets.terrainRaycastMeshes,
      {
        getSunLight: () => this.env.sunLight,
        getSkyDome: () => this.env.skyDome,
        getGridTerrainMesh: () => this.env.gridTerrainMesh,
      },
    );

    this.overlays = new OverlayManager(this.scene, this.textures, () => this.teamFactions);
    this.markers = new WorldMarkerSystem(this.scene);
    this.props = new PropVisuals(this.scene);
    this.vfx = new VfxSystem(this.scene, this.textures, {
      getFactionForTeam: (team) => this.factionForTeam(team),
      addScreenShake: (amount) => this.cameraCtrl.addScreenShake(amount),
      triggerAttackFromEvent: (team, ax, ay, unitKind, tx, ty) => {
        this.units.triggerAttackFromEvent(team, ax, ay, unitKind, tx, ty);
      },
      getLastBuildings: () => this.buildings.lastBuildings,
      getBuildingVisuals: () => this.buildings.buildingVisuals,
      getDeathYaw: (diedKind, x, y) => this.units.lookupDeathYaw(diedKind, x, y),
      spawnUnitWreck: (diedKind, x, z, y, yaw) => {
        this.wrecks.spawn(diedKind, x, z, y, yaw);
      },
    });
    this.wrecks = new WreckPool(
      this.scene,
      this.assets,
      this.vfx,
      (x, y, z, radius) => this.cameraCtrl.isSphereVisible(x, y, z, radius),
    );
    this.resources = new ResourceManager(this.scene, this.textures, this.assets);
    this.hpBars = new HpBarManager(hpLayer);
    this.projectiles = new ProjectileManager(this.scene, this.textures);
    this.buildings = new BuildingManager(
      this.scene,
      this.textures,
      this.assets,
      this.vfx,
      this.hpBars,
      (wx, wy, wz) => this.cameraCtrl.worldToScreen(wx, wy, wz),
    );
    this.units = new UnitManager(
      this.scene,
      this.textures,
      this.assets,
      this.buildings,
      this.cameraCtrl,
      this.hpBars,
      this.resources.lastResources,
    );

    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.30, 0.34, 1.22);
    // Guard against NaN/Inf/FP16 overflow poisoning the bloom mip chain
    this.bloomPass.materialHighPassFilter.fragmentShader =
      this.bloomPass.materialHighPassFilter.fragmentShader.replace(
        'vec4 texel = texture2D( tDiffuse, vUv );',
        `vec4 texel = texture2D( tDiffuse, vUv );
        texel.r = ( texel.r >= 0.0 && texel.r <= 65000.0 ) ? min( texel.r, 64.0 ) : 0.0;
        texel.g = ( texel.g >= 0.0 && texel.g <= 65000.0 ) ? min( texel.g, 64.0 ) : 0.0;
        texel.b = ( texel.b >= 0.0 && texel.b <= 65000.0 ) ? min( texel.b, 64.0 ) : 0.0;`,
      );
    this.bloomPass.materialHighPassFilter.needsUpdate = true;
    this.composer.addPass(this.bloomPass);
    this.composer.addPass(new OutputPass());

    this.cameraCtrl.updateCameraTransform();
  }

  private factionForTeam(team: number): number {
    return this.teamFactions[team === 1 ? 1 : 0];
  }

  async loadAssets(): Promise<void> {
    await this.assets.loadAssets();
  }

  hasMatchupAssets(playerFaction: number, enemyFaction: number): boolean {
    return this.assets.hasMatchupAssets(playerFaction, enemyFaction);
  }

  async loadMatchupAssets(
    playerFaction: number,
    enemyFaction: number,
    onProgress?: (tick: AssetLoadTick) => void,
  ): Promise<void> {
    await this.assets.loadMatchupAssets(playerFaction, enemyFaction, onProgress);
  }

  async warmUnusedFactions(activeFactions: number[]): Promise<void> {
    await this.assets.warmUnusedFactions(activeFactions);
  }

  async loadWreckAssets(playerFaction: number, enemyFaction: number): Promise<void> {
    if (!this.wreckLoadPromise) {
      this.wreckLoadPromise = this.assets.loadWreckModels([playerFaction, enemyFaction]).then(() => {
        this.assets.compileWreckShaders();
      });
    } else {
      await this.wreckLoadPromise;
      await this.assets.loadWreckModels([playerFaction, enemyFaction]);
      this.assets.compileWreckShaders();
    }
    await this.wreckLoadPromise;
  }

  compileScene(): void {
    this.assets.compileScene();
    this.renderer.shadowMap.needsUpdate = true;
  }

  setObstacles(data: Float32Array, count: number): void {
    this.lastObstacles.length = 0;
    for (let i = 0; i < count; i++) {
      const off = i * OBSTACLE_STRIDE;
      this.lastObstacles.push({
        x: data[off],
        y: data[off + 1],
        radius: data[off + 2],
      });
    }
  }

  setAlwaysShowHp(v: boolean): void {
    this.hpBars.setAlwaysShowHp(v);
  }

  resize(width: number, height: number): void {
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
    this.composer.setSize(width, height);
    this.bloomPass.setSize(width, height);
  }

  setArenaBounds(bounds: ArenaBounds): void {
    this.cameraCtrl.setArenaBounds(bounds);
  }

  setMatchupFactions(playerFaction: number, enemyFaction: number): void {
    this.teamFactions = [playerFaction, enemyFaction];
  }

  applyBiome(id: BiomeId): Promise<void> {
    const biome = BIOMES[id] ?? BIOMES.sector09;
    if (this.scene.fog instanceof THREE.FogExp2) {
      this.scene.fog.color.setHex(biome.fogColor);
      this.scene.fog.density = biome.fogDensity;
    }
    this.scene.background = new THREE.Color(biome.fogColor);
    return this.env.applyBiome(biome.id);
  }

  restoreGameplayCamera(): void {
    this.cameraCtrl.setGameplayPose();
  }

  async startMatchIntro(id: BiomeId): Promise<void> {
    this.finishMatchIntro();
    this.cameraCtrl.setGameplayPose();
    if (id === 'sector09') return;
    const biome = BIOMES[id] ?? BIOMES.mars;
    await this.env.ensurePlateTexture(biome.plateUrl);
    const fromPos = new THREE.Vector3(0, id === 'biobloom' ? 4.2 : 3.4, 0);
    const fromLook = new THREE.Vector3(0, fromPos.y, -1);
    const toPos = this.cameraCtrl.gameplayEye();
    const toLook = new THREE.Vector3(-46, 2.0, 0);
    const fromFov = THREE.MathUtils.radToDeg(plateSkyVerticalFov(this.camera.aspect));
    this.env.setSkyPreview(true, biome);
    this.env.setPlateSkyAspect(this.camera.aspect);
    this.camera.fov = fromFov;
    this.camera.near = 0.1;
    this.camera.updateProjectionMatrix();
    this.cameraCtrl.lookFrom(fromPos, fromLook);
    this.env.pinSkyToCamera(this.camera);
    this.renderer.toneMapping = THREE.NoToneMapping;
    const hidden: THREE.Object3D[] = [];
    this.scene.traverse((obj) => {
      if (obj === this.scene || obj === this.env.skyDome || obj === this.camera) return;
      if (obj.visible) {
        obj.visible = false;
        hidden.push(obj);
      }
    });
    if (this.env.skyDome) this.env.skyDome.visible = true;
    this.matchIntro = {
      active: true,
      holding: true,
      startedAt: performance.now(),
      duration: 3,
      hold: 0.9,
      fromPos,
      fromLook,
      toPos,
      toLook,
      fromFov,
      hidden,
      clockStarted: false,
      lastTick: 0,
      hitchRun: 0,
    };
    document.body.classList.add('match-intro');
  }

  isMatchIntro(): boolean {
    return Boolean(this.matchIntro?.active);
  }

  skipMatchIntro(): void {
    if (!this.matchIntro?.active) return;
    this.finishMatchIntro();
  }

  private restoreIntroWorld(intro: { hidden: THREE.Object3D[] }): void {
    for (const obj of intro.hidden) obj.visible = true;
    intro.hidden.length = 0;
  }

  private finishMatchIntro(): void {
    const intro = this.matchIntro;
    if (intro) this.restoreIntroWorld(intro);
    this.matchIntro = null;
    this.env.setSkyPreview(false, BIOMES[this.env.currentBiome] ?? BIOMES.sector09);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.camera.fov = 38;
    this.camera.near = 0.5;
    this.camera.updateProjectionMatrix();
    document.body.classList.remove('match-intro');
    this.cameraCtrl.setGameplayPose();
  }

  private updateMatchIntro(): void {
    const intro = this.matchIntro;
    if (!intro?.active) return;
    const now = performance.now();
    if (!intro.clockStarted) {
      intro.clockStarted = true;
      intro.startedAt = now;
      intro.lastTick = now;
      intro.hitchRun = 0;
    } else {
      const dt = (now - intro.lastTick) / 1000;
      intro.lastTick = now;
      // One long present stall should not skip the landmark hold or the ease.
      // Sustained slow frames still follow the wall clock so the intro ends.
      if (dt > 1) {
        intro.hitchRun += 1;
        if (intro.hitchRun < 2) intro.startedAt += (dt - 1 / 30) * 1000;
      } else {
        intro.hitchRun = 0;
      }
    }
    const elapsed = (now - intro.startedAt) / 1000;
    if (elapsed < intro.hold) {
      intro.holding = true;
      this.camera.fov = intro.fromFov;
      this.camera.updateProjectionMatrix();
      this.env.setPlateSkyAspect(this.camera.aspect);
      this.cameraCtrl.lookFrom(intro.fromPos, intro.fromLook);
      this.env.pinSkyToCamera(this.camera);
      this.renderer.toneMapping = THREE.NoToneMapping;
      return;
    }
    if (intro.holding) {
      intro.holding = false;
      this.restoreIntroWorld(intro);
      this.env.setSkyPreview(false, BIOMES[this.env.currentBiome] ?? BIOMES.mars);
      this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.08;
    }
    const fadeDur = Math.max(0.001, intro.duration - intro.hold);
    const u = THREE.MathUtils.clamp((elapsed - intro.hold) / fadeDur, 0, 1);
    const ease = u * u * (3 - 2 * u);
    this.camera.fov = THREE.MathUtils.lerp(intro.fromFov, 38, ease);
    this.camera.updateProjectionMatrix();
    this.cameraCtrl.lerpLook(intro.fromPos, intro.fromLook, intro.toPos, intro.toLook, ease);
    this.env.pinSkyToCamera(this.camera);
    if (elapsed >= intro.duration) this.finishMatchIntro();
  }

  enterSkyPreview(id: BiomeId): void {
    const biome = BIOMES[id] ?? BIOMES.mars;
    this.skyPreview = true;
    this.renderer.toneMapping = THREE.NoToneMapping;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.scene.traverse((obj) => {
      if (obj === this.scene || obj === this.env.skyDome) return;
      obj.visible = false;
    });
    if (this.env.skyDome) this.env.skyDome.visible = true;
    this.env.setSkyPreview(true, biome);
    const plate = new THREE.TextureLoader().load(biome.plateUrl);
    plate.colorSpace = THREE.SRGBColorSpace;
    if (this.skyPreviewPlate) {
      this.camera.remove(this.skyPreviewPlate);
      this.skyPreviewPlate.geometry.dispose();
      (this.skyPreviewPlate.material as THREE.Material).dispose();
    }
    const dist = 1;
    const vFov = THREE.MathUtils.degToRad(38);
    const aspect = (this.renderer.domElement.clientWidth || 1344) / (this.renderer.domElement.clientHeight || 756);
    const height = 2 * Math.tan(vFov * 0.5) * dist;
    const width = height * aspect;
    this.skyPreviewPlate = new THREE.Mesh(
      new THREE.PlaneGeometry(width, height),
      new THREE.MeshBasicMaterial({ map: plate, depthTest: false, depthWrite: false, fog: false, toneMapped: false }),
    );
    this.skyPreviewPlate.position.set(0, 0, -dist);
    this.skyPreviewPlate.renderOrder = 999;
    this.camera.add(this.skyPreviewPlate);
    if (!this.camera.parent) this.scene.add(this.camera);
    this.camera.fov = 38;
    this.camera.aspect = aspect;
    this.camera.near = 0.1;
    this.camera.far = 800;
    this.camera.position.set(0, 0, 0);
    this.camera.lookAt(0, 0, -1);
    this.camera.updateProjectionMatrix();
  }

  isSkyPreview(): boolean {
    return this.skyPreview;
  }

  panCamera(dx: number, dz: number): void {
    this.cameraCtrl.panCamera(dx, dz);
  }

  centerCamera(x: number, y: number): void {
    this.cameraCtrl.centerCamera(x, y);
  }

  zoomCamera(delta: number): void {
    this.cameraCtrl.zoomCamera(delta);
  }

  toggleShowcaseAngle(focus?: { x: number; y: number }): void {
    this.cameraCtrl.toggleShowcaseAngle(focus);
  }

  getViewportGroundBounds(): { minX: number; maxX: number; minZ: number; maxZ: number } | null {
    return this.cameraCtrl.getViewportGroundBounds();
  }

  screenToGround(clientX: number, clientY: number): THREE.Vector2 | null {
    return this.cameraCtrl.screenToGround(clientX, clientY);
  }

  worldToScreen(wx: number, wy: number, wz: number): { x: number; y: number; visible: boolean } {
    return this.cameraCtrl.worldToScreen(wx, wy, wz);
  }

  spawnGroundPing(x: number, y: number, colorHex: number, z = 0.05): void {
    this.markers.spawnFromColor(x, y, colorHex, z);
  }

  spawnOrderPing(kind: OrderPingKind, x: number, y: number, z = 0.05): void {
    this.markers.spawnPing(kind, x, y, z);
  }

  ingestSimEvents(data: Float32Array, count: number, getTerrainZ: (x: number, y: number) => number): void {
    this.vfx.ingestSimEvents(data, count, getTerrainZ);
  }

  renderFrame(
    unitData: Float32Array,
    unitCount: number,
    projData: Float32Array,
    projCount: number,
    zoneData: Float32Array,
    zoneCount: number,
    linkData: Float32Array,
    linkCount: number,
    resData: Float32Array,
    resCount: number,
    bldgData: Float32Array,
    bldgCount: number,
    selectedIds: ReadonlySet<number>,
    alpha: number,
    dt: number,
    elapsedSec: number,
    selectedBuildingId: number | null = null,
    queueData: Float32Array | null = null,
    queueCount = 0,
  ): void {
    const shadowStride = unitCount <= 80 ? 1 : unitCount <= 140 ? 2 : 3;
    if ((this.shadowFrameCounter++ % shadowStride) === 0) {
      this.renderer.shadowMap.needsUpdate = true;
    }

    if (this.skyPreview) {
      this.camera.position.set(0, 0, 0);
      this.camera.lookAt(0, 0, -1);
      this.renderer.render(this.scene, this.camera);
      return;
    }

    if (this.matchIntro?.active) {
      this.updateMatchIntro();
      if (this.matchIntro?.holding) {
        this.renderer.render(this.scene, this.camera);
        return;
      }
    }

    this.resources.syncResources(resData, resCount, elapsedSec, dt);
    this.buildings.lastUnits = this.units.lastRenderedUnits;
    this.buildings.syncBuildings(bldgData, bldgCount, elapsedSec, dt, selectedBuildingId);
    this.assets.setArmoryPits(this.buildings.lastBuildings.values());
    this.buildings.updateSingularityForgeRigs(unitData, unitCount, dt);
    this.overlays.syncCommandOverlays(
      selectedIds,
      selectedBuildingId,
      queueData,
      queueCount,
      this.units.lastRenderedUnits,
      this.buildings.lastBuildings,
      this.resources.lastResources,
    );
    const heightAt = this.terrainHeightFn ?? (() => 0);
    this.markers.syncPersistent(
      selectedIds,
      selectedBuildingId,
      queueData,
      queueCount,
      this.units.lastRenderedUnits,
      this.buildings.lastBuildings,
      elapsedSec,
      heightAt,
    );
    this.markers.update(dt, elapsedSec);

    this.units.syncUnits(
      unitData,
      unitCount,
      selectedIds,
      alpha,
      dt,
      elapsedSec,
    );
    this.projectiles.syncProjectiles(projData, projCount, alpha, elapsedSec, this.camera.quaternion);
    this.vfx.syncT3Projectiles(projData, projCount, alpha);
    this.vfx.syncT12Status(unitData, unitCount, alpha, elapsedSec);

    this.overlays.updateGroundZones(zoneData, zoneCount, elapsedSec);
    this.vfx.syncT3Zones(zoneData, zoneCount, ZONE_STRIDE, elapsedSec);
    this.overlays.updateMeshLinkLines(linkData, linkCount);
    this.env.updateAtmosphere(dt, elapsedSec);
    this.assets.updateRelayCore(elapsedSec);
    setPlateFxView(this.camera.position.x, this.camera.position.y, this.camera.position.z);
    this.vfx.stepVfx(dt, this.camera.quaternion);
    this.wrecks.update(dt, elapsedSec);
    if (!this.matchIntro?.active) this.cameraCtrl.decayScreenShake(dt);

    this.composer.render();
  }

  private terrainHeightFn: ((x: number, y: number) => number) | null = null;

  setTerrainHeightFn(fn: (x: number, y: number) => number): void {
    this.terrainHeightFn = fn;
    this.cameraCtrl.setTerrainHeightFn(fn);
  }

  isSphereVisible(x: number, y: number, z: number, radius: number): boolean {
    return this.cameraCtrl.isSphereVisible(x, y, z, radius);
  }

  syncProps(data: Float32Array, count: number, heightAt: (x: number, y: number) => number): void {
    this.props.sync(data, count, heightAt);
  }

  setPropGhost(defId: number | null, x: number, y: number, z: number, yaw: number): void {
    this.props.setGhost(defId, x, y, z, yaw);
  }

  clearPropGhost(): void {
    this.props.clearGhost();
  }

  setPlacementGhost(
    x: number,
    y: number,
    z: number,
    radius: number,
    valid: boolean,
    buildingKind: number | null = null,
  ): void {
    this.overlays.setPlacementGhost(x, y, z, radius, valid);
    if (buildingKind !== null) {
      this.overlays.syncBuildFieldRings(buildingKind, this.lastBuildings, this.lastRenderedUnits);
    }
  }

  clearPlacementGhost(): void {
    this.overlays.clearPlacementGhost();
  }

  clearTransientState(): void {
    this.units.clear();
    this.projectiles.clear();
    this.hpBars.clear();
    this.resources.clear();
    this.buildings.clear();
    this.overlays.clear();
    this.markers.clear();
    this.vfx.clear();
    this.wrecks.clear();
    this.renderer.shadowMap.needsUpdate = true;
  }

  updateProceduralGrid(
    meta: { width: number; height: number; cellSize: number; originX: number; originY: number },
    cells: Float32Array,
  ): void {
    this.env.updateProceduralGrid(meta, cells);
    const grid = this.env.gridTerrainMesh;
    if (grid && grid.material) {
      const mats = Array.isArray(grid.material) ? grid.material : [grid.material];
      for (const mat of mats) this.assets.applyArmoryPitCutout(mat);
    }
  }

  setGridWireframeVisible(visible: boolean): void {
    this.env.setGridWireframeVisible(visible);
  }

  setProceduralGridVisible(visible: boolean): void {
    this.env.setProceduralGridVisible(visible);
  }

  setBrushCursor(visible: boolean, wx: number, wy: number, radius: number, height: number): void {
    this.env.setBrushCursor(visible, wx, wy, radius, height);
  }

  updateFogOverlay(
    enabled: boolean,
    meta: { width: number; height: number; cellSize: number; originX: number; originY: number },
    fogGrid: Uint8Array,
  ): void {
    this.env.updateFogOverlay(enabled, meta, fogGrid);
  }
}
