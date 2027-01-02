import * as THREE from 'three';
import {
  Faction,
  PROJ_STRIDE,
  TURRET_SHOT_BASTION,
  TURRET_SHOT_SPINE,
  UNIT_STRIDE,
  UnitKind,
} from '../../simBridge';
import {
  createCrackDecalMaterial,
  createFireVolumeMaterial,
  createSmokeVolumeMaterial,
  createTendrilMaterial,
  createTendrilTubeMaterial,
} from '../t3Vfx/shaders';
import { makeGlowTexture, makePlasmaTexture, makeSmokeTexture, makeSparkTexture } from '../t3Vfx/textures';
import {
  createClawTrailMaterial,
  createCyanCrackMaterial,
  createCyanStarburstMaterial,
  createGoldOrbitMaterial,
  createActiveHexShieldMaterial,
  createHexShieldMaterial,
  createLightningBeamMaterial,
  createLightningRingMaterial,
  createMagentaRingMaterial,
  createMawHaloMaterial,
  createMuzzleFlashMaterial,
  createPlasmaGlobMaterial,
  createThrusterMaterial,
} from './shaders';
import { getPlateTextures, type PlateTextureKey } from '../plateVfx/plateTextures';
import { PlateFxPool, placeBeamQuad } from '../plateVfx/plateFxPool';
import { getPlateAtlases, type PlateAtlasId } from '../plateVfx/plateAtlases';

export const STATUS_SLOW = 1;
export const STATUS_DOT = 2;
export const STATUS_ENEMY_BLOOM = 4;
export const STATUS_PHALANX = 8;
export const STATUS_SANCTUARY = 16;
export const STATUS_RELAY = 32;
export const STATUS_FARADAY = 64;
export const STATUS_BLOOM = 128;
export const STATUS_SHIELD = 256;

export const PROJ_KIND_BASTION = TURRET_SHOT_BASTION;
export const PROJ_KIND_SPINE = TURRET_SHOT_SPINE;

interface TimedFx {
  root: THREE.Object3D;
  life: number;
  maxLife: number;
  fade: boolean;
  spin: number;
  grow: number;
  mats: THREE.Material[];
  active: boolean;
}

interface Particle {
  sprite: THREE.Sprite;
  vx: number;
  vy: number;
  vz: number;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
  rise: number;
  drag: number;
  baseOpacity: number;
  active: boolean;
}

interface Debris {
  mesh: THREE.Mesh;
  vx: number;
  vy: number;
  vz: number;
  rx: number;
  ry: number;
  rz: number;
  life: number;
  active: boolean;
}

interface LiveProj {
  root: THREE.Group;
  kind: number;
  trail: THREE.Sprite[];
  trailIdx: number;
  bastionBody: THREE.Mesh;
  bastionHaze: THREE.Sprite;
  cyanGlob: THREE.Mesh;
  cyanHalo: THREE.Sprite;
  magGlob: THREE.Mesh;
  magHalo: THREE.Sprite;
}

interface StatusRig {
  id: number;
  group: THREE.Group;
  shield: THREE.Mesh;
  shieldMat: THREE.ShaderMaterial;
  phalanx: THREE.Mesh;
  phalanxMat: THREE.ShaderMaterial;
  slowPool: THREE.Mesh;
  slowMat: THREE.ShaderMaterial;
  slowDecal: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>;
  tendrils: THREE.Group;
  tendrilMats: THREE.ShaderMaterial[];
  arcs: THREE.Group;
  arcMats: THREE.ShaderMaterial[];
  orbits: THREE.Group;
  orbitMats: THREE.ShaderMaterial[];
  motes: THREE.Sprite[];
  active: boolean;
}

interface ClawSlot {
  mesh: THREE.Mesh;
  core: THREE.Mesh;
  mat: THREE.ShaderMaterial;
  coreMat: THREE.ShaderMaterial;
  geo: THREE.BufferGeometry;
  coreGeo: THREE.BufferGeometry;
  active: boolean;
}

interface ShieldSlot {
  mesh: THREE.Mesh;
  mat: THREE.ShaderMaterial;
  active: boolean;
}

interface RibbonSlot {
  group: THREE.Group;
  mesh: THREE.Mesh;
  core: THREE.Mesh;
  mat: THREE.ShaderMaterial;
  coreMat: THREE.ShaderMaterial;
  geo: THREE.BufferGeometry;
  coreGeo: THREE.BufferGeometry;
  active: boolean;
}

const MAX_FX = 192;
const MAX_PARTICLES = 380;
const MAX_DEBRIS = 40;
const MAX_TRAIL = 18;
const MAX_STATUS = 72;
const MAX_LIVE_PROJ = 48;

export class T12VfxSystem {
  private readonly scene: THREE.Scene;
  private readonly particleGroup = new THREE.Group();
  private readonly debrisGroup = new THREE.Group();
  private readonly trailGroup = new THREE.Group();
  private readonly fx: TimedFx[] = [];
  private readonly particles: Particle[] = [];
  private readonly debris: Debris[] = [];
  private readonly liveProj = new Map<number, LiveProj>();
  private readonly liveProjPool: LiveProj[] = [];
  private readonly statusRigs: StatusRig[] = [];
  private readonly statusById = new Map<number, StatusRig>();
  private readonly seenProj = new Set<number>();
  private readonly seenStatus = new Set<number>();
  private readonly lastShieldRatio = new Map<number, number>();
  private readonly shieldFlashUntil = new Map<number, number>();
  private readonly seenUnits = new Set<number>();
  private previewBoost = false;
  private readonly up = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();
  private readonly tmpPos = new THREE.Vector3();
  private readonly tmpTan = new THREE.Vector3();
  private readonly tmpSide = new THREE.Vector3();
  private readonly tmpQuat = new THREE.Quaternion();
  private readonly sphereGeo = new THREE.SphereGeometry(1, 20, 14);
  private readonly cylGeo = new THREE.CylinderGeometry(1, 1, 1, 10, 1, true);
  private readonly coneGeo = new THREE.ConeGeometry(1, 1, 10, 1, true);
  private readonly planeGeo = new THREE.PlaneGeometry(2, 2);
  private readonly torusGeo = new THREE.TorusGeometry(1, 0.022, 8, 72);
  private readonly debrisGeo = new THREE.TetrahedronGeometry(0.08, 0);
  private readonly shieldPlateGeo = new THREE.SphereGeometry(1, 40, 28, -1.55, 3.1, 0.12, 2.42);
  private readonly bastionShellGeo = new THREE.CylinderGeometry(0.06, 0.075, 0.26, 8);
  private readonly glowTex: THREE.CanvasTexture;
  private readonly plateTex = getPlateTextures();
  private readonly plateAtlases = getPlateAtlases();
  private readonly smokeTex: THREE.CanvasTexture;
  private readonly plasmaTex: THREE.CanvasTexture;
  private readonly sparkTex: THREE.CanvasTexture;
  private readonly debrisMat: THREE.MeshStandardMaterial;
  private readonly shellMat: THREE.MeshStandardMaterial;
  private platePool!: PlateFxPool;
  private readonly clawPool: ClawSlot[] = [];
  private readonly shieldPool: ShieldSlot[] = [];
  private readonly ribbonPool: RibbonSlot[] = [];
  private elapsed = 0;
  private fxCursor = 0;
  private particleCursor = 0;
  private debrisCursor = 0;

  constructor(scene: THREE.Scene) {
    this.scene = scene;
    this.glowTex = makeGlowTexture();
    this.smokeTex = makeSmokeTexture();
    this.plasmaTex = makePlasmaTexture();
    this.sparkTex = makeSparkTexture();
    this.debrisMat = new THREE.MeshStandardMaterial({ color: 0x6a6258, roughness: 0.86, metalness: 0.12 });
    this.shellMat = new THREE.MeshStandardMaterial({ color: 0xb7b1a4, metalness: 0.82, roughness: 0.28 });
    this.particleGroup.name = 't12ParticlePool';
    this.particleGroup.visible = false;
    this.debrisGroup.name = 't12DebrisPool';
    this.debrisGroup.visible = false;
    this.trailGroup.name = 't12TrailPool';
    this.trailGroup.visible = false;
    this.scene.add(this.particleGroup, this.debrisGroup, this.trailGroup);
    for (let i = 0; i < MAX_FX; i++) this.fx.push(this.makeFxSlot());
    for (let i = 0; i < MAX_PARTICLES; i++) this.particles.push(this.makeParticle());
    for (let i = 0; i < MAX_DEBRIS; i++) this.debris.push(this.makeDebris());
    for (let i = 0; i < MAX_LIVE_PROJ; i++) this.liveProjPool.push(this.makeLiveProjShell());
    for (let i = 0; i < MAX_STATUS; i++) this.statusRigs.push(this.makeStatusRig(i));
    this.platePool = new PlateFxPool(this.planeGeo, 64, 32, 32);
    for (let i = 0; i < 8; i++) this.clawPool.push(this.makeClawSlot());
    for (let i = 0; i < 6; i++) this.shieldPool.push(this.makeShieldSlot());
    for (let i = 0; i < 72; i++) this.ribbonPool.push(this.makeRibbonSlot());
    void this.plateTex.load();
  }

  private plateMap(key: PlateTextureKey): THREE.Texture | undefined {
    return this.plateTex.get(key);
  }

  private spawnPlateBillboard(
    key: PlateTextureKey,
    x: number,
    y: number,
    z: number,
    scale: number,
    life: number,
    additive = true,
  ): void {
    const map = this.plateMap(key);
    if (!map) return;
    const pooled = this.platePool.acquireSprite(map, additive);
    if (!pooled) return;
    const plasma = key === 'plasmaCyan' || key === 'plasmaCyanB';
    pooled.mat.toneMapped = !plasma;
    pooled.mat.color.setRGB(plasma ? 1.15 : 1.4, plasma ? 1.15 : 1.4, plasma ? 1.15 : 1.4);
    pooled.mat.opacity = plasma ? 0.82 : 0.96;
    pooled.mat.userData.baseOpacity = pooled.mat.opacity;
    pooled.sprite.position.set(x, y, z);
    pooled.sprite.scale.setScalar(scale);
    pooled.sprite.layers.set(plasma ? 1 : 0);
    this.addFx(pooled.sprite, life, [pooled.mat]);
  }

  private atlasMap(atlas: PlateAtlasId, frame: string): THREE.Texture | undefined {
    return this.plateAtlases.get(atlas, frame);
  }

