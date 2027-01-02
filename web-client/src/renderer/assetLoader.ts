import * as THREE from 'three';
import { GLTFLoader, type GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js';
import {
  ALL_FACTIONS,
  BUILDING_MODEL_PATHS,
  FACTION_BUILDING_KEYS,
  FACTION_HARVEST_KEYS,
  FACTION_UNIT_KINDS,
  HARVEST_MODEL_PATHS,
  isAxiomForgeFxMesh,
  LEVEL_GLB_URL,
  MODEL_PATHS,
  RESOURCE_MODEL_PATHS,
  SKYBOX_URL,
  WRECK_MODEL_PATHS,
} from './config';
import { isHarvesterKind, UnitKind } from '../simBridge';
import { stateMeshPath } from '../buildingStates/manifest';
import type { AssetLoadTick, FileProgress, RenderedBuildingInfo } from './types';
import type { EnvironmentManager } from './environment';
import {
  DROP_ARMORY_DOOR_Z,
  DROP_ARMORY_MAX_PITS,
  DROP_ARMORY_PIT_ALONG_MAX,
  DROP_ARMORY_PIT_ALONG_MIN,
  DROP_ARMORY_PIT_HALF_W,
} from '../constructionVfx/dropArmoryStairs';
import { BuildingKind } from '../simBridge';
import { createShaderKeepAliveGroup } from './shaderWarmup';
import { configureWreckPuddleMesh, isWreckPuddleMesh, isWreckTranslucentMaterial } from './wreckPool';

/** Authored Vanguard construction palette that must survive the cyan safety remap. */
const VANGUARD_KEEP_PALETTE = /amber|ceramic|cobalt|primer|gunmetal|weld|beacon|hazard|baylight|bayglow|baywall/i;

function isLeftoverVanguardCyanMaterial(name: string, includeHolo: boolean): boolean {
  if (!name || VANGUARD_KEEP_PALETTE.test(name)) return false;
  if (name === 'Mat_CyanGlow' || name.includes('Cyan')) return true;
  return includeHolo && name.includes('Holo');
}

export class AssetLoader {
  private readonly scene: THREE.Scene;
  private readonly renderer: THREE.WebGLRenderer;
  private readonly camera: THREE.PerspectiveCamera;
  private readonly env: EnvironmentManager;

  readonly modelPrefabs = new Map<number, THREE.Group>();
  readonly modelBounds = new Map<number, { min: THREE.Vector3; size: THREE.Vector3; center: THREE.Vector3 }>();
  readonly modelAnimations = new Map<number, THREE.AnimationClip[]>();
  readonly buildingPrefabs = new Map<string, THREE.Group>();
  readonly ruinPrefabs = new Map<string, THREE.Group>();
  readonly stagePrefabs = new Map<string, Partial<Record<'construct_early' | 'construct_mid' | 'damaged' | 'ruin', THREE.Group>>>();
  readonly buildingAnimations = new Map<string, THREE.AnimationClip[]>();
  readonly resourcePrefabs = new Map<number, THREE.Group>();
  readonly harvestPrefabs = new Map<string, THREE.Group>();
  readonly wreckPrefabs = new Map<number, THREE.Group>();
  readonly wreckBounds = new Map<number, { min: THREE.Vector3; size: THREE.Vector3; center: THREE.Vector3 }>();
  readonly levelGroup = new THREE.Group();
  readonly terrainRaycastMeshes: THREE.Object3D[] = [];

  private relayFloatNode?: THREE.Object3D;
  private relayArcsNode?: THREE.Object3D;
  private relayLight?: THREE.PointLight;
  private coreHaloSprite?: THREE.Sprite;
  private coreSpireMesh?: THREE.Mesh;
  private readonly pitMaterials = new Set<THREE.Material>();
  private readonly pitUniforms = {
    uPitCount: { value: 0 },
    uPitA: { value: Array.from({ length: DROP_ARMORY_MAX_PITS }, () => new THREE.Vector4()) },
    uPitB: { value: Array.from({ length: DROP_ARMORY_MAX_PITS }, () => new THREE.Vector4()) },
  };

  private readonly gltfLoader = new GLTFLoader();
  private readonly texLoader = new THREE.TextureLoader();
  private readonly gltfJobs = new Map<string, Promise<GLTF>>();
  private mapLoadPromise: Promise<void> | null = null;
  private sharedModelsPromise: Promise<void> | null = null;
  private mapReady = false;
  private pendingTextureLoads: Promise<void>[] = [];
  private loadFiles = new Map<string, FileProgress>();
  private loadPhase: 'map' | 'models' = 'map';
  private loadListener: ((tick: AssetLoadTick) => void) | null = null;
  private shaderKeepAliveGroup: THREE.Group | null = null;

  constructor(
    scene: THREE.Scene,
    renderer: THREE.WebGLRenderer,
    camera: THREE.PerspectiveCamera,
    env: EnvironmentManager,
  ) {
    this.scene = scene;
    this.renderer = renderer;
    this.camera = camera;
    this.env = env;
    this.scene.add(this.levelGroup);
  }

  private get skyReady(): Promise<void> { return this.env.skyReady; }
  private get terrainPbr() { return this.env.terrainPbr; }
  private set terrainPbr(v) { this.env.terrainPbr = v; }
  private fbmPixel(x: number, y: number, seed: number): number { return this.env.fbmPixel(x, y, seed); }

  updateRelayCore(elapsedSec: number): void {
    const relayHover = 4.60 + Math.sin(elapsedSec * 2.1) * 0.14;
    if (this.relayFloatNode) {
      this.relayFloatNode.position.y = relayHover;
      this.relayFloatNode.rotation.y = elapsedSec * 0.32;
    }
    if (this.relayArcsNode) {
      this.relayArcsNode.position.y = relayHover;
      this.relayArcsNode.rotation.y = elapsedSec * 2.15;
      const arcPulse = 0.94 + Math.sin(elapsedSec * 31.0) * 0.06;
      this.relayArcsNode.scale.setScalar(arcPulse);
    }
    if (this.relayLight) {
      this.relayLight.intensity = 7.5 + Math.sin(elapsedSec * 5.8) * 1.2;
    }
    if (this.coreHaloSprite) {
      const hScale = 4.8 + Math.sin(elapsedSec * 4.2) * 0.36;
      this.coreHaloSprite.scale.set(hScale, hScale, 1);
      this.coreHaloSprite.position.y = relayHover + 0.05;
    }
    if (this.coreSpireMesh) {
      (this.coreSpireMesh.material as THREE.MeshBasicMaterial).opacity =
        0.28 + Math.sin(elapsedSec * 5.2) * 0.05;
    }
  }

  private calibrateLoadedPbrMaterial(mat: THREE.Material, envMapIntensity: number): void {
    if (mat instanceof THREE.MeshStandardMaterial) {
      // Keep GLTFLoader emissiveIntensity / normalScale; only tune IBL response.
      mat.envMapIntensity = envMapIntensity;
    }
  }

  /** Lift resource-node albedo/emissive ~15% so dark rock bases read against terrain. */
  brightenResourceNodeMaterial(mat: THREE.Material): void {
    const brightness = 1.15;
    if (mat instanceof THREE.MeshStandardMaterial) {
      mat.color.multiplyScalar(brightness);
      if (mat.emissiveIntensity > 0 && mat.emissive.r + mat.emissive.g + mat.emissive.b > 0.001) {
        mat.emissiveIntensity *= brightness;
      }
      return;
    }
    if ('color' in mat && (mat as THREE.MeshBasicMaterial).color instanceof THREE.Color) {
      (mat as THREE.MeshBasicMaterial).color.multiplyScalar(brightness);
    }
  }


  private emitLoadTick(): void {
    if (!this.loadListener) return;
    let filesLoaded = 0;
    let bytesLoaded = 0;
    let bytesTotal = 0;
    let modelFilesLoaded = 0;
    let modelFilesTotal = 0;
    for (const [url, file] of this.loadFiles.entries()) {
      if (file.done) filesLoaded++;
      bytesLoaded += file.loaded;
      bytesTotal += Math.max(file.total, file.loaded);
      if (url.endsWith('.glb') && url !== LEVEL_GLB_URL) {
        modelFilesTotal++;
        if (file.done) modelFilesLoaded++;
      }
    }
    this.loadListener({
      phase: this.loadPhase,
      filesLoaded,
      filesTotal: this.loadFiles.size,
      bytesLoaded,
      bytesTotal,
      modelFilesLoaded,
      modelFilesTotal,
    });
  }

  private beginLoadFile(url: string): void {
    if (!this.loadFiles.has(url)) {
      this.loadFiles.set(url, { loaded: 0, total: 0, done: false });
    }
  }

  private updateLoadFile(url: string, loaded: number, total: number): void {
    const file = this.loadFiles.get(url) ?? { loaded: 0, total: 0, done: false };
    file.loaded = loaded;
    if (total > 0) file.total = total;
    this.loadFiles.set(url, file);
    this.emitLoadTick();
  }

  private finishLoadFile(url: string): void {
    const file = this.loadFiles.get(url) ?? { loaded: 0, total: 0, done: false };
    file.done = true;
    if (file.total <= 0) file.total = file.loaded;
    file.loaded = Math.max(file.loaded, file.total);
    this.loadFiles.set(url, file);
    this.emitLoadTick();
  }

  private loadTrackedTexture(url: string): THREE.Texture {
    this.beginLoadFile(url);
    let resolveReady: () => void = () => undefined;
    let rejectReady: (err: unknown) => void = () => undefined;
    const ready = new Promise<void>((resolve, reject) => {
      resolveReady = resolve;
      rejectReady = reject;
    });
    this.pendingTextureLoads.push(ready);
    return this.texLoader.load(
      url,
      () => {
        this.finishLoadFile(url);
        resolveReady();
      },
      (ev) => {
        this.updateLoadFile(url, ev.loaded, ev.total);
      },
      (err) => {
        rejectReady(new Error(`Failed to load texture ${url}: ${String(err)}`));
      },
    );
  }

  private loadPbrSet(
    _texLoader: THREE.TextureLoader,
    name: string,
    maxAniso: number,
  ): {
    map: THREE.Texture;
    normal: THREE.Texture;
    rough: THREE.Texture;
  } {
    const base = `/assets/textures/sector09/${name}`;
    const cfg = (tex: THREE.Texture, srgb: boolean) => {
      if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.RepeatWrapping;
      tex.anisotropy = maxAniso;
      return tex;
    };
    return {
      map: cfg(this.loadTrackedTexture(`${base}_albedo.png`), true),
      normal: cfg(this.loadTrackedTexture(`${base}_normal.png`), false),
      rough: cfg(this.loadTrackedTexture(`${base}_roughness.png`), false),
    };
  }

  private loadBakedMap(
    _texLoader: THREE.TextureLoader,
    filename: string,
    srgb: boolean,
  ): THREE.Texture {
    const tex = this.loadTrackedTexture(`/assets/textures/sector09/${filename}`);
    tex.flipY = false; // Align directly to glTF TEXCOORD_1 (LightMap UV2)
    tex.channel = 1;
    tex.wrapS = THREE.ClampToEdgeWrapping;
    tex.wrapT = THREE.ClampToEdgeWrapping;
    if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  private createRadialGlowTexture(innerRgba: string, midRgba: string, outerRgba: string): THREE.CanvasTexture {
    const size = 128;
    const cv = document.createElement('canvas');
    cv.width = cv.height = size;
    const ctx = cv.getContext('2d')!;
    const half = size * 0.5;
    const grad = ctx.createRadialGradient(half, half, 0, half, half, half);
    grad.addColorStop(0.0, innerRgba);
    grad.addColorStop(0.35, midRgba);
    grad.addColorStop(1.0, outerRgba);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }



  private loadGltf(url: string): Promise<GLTF> {
    const existing = this.gltfJobs.get(url);
    if (existing) return existing;
    this.beginLoadFile(url);
    const job = new Promise<GLTF>((resolve, reject) => {
      this.gltfLoader.load(
        url,
        (gltf) => {
          this.finishLoadFile(url);
          resolve(gltf);
        },
        (ev) => {
          this.updateLoadFile(url, ev.loaded, ev.total);
        },
        (err) => {
          this.gltfJobs.delete(url);
          reject(new Error(`Failed to load ${url}: ${String(err)}`));
        },
      );
    });
    this.gltfJobs.set(url, job);
    return job;
  }

  async loadAssets(): Promise<void> {
    await this.loadFactions(ALL_FACTIONS);
  }

  hasMatchupAssets(playerFaction: number, enemyFaction: number): boolean {
    return this.mapReady && this.hasFactionAssets(playerFaction) && this.hasFactionAssets(enemyFaction) && this.resourcePrefabs.size >= 3;
  }

  async loadMatchupAssets(
    playerFaction: number,
    enemyFaction: number,
    onProgress?: (tick: AssetLoadTick) => void,
  ): Promise<void> {
    await this.loadFactions([playerFaction, enemyFaction], onProgress);
  }

  private async loadFactions(
    factions: number[],
    onProgress?: (tick: AssetLoadTick) => void,
  ): Promise<void> {
    this.loadListener = onProgress ?? null;
    const sky = this.loadFiles.get(SKYBOX_URL);
    this.loadFiles.clear();
    if (sky) this.loadFiles.set(SKYBOX_URL, sky);
    this.loadPhase = this.mapReady ? 'models' : 'map';
    this.emitLoadTick();
    try {
      const mapJob = this.ensureMapAssets().then(() => {
        this.mapReady = true;
        this.loadPhase = 'models';
        this.emitLoadTick();
      });
      const modelJob = Promise.all([this.ensureSharedModels(), this.ensureFactionModels(factions)]);
      await Promise.all([mapJob, modelJob]);
    } finally {
      this.loadListener = null;
    }
  }

  async warmUnusedFactions(activeFactions: number[]): Promise<void> {
    const missing = ALL_FACTIONS.filter((f) => !activeFactions.includes(f));
    if (missing.length === 0) return;
    await this.ensureSharedModels();
    await this.ensureFactionModels(missing);
  }

  compileScene(): void {
    if (!this.shaderKeepAliveGroup) {
      this.shaderKeepAliveGroup = createShaderKeepAliveGroup();
      this.scene.add(this.shaderKeepAliveGroup);
    }

    const seen = new Set<THREE.Texture>();
    const warmObj = (root: THREE.Object3D) => {
      root.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (!mesh.isMesh || !mesh.material) return;
        const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        for (const m of mats) {
          const std = m as THREE.MeshStandardMaterial;
          for (const tex of [std.map, std.normalMap, std.roughnessMap, std.metalnessMap, std.emissiveMap, std.aoMap, std.lightMap]) {
            if (tex && !seen.has(tex)) {
              seen.add(tex);
              this.renderer.initTexture(tex);
            }
          }
        }
      });
    };

    const tempWarmGroup = new THREE.Group();
    tempWarmGroup.position.set(0, -500, 0);
    tempWarmGroup.scale.setScalar(0.0001);
    const attached = new Set<THREE.Object3D>();
    const stagePrefab = (obj: THREE.Object3D | undefined) => {
      if (!obj || obj.parent || attached.has(obj)) return;
      warmObj(obj);
      tempWarmGroup.add(obj);
      attached.add(obj);
    };

    warmObj(this.levelGroup);
    for (const p of this.modelPrefabs.values()) stagePrefab(p);
    for (const p of this.buildingPrefabs.values()) stagePrefab(p);
    for (const p of this.ruinPrefabs.values()) stagePrefab(p);
    for (const stages of this.stagePrefabs.values()) {
      for (const s of Object.values(stages)) stagePrefab(s);
    }
    for (const p of this.resourcePrefabs.values()) stagePrefab(p);
    for (const p of this.harvestPrefabs.values()) stagePrefab(p);
    for (const p of this.wreckPrefabs.values()) stagePrefab(p);

    this.scene.add(tempWarmGroup);
    this.renderer.compile(this.scene, this.camera);
    this.scene.remove(tempWarmGroup);
    for (const obj of attached) {
      tempWarmGroup.remove(obj);
    }
  }

  private hasFactionAssets(faction: number): boolean {
    const units = FACTION_UNIT_KINDS[faction] ?? [];
    const buildings = FACTION_BUILDING_KEYS[faction] ?? [];
    const harvest = FACTION_HARVEST_KEYS[faction] ?? [];
    return (
      units.every((kind) => this.modelPrefabs.has(kind)) &&
      buildings.every((key) => this.buildingPrefabs.has(key)) &&
      harvest.every((key) => this.harvestPrefabs.has(key))
    );
  }

  private async ensureMapAssets(): Promise<void> {
    if (!this.mapLoadPromise) {
      this.mapLoadPromise = this.loadMapAssets();
    }
    await this.mapLoadPromise;
  }

  private async loadMapAssets(): Promise<void> {
    const texLoader = this.texLoader;
    const maxAniso = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());

    const basinSet = this.loadPbrSet(texLoader, 'basin_deck', maxAniso);
    const plateauSet = this.loadPbrSet(texLoader, 'plateau_plate', maxAniso);
    const rampSet = this.loadPbrSet(texLoader, 'ramp_grate', maxAniso);
    const cliffSet = this.loadPbrSet(texLoader, 'basalt_cliff', maxAniso);
    this.terrainPbr = {
      basin: basinSet.map,
      plateau: plateauSet.map,
      ramp: rampSet.map,
      cliff: cliffSet.map,
      plateauNormal: plateauSet.normal,
      plateauRough: plateauSet.rough,
    };
    const dirtSet = this.loadPbrSet(texLoader, 'volcanic_dirt', maxAniso);
    const concreteSet = this.loadPbrSet(texLoader, 'struct_concrete', maxAniso);
    const steelSet = this.loadPbrSet(texLoader, 'struct_steel', maxAniso);

    const terrainAo = this.loadBakedMap(texLoader, 'sector09_terrain_ao.png', false);
    const terrainLm = this.loadBakedMap(texLoader, 'sector09_terrain_lightmap.png', true);
    const archAo = this.loadBakedMap(texLoader, 'sector09_arch_ao.png', false);
    const archLm = this.loadBakedMap(texLoader, 'sector09_arch_lightmap.png', true);
    const macroMap = this.loadBakedMap(texLoader, 'sector09_macro.png', true);
    const splatMap = this.loadBakedMap(texLoader, 'sector09_splat.png', false);

    const applyTerrainSplatAndMacro = (mat: THREE.MeshStandardMaterial) => {
      mat.customProgramCacheKey = () => 'sector09-terrain-splat-macro-v2';
      mat.onBeforeCompile = (shader) => {
        shader.uniforms.uMacroMap = { value: macroMap };
        shader.uniforms.uSplatMap = { value: splatMap };
        shader.uniforms.uDirtMap = { value: dirtSet.map };
        shader.uniforms.uPlatMap = { value: plateauSet.map };
        shader.uniforms.uBasinMap = { value: basinSet.map };
        shader.uniforms.uCliffMap = { value: cliffSet.map };
        shader.fragmentShader = shader.fragmentShader
          .replace(
            '#include <lightmap_pars_fragment>',
            `#include <lightmap_pars_fragment>
            uniform sampler2D uMacroMap;
            uniform sampler2D uSplatMap;
            uniform sampler2D uDirtMap;
            uniform sampler2D uPlatMap;
            uniform sampler2D uBasinMap;
            uniform sampler2D uCliffMap;`,
          )
          .replace(
            '#include <map_fragment>',
            `#include <map_fragment>
            #if defined(USE_LIGHTMAP) && defined(USE_MAP)
              vec4 splat = texture2D( uSplatMap, vLightMapUv );
              vec3 cDirt  = texture2D( uDirtMap,  vMapUv * 1.15 ).rgb;
              vec3 cPlat  = texture2D( uPlatMap,  vMapUv * 0.85 ).rgb;
              vec3 cBasin = texture2D( uBasinMap, vMapUv * 0.90 ).rgb;
              vec3 cCliff = texture2D( uCliffMap, vMapUv * 0.65 ).rgb;
              // Subtle height/contrast-biased blending so volcanic dirt settles into concrete seams
              float hDirt  = dot(cDirt,  vec3(0.3, 0.59, 0.11));
              float hPlat  = dot(cPlat,  vec3(0.3, 0.59, 0.11));
              float hBasin = dot(cBasin, vec3(0.3, 0.59, 0.11));
              float hCliff = dot(cCliff, vec3(0.3, 0.59, 0.11));
              vec4 hw = vec4(
                splat.r * (0.45 + hDirt),
                splat.g * (0.45 + hPlat),
                splat.b * (0.45 + hBasin),
                splat.a * (0.45 + hCliff)
              );
              float hwMax = max(max(hw.r, hw.g), max(hw.b, hw.a));
              hw = max(hw - vec4(hwMax * 0.35), vec4(0.0));
              hw /= max(1e-4, hw.r + hw.g + hw.b + hw.a);
              vec3 blended = cDirt * hw.r + cPlat * hw.g + cBasin * hw.b + cCliff * hw.a;
              diffuseColor.rgb = mix( diffuseColor.rgb, blended, 0.82 );
              vec4 macroSample = texture2D( uMacroMap, vLightMapUv );
              diffuseColor.rgb = mix( diffuseColor.rgb, macroSample.rgb, macroSample.a );
            #endif`,
          );
      };
    };

    const loadLevel = this.loadGltf(LEVEL_GLB_URL).then(async (gltf) => {
      await Promise.all([...this.pendingTextureLoads, this.skyReady]);
      const root = gltf.scene;
      const clonedMatCache = new Map<string, THREE.Material>();

      root.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mesh = obj as THREE.Mesh;
          const isTerrain = mesh.name.includes('Terrain');
          const isRampDeck = mesh.name.includes('RampDeck');
          if (mesh.name === 'RelayCore_Orb') {
            // Hide hard opaque sphere; soft additive plasma halo + ribbons + arcs form the core burst
            mesh.visible = false;
            return;
          }
          if (mesh.name.includes('RelayCore')) {
            mesh.geometry.computeVertexNormals();
          }
          mesh.receiveShadow = true;
          mesh.castShadow = !isTerrain;
          if (isTerrain || isRampDeck) {
            this.terrainRaycastMeshes.push(mesh);
          }

          const srcMats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          const hasUv1 = Boolean(mesh.geometry.attributes.uv1);
          const isHeroScanMesh = mesh.name.startsWith('HeroEnv_') && srcMats.some((m) => m instanceof THREE.MeshStandardMaterial && m.name.startsWith('HeroEnv_'));
          const outMats = srcMats.map((origMat) => {
            if (!(origMat instanceof THREE.MeshStandardMaterial)) return origMat;
            // Preserve embedded baked PBR textures from real 3D photogrammetry cliff/boulder scans
            if (isHeroScanMesh || origMat.name.startsWith('HeroEnv_')) {
              const scanKey = `SCAN_${origMat.name}`;
              const cachedScan = clonedMatCache.get(scanKey);
              if (cachedScan) return cachedScan;
              const sm = origMat.clone();
              sm.roughness = 0.90;
              sm.metalness = 0.05;
              sm.envMapIntensity = 0.68;
              if (sm.normalMap) sm.normalScale.set(1.25, 1.25);
              sm.needsUpdate = true;
              clonedMatCache.set(scanKey, sm);
              return sm;
            }
            const useLm = isTerrain || hasUv1;
            const cacheKey = `${origMat.name}_${isTerrain ? 'T' : useLm ? 'A' : 'P'}`;
            const cached = clonedMatCache.get(cacheKey);
            if (cached) return cached;

            const mat = origMat.clone();
            const aoTex = isTerrain ? terrainAo : archAo;
            const lmTex = isTerrain ? terrainLm : archLm;

            if (mat.name === 'BasinDeck') {
              mat.color.setHex(0xb4beca);
              mat.map = basinSet.map;
              mat.normalMap = basinSet.normal;
              mat.normalScale.set(1.15, 1.15);
              mat.roughnessMap = basinSet.rough;
              mat.roughness = 0.72;
              mat.metalness = 0.22;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.80;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 1.55 : 1.50;
                mat.envMapIntensity = 0.90;
              } else {
                mat.envMapIntensity = 1.05;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'PlateauPlate') {
              mat.color.setHex(0xffffff);
              mat.map = plateauSet.map;
              mat.normalMap = plateauSet.normal;
              mat.normalScale.set(1.08, 1.08);
              mat.roughnessMap = plateauSet.rough;
              mat.roughness = 0.88;
              mat.metalness = 0.12;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.82;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 2.08 : 1.88;
                mat.envMapIntensity = 0.88;
              } else {
                mat.envMapIntensity = 1.12;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'RampGrate') {
              mat.color.setHex(0xe8eef6);
              mat.map = rampSet.map;
              mat.normalMap = rampSet.normal;
              mat.normalScale.set(1.40, 1.40);
              mat.roughnessMap = rampSet.rough;
              mat.roughness = 0.54;
              mat.metalness = 0.52;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.72;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 2.15 : 2.15;
                mat.envMapIntensity = 1.48;
              } else {
                mat.envMapIntensity = 1.48;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'BasaltCliff' || mat.name === 'StructBasalt') {
              mat.color.setHex(0xffffff);
              mat.map = cliffSet.map;
              mat.normalMap = cliffSet.normal;
              mat.normalScale.set(1.50, 1.50);
              mat.roughnessMap = cliffSet.rough;
              mat.roughness = 0.94;
              mat.metalness = 0.05;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.84;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 1.72 : 1.55;
                mat.envMapIntensity = 0.70;
              } else {
                mat.envMapIntensity = 1.05;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'DirtGround') {
              mat.color.setHex(0xffffff);
              mat.map = dirtSet.map;
              mat.normalMap = dirtSet.normal;
              mat.normalScale.set(1.30, 1.30);
              mat.roughnessMap = dirtSet.rough;
              mat.roughness = 0.95;
              mat.metalness = 0.03;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.80;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.85;
                mat.envMapIntensity = 0.58;
              } else {
                mat.envMapIntensity = 0.98;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'StructConcrete') {
              mat.color.setHex(0xffffff);
              mat.map = concreteSet.map;
              mat.normalMap = concreteSet.normal;
              mat.normalScale.set(0.95, 0.95);
              mat.roughnessMap = concreteSet.rough;
              mat.roughness = 0.88;
              mat.metalness = 0.08;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.80;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.62;
                mat.envMapIntensity = 0.74;
              } else {
                mat.envMapIntensity = 1.15;
              }
              mat.needsUpdate = true;
            } else if (mat.name === 'StructSteel' || mat.name === 'StructTrim') {
              mat.color.setHex(mat.name === 'StructTrim' ? 0xe4eaf4 : 0xd0d8e4);
              mat.map = steelSet.map;
              mat.normalMap = steelSet.normal;
              mat.normalScale.set(0.90, 0.90);
              mat.roughnessMap = steelSet.rough;
              mat.roughness = mat.name === 'StructTrim' ? 0.52 : 0.60;
              mat.metalness = 0.72;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.76;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.62;
                mat.envMapIntensity = 1.24;
              } else {
                mat.envMapIntensity = 1.32;
              }
              mat.needsUpdate = true;
            } else if (mat.name === 'StructObsidian') {
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.78;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.45;
                mat.envMapIntensity = 1.15;
              } else {
                mat.envMapIntensity = 1.25;
              }
              mat.needsUpdate = true;
            } else if (mat.name === 'RelayObsidian') {
              mat.color.setHex(0x6c7c92);
              mat.map = cliffSet.map;
              mat.normalMap = cliffSet.normal;
              mat.normalScale.set(0.95, 0.95);
              mat.roughnessMap = cliffSet.rough;
              mat.roughness = 0.42;
              mat.metalness = 0.35;
              mat.envMapIntensity = 0.92;
              mat.needsUpdate = true;
            } else if (mat.name === 'GlowCyan') {
              mat.emissive.setRGB(0.06, 0.72, 1.0);
              mat.emissiveIntensity = 1.25;
              mat.toneMapped = false;
            } else if (mat.name === 'RelayArc') {
              mat.emissive.setRGB(0.22, 0.85, 1.0);
              mat.emissiveIntensity = 1.85;
              mat.toneMapped = false;
            } else if (mat.name === 'GlowAmber') {
              mat.emissiveIntensity = 2.6;
              mat.toneMapped = false;
            }

            clonedMatCache.set(cacheKey, mat);
            return mat;
          });

          mesh.material = Array.isArray(mesh.material) ? outMats : outMats[0];
          if (isTerrain || isRampDeck) {
            const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
            for (const mat of mats) this.applyArmoryPitCutout(mat);
          }
        }
      });

      this.relayFloatNode = root.getObjectByName('RelayCore_Float');
      this.relayArcsNode = root.getObjectByName('RelayCore_Arcs');
      this.levelGroup.add(root);

      // Soft feathered plasma orb burst (replaces hard opaque sphere!)
      const cyanGlowTex = this.createRadialGlowTexture(
        'rgba(245, 255, 255, 1.0)',
        'rgba(32, 200, 255, 0.62)',
        'rgba(8, 110, 180, 0.0)',
      );
      const haloMat = new THREE.SpriteMaterial({
        map: cyanGlowTex,
        color: 0x4cdbff,
        transparent: true,
        opacity: 0.92,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      this.coreHaloSprite = new THREE.Sprite(haloMat);
      this.coreHaloSprite.position.set(0, 4.6, 0);
      this.coreHaloSprite.scale.set(4.8, 4.8, 1);
      this.levelGroup.add(this.coreHaloSprite);

      // Soft tapered wispy cyan plasma ribbons (avoids hard straight laser-tube look)
      const spireTex = (() => {
        const cv = document.createElement('canvas');
        cv.width = 128;
        cv.height = 256;
        const ctx = cv.getContext('2d')!;
        const img = ctx.createImageData(128, 256);
        for (let y = 0; y < 256; y++) {
          const v = y / 255; // 0=top, 1=bottom
          const vert = Math.pow(Math.sin(Math.pow(1 - v, 0.62) * Math.PI), 1.35) * (1 - v * 0.25);
          const widthScale = 0.45 + 0.75 * v;
          for (let x = 0; x < 128; x++) {
            const u = ((x / 127) * 2 - 1) / widthScale;
            const horiz = Math.exp(-u * u * 4.2);
            const wisp = 0.55 + 0.45 * this.fbmPixel(x * 0.08, y * 0.04, 31.4);
            const a = Math.max(0, Math.min(1, vert * horiz * wisp));
            const i = (y * 128 + x) * 4;
            img.data[i] = Math.round(90 + 130 * horiz);
            img.data[i + 1] = Math.round(212 + 38 * horiz);
            img.data[i + 2] = 255;
            img.data[i + 3] = Math.round(a * 165);
          }
        }
        ctx.putImageData(img, 0, 0);
        const t = new THREE.CanvasTexture(cv);
        t.colorSpace = THREE.SRGBColorSpace;
        return t;
      })();
      const ribbonMat = new THREE.MeshBasicMaterial({
        map: spireTex,
        transparent: true,
        opacity: 0.30,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const spireGeo = new THREE.PlaneGeometry(3.2, 12.2);
      this.coreSpireMesh = new THREE.Mesh(spireGeo, ribbonMat);
      this.coreSpireMesh.position.set(0, 7.6, 0);
      this.levelGroup.add(this.coreSpireMesh);
      const ribbonB = new THREE.Mesh(spireGeo, ribbonMat);
      ribbonB.position.set(0, 7.6, 0);
      ribbonB.rotation.y = Math.PI * 0.5;
      this.levelGroup.add(ribbonB);
      const ribbonC = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 10.8), ribbonMat);
      ribbonC.position.set(0, 7.2, 0);
      ribbonC.rotation.y = Math.PI * 0.25;
      this.levelGroup.add(ribbonC);

      // Crisp pinpoint ivory-amber lantern cores merged into a single THREE.Points (56 draw calls -> 1)
      const amberGlowTex = this.createRadialGlowTexture(
        'rgba(255, 246, 212, 0.98)',
        'rgba(255, 164, 58, 0.52)',
        'rgba(255, 92, 14, 0.0)',
      );
      const lanternPos: number[] = [];
      const addAmberHalo = (x: number, y: number, z: number, _scale: number) => {
        lanternPos.push(x, y, z);
      };
      const invS2 = 0.70710678;
      for (const sx of [-1, 1]) {
        for (const sy of [-1, 1]) {
          const ux = sx * invS2;
          const uy = sy * invS2;
          const tx = -uy;
          const ty = ux;
          for (const sideS of [-1, 1]) {
            addAmberHalo(ux * 19.88 + tx * sideS * 4.60, 1.24, uy * 19.88 + ty * sideS * 4.60, 0.72);
            addAmberHalo(ux * 26.00 + tx * sideS * 4.60, 2.84, uy * 26.00 + ty * sideS * 4.60, 0.68);
            addAmberHalo(ux * 32.12 + tx * sideS * 4.60, 4.44, uy * 32.12 + ty * sideS * 4.60, 0.74);
          }
        }
        for (const lz of [-13.0, -7.8, -2.6, 2.6, 7.8, 13.0]) {
          addAmberHalo(sx * 32.0, 4.92, lz, 0.70);
        }
        for (const sy of [-1, 1]) {
          for (const lx of [22.0, 29.0, 36.0, 43.0, 50.0]) {
            addAmberHalo(sx * lx, 4.92, sy * 36.5, 0.66);
          }
        }
      }
      const lanternGeo = new THREE.BufferGeometry();
      lanternGeo.setAttribute('position', new THREE.Float32BufferAttribute(lanternPos, 3));
      const lanternMat = new THREE.PointsMaterial({
        map: amberGlowTex,
        size: 0.72,
        sizeAttenuation: true,
        transparent: true,
        opacity: 0.92,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      this.levelGroup.add(new THREE.Points(lanternGeo, lanternMat));

      this.renderer.shadowMap.needsUpdate = true;
    });

    await Promise.all([loadLevel, Promise.all(this.pendingTextureLoads), this.skyReady]);
  }

  private async ensureSharedModels(): Promise<void> {
    if (!this.sharedModelsPromise) {
      this.sharedModelsPromise = this.loadSharedModels();
    }
    await this.sharedModelsPromise;
  }

  private async loadSharedModels(): Promise<void> {
    await Promise.all(
      Object.entries(RESOURCE_MODEL_PATHS).map(async ([key, url]) => {
        const gltf = await this.loadGltf(url);
        const seenMats = new Set<THREE.Material>();
        gltf.scene.traverse((obj) => {
          if ((obj as THREE.Mesh).isMesh) {
            const m = obj as THREE.Mesh;
            const mats = Array.isArray(m.material) ? m.material : [m.material];
            const isTransparent = mats.some((mat) => mat.transparent === true);
            m.castShadow = !isTransparent;
            m.receiveShadow = !isTransparent;
            for (const mat of mats) {
              if (seenMats.has(mat)) continue;
              seenMats.add(mat);
              this.calibrateLoadedPbrMaterial(mat, 1.28);
              this.brightenResourceNodeMaterial(mat);
            }
          }
        });
        this.resourcePrefabs.set(Number(key), gltf.scene);
      }),
    );
  }

  private async ensureFactionModels(factions: number[]): Promise<void> {
    const unique = [...new Set(factions)];
    const jobs: Promise<void>[] = [];
    for (const faction of unique) {
      for (const kind of FACTION_UNIT_KINDS[faction] ?? []) {
        jobs.push(this.loadUnitModel(kind));
      }
      for (const key of FACTION_BUILDING_KEYS[faction] ?? []) {
        jobs.push(this.loadBuildingModel(key));
        jobs.push(this.loadRuinModel(key));
        jobs.push(this.loadStageModels(key));
      }
      for (const key of FACTION_HARVEST_KEYS[faction] ?? []) {
        jobs.push(this.loadHarvestModel(key));
      }
    }
    await Promise.all(jobs);
  }

  /** Lift dark Xenovir chitin so forward units and harvesters read clearly against Sector 09. */
  private brightenXenovirUnitMaterial(mat: THREE.Material, kind: number): void {
    if (!(mat instanceof THREE.MeshStandardMaterial)) return;
    const isVesper = kind === UnitKind.VesperSlinger;
    const mult = isVesper ? 1.65 : 2.05;
    mat.color.multiplyScalar(mult);
    mat.envMapIntensity = 2.15;
    mat.roughness = Math.min(mat.roughness, 0.55);
    mat.metalness = Math.min(mat.metalness, 0.35);
    const hasEmissive =
      Boolean(mat.emissiveMap) ||
      (mat.emissiveIntensity > 0 && mat.emissive.r + mat.emissive.g + mat.emissive.b > 0.001);
    if (hasEmissive) {
      mat.emissiveIntensity = Math.max(mat.emissiveIntensity * 1.6, 0.9);
    } else {
      mat.emissive.setHex(0x2d1646);
      mat.emissiveIntensity = 0.55;
    }
    mat.needsUpdate = true;
  }

  private async loadUnitModel(kind: number): Promise<void> {
    if (this.modelPrefabs.has(kind)) return;
    const url = MODEL_PATHS[kind];
    if (!url) throw new Error(`Missing unit model path for kind ${kind}`);
    const gltf = await this.loadGltf(url);
    const disableShadow = kind === UnitKind.RazorMite || isHarvesterKind(kind);
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        m.castShadow = !disableShadow && (m.name === 'Torso' || m.name === 'Chassis' || m.name === 'Cockpit' || m.name === 'Body' || m.name === 'Hull' || m.name === 'Bell');
        m.receiveShadow = true;
        if (m.material instanceof THREE.MeshStandardMaterial) {
          this.calibrateLoadedPbrMaterial(m.material, 1.32);
          if (
            kind === UnitKind.NyxLasher ||
            kind === UnitKind.VesperSlinger ||
            kind === UnitKind.MawLeviathan ||
            kind === UnitKind.VeilCantor ||
            kind === UnitKind.UmbraBombard ||
            kind === UnitKind.SporeForager
          ) {
            this.brightenXenovirUnitMaterial(m.material, kind);
          }
          const maxAniso = this.renderer.capabilities.getMaxAnisotropy();
          for (const tex of [m.material.map, m.material.normalMap, m.material.roughnessMap]) {
            if (tex) {
              tex.anisotropy = maxAniso;
              tex.needsUpdate = true;
            }
          }
        }
      }
    });
    gltf.scene.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(gltf.scene);
    this.modelBounds.set(kind, {
      min: box.min.clone(),
      size: box.getSize(new THREE.Vector3()),
      center: box.getCenter(new THREE.Vector3()),
    });
    this.modelPrefabs.set(kind, gltf.scene);
    this.modelAnimations.set(kind, gltf.animations || []);
  }

  private async loadBuildingModel(key: string): Promise<void> {
    if (this.buildingPrefabs.has(key)) return;
    const url = BUILDING_MODEL_PATHS[key];
    if (!url) throw new Error(`Missing building model path for ${key}`);
    const gltf = await this.loadGltf(url);
    const maxAniso = this.renderer.capabilities.getMaxAnisotropy();
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        const forgeFx = key === 'axiom_forge' && isAxiomForgeFxMesh(m);
        m.castShadow = !forgeFx;
        m.receiveShadow = !forgeFx;
        const mats = Array.isArray(m.material) ? m.material : [m.material];
        for (const mat of mats) {
          this.calibrateLoadedPbrMaterial(mat, 1.38);
          if (mat instanceof THREE.MeshStandardMaterial) {
            for (const tex of [mat.map, mat.normalMap, mat.roughnessMap, mat.metalnessMap, mat.emissiveMap]) {
              if (tex) {
                tex.anisotropy = maxAniso;
                tex.minFilter = THREE.LinearMipmapLinearFilter;
                tex.needsUpdate = true;
              }
            }
            if (mat.normalMap) {
              mat.normalScale.set(1.25, 1.25);
            }
            if (key === 'axiom_hq') {
              if (mat.name === 'Axiom_CyanGlow') {
                mat.emissiveIntensity = 1.55;
              } else if (mat.name === 'Axiom_NodeCyan') {
                mat.emissiveIntensity = 1.42;
              }
            }
            if (key.startsWith('vanguard_') && isLeftoverVanguardCyanMaterial(mat.name, false)) {
              mat.color.setHex(0xff9d2e);
              mat.emissive.setHex(0xff9d2e);
            }
          }
        }
      }
    });
    this.buildingPrefabs.set(key, gltf.scene);
    this.buildingAnimations.set(key, gltf.animations || []);
  }

  private async loadOptionalStageModel(url: string): Promise<THREE.Group | undefined> {
    try {
      const gltf = await this.loadGltf(url);
      gltf.scene.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = obj as THREE.Mesh;
          const mats = Array.isArray(m.material) ? m.material : [m.material];
          const translucent = mats.some((mat) => mat.transparent || mat.opacity < 0.999);
          // Cyan hologram shells should not stamp opaque shadows or receive them.
          m.castShadow = !translucent;
          m.receiveShadow = !translucent;
          for (const mat of mats) {
            this.calibrateLoadedPbrMaterial(mat, 1.38);
            if (
              url.includes('vanguard_') &&
              mat instanceof THREE.MeshStandardMaterial &&
              isLeftoverVanguardCyanMaterial(mat.name, true)
            ) {
              mat.color.setHex(0x4d5560);
              mat.emissive.setHex(0xff9d2e);
              mat.emissiveIntensity = Math.min(mat.emissiveIntensity || 1, 0.85);
            }
          }
        }
      });
      return gltf.scene;
    } catch {
      return undefined;
    }
  }

  private async loadRuinModel(key: string): Promise<void> {
    if (this.ruinPrefabs.has(key)) return;
    const url = stateMeshPath(key, 'ruin');
    if (!url) return;
    const scene = await this.loadOptionalStageModel(url);
    if (scene) this.ruinPrefabs.set(key, scene);
  }

  private async loadStageModels(key: string): Promise<void> {
    if (this.stagePrefabs.has(key)) return;
    const entry: Partial<Record<'construct_early' | 'construct_mid' | 'damaged' | 'ruin', THREE.Group>> = {};
    for (const stage of ['construct_early', 'construct_mid', 'damaged'] as const) {
      const url = stateMeshPath(key, stage);
      if (!url) continue;
      const scene = await this.loadOptionalStageModel(url);
      if (scene) entry[stage] = scene;
    }
    this.stagePrefabs.set(key, entry);
  }

  /** Punch terrain holes over completed Drop Armory stairwells. */
  setArmoryPits(buildings: Iterable<RenderedBuildingInfo>): void {
    let count = 0;
    for (const b of buildings) {
      if (count >= DROP_ARMORY_MAX_PITS) break;
      if (b.kind !== BuildingKind.DropArmory || b.constructProgress < 0.999) continue;
      const facing = b.team === 0 ? 1 : -1;
      this.pitUniforms.uPitA.value[count].set(b.x, b.y, facing, DROP_ARMORY_DOOR_Z * b.radius);
      this.pitUniforms.uPitB.value[count].set(
        DROP_ARMORY_PIT_ALONG_MIN * b.radius,
        DROP_ARMORY_PIT_ALONG_MAX * b.radius,
        DROP_ARMORY_PIT_HALF_W * b.radius,
        b.z,
      );
      count++;
    }
    this.pitUniforms.uPitCount.value = count;
  }

  applyArmoryPitCutout(mat: THREE.Material, pad = 0): void {
    if (this.pitMaterials.has(mat)) return;
    this.pitMaterials.add(mat);
    const prevCompile = mat.onBeforeCompile;
    const prevKey = mat.customProgramCacheKey.bind(mat);
    mat.customProgramCacheKey = () => `${prevKey()}|armory-pit-v2|${pad}`;
    mat.onBeforeCompile = (shader, renderer) => {
      prevCompile.call(mat, shader, renderer);
      shader.uniforms.uPitCount = this.pitUniforms.uPitCount;
      shader.uniforms.uPitA = this.pitUniforms.uPitA;
      shader.uniforms.uPitB = this.pitUniforms.uPitB;
      shader.uniforms.uPitPad = { value: pad };
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 vArmoryPitWorldPos;')
        .replace(
          '#include <project_vertex>',
          '#include <project_vertex>\nvArmoryPitWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;',
        );
      shader.fragmentShader = shader.fragmentShader
        .replace(
          '#include <common>',
          `#include <common>
varying vec3 vArmoryPitWorldPos;
uniform int uPitCount;
uniform float uPitPad;
uniform vec4 uPitA[${DROP_ARMORY_MAX_PITS}];
uniform vec4 uPitB[${DROP_ARMORY_MAX_PITS}];`,
        )
        .replace(
          'void main() {',
          `void main() {
	for (int i = 0; i < ${DROP_ARMORY_MAX_PITS}; i++) {
		if (i >= uPitCount) break;
		vec4 a = uPitA[i];
		vec4 b = uPitB[i];
		float along = (vArmoryPitWorldPos.x - a.x) * a.z;
		float lat = (vArmoryPitWorldPos.z - a.y) * a.z - a.w;
		float pad = b.z * uPitPad;
		if (along >= b.x - pad && along <= b.y + pad && abs(lat) <= b.z + pad && vArmoryPitWorldPos.y <= b.w + 0.55) {
			discard;
		}
	}`,
        );
    };
    mat.needsUpdate = true;
  }

  async loadWreckModels(factions: number[] = ALL_FACTIONS): Promise<void> {
    const kinds = new Set<number>();
    for (const faction of factions) {
      for (const kind of FACTION_UNIT_KINDS[faction] ?? []) {
        if (WRECK_MODEL_PATHS[kind]) kinds.add(kind);
      }
    }
    await Promise.all([...kinds].map((kind) => this.loadWreckModel(kind)));
  }

  compileWreckShaders(): void {
    if (this.wreckPrefabs.size === 0) return;
    const tempWarmGroup = new THREE.Group();
    tempWarmGroup.position.set(0, -500, 0);
    tempWarmGroup.scale.setScalar(0.0001);
    const attached: THREE.Object3D[] = [];
    for (const prefab of this.wreckPrefabs.values()) {
      if (prefab.parent) continue;
      tempWarmGroup.add(prefab);
      attached.push(prefab);
    }
    this.scene.add(tempWarmGroup);
    this.renderer.compile(this.scene, this.camera);
    this.scene.remove(tempWarmGroup);
    for (const obj of attached) tempWarmGroup.remove(obj);
  }

  private async loadWreckModel(kind: number): Promise<void> {
    if (this.wreckPrefabs.has(kind)) return;
    const url = WRECK_MODEL_PATHS[kind];
    if (!url) return;
    const gltf = await this.loadGltf(url);
    const maxAniso = this.renderer.capabilities.getMaxAnisotropy();
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        const mats = Array.isArray(m.material) ? m.material : [m.material];
        const puddle = isWreckPuddleMesh(m);
        const translucent = mats.some((mat) => !!mat && isWreckTranslucentMaterial(mat));
        m.castShadow = !puddle && !translucent;
        m.receiveShadow = !puddle && !translucent;
        if (puddle) configureWreckPuddleMesh(m);
        for (const mat of mats) {
          this.calibrateLoadedPbrMaterial(mat, 1.22);
          if (puddle) {
            mat.transparent = true;
            mat.depthWrite = false;
          } else if (isWreckTranslucentMaterial(mat)) {
            // Keep authored BLEND parts such as Vesper tentacles translucent.
            mat.transparent = true;
            mat.depthWrite = false;
          } else {
            // TRELLIS wrecks ship RGBA albedos. Keep the body opaque at rest so
            // unused texel alpha cannot punch holes before the fade starts.
            mat.transparent = false;
            mat.opacity = 1;
            mat.depthWrite = true;
            mat.alphaTest = 0;
            if (kind === UnitKind.NyxLasher || kind === UnitKind.MawLeviathan) {
              this.brightenXenovirUnitMaterial(mat, kind);
            }
          }
          if (mat instanceof THREE.MeshStandardMaterial) {
            for (const tex of [mat.map, mat.normalMap, mat.roughnessMap, mat.metalnessMap, mat.emissiveMap]) {
              if (tex) {
                tex.anisotropy = maxAniso;
                tex.needsUpdate = true;
              }
            }
          }
        }
      }
    });
    gltf.scene.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(gltf.scene);
    this.wreckBounds.set(kind, {
      min: box.min.clone(),
      size: box.getSize(new THREE.Vector3()),
      center: box.getCenter(new THREE.Vector3()),
    });
    this.wreckPrefabs.set(kind, gltf.scene);
  }

  private async loadHarvestModel(key: string): Promise<void> {
    if (this.harvestPrefabs.has(key)) return;
    const url = HARVEST_MODEL_PATHS[key];
    if (!url) throw new Error(`Missing harvest model path for ${key}`);
    const gltf = await this.loadGltf(url);
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        m.castShadow = true;
        m.receiveShadow = true;
        if (m.material instanceof THREE.MeshStandardMaterial) {
          m.material.envMapIntensity = 1.2;
        }
      }
    });
    this.harvestPrefabs.set(key, gltf.scene);
  }


}