  private spawnAtlasBillboard(
    atlas: PlateAtlasId,
    frame: string,
    x: number,
    y: number,
    z: number,
    scale: number,
    life: number,
    additive = true,
  ): boolean {
    const map = this.atlasMap(atlas, frame);
    if (!map) return false;
    const pooled = this.platePool.acquireSprite(map, additive);
    if (!pooled) return false;
    pooled.mat.color.setRGB(1.85, 1.85, 1.85);
    pooled.mat.opacity = 1;
    pooled.mat.toneMapped = false;
    pooled.mat.userData.baseOpacity = 1;
    pooled.sprite.position.set(x, y, z);
    pooled.sprite.scale.setScalar(scale);
    this.addFx(pooled.sprite, life, [pooled.mat], { fade: false });
    return true;
  }

  private spawnAtlasBeam(
    atlas: PlateAtlasId,
    frame: string,
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    width: number,
    life: number,
  ): boolean {
    const map = this.atlasMap(atlas, frame);
    if (!map) return false;
    const pooled = this.platePool.acquireBeam(map);
    if (!pooled) return false;
    placeBeamQuad(pooled.mesh, x0, y0, z0, x1, y1, z1, width);
    this.addFx(pooled.mesh, life, [pooled.mat], { fade: false });
    return true;
  }

  private spawnPlateDecal(
    key: PlateTextureKey,
    x: number,
    z: number,
    y: number,
    radius: number,
    life: number,
  ): void {
    const map = this.plateMap(key);
    if (!map) return;
    const pooled = this.platePool.acquireDecal(map);
    if (!pooled) return;
    pooled.mat.color.setRGB(1.35, 1.35, 1.35);
    pooled.mesh.rotation.x = -Math.PI / 2;
    pooled.mesh.position.set(x, z + 0.055, y);
    pooled.mesh.scale.setScalar(radius);
    this.addFx(pooled.mesh, life, [pooled.mat], { grow: 0.06 });
  }

  spawnVectorShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const muzzle = this.offsetAlong(x, y, tx, ty, 0.7);
    this.spawnLightningLance(muzzle.x, z + 0.62, muzzle.z, tx, tz + 0.18, ty, 0.55, 0.17, true);
    this.spawnCyanStarburst(tx, tz, ty, 2.15, 0.75);
    this.spawnCyanCrack(tx, tz, ty, 3.35, 1.15);
    this.spawnPlateDecal('crackAxiom', tx, tz, ty, 3.7, 1.15);
    this.spawnPlateBillboard('lightningBolt', (muzzle.x + tx) * 0.5, (z + tz) * 0.5 + 0.55, (muzzle.z + ty) * 0.5, 3.35, 0.5);
    this.spawnParticle(tx, tz + 0.14, ty, 0x7af6ff, 0.22, 0.4, 0.24, true);
    this.spawnMuzzle(muzzle.x, z + 0.58, muzzle.z, false, 0.72);
    this.spawnPlateBillboard('muzzleCyan', muzzle.x, z + 0.58, muzzle.z, 1.15, 0.32);
    this.spawnSparks(tx, tz + 0.2, ty, 0x4ec8e8, 5);
  }

  spawnTesseraShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const tmuzzle = this.offsetAlong(x, y, tx, ty, 0.85);
    this.spawnLightningLance(tmuzzle.x, z + 0.78, tmuzzle.z, tx, tz + 0.4, ty, 0.55, 0.16, true);
    this.spawnCyanStarburst(tx, tz, ty, 2.05, 0.75);
    this.spawnCyanCrack(tx, tz, ty, 3.4, 1.15);
    this.spawnPlateDecal('crackTessera', tx, tz, ty, 3.4, 1.15);
    this.spawnPlateBillboard('lightningBolt', (tmuzzle.x + tx) * 0.5, z + 0.62, (tmuzzle.z + ty) * 0.5, 3.25, 0.5);
    this.spawnParticle(tx, tz + 0.14, ty, 0x7af6ff, 0.22, 0.4, 0.24, true);
    this.spawnMuzzle(tmuzzle.x, z + 0.72, tmuzzle.z, false, 0.78);
    this.spawnPlateBillboard('muzzleCyan', tmuzzle.x, z + 0.72, tmuzzle.z, 1.2, 0.32);
  }

  spawnTesseraAura(x: number, z: number, y: number): void {
    this.spawnLightningLoop(x, z, y, 2.85, 1.05);
    this.spawnPlateDecal('crackTessera', x, z, y, 4.15, 1.05);
    this.spawnGoldOrbits(x, z + 1.15, y, 1.72, 1.1);
  }

  spawnGoldOrbitsPublic(x: number, y: number, z: number, radius: number, life: number): void {
    this.spawnGoldOrbits(x, y, z, radius, life);
  }

  spawnPlateBillboardPublic(
    key: PlateTextureKey,
    x: number,
    y: number,
    z: number,
    scale: number,
    life: number,
    additive = true,
  ): void {
    this.spawnPlateBillboard(key, x, y, z, scale, life, additive);
  }

  spawnPlateDecalPublic(
    key: PlateTextureKey,
    x: number,
    z: number,
    y: number,
    radius: number,
    life: number,
  ): void {
    this.spawnPlateDecal(key, x, z, y, radius, life);
  }

  setPreviewBoost(enabled: boolean): void {
    this.previewBoost = enabled;
  }

  spawnPlatePlasmaPublic(x: number, y: number, z: number): void {
    this.spawnPlateBillboard('plasmaCyan', x, y, z, 1.45, 0.8);
  }

  spawnRangerShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const muzzle = this.offsetAlong(x, y, tx, ty, 0.72);
    this.spawnMuzzle(muzzle.x, z + 0.72, muzzle.z, true, 1.05);
    this.spawnPlateBillboard('muzzleWarm', muzzle.x, z + 0.72, muzzle.z, 1.35, 0.34);
    this.spawnPlateBillboard('smokePuff', muzzle.x - 0.15, z + 0.85, muzzle.z - 0.1, 0.95, 0.4, false);
    this.spawnParticle(muzzle.x, z + 0.72, muzzle.z, 0xfff4d0, 0.42, 0.72, 0.32, true);
    if (!this.spawnAtlasBeam('vanguard', 'rangerTracer0', muzzle.x, z + 0.68, muzzle.z, tx, tz + 0.52, ty, 0.62, 0.42)) {
      this.spawnTracer(muzzle.x, z + 0.68, muzzle.z, tx, tz + 0.52, ty, 0xffb24a, 0.42);
    }
    this.spawnSparks(muzzle.x, z + 0.72, muzzle.z, 0xffc45a, 10);
    this.spawnSparks(tx, tz + 0.48, ty, 0xffc45a, 6);
    this.spawnLegThrusters(x, z, y, tx, ty);
  }

  spawnAegisShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const muzzle = this.offsetAlong(x, y, tx, ty, 1.15);
    this.spawnMuzzle(muzzle.x, z + 0.78, muzzle.z, true, 1.12);
    this.spawnPlateBillboard('muzzleAegis', muzzle.x, z + 0.78, muzzle.z, 1.55, 0.34);
    this.spawnPlateBillboard('shotgunSpread', (muzzle.x + tx) * 0.5, z + 0.62, (muzzle.z + ty) * 0.5, 3.85, 0.38);
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const px = (-dz / len) * 0.48;
    const pz = (dx / len) * 0.48;
    for (let s = -2; s <= 2; s++) {
      const ex = tx + px * s * 0.85;
      const ez = ty + pz * s * 0.85;
      this.spawnPellet(muzzle.x, z + 0.72, muzzle.z, ex, tz + 0.5, ez, 0.42);
      this.spawnParticle(
        muzzle.x + (ex - muzzle.x) * 0.55,
        z + 0.68,
        muzzle.z + (ez - muzzle.z) * 0.55,
        0xffc45a,
        0.14,
        0.22,
        0.28,
        true,
      );
    }
    this.spawnSparks(muzzle.x, z + 0.78, muzzle.z, 0xffe2a0, 10);
    this.spawnSparks(tx, tz + 0.5, ty, 0xffc45a, 12);
    this.spawnSparks(tx, tz + 0.42, ty, 0xff9a32, 6);
  }

  spawnValkyrieShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const px = (-dz / len) * 0.22;
    const pz = (dx / len) * 0.22;
    const muzzle = this.offsetAlong(x, y, tx, ty, 0.95);
    const far = this.offsetAlong(x, y, tx, ty, len + 1.15);
    this.spawnRailLance(muzzle.x + px, z + 1.38, muzzle.z + pz, far.x + px, z + 0.72, far.z + pz, 0.55);
    this.spawnRailLance(muzzle.x - px, z + 1.38, muzzle.z - pz, far.x - px, z + 0.72, far.z - pz, 0.55);
    this.spawnLightningLance(muzzle.x + px, z + 1.38, muzzle.z + pz, far.x + px, z + 0.72, far.z + pz, 0.5, 0.028, false);
    this.spawnLightningLance(muzzle.x - px, z + 1.38, muzzle.z - pz, far.x - px, z + 0.72, far.z - pz, 0.5, 0.028, false);
    this.spawnMuzzle(muzzle.x + px, z + 1.34, muzzle.z + pz, false, 0.92);
    this.spawnMuzzle(muzzle.x - px, z + 1.34, muzzle.z - pz, false, 0.92);
    this.spawnPlateBillboard('railBolt', (muzzle.x + px + far.x + px) * 0.5, z + 1.12, (muzzle.z + pz + far.z + pz) * 0.5, 3.45, 0.5);
    this.spawnPlateBillboard('railBolt', (muzzle.x - px + far.x - px) * 0.5, z + 0.98, (muzzle.z - pz + far.z - pz) * 0.5, 3.45, 0.5);
    this.spawnCyanCrack(tx, tz, ty, 0.95, 0.55);
  }

  spawnNyxSlash(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnClawTrail(x, z + 0.55, y, tx, tz + 0.2, ty);
    this.spawnPlateBillboard('clawTrail', (x + tx) * 0.5 - 0.15, z + 1.15, (y + ty) * 0.5, 4.35, 0.55);
    this.spawnSparks(tx, tz + 0.28, ty, 0x5efcff, 8);
  }

  spawnVesperShot(x: number, y: number, z: number): void {
    this.spawnMuzzle(x, z + 0.82, y, false, 0.7);
    this.spawnParticleBurst(x, z + 0.78, y, 0x5ef0dc, 5, 0.28, 0.42, true);
  }

  spawnVesperImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(1.25, radius * 1.2);
    this.spawnCyanCrack(x, z, y, r * 1.35, 1.05);
    this.spawnCyanStarburst(x, z, y, r * 0.92, 0.7);
    this.spawnPlateDecal('impactCyan', x, z, y, r * 2.35, 1.05);
    this.spawnPlateBillboard('impactCyan', x, z + 0.32, y, r * 2.05, 0.7);
    this.spawnTendrilSplash(x, z, y, r * 0.42, false, 0.8);
    this.spawnParticleBurst(x, z + 0.28, y, 0x4ad8f0, 6, 0.28, 0.42, true);
  }

  spawnMawShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnMagentaBeam(x, z + 0.95, y, tx, tz + 0.55, ty, 0.42);
    this.spawnMawHalo(x - 0.72, z, y, 2.72, 0.85);
    this.spawnPlateDecal('mawRing', x - 0.72, z, y, 3.15, 0.85);
    this.spawnPlateBillboard('mawBeam', (x + tx) * 0.5, z + 0.75, (y + ty) * 0.5, 2.35, 0.4);
    this.spawnParticle(x, z + 1.05, y, 0xff4ad4, 0.42, 0.7, 0.35, true);
    this.spawnSparks(tx, tz + 0.5, ty, 0xff4ad4, 10);
  }

  spawnSentinelShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const smuzzle = this.offsetAlong(x, y, tx, ty, 1.05);
    if (!this.spawnAtlasBeam('turrets', 'sentinelBeam0', smuzzle.x, z + 2.15, smuzzle.z, tx, tz + 0.08, ty, 1.35, 0.55)) {
      this.spawnRailLance(smuzzle.x, z + 2.15, smuzzle.z, tx, tz + 0.08, ty, 0.55);
      this.spawnPlateBillboard('sentinelBeam', (smuzzle.x + tx) * 0.5, z + 1.15, (smuzzle.z + ty) * 0.5, 3.15, 0.5);
    }
    this.spawnCyanCrack(tx, tz, ty, 2.15, 1.05);
    this.spawnCyanStarburst(tx, tz, ty, 1.85, 0.75);
    this.spawnPlateDecal('sentinelImpact', tx, tz, ty, 2.25, 0.85);
    this.spawnPlateBillboard('sentinelImpact', tx, tz + 0.22, ty, 1.35, 0.55);
    this.spawnMuzzle(x, z + 1.68, y, false, 0.8);
    this.spawnSparks(tx, tz + 0.22, ty, 0x7af6ff, 12);
  }

  spawnBastionShot(x: number, y: number, z: number, tx: number, ty: number): void {
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const nx = dx / len;
    const nz = dz / len;
    const px = -nz * 0.16;
    const pz = nx * 0.16;
    this.spawnMuzzle(x + nx * 1.05 + px, z + 1.12, y + nz * 1.05 + pz, true, 0.62);
    this.spawnMuzzle(x + nx * 1.05 - px, z + 1.12, y + nz * 1.05 - pz, true, 0.62);
    this.spawnOrangeBeam(x + nx * 1.05 + px, z + 1.08, y + nz * 1.05 + pz, tx + px, z + 0.45, ty + pz, 0.52);
    this.spawnOrangeBeam(x + nx * 1.05 - px, z + 1.08, y + nz * 1.05 - pz, tx - px, z + 0.45, ty - pz, 0.52);
    this.spawnPlateBillboard('bastionMuzzle', x + nx * 1.05, z + 1.12, y + nz * 1.05, 1.55, 0.32);
    this.spawnPlateBillboard('bastionBeam', (x + tx) * 0.5, z + 0.85, (y + ty) * 0.5, 3.05, 0.45);
    this.spawnSparks(x + nx * 1.1, z + 1.1, y + nz * 1.1, 0xffc45a, 10);
  }

  spawnBastionImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(1.55, radius * 1.35);
    this.spawnMuzzle(x, z + 0.45, y, true, 0.85);
    this.spawnFireVolume(x, z + 0.55, y, r * 0.95, 0.55);
    this.spawnSmokeVolume(x, z + 1.15, y, r * 0.62, 1.45, 0.9);
    this.spawnCrack(x, z, y, r * 0.85, 1.6);
    this.spawnPlateDecal('bastionImpact', x, z, y, r * 1.15, 1.2);
    this.spawnPlateBillboard('fireBurst', x, z + 0.55, y, r * 1.15, 0.55);
    this.spawnSparks(x, z + 0.4, y, 0xffc45a, 16);
    this.spawnDebrisBurst(x, z + 0.22, y, 8);
  }

  spawnSpineShot(x: number, y: number, z: number): void {
    this.spawnMuzzle(x, z + 1.78, y, false, 0.7);
    this.spawnParticleBurst(x, z + 1.71, y, 0xd45aff, 5, 0.3, 0.48, true);
  }

  spawnSpineImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(0.95, radius * 1.35);
    this.spawnTendrilSplash(x, z, y, r * 0.95, true, 0.85);
    this.spawnTendrilTubes(x, z, y, r * 0.78, true, 0.85);
    this.spawnPlateDecal('spineImpact', x, z, y, r * 1.55, 0.7);
    this.spawnPlateBillboard('spineImpact', x, z + 0.32, y, r * 1.35, 0.5);
    this.spawnPlateBillboard('spinePlasma', x, z + 0.45, y, 1.55, 0.45);
    this.spawnParticleBurst(x, z + 0.28, y, 0xd45aff, 8, 0.42, 0.62, true);
  }

  spawnFactionDeath(faction: number, x: number, z: number, y: number, radius: number): void {
    const r = Math.max(0.9, radius * 1.55);
    if (faction === Faction.Vanguard) {
      this.spawnFireVolume(x, z + 0.45, y, r * 0.7, 0.42);
      this.spawnSmokeVolume(x, z + 0.95, y, r * 0.5, 1.15, 0.75);
      this.spawnSparks(x, z + 0.4, y, 0xffb852, 12);
      this.spawnDebrisBurst(x, z + 0.2, y, 6);
    } else if (faction === Faction.Axiom) {
      this.spawnCyanStarburst(x, z, y, r, 0.5);
      this.spawnLightningRing(x, z, y, r * 1.05, 0.45);
      this.spawnSparks(x, z + 0.4, y, 0x7af6ff, 10);
    } else {
      this.spawnTendrilSplash(x, z, y, r, true, 0.7);
      this.spawnTendrilTubes(x, z, y, r * 0.85, true, 0.7);
      this.spawnMagentaRing(x, z, y, r, 0.4);
      this.spawnParticleBurst(x, z + 0.3, y, 0xd45aff, 8, 0.4, 0.55, true);
    }
  }

  spawnDashTrail(x: number, y: number, z: number, tx: number, ty: number, _tz: number): void {
    this.spawnLegThrusters(x, z, y, tx, ty);
    const back = this.offsetAlong(x, y, tx, ty, -1.15);
    this.spawnTracer(back.x, z + 0.62, back.z, x, z + 0.55, y, 0x5be3ff, 0.38);
    this.spawnPlateBillboard('thrusterBlue', back.x, z + 0.72, back.z, 1.45, 0.36);
  }

  spawnPhalanxPulse(x: number, z: number, y: number, radius: number): void {
    this.spawnAtlasBillboard('vanguard', 'aegisShield', x + 0.72, z + 1.62, y + 0.18, Math.max(6.8, radius * 3.15), 0.95);
    const slot = this.acquireShield();
    if (!slot) return;
    slot.mat.uniforms.uOpacity.value = 0.7;
    slot.mat.side = THREE.DoubleSide;
    slot.mesh.position.set(x + 0.18, z + 1.42, y + 0.06);
    slot.mesh.rotation.y = Math.PI * 0.12;
    slot.mesh.scale.set(Math.max(1.42, radius * 0.68), Math.max(2.48, radius * 1.16), Math.max(1.02, radius * 0.48));
    this.addFx(slot.mesh, 0.95, [slot.mat]);
  }

  spawnOverclockPulse(x: number, z: number, y: number): void {
    this.spawnGoldOrbits(x, z + 0.7, y, 0.85, 0.7);
    this.spawnLightningRing(x, z, y, 1.15, 0.45);
  }

  syncProjectiles(projData: Float32Array, projCount: number, alpha: number): void {
    this.seenProj.clear();
    const count = Math.min(projCount, MAX_LIVE_PROJ);
    for (let i = 0; i < count; i++) {
      const off = i * PROJ_STRIDE;
      const pid = Math.round(projData[off]);
      const kind = Math.round(projData[off + 2]);
      if (!this.isLiveKind(kind)) continue;
      const x = projData[off + 3];
      const y = projData[off + 4];
      const z = projData[off + 5];
      const px = projData[off + 6];
      const py = projData[off + 7];
      const pz = projData[off + 8];
      const wx = px + (x - px) * alpha;
      const wy = pz + (z - pz) * alpha;
      const wz = py + (y - py) * alpha;
      this.seenProj.add(pid);
      let live = this.liveProj.get(pid);
      if (!live) {
        live = this.acquireLiveProj(kind);
        if (!live) continue;
        this.liveProj.set(pid, live);
      }
      live.root.visible = true;
      live.root.position.set(wx, wy, wz);
      this.tmpDir.set(x - px, z - pz, y - py);
      if (this.tmpDir.lengthSq() > 1e-6) {
        this.tmpDir.normalize();
        live.root.quaternion.setFromUnitVectors(this.up, this.tmpDir);
      }
      this.pushTrail(live, wx, wy, wz);
    }
    for (const [pid, live] of this.liveProj) {
      if (this.seenProj.has(pid)) continue;
      this.releaseLiveProj(live);
      this.liveProj.delete(pid);
    }
    this.trailGroup.visible = this.liveProj.size > 0;
  }

  syncStatus(unitData: Float32Array, unitCount: number, alpha: number, elapsedSec: number): void {
    this.seenStatus.clear();
    this.seenUnits.clear();
    for (let i = 0; i < unitCount; i++) {
      const off = i * UNIT_STRIDE;
      const id = Math.round(unitData[off]);
      const kind = Math.round(unitData[off + 2]);
      const x = unitData[off + 3];
      const y = unitData[off + 4];
      const z = unitData[off + 5];
      const px = unitData[off + 6];
      const py = unitData[off + 7];
      const pz = unitData[off + 8];
      const radius = unitData[off + 12];
      const buff = unitData[off + 15] > 0.5;
      const flags = Math.round(unitData[off + 21] ?? 0);
      const shieldRatio = unitData[off + 11];
      this.seenUnits.add(id);
      const prevShield = this.lastShieldRatio.get(id);
      if (prevShield !== undefined && shieldRatio < prevShield - 0.005) {
        this.shieldFlashUntil.set(id, elapsedSec + 0.45);
      }
      this.lastShieldRatio.set(id, shieldRatio);
      const flashRem = (this.shieldFlashUntil.get(id) ?? -1) - elapsedSec;
      const shieldFlashing = flashRem > 0 && flashRem <= 0.5;
      const inSanctuary = (flags & STATUS_SANCTUARY) !== 0;
      const slowed = (flags & (STATUS_SLOW | STATUS_ENEMY_BLOOM)) !== 0;
      const dotted = (flags & STATUS_DOT) !== 0;
      const shielded = (flags & STATUS_SHIELD) !== 0 && shieldRatio > 0.02 && (shieldFlashing || inSanctuary);
      const phalanx = (flags & STATUS_PHALANX) !== 0 || (buff && kind === UnitKind.Aegis);
      const overclock = buff && (kind === UnitKind.VectorDrone || kind === UnitKind.Tessera || kind === UnitKind.Ranger);
      if (!slowed && !dotted && !shielded && !phalanx && !overclock) continue;
      this.seenStatus.add(id);
      let rig = this.statusById.get(id);
      if (!rig) {
        rig = this.acquireStatusRig();
        if (!rig) continue;
        this.statusById.set(id, rig);
      }
      const ix = px + (x - px) * alpha;
      const iy = py + (y - py) * alpha;
      const iz = pz + (z - pz) * alpha;
      rig.group.visible = true;
      rig.group.position.set(ix, iz, iy);
      const scale = Math.max(0.85, radius * 2.35);
      rig.shield.visible = shielded && !phalanx;
      rig.phalanx.visible = phalanx;
      if (rig.shield.visible) {
        rig.shield.scale.setScalar(scale * 0.62);
        rig.shield.position.y = scale * 0.42;
        rig.shieldMat.uniforms.uTime.value = elapsedSec;
        const flashFade = shieldFlashing ? Math.max(0, Math.min(1, flashRem / 0.45)) : 0;
        rig.shieldMat.uniforms.uOpacity.value = shieldFlashing ? 0.18 + flashFade * 0.42 : 0.24;
      }
      if (rig.phalanx.visible) {
        const hex = this.previewBoost ? 1.04 : 1;
        rig.phalanx.scale.set(scale * 0.78 * hex, scale * 1.42 * hex, scale * 0.62 * hex);
        rig.phalanx.position.y = scale * 0.8;
        rig.phalanxMat.uniforms.uTime.value = elapsedSec;
        rig.phalanxMat.uniforms.uOpacity.value = this.previewBoost ? 0.5 : 0.5;
      }
      rig.slowPool.visible = slowed;
      rig.slowDecal.visible = slowed;
      rig.tendrils.visible = slowed;
      if (slowed) {
        rig.slowPool.scale.setScalar(scale * (this.previewBoost ? 1.85 : 1.65));
        rig.slowMat.uniforms.uTime.value = elapsedSec;
        rig.slowMat.uniforms.uOpacity.value = this.previewBoost ? 0.38 : 0.28;
        const slowMap = this.plateMap('statusSlow');
        if (slowMap && rig.slowDecal.material.map !== slowMap) {
          rig.slowDecal.material.map = slowMap;
          rig.slowDecal.material.needsUpdate = true;
        }
        rig.slowDecal.visible = true;
        rig.slowDecal.scale.setScalar(scale * (this.previewBoost ? 1.95 : 1.7));
        rig.slowDecal.material.opacity = this.previewBoost ? 0.82 : 0.48;
        for (const mat of rig.tendrilMats) {
          mat.uniforms.uTime.value = elapsedSec;
          mat.uniforms.uOpacity.value = this.previewBoost ? 0.72 : 0.55;
          mat.uniforms.uGrow.value = 1;
        }
        rig.tendrils.scale.setScalar(scale * (this.previewBoost ? 0.92 : 0.82));
      }
      rig.arcs.visible = overclock;
      if (rig.arcs.visible) {
        for (const mat of rig.arcMats) {
          mat.uniforms.uTime.value = elapsedSec;
          mat.uniforms.uOpacity.value = this.previewBoost ? 0.72 : 0.55;
        }
        rig.arcs.scale.setScalar(scale * (this.previewBoost ? 1.12 : 0.86));
        rig.arcs.position.y = this.previewBoost ? scale * 0.16 : 0.08;
        rig.arcs.rotation.y = elapsedSec * 1.4;
      }
      rig.orbits.visible = overclock && (kind === UnitKind.VectorDrone || kind === UnitKind.Tessera);
      if (rig.orbits.visible) {
        for (const mat of rig.orbitMats) {
          mat.uniforms.uTime.value = elapsedSec;
          mat.uniforms.uOpacity.value = 0.98;
        }
        rig.orbits.scale.setScalar(scale * (this.previewBoost ? 1.28 : 1.18));
        rig.orbits.rotation.y = elapsedSec * 1.8;
        rig.orbits.rotation.x = 0.55;
      }
      for (let m = 0; m < rig.motes.length; m++) {
        const mote = rig.motes[m];
        mote.visible = dotted;
        if (!dotted) continue;
        const a = elapsedSec * 2.4 + m * 1.7;
        mote.position.set(Math.cos(a) * scale * 0.45, scale * (0.35 + (m % 3) * 0.22), Math.sin(a) * scale * 0.45);
        mote.scale.setScalar(0.16 + (m % 2) * 0.06);
        mote.material.opacity = 0.55 + 0.3 * Math.sin(elapsedSec * 8 + m);
      }
    }
    for (const [id, rig] of this.statusById) {
      if (this.seenStatus.has(id)) continue;
      this.releaseStatusRig(rig);
      this.statusById.delete(id);
    }
    for (const id of this.lastShieldRatio.keys()) {
      if (!this.seenUnits.has(id)) this.lastShieldRatio.delete(id);
    }
    for (const id of this.shieldFlashUntil.keys()) {
      if (!this.seenUnits.has(id)) this.shieldFlashUntil.delete(id);
    }
  }

  step(dt: number): void {
    this.elapsed += dt;
    let activeParticles = 0;
    for (const p of this.particles) {
      if (!p.active) continue;
      p.life -= dt;
      if (p.life <= 0) {
        p.active = false;
        p.sprite.visible = false;
        continue;
      }
      activeParticles++;
      p.vy += p.rise * dt;
      p.vx *= 1 - p.drag * dt;
      p.vz *= 1 - p.drag * dt;
      p.sprite.position.x += p.vx * dt;
      p.sprite.position.y += p.vy * dt;
      p.sprite.position.z += p.vz * dt;
      const t = 1 - p.life / p.maxLife;
      p.sprite.scale.setScalar(p.startScale + (p.endScale - p.startScale) * t);
      p.sprite.material.opacity = p.baseOpacity * (1 - t);
    }
    this.particleGroup.visible = activeParticles > 0;
    let activeDebris = 0;
    for (const d of this.debris) {
      if (!d.active) continue;
      d.life -= dt;
      if (d.life <= 0) {
        d.active = false;
        d.mesh.visible = false;
        continue;
      }
      activeDebris++;
      d.vy -= 11 * dt;
      d.mesh.position.x += d.vx * dt;
      d.mesh.position.y = Math.max(0.04, d.mesh.position.y + d.vy * dt);
      d.mesh.position.z += d.vz * dt;
      d.mesh.rotation.x += d.rx * dt;
      d.mesh.rotation.y += d.ry * dt;
      d.mesh.rotation.z += d.rz * dt;
    }
    this.debrisGroup.visible = activeDebris > 0;
    for (const f of this.fx) {
      if (!f.active) continue;
      f.life -= dt;
      const p = Math.max(0, f.life / f.maxLife);
      if (f.spin) f.root.rotation.y += f.spin * dt;
      if (f.grow) f.root.scale.setScalar(1 + (1 - p) * f.grow);
      for (const mat of f.mats) {
        const anyMat = mat as THREE.ShaderMaterial & THREE.MeshBasicMaterial;
        if (anyMat.uniforms?.uTime) anyMat.uniforms.uTime.value = this.elapsed;
        if (anyMat.uniforms?.uOpacity) anyMat.uniforms.uOpacity.value = f.fade ? p : 1;
        if (anyMat.uniforms?.uAge) anyMat.uniforms.uAge.value = 1 - p;
        if (anyMat.uniforms?.uGrow) {
          const age = 1 - p;
          anyMat.uniforms.uGrow.value = age < 0.28 ? age / 0.28 : age > 0.72 ? (1 - age) / 0.28 : 1;
        }
        if ('opacity' in anyMat && !anyMat.uniforms) {
          anyMat.opacity = (f.fade ? p : 1) * (anyMat.userData.baseOpacity ?? 1);
        }
      }
      if (f.life <= 0) this.releaseFx(f);
    }
  }

  clearTransient(): void {
    for (const f of this.fx) if (f.active) this.releaseFx(f);
    for (const p of this.particles) {
      p.active = false;
      p.sprite.visible = false;
    }
    for (const d of this.debris) {
      d.active = false;
      d.mesh.visible = false;
    }
  }

  clear(): void {
    this.clearTransient();
    for (const p of this.particles) {
      p.active = false;
      p.sprite.visible = false;
    }
    for (const d of this.debris) {
      d.active = false;
      d.mesh.visible = false;
    }
    this.particleGroup.visible = false;
    this.debrisGroup.visible = false;
    this.trailGroup.visible = false;
    for (const live of this.liveProj.values()) this.releaseLiveProj(live);
    this.liveProj.clear();
    for (const rig of this.statusById.values()) this.releaseStatusRig(rig);
    this.statusById.clear();
    this.lastShieldRatio.clear();
    this.shieldFlashUntil.clear();
  }

  isLiveKind(kind: number): boolean {
    return (
      kind === UnitKind.VectorDrone ||
      kind === UnitKind.Tessera ||
      kind === UnitKind.VesperSlinger ||
      kind === PROJ_KIND_BASTION ||
      kind === PROJ_KIND_SPINE
    );
  }

  private makeFxSlot(): TimedFx {
    const root = new THREE.Group();
    root.visible = false;
    this.scene.add(root);
    return { root, life: 0, maxLife: 1, fade: true, spin: 0, grow: 0, mats: [], active: false };
  }

  private acquireFx(): TimedFx | undefined {
    for (let n = 0; n < MAX_FX; n++) {
      const i = (this.fxCursor + n) % MAX_FX;
      const slot = this.fx[i];
      if (!slot.active) {
        this.fxCursor = (i + 1) % MAX_FX;
        slot.active = true;
        slot.root.visible = true;
        slot.root.rotation.set(0, 0, 0);
        slot.root.scale.setScalar(1);
        slot.root.position.set(0, 0, 0);
        return slot;
      }
    }
    return undefined;
  }

  private releaseFx(f: TimedFx): void {
    f.active = false;
    f.root.visible = false;
    f.root.traverse((obj) => {
      if (this.platePool.releaseObject(obj)) return;
      if (this.releasePooledShot(obj)) return;
      const geo = (obj as THREE.Mesh).geometry;
      if (
        geo &&
        geo !== this.sphereGeo &&
        geo !== this.cylGeo &&
        geo !== this.coneGeo &&
        geo !== this.planeGeo &&
        geo !== this.torusGeo &&
        geo !== this.debrisGeo &&
        geo !== this.bastionShellGeo &&
        geo !== this.shieldPlateGeo
      ) {
        geo.dispose();
      }
    });
    for (const m of f.mats) {
      if (m.userData.pooled) continue;
      if (m !== this.debrisMat && m !== this.shellMat) m.dispose();
    }
    while (f.root.children.length) f.root.remove(f.root.children[0]);
    f.mats.length = 0;
  }

  private addFx(obj: THREE.Object3D, life: number, mats: THREE.Material[], opts?: { fade?: boolean; spin?: number; grow?: number }): void {
    const slot = this.acquireFx();
    if (!slot) return;
    slot.life = life;
    slot.maxLife = life;
    slot.fade = opts?.fade !== false;
    slot.spin = opts?.spin ?? 0;
    slot.grow = opts?.grow ?? 0;
    slot.mats.length = 0;
    for (const m of mats) slot.mats.push(m);
    slot.root.add(obj);
  }

  private offsetAlong(x: number, y: number, tx: number, ty: number, dist: number): { x: number; z: number } {
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    return { x: x + (dx / len) * dist, z: y + (dz / len) * dist };
  }

  private spawnLightningLance(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, life: number, width: number, forks = true,
  ): void {
    const pts = this.jaggedPoints(x0, y0, z0, x1, y1, z1, 16, forks ? 0.36 : 0.08);
    this.spawnRibbon(pts, width, life, true);
    if (forks) {
      const dx = x1 - x0;
      const dz = z1 - z0;
      const len = Math.max(0.01, Math.hypot(dx, dz));
      const nx = -dz / len;
      const nz = dx / len;
      const mid = pts[8];
      const forkA = this.jaggedPoints(
        mid.x, mid.y, mid.z,
        mid.x + nx * 0.58 + (dx / len) * 0.26, mid.y + 0.2, mid.z + nz * 0.58 + (dz / len) * 0.26,
        6, 0.16,
      );
      const tip = pts[12];
      const forkB = this.jaggedPoints(
        tip.x, tip.y, tip.z,
        tip.x - nx * 0.48 + (dx / len) * 0.2, tip.y - 0.1, tip.z - nz * 0.48 + (dz / len) * 0.2,
        6, 0.14,
      );
      this.spawnRibbon(forkA, width * 0.5, life * 0.85, true);
      this.spawnRibbon(forkB, width * 0.42, life * 0.8, true);
      const midB = pts[5];
      const forkC = this.jaggedPoints(
        midB.x, midB.y, midB.z,
        midB.x - nx * 0.42 + (dx / len) * 0.18, midB.y + 0.16, midB.z - nz * 0.42 + (dz / len) * 0.18,
        5, 0.12,
      );
      this.spawnRibbon(forkC, width * 0.36, life * 0.75, true);
    }
    this.spawnParticle(x1, y1, z1, 0x7af6ff, 0.16, 0.28, 0.2, true);
  }

  private jaggedPoints(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, segs: number, amp: number,
  ): THREE.Vector3[] {
    const pts: THREE.Vector3[] = [];
    const dx = x1 - x0;
    const dy = y1 - y0;
    const dz = z1 - z0;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const nx = -dz / len;
    const nz = dx / len;
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const edge = i === 0 || i === segs ? 0 : 1;
      const jag = edge * amp * ((i % 2 === 0 ? 1 : -1) * (0.65 + 0.35 * Math.sin(i * 2.3 + this.elapsed * 7.0)));
      pts.push(new THREE.Vector3(
        x0 + dx * t + nx * jag,
        y0 + dy * t + edge * amp * 0.35 * Math.cos(i * 1.7),
        z0 + dz * t + nz * jag,
      ));
    }
    return pts;
  }

  private spawnRibbon(points: THREE.Vector3[], width: number, life: number, jagged = false): void {
    const slot = this.acquireRibbon();
    if (!slot) return;
    if (jagged) {
      this.writePolylineRibbon(slot.geo, points, width);
      this.writePolylineRibbon(slot.coreGeo, points, width * 0.34);
    } else {
      const curve = new THREE.CatmullRomCurve3(points, false, 'catmullrom', 0.08);
      this.writeClawRibbon(slot.geo, curve, width);
      this.writeClawRibbon(slot.coreGeo, curve, width * 0.34);
    }
    slot.mat.uniforms.uOpacity.value = 0.88;
    slot.coreMat.uniforms.uOpacity.value = 0.98;
    slot.mat.uniforms.uTime.value = this.elapsed;
    slot.coreMat.uniforms.uTime.value = this.elapsed;
    slot.mesh.visible = true;
    slot.core.visible = true;
    slot.group.visible = true;
    slot.group.position.set(0, 0, 0);
    slot.group.rotation.set(0, 0, 0);
    slot.group.scale.setScalar(1);
    this.addFx(slot.group, life, [slot.mat, slot.coreMat]);
  }

  private spawnLightningLoop(x: number, z: number, y: number, radius: number, life: number): void {
    const segs = 8;
    for (let i = 0; i < segs; i++) {
      const a0 = (i / segs) * Math.PI * 2;
      const a1 = ((i + 1) / segs) * Math.PI * 2;
      const pts = this.jaggedPoints(
        x + Math.cos(a0) * radius, z + 0.08, y + Math.sin(a0) * radius,
        x + Math.cos(a1) * radius, z + 0.08, y + Math.sin(a1) * radius,
        5, 0.18,
      );
      this.spawnRibbon(pts, 0.12, life, true);
      if (i % 2 === 0) {
        const inward = this.jaggedPoints(
          x + Math.cos(a0) * radius, z + 0.1, y + Math.sin(a0) * radius,
          x + Math.cos(a0) * radius * 0.38, z + 0.18, y + Math.sin(a0) * radius * 0.38,
          5, 0.14,
        );
        this.spawnRibbon(inward, 0.062, life * 0.9, true);
      }
    }
  }

  private spawnRailLance(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, life: number,
  ): void {
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.078, 0x3ec8ff, life, 0.88);
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.026, 0xe8ffff, life, 0.98);
  }

  private spawnMagentaBeam(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, life: number,
  ): void {
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.16, 0xff4ad4, life, 0.78);
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.05, 0xffd6f6, life, 0.98);
  }

  private placeColoredBeam(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number,
    width: number, color: number, life: number, opacity: number,
  ): void {
    this.tmpDir.set(x1 - x0, y1 - y0, z1 - z0);
    const len = Math.max(0.08, this.tmpDir.length());
    this.tmpDir.normalize();
    this.tmpQuat.setFromUnitVectors(this.up, this.tmpDir);
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = opacity;
    const mesh = new THREE.Mesh(this.cylGeo, mat);
    mesh.scale.set(width, len, width);
    mesh.position.set((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5);
    mesh.quaternion.copy(this.tmpQuat);
    this.addFx(mesh, life, [mat]);
  }

  private spawnTracer(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, color: number, life: number,
  ): void {
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.028, color, life, 0.92);
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.01, 0xfff6d8, life, 0.88);
  }

  private spawnCyanStarburst(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createCyanStarburstMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.05, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { grow: 0.14 });
  }

  private spawnLightningRing(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createLightningRingMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.06, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { spin: 0.4 });
  }

  private spawnMagentaRing(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createMagentaRingMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.06, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { spin: 0.35 });
  }

  private spawnMawHalo(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createMawHaloMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.06, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { spin: 0.35 });
  }

  private spawnMuzzle(x: number, y: number, z: number, warm: boolean, scale: number): void {
    const mat = createMuzzleFlashMaterial(warm);
    const group = new THREE.Group();
    const a = new THREE.Mesh(this.planeGeo, mat);
    const b = new THREE.Mesh(this.planeGeo, mat);
    b.rotation.y = Math.PI / 2;
    group.add(a, b);
    group.position.set(x, y, z);
    group.scale.setScalar(scale);
    this.addFx(group, 0.38, [mat]);
  }

  private spawnCrack(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createCrackDecalMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.04, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat]);
  }

  private spawnFireVolume(x: number, y: number, z: number, radius: number, life: number): void {
    const mat = createFireVolumeMaterial();
    mat.uniforms.uCenter.value.set(x, y, z);
    mat.uniforms.uRadius.value = radius;
    const mesh = new THREE.Mesh(this.sphereGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.setScalar(radius * 1.15);
    this.addFx(mesh, life, [mat]);
  }

  private spawnSmokeVolume(x: number, y: number, z: number, radius: number, height: number, life: number): void {
    const mat = createSmokeVolumeMaterial();
    mat.uniforms.uCenter.value.set(x, y, z);
    mat.uniforms.uRadius.value = radius;
    mat.uniforms.uHeight.value = height;
    const mesh = new THREE.Mesh(this.sphereGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.set(radius * 1.2, height * 0.7, radius * 1.2);
    this.addFx(mesh, life, [mat]);
  }

  private spawnTendrilSplash(x: number, z: number, y: number, radius: number, magenta: boolean, life: number): void {
    const mat = createTendrilMaterial(magenta);
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.05, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { grow: 0.18 });
  }

  private spawnTendrilTubes(x: number, z: number, y: number, radius: number, magenta: boolean, life: number): void {
    const group = new THREE.Group();
    const mats: THREE.Material[] = [];
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2 + 0.2;
      const pts = [
        new THREE.Vector3(0, 0.06, 0),
        new THREE.Vector3(Math.cos(a) * radius * 0.28, 0.22, Math.sin(a) * radius * 0.28),
        new THREE.Vector3(Math.cos(a + 0.25) * radius * 0.62, 0.28, Math.sin(a + 0.25) * radius * 0.62),
        new THREE.Vector3(Math.cos(a) * radius * 0.95, 0.08, Math.sin(a) * radius * 0.95),
      ];
      const curve = new THREE.CatmullRomCurve3(pts);
      const geo = this.makeTendrilTube(curve, magenta ? 0.11 : 0.08);
      const mat = createTendrilTubeMaterial(magenta);
      mats.push(mat);
      group.add(new THREE.Mesh(geo, mat));
    }
    group.position.set(x, z, y);
    this.addFx(group, life, mats);
  }

  private spawnGoldOrbits(x: number, y: number, z: number, radius: number, life: number): void {
    const group = new THREE.Group();
    const mats: THREE.Material[] = [];
    for (let i = 0; i < 2; i++) {
      const mat = createGoldOrbitMaterial();
      const mesh = new THREE.Mesh(this.torusGeo, mat);
      mesh.scale.setScalar(radius * (0.92 + i * 0.12));
      mesh.rotation.x = 1.15 + i * 0.35;
      mesh.rotation.y = i * 0.55;
      group.add(mesh);
      mats.push(mat);
    }
    group.position.set(x, y, z);
    this.addFx(group, life, mats, { spin: 0.35 });
    this.spawnPlateBillboard('goldOrbit', x, y, z, radius * 1.85, life);
  }

  private spawnThruster(x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): void {
    const mat = createThrusterMaterial();
    const mesh = new THREE.Mesh(this.coneGeo, mat);
    this.tmpDir.set(x0 - x1, y0 - y1, z0 - z1);
    if (this.tmpDir.lengthSq() < 1e-6) this.tmpDir.set(0, 0, 1);
    this.tmpDir.normalize();
    mesh.quaternion.setFromUnitVectors(this.up, this.tmpDir);
    mesh.position.set(x0, y0, z0);
    mesh.scale.set(0.2, 0.92, 0.2);
    this.addFx(mesh, 0.42, [mat]);
  }

  private spawnLegThrusters(x: number, z: number, y: number, tx: number, ty: number): void {
    const back = this.offsetAlong(x, y, tx, ty, -0.22);
    this.spawnThruster(back.x - 0.16, z + 1.05, back.z, back.x - 0.16, z + 0.42, back.z - 0.55);
    this.spawnThruster(back.x + 0.16, z + 1.05, back.z, back.x + 0.16, z + 0.42, back.z - 0.55);
    this.spawnParticle(back.x - 0.16, z + 0.72, back.z, 0x5ab8ff, 0.28, 0.55, 0.36, true);
    this.spawnParticle(back.x + 0.16, z + 0.72, back.z, 0x5ab8ff, 0.28, 0.55, 0.36, true);
    this.spawnPlateBillboard('thrusterBlue', back.x, z + 0.78, back.z - 0.12, 0.95, 0.36);
  }

  private spawnCyanCrack(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createCyanCrackMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.05, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { grow: 0.08 });
  }

  private spawnClawTrail(x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): void {
    const dx = x1 - x0;
    const dz = z1 - z0;
    const len = Math.max(0.4, Math.hypot(dx, dz));
    const nx = -dz / len;
    const nz = dx / len;
    const pts = [
      new THREE.Vector3(x0 + nx * 0.22, y0 + 0.62, z0 + nz * 0.22),
      new THREE.Vector3(x0 + dx * 0.08 - nx * 1.85, y0 + 2.15, z0 + dz * 0.08 - nz * 1.85),
      new THREE.Vector3(x0 + dx * 0.28 - nx * 2.95, y0 + 1.35, z0 + dz * 0.28 - nz * 2.95),
      new THREE.Vector3(x0 + dx * 0.62 - nx * 2.15, y0 + 0.28, z0 + dz * 0.62 - nz * 2.15),
      new THREE.Vector3(x1, y1 + 0.08, z1),
    ];
    const curve = new THREE.CatmullRomCurve3(pts);
    const slot = this.acquireClaw();
    if (!slot) return;
    this.writeClawRibbon(slot.geo, curve, 0.46, true, true);
    this.writeClawRibbon(slot.coreGeo, curve, 0.08, true, true);
    slot.mat.uniforms.uOpacity.value = 0.92;
    slot.coreMat.uniforms.uOpacity.value = 0.7;
    slot.mesh.visible = true;
    slot.core.visible = true;
    this.addFx(slot.mesh, 0.55, [slot.mat], { grow: 0.12 });
    this.addFx(slot.core, 0.55, [slot.coreMat], { grow: 0.12 });
    this.spawnParticle(x1, y1 + 0.12, z1, 0x7af6ff, 0.28, 0.5, 0.32, true);
  }

  private spawnPellet(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, life: number,
  ): void {
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.026, 0xffb24a, life, 0.95);
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.01, 0xfff4d0, life, 0.92);
  }

  private spawnOrangeBeam(
    x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, life: number,
  ): void {
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.078, 0xff9a32, life, 0.92);
    this.placeColoredBeam(x0, y0, z0, x1, y1, z1, 0.028, 0xfff1c0, life, 0.98);
  }

  private spawnSparks(x: number, y: number, z: number, color: number, count: number): void {
    for (let i = 0; i < count; i++) this.spawnParticle(x, y, z, color, 0.08, 0.16, 0.28, true);
  }

  private spawnParticleBurst(
    x: number, y: number, z: number, color: number, count: number, life: number, endScale: number, additive: boolean,
  ): void {
    for (let i = 0; i < count; i++) {
      this.spawnParticle(
        x + (((i * 17) % 10) / 10 - 0.5) * 0.25,
        y + (i % 3) * 0.06,
        z + (((i * 13) % 10) / 10 - 0.5) * 0.25,
        color,
        0.18,
        endScale,
        life,
        additive,
      );
    }
  }

  private spawnParticle(
    x: number, y: number, z: number, color: number, start: number, end: number, life: number, additive: boolean,
  ): void {
    const slot = this.acquireParticle();
    if (!slot) return;
    slot.active = true;
    slot.life = life;
    slot.maxLife = life;
    slot.startScale = start;
    slot.endScale = end;
    slot.rise = additive ? 0.55 : 0.4;
    slot.drag = additive ? 0.8 : 0.35;
    slot.baseOpacity = additive ? 0.9 : 0.7;
    slot.vx = ((this.particleCursor * 13) % 10) / 10 - 0.5;
    slot.vy = 0.3 + ((this.particleCursor * 7) % 10) / 18;
    slot.vz = ((this.particleCursor * 11) % 10) / 10 - 0.5;
    slot.sprite.visible = true;
    this.particleGroup.visible = true;
    slot.sprite.position.set(x, y, z);
    slot.sprite.scale.setScalar(start);
    slot.sprite.material.map = additive ? this.sparkTex : this.smokeTex;
    slot.sprite.material.color.setHex(color);
    slot.sprite.material.blending = additive ? THREE.AdditiveBlending : THREE.NormalBlending;
    slot.sprite.material.opacity = slot.baseOpacity;
  }

  private spawnDebrisBurst(x: number, y: number, z: number, count: number): void {
    let spawned = 0;
    for (let n = 0; n < MAX_DEBRIS && spawned < count; n++) {
      const i = (this.debrisCursor + n) % MAX_DEBRIS;
      const d = this.debris[i];
      if (d.active) continue;
      d.active = true;
      d.life = 0.9 + (spawned % 3) * 0.12;
      d.mesh.visible = true;
      this.debrisGroup.visible = true;
      d.mesh.position.set(x, y, z);
      d.mesh.scale.setScalar(0.7 + (spawned % 4) * 0.18);
      const ang = spawned * 0.9;
      d.vx = Math.cos(ang) * (2.8 + spawned * 0.25);
      d.vy = 2.8 + (spawned % 4) * 0.4;
      d.vz = Math.sin(ang) * (2.8 + spawned * 0.25);
      d.rx = (spawned % 2 === 0 ? 1 : -1) * 6;
      d.ry = 5;
      d.rz = (spawned % 3) - 1;
      spawned++;
      this.debrisCursor = (i + 1) % MAX_DEBRIS;
    }
  }

  private acquireParticle(): Particle | undefined {
    for (let n = 0; n < MAX_PARTICLES; n++) {
      const i = (this.particleCursor + n) % MAX_PARTICLES;
      if (!this.particles[i].active) {
        this.particleCursor = (i + 1) % MAX_PARTICLES;
        return this.particles[i];
      }
    }
    return undefined;
  }

  private makeParticle(): Particle {
    const mat = new THREE.SpriteMaterial({
      map: this.glowTex,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    const sprite = new THREE.Sprite(mat);
    sprite.visible = false;
    this.particleGroup.add(sprite);
    return {
      sprite, vx: 0, vy: 0, vz: 0, life: 0, maxLife: 1, startScale: 0.2, endScale: 0.5,
      rise: 0, drag: 0.4, baseOpacity: 0.7, active: false,
    };
  }

  private makeDebris(): Debris {
    const mesh = new THREE.Mesh(this.debrisGeo, this.debrisMat);
    mesh.visible = false;
    this.debrisGroup.add(mesh);
    return { mesh, vx: 0, vy: 0, vz: 0, rx: 0, ry: 0, rz: 0, life: 0, active: false };
  }

  private makeLiveProjShell(): LiveProj {
    const root = new THREE.Group();
    root.visible = false;
    this.scene.add(root);
    const trail: THREE.Sprite[] = [];
    for (let i = 0; i < MAX_TRAIL; i++) {
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: this.plasmaTex,
        transparent: true,
        opacity: 0,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }));
      sprite.visible = false;
      this.trailGroup.add(sprite);
      trail.push(sprite);
    }
    const bastionBody = new THREE.Mesh(this.bastionShellGeo, this.shellMat);
    const bastionHaze = new THREE.Sprite(new THREE.SpriteMaterial({
      map: this.glowTex, color: 0xff9a32, transparent: true, opacity: 0.85, depthWrite: false, blending: THREE.AdditiveBlending,
    }));
    bastionHaze.scale.setScalar(0.42);
    const cyanMat = createPlasmaGlobMaterial(true);
    cyanMat.toneMapped = false;
    const magMat = createPlasmaGlobMaterial(false);
    magMat.toneMapped = false;
    const cyanGlob = new THREE.Mesh(this.sphereGeo, cyanMat);
    const magGlob = new THREE.Mesh(this.sphereGeo, magMat);
    cyanGlob.layers.set(1);
    magGlob.layers.set(1);
    const cyanHalo = new THREE.Sprite(new THREE.SpriteMaterial({
      map: this.plasmaTex, color: 0x19b4e0, transparent: true, opacity: 0.9, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
    }));
    const magHalo = new THREE.Sprite(new THREE.SpriteMaterial({
      map: this.plasmaTex, color: 0xff8ae8, transparent: true, opacity: 0.9, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
    }));
    cyanHalo.scale.set(0.62, 0.88, 1);
    magHalo.scale.set(0.62, 0.88, 1);
    cyanHalo.layers.set(1);
    magHalo.layers.set(1);
    bastionBody.visible = false;
    bastionHaze.visible = false;
    cyanGlob.visible = false;
    cyanHalo.visible = false;
    magGlob.visible = false;
    magHalo.visible = false;
    root.add(bastionBody, bastionHaze, cyanGlob, cyanHalo, magGlob, magHalo);
    return { root, kind: 0, trail, trailIdx: 0, bastionBody, bastionHaze, cyanGlob, cyanHalo, magGlob, magHalo };
  }

  private acquireLiveProj(kind: number): LiveProj | undefined {
    for (const live of this.liveProjPool) {
      if (live.root.visible || live.kind !== 0) continue;
      live.kind = kind;
      live.root.visible = true;
      this.showProjVisual(live);
      return live;
    }
    return undefined;
  }

  private showProjVisual(live: LiveProj): void {
    const kind = live.kind;
    const bastion = kind === PROJ_KIND_BASTION;
    const cyan = kind === UnitKind.VectorDrone || kind === UnitKind.Tessera || kind === UnitKind.VesperSlinger;
    live.bastionBody.visible = bastion;
    live.bastionHaze.visible = bastion;
    live.cyanGlob.visible = cyan;
    live.cyanHalo.visible = cyan;
    live.magGlob.visible = !bastion && !cyan;
    live.magHalo.visible = !bastion && !cyan;
    const globScale = kind === UnitKind.VesperSlinger || kind === PROJ_KIND_SPINE ? 0.2 : 0.13;
    live.cyanGlob.scale.setScalar(globScale);
    live.magGlob.scale.setScalar(globScale);
    const platePlasma = cyan ? this.plateMap('plasmaCyan') : this.plateMap('spinePlasma');
    if (platePlasma) {
      live.cyanHalo.material.map = cyan ? platePlasma : live.cyanHalo.material.map;
      live.magHalo.material.map = cyan ? live.magHalo.material.map : platePlasma;
    }
    live.root.layers.set(bastion ? 0 : 1);
  }

  private releaseLiveProj(live: LiveProj): void {
    live.root.visible = false;
    live.kind = 0;
    live.bastionBody.visible = false;
    live.bastionHaze.visible = false;
    live.cyanGlob.visible = false;
    live.cyanHalo.visible = false;
    live.magGlob.visible = false;
    live.magHalo.visible = false;
    for (const sprite of live.trail) {
      sprite.visible = false;
      sprite.material.opacity = 0;
    }
  }

  private pushTrail(live: LiveProj, x: number, y: number, z: number): void {
    const cyan = live.kind === UnitKind.VectorDrone || live.kind === UnitKind.Tessera || live.kind === UnitKind.VesperSlinger;
    const color = live.kind === PROJ_KIND_BASTION ? 0xff9a32 : cyan ? 0x5ef0dc : 0xd45aff;
    for (let i = live.trail.length - 1; i > 0; i--) {
      live.trail[i].position.copy(live.trail[i - 1].position);
      live.trail[i].visible = live.trail[i - 1].visible;
      live.trail[i].material.opacity = live.trail[i - 1].material.opacity * 0.84;
      live.trail[i].scale.copy(live.trail[i - 1].scale).multiplyScalar(1.05);
    }
    live.trail[0].position.set(x, y, z);
    live.trail[0].visible = true;
    live.trail[0].material.opacity = 0.8;
    live.trail[0].material.color.setHex(color);
    live.trail[0].scale.setScalar(live.kind === PROJ_KIND_BASTION ? 0.28 : 0.42);
  }

  private makeStatusRig(id: number): StatusRig {
    const group = new THREE.Group();
    group.visible = false;
    this.scene.add(group);
    const shieldMat = createHexShieldMaterial();
    const shield = new THREE.Mesh(this.sphereGeo, shieldMat);
    shield.visible = false;
    const phalanxMat = createActiveHexShieldMaterial();
    phalanxMat.side = THREE.DoubleSide;
    const phalanx = new THREE.Mesh(this.sphereGeo, phalanxMat);
    phalanx.visible = false;
    const slowMat = createTendrilMaterial(true, true);
    const slowPool = new THREE.Mesh(this.planeGeo, slowMat);
    slowPool.rotation.x = -Math.PI / 2;
    slowPool.position.y = 0.04;
    slowPool.visible = false;
    const slowDecal = new THREE.Mesh(
      this.planeGeo,
      new THREE.MeshBasicMaterial({
        transparent: true,
        opacity: 0.88,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
      }),
    );
    slowDecal.rotation.x = -Math.PI / 2;
    slowDecal.position.y = 0.06;
    slowDecal.visible = false;
    const tendrils = new THREE.Group();
    const tendrilMats: THREE.ShaderMaterial[] = [];
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2;
      const pts = [
        new THREE.Vector3(Math.cos(a) * 0.16, 0.04, Math.sin(a) * 0.16),
        new THREE.Vector3(Math.cos(a + 0.22) * 0.38, 0.14, Math.sin(a + 0.22) * 0.38),
        new THREE.Vector3(Math.cos(a + 0.48) * 0.58, 0.1, Math.sin(a + 0.48) * 0.58),
        new THREE.Vector3(Math.cos(a + 0.18) * 0.74, 0.05, Math.sin(a + 0.18) * 0.74),
      ];
      const mat = createTendrilTubeMaterial(i % 2 === 0);
      tendrilMats.push(mat);
      tendrils.add(new THREE.Mesh(this.makeTendrilTube(new THREE.CatmullRomCurve3(pts), 0.038), mat));
    }
    tendrils.visible = false;
    const arcs = new THREE.Group();
    const arcMats: THREE.ShaderMaterial[] = [];
    for (let i = 0; i < 6; i++) {
      const core = i % 2 === 0;
      const mat = createLightningBeamMaterial(core);
      mat.uniforms.uSeed.value = i * 1.7;
      arcMats.push(mat);
      const a0 = (i / 6) * Math.PI * 2;
      const pts: THREE.Vector3[] = [];
      for (let s = 0; s <= 8; s++) {
        const t = s / 8;
        const jag = s === 0 || s === 8 ? 0 : (s % 2 === 0 ? 1 : -1) * 0.16;
        const ang = a0 + t * 2.4 + jag * 0.35;
        const rad = 0.34 + 0.28 * Math.sin(t * Math.PI) + jag;
        pts.push(new THREE.Vector3(Math.cos(ang) * rad, 0.12 + t * 1.72, Math.sin(ang) * rad));
      }
      arcs.add(new THREE.Mesh(
        this.makeClawRibbon(new THREE.CatmullRomCurve3(pts, false, 'catmullrom', 0.05), core ? 0.032 : 0.062),
        mat,
      ));
    }
    arcs.visible = false;
    const orbits = new THREE.Group();
    const orbitMats: THREE.ShaderMaterial[] = [];
    for (let i = 0; i < 2; i++) {
      const mat = createGoldOrbitMaterial();
      orbitMats.push(mat);
      const mesh = new THREE.Mesh(this.torusGeo, mat);
      mesh.scale.setScalar(0.85 + i * 0.16);
      mesh.rotation.x = 0.8 + i * 0.45;
      orbits.add(mesh);
    }
    orbits.position.y = 0.7;
    orbits.visible = false;
    const motes: THREE.Sprite[] = [];
    for (let i = 0; i < 6; i++) {
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: this.plasmaTex, color: 0xd45aff, transparent: true, opacity: 0.7, depthWrite: false, blending: THREE.AdditiveBlending,
      }));
      sprite.visible = false;
      motes.push(sprite);
      group.add(sprite);
    }
    group.add(shield, phalanx, slowPool, slowDecal, tendrils, arcs, orbits);
    void id;
    return {
      id, group, shield, shieldMat, phalanx, phalanxMat, slowPool, slowMat, slowDecal, tendrils, tendrilMats,
      arcs, arcMats, orbits, orbitMats, motes, active: false,
    };
  }

  private acquireStatusRig(): StatusRig | undefined {
    for (const rig of this.statusRigs) {
      if (rig.active) continue;
      rig.active = true;
      return rig;
    }
    if (this.statusRigs.length < MAX_STATUS) {
      const rig = this.makeStatusRig(this.statusRigs.length);
      rig.active = true;
      this.statusRigs.push(rig);
      return rig;
    }
    return undefined;
  }

  private releaseStatusRig(rig: StatusRig): void {
    rig.active = false;
    rig.group.visible = false;
    rig.shield.visible = false;
    rig.phalanx.visible = false;
    rig.slowPool.visible = false;
    rig.slowDecal.visible = false;
    rig.tendrils.visible = false;
    rig.arcs.visible = false;
    rig.orbits.visible = false;
    for (const mote of rig.motes) mote.visible = false;
  }

  private makeClawSlot(): ClawSlot {
    const dummy = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, 0, 0),
      new THREE.Vector3(0.2, 0.2, 0),
      new THREE.Vector3(0.4, 0.1, 0),
    ]);
    const geo = this.makeClawRibbon(dummy, 0.12);
    const coreGeo = this.makeClawRibbon(dummy, 0.05);
    const mat = createClawTrailMaterial();
    const coreMat = createClawTrailMaterial();
    mat.userData.pooled = true;
    coreMat.userData.pooled = true;
    const mesh = new THREE.Mesh(geo, mat);
    const core = new THREE.Mesh(coreGeo, coreMat);
    mesh.userData.pooledClaw = true;
    core.userData.pooledClaw = true;
    mesh.visible = false;
    core.visible = false;
    return { mesh, core, mat, coreMat, geo, coreGeo, active: false };
  }

  private acquireClaw(): ClawSlot | undefined {
    for (const slot of this.clawPool) {
      if (slot.active) continue;
      slot.active = true;
      return slot;
    }
    return undefined;
  }

  private makeRibbonSlot(): RibbonSlot {
    const dummy = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, 0, 0),
      new THREE.Vector3(0.2, 0.1, 0),
      new THREE.Vector3(0.4, 0, 0),
    ]);
    const geo = this.makeClawRibbon(dummy, 0.06);
    const coreGeo = this.makeClawRibbon(dummy, 0.025);
    const mat = createLightningBeamMaterial(false);
    const coreMat = createLightningBeamMaterial(true);
    mat.userData.pooled = true;
    coreMat.userData.pooled = true;
    const mesh = new THREE.Mesh(geo, mat);
    const core = new THREE.Mesh(coreGeo, coreMat);
    const group = new THREE.Group();
    mesh.userData.pooledRibbon = true;
    core.userData.pooledRibbon = true;
    group.userData.pooledRibbon = true;
    mesh.visible = false;
    core.visible = false;
    group.visible = false;
    mesh.frustumCulled = false;
    core.frustumCulled = false;
    group.add(mesh, core);
    return { group, mesh, core, mat, coreMat, geo, coreGeo, active: false };
  }

  private acquireRibbon(): RibbonSlot | undefined {
    for (const slot of this.ribbonPool) {
      if (slot.active) continue;
      slot.active = true;
      return slot;
    }
    return undefined;
  }

  private makeShieldSlot(): ShieldSlot {
    const mat = createActiveHexShieldMaterial();
    mat.side = THREE.DoubleSide;
    mat.userData.pooled = true;
    const mesh = new THREE.Mesh(this.sphereGeo, mat);
    mesh.userData.pooledShield = true;
    mesh.visible = false;
    return { mesh, mat, active: false };
  }

  private acquireShield(): ShieldSlot | undefined {
    for (const slot of this.shieldPool) {
      if (slot.active) continue;
      slot.active = true;
      slot.mesh.visible = true;
      return slot;
    }
    return undefined;
  }

  private releasePooledShot(obj: THREE.Object3D): boolean {
    if (obj.userData.pooledClaw) {
      obj.visible = false;
      for (const slot of this.clawPool) {
        if (slot.mesh === obj || slot.core === obj) {
          if (!slot.mesh.visible && !slot.core.visible) slot.active = false;
          return true;
        }
      }
      return true;
    }
    if (obj.userData.pooledRibbon) {
      obj.visible = false;
      for (const slot of this.ribbonPool) {
        if (slot.group === obj || slot.mesh === obj || slot.core === obj) {
          slot.mesh.visible = false;
          slot.core.visible = false;
          slot.group.visible = false;
          slot.active = false;
          return true;
        }
      }
      return true;
    }
    if (obj.userData.pooledShield) {
      obj.visible = false;
      for (const slot of this.shieldPool) {
        if (slot.mesh === obj) {
          slot.active = false;
          return true;
        }
      }
      return true;
    }
    return false;
  }

  private makeClawRibbon(curve: THREE.CatmullRomCurve3, width: number): THREE.BufferGeometry {
    const geo = new THREE.BufferGeometry();
    const segs = 28;
    const positions = new Float32Array((segs + 1) * 6);
    const normals = new Float32Array((segs + 1) * 6);
    const uvs = new Float32Array((segs + 1) * 4);
    const indices: number[] = [];
    for (let i = 0; i < segs; i++) {
      const a = i * 2;
      indices.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
    }
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geo.setAttribute('normal', new THREE.BufferAttribute(normals, 3));
    geo.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
    geo.setIndex(indices);
    this.writeClawRibbon(geo, curve, width);
    return geo;
  }

  private writePolylineRibbon(geo: THREE.BufferGeometry, points: THREE.Vector3[], width: number): void {
    const segs = 28;
    const positions = geo.getAttribute('position') as THREE.BufferAttribute;
    const normals = geo.getAttribute('normal') as THREE.BufferAttribute;
    const uvs = geo.getAttribute('uv') as THREE.BufferAttribute;
    const last = Math.max(1, points.length - 1);
    const lens = new Float32Array(points.length);
    for (let i = 1; i < points.length; i++) {
      lens[i] = lens[i - 1] + points[i].distanceTo(points[i - 1]);
    }
    const total = Math.max(1e-4, lens[last]);
    for (let i = 0; i <= segs; i++) {
      const dist = (i / segs) * total;
      let s = 1;
      while (s < last && lens[s] < dist) s++;
      const a = points[s - 1];
      const b = points[s];
      const span = Math.max(1e-4, lens[s] - lens[s - 1]);
      const u = (dist - lens[s - 1]) / span;
      this.tmpPos.set(a.x + (b.x - a.x) * u, a.y + (b.y - a.y) * u, a.z + (b.z - a.z) * u);
      this.tmpTan.set(b.x - a.x, b.y - a.y, b.z - a.z);
      if (this.tmpTan.lengthSq() < 1e-8) this.tmpTan.set(1, 0, 0);
      this.tmpTan.normalize();
      this.tmpSide.crossVectors(this.tmpTan, this.up);
      if (this.tmpSide.lengthSq() < 1e-6) this.tmpSide.set(1, 0, 0);
      this.tmpSide.normalize();
      const t = i / segs;
      const w = width * (0.35 + 0.65 * Math.sin(Math.min(1, t * 1.15) * Math.PI));
      const i6 = i * 6;
      positions.array[i6] = this.tmpPos.x + this.tmpSide.x * w;
      positions.array[i6 + 1] = this.tmpPos.y + this.tmpSide.y * w;
      positions.array[i6 + 2] = this.tmpPos.z + this.tmpSide.z * w;
      positions.array[i6 + 3] = this.tmpPos.x - this.tmpSide.x * w;
      positions.array[i6 + 4] = this.tmpPos.y - this.tmpSide.y * w;
      positions.array[i6 + 5] = this.tmpPos.z - this.tmpSide.z * w;
      normals.array[i6] = this.up.x;
      normals.array[i6 + 1] = this.up.y;
      normals.array[i6 + 2] = this.up.z;
      normals.array[i6 + 3] = this.up.x;
      normals.array[i6 + 4] = this.up.y;
      normals.array[i6 + 5] = this.up.z;
      uvs.array[i * 4] = 0;
      uvs.array[i * 4 + 1] = t;
      uvs.array[i * 4 + 2] = 1;
      uvs.array[i * 4 + 3] = t;
    }
    positions.needsUpdate = true;
    normals.needsUpdate = true;
    uvs.needsUpdate = true;
  }

  private writeClawRibbon(
    geo: THREE.BufferGeometry,
    curve: THREE.CatmullRomCurve3,
    width: number,
    lead = false,
    blade = false,
  ): void {
    const segs = 28;
    const positions = geo.getAttribute('position') as THREE.BufferAttribute;
    const normals = geo.getAttribute('normal') as THREE.BufferAttribute;
    const uvs = geo.getAttribute('uv') as THREE.BufferAttribute;
    const frames = blade ? null : curve.computeFrenetFrames(segs, false);
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      curve.getPointAt(t, this.tmpPos);
      let bx: number;
      let by: number;
      let bz: number;
      let nx: number;
      let ny: number;
      let nz: number;
      if (blade) {
        curve.getTangentAt(t, this.tmpTan);
        this.tmpSide.crossVectors(this.tmpTan, this.up);
        if (this.tmpSide.lengthSq() < 1e-6) this.tmpSide.set(1, 0, 0);
        this.tmpSide.normalize();
        bx = this.tmpSide.x;
        by = this.tmpSide.y;
        bz = this.tmpSide.z;
        nx = this.up.x;
        ny = this.up.y;
        nz = this.up.z;
      } else {
        const B = frames!.binormals[i];
        const N = frames!.normals[i];
        bx = B.x;
        by = B.y;
        bz = B.z;
        nx = N.x;
        ny = N.y;
        nz = N.z;
      }
      const taper = lead
        ? (blade ? 0.12 + 0.88 * t : 0.22 + 0.78 * t)
        : 0.35 + 0.65 * Math.sin(Math.min(1, t * 1.15) * Math.PI);
      const w = width * taper;
      const i6 = i * 6;
      positions.array[i6] = this.tmpPos.x + bx * w;
      positions.array[i6 + 1] = this.tmpPos.y + by * w;
      positions.array[i6 + 2] = this.tmpPos.z + bz * w;
      positions.array[i6 + 3] = this.tmpPos.x - bx * w;
      positions.array[i6 + 4] = this.tmpPos.y - by * w;
      positions.array[i6 + 5] = this.tmpPos.z - bz * w;
      normals.array[i6] = nx;
      normals.array[i6 + 1] = ny;
      normals.array[i6 + 2] = nz;
      normals.array[i6 + 3] = nx;
      normals.array[i6 + 4] = ny;
      normals.array[i6 + 5] = nz;
      uvs.array[i * 4] = 0;
      uvs.array[i * 4 + 1] = t;
      uvs.array[i * 4 + 2] = 1;
      uvs.array[i * 4 + 3] = t;
    }
    positions.needsUpdate = true;
    normals.needsUpdate = true;
    uvs.needsUpdate = true;
  }

  private makeTendrilTube(curve: THREE.CatmullRomCurve3, radius: number): THREE.BufferGeometry {
    const tubular = 18;
    const radial = 6;
    const frames = curve.computeFrenetFrames(tubular, false);
    const positions: number[] = [];
    const normals: number[] = [];
    const uvs: number[] = [];
    const centers: number[] = [];
    const indices: number[] = [];
    for (let i = 0; i <= tubular; i++) {
      const t = i / tubular;
      curve.getPointAt(t, this.tmpPos);
      const N = frames.normals[i];
      const B = frames.binormals[i];
      for (let j = 0; j <= radial; j++) {
        const v = (j / radial) * Math.PI * 2;
        const cx = Math.cos(v);
        const sy = Math.sin(v);
        const nx = cx * N.x + sy * B.x;
        const ny = cx * N.y + sy * B.y;
        const nz = cx * N.z + sy * B.z;
        positions.push(this.tmpPos.x + nx * radius, this.tmpPos.y + ny * radius, this.tmpPos.z + nz * radius);
        normals.push(nx, ny, nz);
        uvs.push(j / radial, t);
        centers.push(this.tmpPos.x, this.tmpPos.y, this.tmpPos.z);
      }
    }
    for (let i = 0; i < tubular; i++) {
      for (let j = 0; j < radial; j++) {
        const a = i * (radial + 1) + j;
        const b = (i + 1) * (radial + 1) + j;
        indices.push(a, b, a + 1, b, b + 1, a + 1);
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    geo.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
    geo.setAttribute('aCenter', new THREE.Float32BufferAttribute(centers, 3));
    geo.setIndex(indices);
    return geo;
  }
}

export function isT12Shooter(kind: number): boolean {
  return (
    kind === UnitKind.Ranger ||
    kind === UnitKind.Aegis ||
    kind === UnitKind.Valkyrie ||
    kind === UnitKind.VectorDrone ||
    kind === UnitKind.Tessera ||
    kind === UnitKind.NyxLasher ||
    kind === UnitKind.VesperSlinger ||
    kind === UnitKind.MawLeviathan
  );
}
