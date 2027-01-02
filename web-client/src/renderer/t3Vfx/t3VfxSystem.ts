import * as THREE from 'three';
import { PROJ_STRIDE, UnitKind, ZoneKind } from '../../simBridge';
import {
  createBladeMaterial,
  createChoirRingMaterial,
  createCrackDecalMaterial,
  createFaradayDomeMaterial,
  createFireVolumeMaterial,
  createHexDomeMaterial,
  createRingBandMaterial,
  createSmokeVolumeMaterial,
  createStarburstMaterial,
  createTendrilMaterial,
  createTendrilTubeMaterial,
} from './shaders';
import {
  makeFireTexture,
  makeGlowTexture,
  makePlasmaTexture,
  makeSmokeTexture,
  makeSparkTexture,
} from './textures';
import { getPlateTextures, type PlateTextureKey } from '../plateVfx/plateTextures';
import { PlateFxPool } from '../plateVfx/plateFxPool';
import { getPlateAtlases, type PlateAtlasId } from '../plateVfx/plateAtlases';

interface TimedFx {
  root: THREE.Object3D;
  life: number;
  maxLife: number;
  fade?: boolean;
  spin?: number;
  grow?: number;
  mats: THREE.Material[];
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
  atlas?: THREE.Texture;
  frame: number;
  hold: number;
  curl: number;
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

interface ZoneDome {
  key: string;
  mesh: THREE.Mesh;
  mat: THREE.ShaderMaterial;
  kind: number;
}

interface FaradayCage {
  x: number;
  z: number;
  y: number;
  radius: number;
  life: number;
  regen: number;
  group: THREE.Group;
}

interface LiveProj {
  root: THREE.Group;
  kind: number;
  trail: THREE.Sprite[];
}

const MAX_FX = 128;
const MAX_PARTICLES = 420;
const MAX_DEBRIS = 48;
const MAX_TRAIL = 28;

export class T3VfxSystem {
  private readonly scene: THREE.Scene;
  private readonly particleGroup = new THREE.Group();
  private readonly debrisGroup = new THREE.Group();
  private readonly fx: TimedFx[] = [];
  private readonly particles: Particle[] = [];
  private readonly debris: Debris[] = [];
  private readonly liveProj = new Map<number, LiveProj>();
  private readonly zoneDomes = new Map<string, ZoneDome>();
  private readonly cages: FaradayCage[] = [];
  private readonly up = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();
  private readonly tmpPos = new THREE.Vector3();
  private readonly hemiGeo = new THREE.SphereGeometry(1, 32, 18, 0, Math.PI * 2, 0, Math.PI * 0.52);
  private readonly sphereGeo = new THREE.SphereGeometry(1, 32, 20);
  private readonly sanctuaryGeo = new THREE.SphereGeometry(1, 36, 24);
  private readonly cylGeo = new THREE.CylinderGeometry(1, 1, 1, 12, 1, true);
  private readonly coneGeo = new THREE.ConeGeometry(1, 1, 10, 1, true);
  private readonly planeGeo = new THREE.PlaneGeometry(2, 2);
  private readonly sparkGeo = new THREE.SphereGeometry(0.045, 6, 5);
  private readonly shellBodyGeo = new THREE.CylinderGeometry(0.07, 0.085, 0.28, 10);
  private readonly shellNoseGeo = new THREE.ConeGeometry(0.07, 0.16, 10);
  private readonly debrisGeo = new THREE.TetrahedronGeometry(0.09, 0);
  private elapsed = 0;
  private readonly glowTex: THREE.CanvasTexture;
  private readonly smokeTex: THREE.CanvasTexture;
  private readonly fireTex: THREE.CanvasTexture;
  private readonly plasmaTex: THREE.CanvasTexture;
  private readonly sparkTex: THREE.CanvasTexture;
  private plasmaAtlas?: THREE.Texture;
  private readonly plateTex = getPlateTextures();
  private readonly plateAtlases = getPlateAtlases();
  private platePool!: PlateFxPool;
  private readonly shellMat: THREE.MeshStandardMaterial;
  private readonly shellRearMat: THREE.MeshBasicMaterial;
  private readonly debrisMat: THREE.MeshStandardMaterial;

  constructor(scene: THREE.Scene) {
    this.scene = scene;
    this.glowTex = makeGlowTexture();
    this.smokeTex = makeSmokeTexture();
    this.fireTex = makeFireTexture();
    this.plasmaTex = makePlasmaTexture();
    this.sparkTex = makeSparkTexture();
    this.shellMat = new THREE.MeshStandardMaterial({
      color: 0xb7b1a4,
      metalness: 0.82,
      roughness: 0.28,
    });
    this.shellRearMat = new THREE.MeshBasicMaterial({
      color: 0xff9a32,
      transparent: true,
      opacity: 0.95,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.debrisMat = new THREE.MeshStandardMaterial({
      color: 0x6a6258,
      roughness: 0.86,
      metalness: 0.12,
    });
    this.shellNoseGeo.translate(0, 0.2, 0);
    this.particleGroup.name = 't3ParticlePool';
    this.particleGroup.visible = false;
    this.debrisGroup.name = 't3DebrisPool';
    this.debrisGroup.visible = false;
    this.scene.add(this.particleGroup, this.debrisGroup);
    for (let i = 0; i < MAX_PARTICLES; i++) this.particles.push(this.makeParticle());
    for (let i = 0; i < MAX_DEBRIS; i++) this.debris.push(this.makeDebris());
    const loader = new THREE.TextureLoader();
    const prep = (tex: THREE.Texture) => {
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.repeat.set(1 / 8, 1 / 8);
      return tex;
    };
    loader.load('/assets/vfx/plasma_flipbook.png', (t) => { this.plasmaAtlas = prep(t); });
    this.platePool = new PlateFxPool(this.planeGeo, 48, 24);
    void this.plateTex.load();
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
    const map = this.plateTex.get(key);
    if (!map) return;
    const pooled = this.platePool.acquireSprite(map, additive);
    if (!pooled) return;
    pooled.mat.color.setRGB(1.45, 1.45, 1.45);
    pooled.sprite.position.set(x, y, z);
    pooled.sprite.scale.setScalar(scale);
    this.addFx(pooled.sprite, life, [pooled.mat]);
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
    const map = this.plateAtlases.get(atlas, frame);
    if (!map) return false;
    const pooled = this.platePool.acquireSprite(map, additive);
    if (!pooled) return false;
    pooled.mat.color.setRGB(1.7, 1.7, 1.7);
    pooled.mat.opacity = 1;
    pooled.mat.toneMapped = false;
    pooled.mat.userData.baseOpacity = 1;
    pooled.sprite.position.set(x, y, z);
    pooled.sprite.scale.setScalar(scale);
    this.addFx(pooled.sprite, life, [pooled.mat], { fade: false });
    return true;
  }

  private spawnPlateDecal(key: PlateTextureKey, x: number, z: number, y: number, radius: number, life: number): void {
    const map = this.plateTex.get(key);
    if (!map) return;
    const pooled = this.platePool.acquireDecal(map);
    if (!pooled) return;
    pooled.mat.color.setRGB(1.35, 1.35, 1.35);
    pooled.mesh.rotation.x = -Math.PI / 2;
    pooled.mesh.position.set(x, z + 0.055, y);
    pooled.mesh.scale.setScalar(radius);
    this.addFx(pooled.mesh, life, [pooled.mat], { grow: 0.06 });
  }

  spawnObeliskShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const startY = z + 1.28;
    const endY = tz + 0.18;
    this.spawnJaggedLance(x, startY, y, tx, endY, ty, 0.85);
    this.spawnPlateStarburst(tx, tz, ty, 4.05, 0.8);
    this.spawnPlateDecal('obeliskImpact', tx, tz, ty, 3.65, 0.85);
    this.spawnPlateDecal('starburstCyan', tx, tz, ty, 3.45, 0.75);
    this.spawnCrack(tx, tz, ty, 2.55, 0.85);
    for (let i = 0; i < 9; i++) {
      const j = 0.16 + i * 0.04;
      this.spawnLightning(
        x + (Math.random() - 0.5) * 0.1,
        startY - 0.06,
        y + (Math.random() - 0.5) * 0.1,
        tx + (Math.random() - 0.5) * 0.28,
        endY + 0.08,
        ty + (Math.random() - 0.5) * 0.28,
        i % 2 === 0 ? 0xd8ffff : 0x62f4ff,
        0.28,
        j,
      );
    }
    this.spawnSparks(tx, tz + 0.22, ty, 0x7af6ff, 18, 0.42);
    this.spawnParticleBurst(tx, tz + 0.2, ty, 0xb8fbff, 14, 0.35, 0.55, true, this.sparkTex);
  }

  spawnWardenSanctuary(x: number, z: number, y: number, radius: number): void {
    this.spawnDome(x, z, y, radius * 0.96, 'sanctuary', 5.0);
    this.spawnRingBand(x, z, y, radius * 0.72, 0x62f4ff, false, 0.75);
    this.spawnRingBand(x, z, y, radius * 0.98, 0x7af6ff, false, 0.7);
    this.spawnFlash(x, z + 0.40, y, 0x7af6ff, 0.18, radius * 0.28, 0.22);
  }

  spawnWeaverShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnBlade(x, z + 0.72, y, tx, tz + 0.45, ty, 0.7);
    this.spawnPlateBillboard('weaverBlade', (x + tx) * 0.5, z + 0.7, (y + ty) * 0.5, 2.55, 0.55);
    this.spawnFlash(x, z + 0.78, y, 0x9af8ff, 0.28, 1.15, 0.14);
    this.spawnSparks(tx, tz + 0.4, ty, 0x7af6ff, 10, 0.28);
    this.spawnLightning(x, z + 0.78, y, tx, tz + 0.42, ty, 0x9af8ff, 0.32, 0.18);
  }

  spawnWeaverEmp(x: number, z: number, y: number, radius: number): void {
    this.spawnRingBand(x, z, y, radius * 0.48, 0x62f4ff, false, 0.7);
    this.spawnRingBand(x, z, y, radius * 0.78, 0xffd15c, true, 0.85);
    this.spawnRingBand(x, z, y, radius * 1.08, 0xffe08a, true, 0.8);
    this.spawnPlateDecal('weaverRings', x, z, y, radius * 1.28, 0.85);
    this.spawnFlash(x, z + 0.85, y, 0xdffcff, 0.28, radius * 0.42, 0.28);
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2;
      this.spawnLightning(
        x,
        z + 0.7,
        y,
        x + Math.cos(a) * radius * 1.05,
        z + 0.18,
        y + Math.sin(a) * radius * 1.05,
        i % 2 === 0 ? 0x62f4ff : 0xffe08a,
        0.32,
        0.22,
      );
    }
  }

  spawnObeliskFocus(x: number, z: number, y: number): void {
    this.spawnRingBand(x, z, y, 1.15, 0x62f4ff, false, 0.5);
    this.spawnFlash(x, z + 1.35, y, 0xdffcff, 0.3, 1.2, 0.22);
  }

  spawnVulcanShot(x: number, y: number, z: number, tx: number, ty: number): void {
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const nx = dx / len;
    const nz = dz / len;
    this.spawnMuzzleCone(x + nx * 0.87, z + 1.67, y + nz * 0.87, nx, nz);
    this.spawnPlateBillboard('vulcanMuzzle', x + nx * 0.90, z + 1.67, y + nz * 0.90, 1.35, 0.35);
    this.spawnPlateBillboard('vulcanSmoke', x + nx * 1.6, z + 1.82, y + nz * 1.6, 2.2, 1.1, false);
    this.spawnPlateBillboard('fireBurst', x + nx * (len * 0.55), z + 1.70, y + nz * (len * 0.55), 0.55, 0.4);
    this.spawnSmokeRibbon(x + nx * 0.87, z + 1.65, y + nz * 0.87, tx, z + 1.82, ty, 2.0);
    for (let i = 0; i < 22; i++) {
      const t = i / 21;
      const curl = Math.sin(t * 11.0) * 0.16;
      this.spawnTrailPuff(
        x + nx * (0.87 + t * Math.max(1.6, len - 0.4)) + curl,
        z + 1.62 + t * 0.28 + Math.cos(t * 8.0) * 0.1,
        y + nz * (0.87 + t * Math.max(1.6, len - 0.4)) - curl,
        0.58 + t * 0.16,
        2.0,
      );
    }
  }

  spawnVulcanImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(4.6, radius * 3.6);
    this.spawnFlash(x, z + 0.85, y, 0xffe8c0, 0.45, 1.8, 0.12);
    this.spawnCrack(x, z, y, r * 0.38, 3.8);
    this.spawnFireVolume(x, z + 0.95, y, 2.85, 0.72);
    this.spawnPlateDecal('vulcanImpact', x, z, y, 3.8, 1.4);
    this.spawnPlateBillboard('vulcanFire', x, z + 1.15, y, 3.35, 0.7);
    this.spawnAtlasBillboard('vanguard_t3', 'vulcanFire', x, z + 1.25, y, 4.4, 0.85);
    this.spawnPlateBillboard('fireBurst', x, z + 0.95, y, 2.85, 0.55);
    this.spawnSmokeVolume(x + 0.08, z + 2.15, y - 0.05, 0.85, 2.15, 2.2);
    this.spawnPlateBillboard('vulcanSmoke', x, z + 2.15, y, 2.15, 1.4, false);
    this.spawnPlateBillboard('vulcanSmoke', x + 0.28, z + 2.85, y - 0.1, 1.55, 1.5, false);
    this.spawnThinSparks(x, z + 0.55, y, 36);
    this.spawnDebrisBurst(x, z + 0.28, y, 12);
  }

  spawnArgusShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const nx = dx / len;
    const nz = dz / len;
    const px = (-dz / len) * 0.59;
    const pz = (dx / len) * 0.59;
    const fx = 0.49;
    this.spawnMuzzleCone(x + nx * fx + px, z + 1.09, y + nz * fx + pz, nx, nz);
    this.spawnMuzzleCone(x + nx * fx - px, z + 1.09, y + nz * fx - pz, nx, nz);
    this.spawnPlateBillboard('argusMuzzle', x + nx * fx + px, z + 1.09, y + nz * fx + pz, 0.85, 0.28);
    this.spawnPlateBillboard('argusMuzzle', x + nx * fx - px, z + 1.09, y + nz * fx - pz, 0.85, 0.28);
    this.spawnTracer(x + nx * fx + px, z + 1.07, y + nz * fx + pz, tx, tz + 0.45, ty, 0xffd27a, 0.12);
    this.spawnTracer(x + nx * fx - px, z + 1.07, y + nz * fx - pz, tx, tz + 0.45, ty, 0xffc45a, 0.12);
  }

  spawnArgusFaraday(x: number, z: number, y: number, radius: number): void {
    this.spawnDome(x, z, y, radius * 1.04, 'faraday', 5.0);
    this.spawnPlateBillboard('argusDome', x, z + radius * 0.78, y, radius * 2.15, 1.4);
    this.spawnBranchingCage(x, z, y, radius, 5.0);
  }

  spawnBombardShot(x: number, y: number, z: number, tx = x + 2.4, ty = y + 1.1): void {
    this.spawnFlipbookBurst(x, z + 0.95, y, 0xff6ae8, 4, 0.45, 0.9, true, 'plasma');
    const dx = tx - x;
    const dy = ty - y;
    for (let i = 1; i <= 4; i++) {
      const t = i / 5;
      const arc = Math.sin(t * Math.PI) * 1.48;
      this.spawnPlateBillboard(
        'bombardPlasma',
        x + dx * t,
        z + 0.85 + arc,
        y + dy * t,
        2.35 - t * 0.3,
        0.62,
      );
    }
    this.spawnTendrilArc(x, z, y, tx, ty, 1.52, true, 0.55);
  }

  spawnBombardImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(1.65, radius * 1.45);
    this.spawnTendrilSplash(x, z, y, r * 0.85, true, 1.15);
    this.spawnTendrilTubes(x, z, y, r * 0.72, true, 1.05);
    this.spawnPlateDecal('bombardImpact', x, z, y, r * 1.45, 1.05);
    this.spawnPlateDecal('impactCyanB', x, z, y, r * 0.85, 0.8);
    this.spawnFlash(x, z + 0.4, y, 0xb01488, 0.06, r * 0.16, 0.12);
    this.spawnFlipbookBurst(x, z + 0.38, y, 0xc01898, 5, 0.55, 1.05, true, 'plasma');
    this.spawnFlipbookBurst(x, z + 0.5, y, 0x2eb8b0, 2, 0.45, 0.72, true, 'plasma');
    this.spawnMotes(x, z + 0.35, y, r * 0.8, 14, 1.1);
  }

  spawnCantorShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnFlash(x, z + 1.15, y, 0x7af6e8, 0.24, 1.05, 0.14);
    this.spawnPlateBillboard('cantorBeam', (x + tx) * 0.5, z + 0.85, (y + ty) * 0.5, 3.15, 0.45);
    this.spawnTracer(x, z + 1.05, y, tx, tz + 0.45, ty, 0x5ef0dc, 0.16);
    this.spawnRingBand(x, z, y, 0.95, 0xd45aff, false, 0.28);
  }

  spawnChoirResonance(x: number, z: number, y: number, radius: number): void {
    this.spawnChoirRings(x, z, y, radius * 1.55, 5.0);
    this.spawnPlateDecal('cantorRings', x, z, y, radius * 2.35, 1.6);
    this.spawnTendrilSplash(x, z, y, radius * 0.55, false, 5.0);
    this.spawnTendrilTubes(x, z, y, radius * 0.48, false, 5.0);
    this.spawnFlash(x, z + 1.2, y, 0x9af8f0, 0.28, radius * 0.42, 0.32);
    this.spawnMotes(x, z + 0.4, y, radius, 22, 5.0);
  }

  spawnCantorImpact(x: number, z: number, y: number, radius: number): void {
    this.spawnTendrilSplash(x, z, y, Math.max(0.9, radius * 1.15), false, 0.55);
    this.spawnFlash(x, z + 0.4, y, 0x5ef0dc, 0.12, 0.55, 0.16);
  }

  syncProjectiles(projData: Float32Array, projCount: number, alpha: number): void {
    const seen = new Set<number>();
    const count = Math.min(projCount, 64);
    for (let i = 0; i < count; i++) {
      const off = i * PROJ_STRIDE;
      const pid = Math.round(projData[off]);
      const kind = Math.round(projData[off + 2]);
      if (kind !== UnitKind.Vulcan && kind !== UnitKind.UmbraBombard) continue;
      const x = projData[off + 3];
      const y = projData[off + 4];
      const z = projData[off + 5];
      const px = projData[off + 6];
      const py = projData[off + 7];
      const pz = projData[off + 8];
      const wx = px + (x - px) * alpha;
      const wy = pz + (z - pz) * alpha;
      const wz = py + (y - py) * alpha;
      seen.add(pid);
      let live = this.liveProj.get(pid);
      if (!live) {
        live = this.makeLiveProj(kind);
        this.liveProj.set(pid, live);
      }
      live.root.position.set(wx, wy, wz);
      this.tmpDir.set(x - px, z - pz, y - py);
      if (this.tmpDir.lengthSq() > 1e-6) {
        this.tmpDir.normalize();
        live.root.quaternion.setFromUnitVectors(this.up, this.tmpDir);
      }
      this.updateTrail(live, wx, wy, wz);
      if (kind === UnitKind.Vulcan) {
        this.spawnTrailPuff(wx, wy, wz, 0.52, 2.0);
        this.spawnTrailPuff(wx + 0.05, wy - 0.04, wz + 0.04, 0.44, 2.0);
      } else if (kind === UnitKind.UmbraBombard) {
        this.spawnFlipbookBurst(wx, wy, wz, 0xd428b0, 1, 0.55, 0.7, true, 'plasma');
      }
    }
    for (const [pid, live] of this.liveProj) {
      if (seen.has(pid)) continue;
      this.disposeLiveProj(live);
      this.liveProj.delete(pid);
    }
  }

  syncZones(zoneData: Float32Array, zoneCount: number, stride: number, elapsedSec: number): void {
    this.elapsed = elapsedSec;
    const seen = new Set<string>();
    for (let i = 0; i < zoneCount; i++) {
      const off = i * stride;
      const kind = Math.round(zoneData[off]);
      if (kind !== ZoneKind.SanctuaryAura && kind !== ZoneKind.FaradayAura) continue;
      const x = zoneData[off + 2];
      const y = zoneData[off + 3];
      const z = zoneData[off + 4];
      const rad = zoneData[off + 5];
      const key = `${kind}:${x.toFixed(2)}:${y.toFixed(2)}`;
      seen.add(key);
      let dome = this.zoneDomes.get(key);
      if (!dome) {
        const mat =
          kind === ZoneKind.SanctuaryAura
            ? createHexDomeMaterial(new THREE.Color(0x3ad8ff), new THREE.Color(0x9af8ff))
            : createFaradayDomeMaterial();
        const mesh = new THREE.Mesh(kind === ZoneKind.FaradayAura ? this.sphereGeo : this.hemiGeo, mat);
        mesh.renderOrder = 3;
        this.scene.add(mesh);
        dome = { key, mesh, mat, kind };
        this.zoneDomes.set(key, dome);
      }
      dome.mesh.position.set(x, z, y);
      dome.mesh.scale.setScalar(rad);
      dome.mat.uniforms.uTime.value = elapsedSec;
      dome.mat.uniforms.uOpacity.value = 0.92;
    }
    for (const [key, dome] of this.zoneDomes) {
      if (seen.has(key)) continue;
      this.scene.remove(dome.mesh);
      dome.mat.dispose();
      this.zoneDomes.delete(key);
    }
  }

  step(dt: number): void {
    this.elapsed += dt;
    for (const dome of this.zoneDomes.values()) {
      dome.mat.uniforms.uTime.value = this.elapsed;
    }
    for (let i = this.cages.length - 1; i >= 0; i--) {
      const cage = this.cages[i];
      cage.life -= dt;
      cage.regen -= dt;
      if (cage.life <= 0) {
        this.scene.remove(cage.group);
        cage.group.traverse((obj) => {
          const line = obj as THREE.Line;
          if (line.geometry) line.geometry.dispose();
        });
        this.cages.splice(i, 1);
      } else if (cage.regen <= 0) {
        this.rebuildCage(cage);
        cage.regen = 0.06;
      }
    }
    for (const live of this.liveProj.values()) {
      live.root.traverse((obj) => {
        const mat = (obj as THREE.Mesh).material as THREE.ShaderMaterial | undefined;
        if (mat?.uniforms?.uTime) mat.uniforms.uTime.value = this.elapsed;
      });
    }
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
      const s = p.startScale + (p.endScale - p.startScale) * t;
      p.sprite.scale.setScalar(s);
      const fade = t < p.hold ? 1 : 1 - (t - p.hold) / Math.max(0.001, 1 - p.hold);
      p.sprite.material.opacity = p.baseOpacity * fade;
      if (p.curl !== 0) {
        p.sprite.position.x += Math.sin(this.elapsed * 3.2 + p.curl) * 0.012;
        p.sprite.position.z += Math.cos(this.elapsed * 2.7 + p.curl) * 0.012;
      }
      if (p.atlas) {
        p.frame = Math.min(63, t * 63);
        const fi = Math.floor(p.frame);
        p.atlas.offset.set((fi % 8) / 8, 1 - (Math.floor(fi / 8) + 1) / 8);
      }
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
    for (let i = this.fx.length - 1; i >= 0; i--) {
      const f = this.fx[i];
      f.life -= dt;
      const p = Math.max(0, f.life / f.maxLife);
      if (f.spin) f.root.rotation.y += f.spin * dt;
      if (f.grow) {
        const s = 1 + (1 - p) * f.grow;
        f.root.scale.setScalar(s);
      }
      for (const mat of f.mats) {
        const anyMat = mat as THREE.ShaderMaterial & THREE.MeshBasicMaterial & THREE.SpriteMaterial;
        if (anyMat.uniforms?.uTime) anyMat.uniforms.uTime.value = this.elapsed;
        if (anyMat.uniforms?.uOpacity) anyMat.uniforms.uOpacity.value = f.fade === false ? 1 : p;
        if (anyMat.uniforms?.uAge) anyMat.uniforms.uAge.value = 1 - p;
        if (anyMat.uniforms?.uGrow) {
          const age = 1 - p;
          anyMat.uniforms.uGrow.value = age < 0.28 ? age / 0.28 : age > 0.72 ? (1 - age) / 0.28 : 1;
        }
        if ('opacity' in anyMat && !anyMat.uniforms) {
          anyMat.opacity = (f.fade === false ? 1 : p) * (anyMat.userData.baseOpacity ?? 1);
        }
      }
      const sparks = f.root.userData.sparks as
        | { vx: number; vy: number; vz: number; grav: number }[]
        | undefined;
      if (sparks) {
        f.root.children.forEach((child, idx) => {
          const s = sparks[idx];
          if (!s) return;
          s.vy -= s.grav * dt;
          child.position.x += s.vx * dt;
          child.position.y += s.vy * dt;
          child.position.z += s.vz * dt;
        });
      }
      if (f.life <= 0) {
        this.disposeFx(f);
        this.fx.splice(i, 1);
      }
    }
  }

  clear(): void {
    for (const f of this.fx) this.disposeFx(f);
    this.fx.length = 0;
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
    for (const live of this.liveProj.values()) this.disposeLiveProj(live);
    this.liveProj.clear();
    for (const dome of this.zoneDomes.values()) {
      this.scene.remove(dome.mesh);
      dome.mat.dispose();
    }
    this.zoneDomes.clear();
    for (const cage of this.cages) this.scene.remove(cage.group);
    this.cages.length = 0;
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
      sprite,
      vx: 0,
      vy: 0,
      vz: 0,
      life: 0,
      maxLife: 1,
      startScale: 0.2,
      endScale: 0.6,
      rise: 0,
      drag: 0.4,
      baseOpacity: 0.7,
      active: false,
      frame: 0,
      hold: 0,
      curl: 0,
    };
  }

  private makeDebris(): Debris {
    const mesh = new THREE.Mesh(this.debrisGeo, this.debrisMat);
    mesh.visible = false;
    mesh.castShadow = true;
    this.debrisGroup.add(mesh);
    return { mesh, vx: 0, vy: 0, vz: 0, rx: 0, ry: 0, rz: 0, life: 0, active: false };
  }

  private spawnParticle(
    x: number,
    y: number,
    z: number,
    color: number,
    start: number,
    end: number,
    life: number,
    additive: boolean,
    map: THREE.Texture,
    rise: number,
    opacity: number,
  ): Particle | undefined {
    const slot = this.particles.find((p) => !p.active);
    if (!slot) return undefined;
    slot.active = true;
    slot.life = life;
    slot.maxLife = life;
    slot.startScale = start;
    slot.endScale = end;
    slot.rise = rise;
    slot.drag = additive ? 0.8 : 0.35;
    slot.baseOpacity = opacity;
    slot.vx = (Math.random() - 0.5) * (additive ? 1.4 : 0.55);
      slot.vy = additive ? 0.35 + Math.random() * 0.7 : 0.45 + Math.random() * 0.55;
    slot.vz = (Math.random() - 0.5) * (additive ? 1.4 : 0.55);
    slot.sprite.visible = true;
    this.particleGroup.visible = true;
    slot.sprite.position.set(x, y, z);
    slot.sprite.scale.setScalar(start);
    slot.atlas = undefined;
    slot.frame = 0;
    slot.hold = 0;
    slot.curl = 0;
    slot.sprite.renderOrder = additive ? 4 : 2;
    slot.sprite.material.map = map;
    slot.sprite.material.color.setHex(color);
    slot.sprite.material.blending = additive ? THREE.AdditiveBlending : THREE.NormalBlending;
    slot.sprite.material.opacity = opacity;
    return slot;
  }

  private spawnFlipbookBurst(
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    life: number,
    endScale: number,
    additive: boolean,
    kind: 'smoke' | 'fire' | 'plasma',
  ): void {
    const fallback = kind === 'smoke' ? this.smokeTex : kind === 'fire' ? this.fireTex : this.plasmaTex;
    for (let i = 0; i < count; i++) {
      this.spawnParticle(
        x + (Math.random() - 0.5) * 0.3,
        y + Math.random() * 0.25,
        z + (Math.random() - 0.5) * 0.3,
        color,
        0.55 + Math.random() * 0.35,
        endScale * (0.85 + Math.random() * 0.4),
        life * (0.8 + Math.random() * 0.35),
        additive,
        fallback,
        additive ? 0.35 : 0.7,
        additive ? 0.95 : 0.9,
      );
    }
  }

  private spawnParticleBurst(
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    life: number,
    endScale: number,
    additive: boolean,
    map: THREE.Texture,
  ): void {
    for (let i = 0; i < count; i++) {
      this.spawnParticle(
        x + (Math.random() - 0.5) * 0.25,
        y + Math.random() * 0.2,
        z + (Math.random() - 0.5) * 0.25,
        color,
        (additive ? 0.22 : 0.55) + Math.random() * 0.28,
        endScale * (0.85 + Math.random() * 0.45),
        life * (0.75 + Math.random() * 0.4),
        additive,
        map,
        additive ? 0.7 : 0.55 + Math.random() * 0.35,
        additive ? 0.9 : 0.88,
      );
    }
  }

  private spawnDebrisBurst(x: number, y: number, z: number, count: number): void {
    let spawned = 0;
    for (const d of this.debris) {
      if (d.active) continue;
      d.active = true;
      d.life = 1.15 + Math.random() * 0.45;
      d.mesh.visible = true;
      this.debrisGroup.visible = true;
      d.mesh.position.set(x, y, z);
      d.mesh.scale.setScalar(0.7 + Math.random() * 1.1);
      const ang = Math.random() * Math.PI * 2;
      d.vx = Math.cos(ang) * (3.4 + Math.random() * 5.2);
      d.vy = 3.4 + Math.random() * 4.2;
      d.vz = Math.sin(ang) * (3.4 + Math.random() * 5.2);
      d.rx = (Math.random() - 0.5) * 10;
      d.ry = (Math.random() - 0.5) * 10;
      d.rz = (Math.random() - 0.5) * 10;
      spawned++;
      if (spawned >= count) break;
    }
  }

  private makeLiveProj(kind: number): LiveProj {
    const root = new THREE.Group();
    if (kind === UnitKind.Vulcan) {
      const body = new THREE.Mesh(this.shellBodyGeo, this.shellMat);
      const nose = new THREE.Mesh(this.shellNoseGeo, this.shellMat);
      nose.position.y = 0.2;
      const rear = new THREE.Mesh(this.sparkGeo, this.shellRearMat);
      rear.position.y = -0.16;
      rear.scale.setScalar(2.4);
      const haze = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: this.fireTex,
          color: 0xff9a32,
          transparent: true,
          opacity: 0.7,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      haze.position.y = -0.22;
      haze.scale.setScalar(0.55);
      root.add(body, nose, rear, haze);
    } else {
      const halo = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: this.plasmaAtlas ?? this.plasmaTex,
          color: 0xd020a0,
          transparent: true,
          opacity: 0.82,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      halo.scale.set(0.55, 1.15, 1);
      const wisp = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: this.plasmaTex,
          color: 0xc84aff,
          transparent: true,
          opacity: 0.7,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      wisp.position.y = -0.42;
      wisp.scale.set(0.28, 0.95, 1);
      root.add(halo, wisp);
    }
    this.scene.add(root);
    const trail: THREE.Sprite[] = [];
    for (let i = 0; i < MAX_TRAIL; i++) {
      const sprite = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: kind === UnitKind.Vulcan ? this.smokeTex : this.plasmaTex,
          color: kind === UnitKind.Vulcan ? 0x6a655c : 0xff6ae8,
          transparent: true,
          opacity: 0.0,
          depthWrite: false,
          blending: kind === UnitKind.Vulcan ? THREE.NormalBlending : THREE.AdditiveBlending,
        }),
      );
      sprite.material.color.setHex(kind === UnitKind.Vulcan ? 0xc8c2b8 : 0xff6ae8);
      sprite.visible = false;
      this.scene.add(sprite);
      trail.push(sprite);
    }
    return { root, kind, trail };
  }

  private updateTrail(live: LiveProj, x: number, y: number, z: number): void {
    for (let i = live.trail.length - 1; i > 0; i--) {
      live.trail[i].position.copy(live.trail[i - 1].position);
      live.trail[i].visible = live.trail[i - 1].visible;
      live.trail[i].material.opacity = live.trail[i - 1].material.opacity * 0.82;
      live.trail[i].scale.copy(live.trail[i - 1].scale).multiplyScalar(1.06);
    }
    live.trail[0].position.set(x, y, z);
    live.trail[0].visible = true;
    live.trail[0].material.opacity = live.kind === UnitKind.Vulcan ? 0.7 : 0.85;
    live.trail[0].scale.setScalar(live.kind === UnitKind.Vulcan ? 0.48 : 0.55);
  }

  private disposeLiveProj(live: LiveProj): void {
    this.scene.remove(live.root);
    live.root.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      const mat = mesh.material as THREE.Material | undefined;
      if (mat && mat !== this.shellMat && mat !== this.shellRearMat) mat.dispose();
    });
    for (const sprite of live.trail) {
      this.scene.remove(sprite);
      sprite.material.dispose();
    }
  }

  private spawnJaggedLance(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    life: number,
  ): void {
    const pts: THREE.Vector3[] = [new THREE.Vector3(x0, y0, z0)];
    const segs = 7;
    for (let i = 1; i < segs; i++) {
      const t = i / segs;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + (Math.random() - 0.5) * 0.34,
          y0 + (y1 - y0) * t + (Math.random() - 0.5) * 0.18,
          z0 + (z1 - z0) * t + (Math.random() - 0.5) * 0.34,
        ),
      );
    }
    pts.push(new THREE.Vector3(x1, y1, z1));
    const group = new THREE.Group();
    const mats: THREE.Material[] = [];
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i];
      const b = pts[i + 1];
      this.tmpDir.copy(b).sub(a);
      const len = Math.max(0.05, this.tmpDir.length());
      this.tmpDir.normalize();
      const quat = new THREE.Quaternion().setFromUnitVectors(this.up, this.tmpDir);
      const outerMat = new THREE.MeshBasicMaterial({
        color: 0x4adfff,
        transparent: true,
        opacity: 0.55,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      outerMat.userData.baseOpacity = 0.55;
      const coreMat = new THREE.MeshBasicMaterial({
        color: 0xb8fbff,
        transparent: true,
        opacity: 0.95,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      coreMat.userData.baseOpacity = 0.95;
      const outer = new THREE.Mesh(this.cylGeo, outerMat);
      const core = new THREE.Mesh(this.cylGeo, coreMat);
      outer.scale.set(0.052, len, 0.052);
      core.scale.set(0.02, len, 0.02);
      const mid = a.clone().lerp(b, 0.5);
      outer.position.copy(mid);
      core.position.copy(mid);
      outer.quaternion.copy(quat);
      core.quaternion.copy(quat);
      group.add(outer, core);
      mats.push(outerMat, coreMat);
    }
    this.addFx(group, life, mats);
    this.spawnSparks(x1, y1, z1, 0x7af6ff, 12, 0.35);
  }

  private spawnMuzzleCone(x: number, y: number, z: number, nx: number, nz: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color: 0xffc45a,
      transparent: true,
      opacity: 0.9,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.9;
    const mesh = new THREE.Mesh(this.coneGeo, mat);
    mesh.scale.set(0.28, 0.95, 0.28);
    mesh.position.set(x, y, z);
    this.tmpDir.set(nx, 0.15, nz).normalize();
    mesh.quaternion.setFromUnitVectors(this.up, this.tmpDir);
    this.addFx(mesh, 0.12, [mat]);
  }

  private spawnRibbon(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    life: number,
    additive: boolean,
  ): void {
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= 10; i++) {
      const t = i / 10;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + Math.sin(t * 6.0) * 0.12,
          y0 + (y1 - y0) * t + t * 0.35,
          z0 + (z1 - z0) * t + Math.cos(t * 5.0) * 0.1,
        ),
      );
    }
    const curve = new THREE.CatmullRomCurve3(pts);
    const geo = new THREE.TubeGeometry(curve, 16, additive ? 0.035 : 0.09, 5, false);
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: additive ? 0.7 : 0.55,
      depthWrite: false,
      blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
    });
    mat.userData.baseOpacity = additive ? 0.7 : 0.55;
    this.addFx(new THREE.Mesh(geo, mat), life, [mat]);
  }

  private spawnBranchingCage(x: number, z: number, y: number, radius: number, life: number): void {
    const group = new THREE.Group();
    this.scene.add(group);
    const cage: FaradayCage = { x, z, y, radius, life, regen: 0, group };
    this.rebuildCage(cage);
    this.cages.push(cage);
  }

  private rebuildCage(cage: FaradayCage): void {
    while (cage.group.children.length) {
      const child = cage.group.children[0] as THREE.Line;
      cage.group.remove(child);
      child.geometry.dispose();
    }
    const mat = new THREE.LineBasicMaterial({
      color: 0xff6a2a,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    for (let i = 0; i < 10; i++) {
      const pts: THREE.Vector3[] = [];
      let theta = Math.random() * Math.PI * 2;
      let phi = 0.25 + Math.random() * 0.9;
      for (let s = 0; s < 7; s++) {
        pts.push(
          new THREE.Vector3(
            cage.x + Math.cos(theta) * Math.sin(phi) * cage.radius,
            cage.z + Math.cos(phi) * cage.radius,
            cage.y + Math.sin(theta) * Math.sin(phi) * cage.radius,
          ),
        );
        theta += (Math.random() - 0.5) * 0.55;
        phi += (Math.random() - 0.35) * 0.28;
        phi = Math.max(0.12, Math.min(1.45, phi));
      }
      cage.group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
      if (Math.random() < 0.7) {
        const branch: THREE.Vector3[] = [pts[3].clone()];
        let bt = theta + 0.6;
        let bp = phi;
        for (let s = 0; s < 4; s++) {
          bp += (Math.random() - 0.4) * 0.22;
          bt += (Math.random() - 0.5) * 0.4;
          branch.push(
            new THREE.Vector3(
              cage.x + Math.cos(bt) * Math.sin(bp) * cage.radius,
              cage.z + Math.cos(bp) * cage.radius,
              cage.y + Math.sin(bt) * Math.sin(bp) * cage.radius,
            ),
          );
        }
        cage.group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(branch), mat));
      }
    }
  }

  private spawnFireVolume(x: number, y: number, z: number, radius: number, life: number): void {
    const mat = createFireVolumeMaterial();
    mat.uniforms.uCenter.value.set(x, y, z);
    mat.uniforms.uRadius.value = radius;
    const mesh = new THREE.Mesh(this.sphereGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.setScalar(radius * 1.15);
    mesh.renderOrder = 5;
    this.addFx(mesh, life, [mat]);
  }

  private spawnSmokeVolume(x: number, y: number, z: number, radius: number, height: number, life: number): void {
    const mat = createSmokeVolumeMaterial();
    mat.uniforms.uCenter.value.set(x, y, z);
    mat.uniforms.uRadius.value = radius;
    mat.uniforms.uHeight.value = height;
    const mesh = new THREE.Mesh(this.sphereGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.set(radius * 1.6, height * 1.15, radius * 1.6);
    mesh.renderOrder = 4;
    this.addFx(mesh, life, [mat]);
  }

  private makeTendrilTube(curve: THREE.CatmullRomCurve3, radius: number): THREE.BufferGeometry {
    const tubular = 28;
    const radial = 7;
    const frames = curve.computeFrenetFrames(tubular, false);
    const positions: number[] = [];
    const normals: number[] = [];
    const uvs: number[] = [];
    const centers: number[] = [];
    const indices: number[] = [];
    for (let i = 0; i <= tubular; i++) {
      const t = i / tubular;
      const center = curve.getPointAt(t);
      const nrm = frames.normals[i];
      const bin = frames.binormals[i];
      const taper = 1 - t * 0.82;
      for (let j = 0; j <= radial; j++) {
        const v = (j / radial) * Math.PI * 2;
        const nx = Math.cos(v) * nrm.x + Math.sin(v) * bin.x;
        const ny = Math.cos(v) * nrm.y + Math.sin(v) * bin.y;
        const nz = Math.cos(v) * nrm.z + Math.sin(v) * bin.z;
        positions.push(center.x + nx * radius * taper, center.y + ny * radius * taper, center.z + nz * radius * taper);
        normals.push(nx, ny, nz);
        uvs.push(j / radial, t);
        centers.push(center.x, center.y, center.z);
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

  private spawnTrailPuff(x: number, y: number, z: number, width: number, life: number): void {
    const live = this.spawnParticle(x, y, z, 0xd8d2c8, width, width * 1.55, life, false, this.smokeTex, 0.14, 0.82);
    if (!live) return;
    live.hold = 0.28;
    live.curl = Math.random() * 8;
    live.vx *= 0.12;
    live.vz *= 0.12;
    live.vy = 0.1 + Math.random() * 0.08;
    live.sprite.renderOrder = 2;
  }

  private spawnSmokeRibbon(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    life: number,
  ): void {
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= 16; i++) {
      const t = i / 16;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + Math.sin(t * 8.0) * 0.1,
          y0 + (y1 - y0) * t + t * 0.28,
          z0 + (z1 - z0) * t + Math.cos(t * 6.5) * 0.08,
        ),
      );
    }
    const curve = new THREE.CatmullRomCurve3(pts);
    const geo = new THREE.TubeGeometry(curve, 28, 0.28, 7, false);
    const mat = new THREE.MeshBasicMaterial({
      color: 0xb8b2a8,
      map: this.smokeTex,
      transparent: true,
      opacity: 0.7,
      depthWrite: false,
      blending: THREE.NormalBlending,
    });
    mat.userData.baseOpacity = 0.7;
    this.addFx(new THREE.Mesh(geo, mat), life, [mat]);
  }

  private spawnThinSparks(x: number, y: number, z: number, count: number): void {
    const group = new THREE.Group();
    const mat = new THREE.LineBasicMaterial({
      color: 0xffd27a,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.95;
    const sparks: { vx: number; vy: number; vz: number; grav: number }[] = [];
    for (let i = 0; i < count; i++) {
      const a = Math.random() * Math.PI * 2;
      const spd = 2.2 + Math.random() * 3.4;
      const vx = Math.cos(a) * spd;
      const vy = 1.4 + Math.random() * 2.6;
      const vz = Math.sin(a) * spd;
      const geo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(x, y, z),
        new THREE.Vector3(x - vx * 0.04, y - vy * 0.04, z - vz * 0.04),
      ]);
      const line = new THREE.Line(geo, mat);
      group.add(line);
      sparks.push({ vx, vy, vz, grav: 9.5 });
    }
    group.userData.sparks = sparks;
    this.addFx(group, 0.45, [mat]);
  }

  private spawnPlateStarburst(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createStarburstMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.05, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { grow: 0.12 });
  }

  private spawnBlade(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    life: number,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    this.tmpDir.copy(end).sub(start);
    const len = Math.max(0.8, this.tmpDir.length());
    this.tmpDir.normalize();
    const quat = new THREE.Quaternion().setFromUnitVectors(this.up, this.tmpDir);
    const mat = createBladeMaterial();
    const mesh = new THREE.Mesh(new THREE.OctahedronGeometry(1, 0), mat);
    mesh.scale.set(0.12, Math.max(len, 2.2) * 0.5, 0.045);
    this.spawnRibbon(x0, y0, z0, x1, y1, z1, 0x7af6ff, life, true);
    mesh.position.copy(start).lerp(end, 0.5);
    mesh.quaternion.copy(quat);
    this.addFx(mesh, life, [mat]);
    for (let i = 1; i <= 5; i++) {
      const t = i / 6;
      this.tmpPos.copy(start).lerp(end, t);
      this.spawnParticle(this.tmpPos.x, this.tmpPos.y, this.tmpPos.z, 0x7af6ff, 0.16, 0.28, 0.28, true, this.glowTex, 0.05, 0.55);
    }
  }

  private spawnTracer(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    life: number,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    this.tmpDir.copy(end).sub(start);
    const len = Math.max(0.08, this.tmpDir.length());
    this.tmpDir.normalize();
    const quat = new THREE.Quaternion().setFromUnitVectors(this.up, this.tmpDir);
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.95;
    const mesh = new THREE.Mesh(this.cylGeo, mat);
    mesh.scale.set(0.028, len, 0.028);
    mesh.position.copy(start).lerp(end, 0.5);
    mesh.quaternion.copy(quat);
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    coreMat.userData.baseOpacity = 0.95;
    const core = new THREE.Mesh(this.cylGeo, coreMat);
    core.scale.set(0.012, len * 0.98, 0.012);
    mesh.add(core);
    this.addFx(mesh, life, [mat, coreMat]);
  }

  private spawnDome(x: number, z: number, y: number, radius: number, kind: 'sanctuary' | 'faraday', life: number): void {
    const mat =
      kind === 'sanctuary'
        ? createHexDomeMaterial(new THREE.Color(0x3ad8ff), new THREE.Color(0x9af8ff))
        : createFaradayDomeMaterial();
    const mesh = new THREE.Mesh(kind === 'faraday' ? this.sphereGeo : this.sanctuaryGeo, mat);
    mesh.position.set(x, kind === 'sanctuary' ? z + radius * 0.72 : z + radius * 0.55, y);
    mesh.scale.setScalar(radius);
    mesh.renderOrder = 3;
    this.addFx(mesh, life, [mat], { fade: true });
  }

  private spawnTendrilSplash(x: number, z: number, y: number, radius: number, magenta: boolean, life: number): void {
    const mat = createTendrilMaterial(magenta);
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.055, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { grow: life > 1 ? 0.04 : 0.22 });
  }

  private spawnTendrilTubes(x: number, z: number, y: number, radius: number, magenta: boolean, life: number): void {
    const group = new THREE.Group();
    const mats: THREE.Material[] = [];
    const count = 11;
    for (let i = 0; i < count; i++) {
      const a = (i / count) * Math.PI * 2 + 0.2;
      const lift = 0.18 + (i % 3) * 0.12;
      const pts = [
        new THREE.Vector3(x, z + 0.08, y),
        new THREE.Vector3(x + Math.cos(a) * radius * 0.22, z + lift, y + Math.sin(a) * radius * 0.22),
        new THREE.Vector3(
          x + Math.cos(a + 0.28) * radius * 0.52,
          z + lift * 1.35,
          y + Math.sin(a + 0.28) * radius * 0.52,
        ),
        new THREE.Vector3(
          x + Math.cos(a + 0.08) * radius * 0.82,
          z + 0.12 + (i % 2) * 0.16,
          y + Math.sin(a + 0.08) * radius * 0.82,
        ),
        new THREE.Vector3(x + Math.cos(a) * radius * 1.02, z + 0.06, y + Math.sin(a) * radius * 1.02),
      ];
      const curve = new THREE.CatmullRomCurve3(pts);
      const geo = this.makeTendrilTube(curve, magenta ? 0.14 : 0.1);
      const mat = createTendrilTubeMaterial(magenta);
      mats.push(mat);
      group.add(new THREE.Mesh(geo, mat));
      if (i % 2 === 0) {
        const ba = a + 0.45;
        const branch = new THREE.CatmullRomCurve3([
          pts[2].clone(),
          new THREE.Vector3(pts[2].x + Math.cos(ba) * radius * 0.18, pts[2].y + 0.12, pts[2].z + Math.sin(ba) * radius * 0.18),
          new THREE.Vector3(pts[2].x + Math.cos(ba) * radius * 0.32, pts[2].y + 0.04, pts[2].z + Math.sin(ba) * radius * 0.32),
        ]);
        const bgeo = this.makeTendrilTube(branch, 0.055);
        const bmat = createTendrilTubeMaterial(magenta);
        mats.push(bmat);
        group.add(new THREE.Mesh(bgeo, bmat));
      }
    }
    this.addFx(group, life, mats);
  }

  private spawnTendrilArc(
    x: number, z: number, y: number, tx: number, ty: number, height: number, magenta: boolean, life: number,
  ): void {
    const group = new THREE.Group();
    const mats: THREE.Material[] = [];
    for (let k = 0; k < 3; k++) {
      const side = (k - 1) * 0.28;
      const pts = [
        new THREE.Vector3(x, z + 0.7, y),
        new THREE.Vector3(x + (tx - x) * 0.28 + side, z + 0.7 + height * 0.72, y + (ty - y) * 0.28),
        new THREE.Vector3(x + (tx - x) * 0.58 - side * 0.6, z + 0.55 + height, y + (ty - y) * 0.58),
        new THREE.Vector3(x + (tx - x) * 0.82 + side * 0.4, z + 0.45 + height * 0.35, y + (ty - y) * 0.82),
        new THREE.Vector3(tx, z + 0.18, ty),
      ];
      const curve = new THREE.CatmullRomCurve3(pts);
      const geo = this.makeTendrilTube(curve, 0.042 + k * 0.008);
      const mat = createTendrilTubeMaterial(magenta);
      mats.push(mat);
      group.add(new THREE.Mesh(geo, mat));
    }
    this.addFx(group, life, mats);
  }

  private spawnChoirRings(x: number, z: number, y: number, radius: number, life: number): void {
    const innerMat = createChoirRingMaterial(true);
    const outerMat = createChoirRingMaterial(false);
    const midMat = createChoirRingMaterial(true);
    const inner = new THREE.Mesh(this.planeGeo, innerMat);
    const mid = new THREE.Mesh(this.planeGeo, midMat);
    const outer = new THREE.Mesh(this.planeGeo, outerMat);
    for (const m of [inner, mid, outer]) {
      m.rotation.x = -Math.PI / 2;
      m.position.set(x, z + 0.07, y);
    }
    inner.scale.setScalar(radius * 0.4);
    mid.scale.setScalar(radius * 0.68);
    outer.scale.setScalar(radius * 1.04);
    const group = new THREE.Group();
    group.add(inner, mid, outer);
    this.addFx(group, life, [innerMat, midMat, outerMat], { spin: 0.28 });
  }

  private spawnRingBand(
    x: number,
    z: number,
    y: number,
    radius: number,
    color: number,
    gold: boolean,
    life: number,
  ): void {
    const mat = createRingBandMaterial(new THREE.Color(color), gold);
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.065, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { grow: 0.08 });
  }

  private spawnCrack(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createCrackDecalMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.rotation.z = Math.random() * Math.PI;
    mesh.position.set(x, z + 0.04, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat]);
  }

  private spawnFlash(x: number, y: number, z: number, color: number, start: number, end: number, life: number): void {
    const mat = new THREE.SpriteMaterial({
      color,
      map: this.glowTex,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.95;
    const sprite = new THREE.Sprite(mat);
    sprite.position.set(x, y, z);
    sprite.scale.setScalar(start);
    this.addFx(sprite, life, [mat], { grow: (end - start) / Math.max(0.001, start) });
  }

  private spawnSparks(x: number, y: number, z: number, color: number, count: number, life: number): void {
    const group = new THREE.Group();
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 1,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 1;
    const sparks: { vx: number; vy: number; vz: number; grav: number }[] = [];
    for (let i = 0; i < count; i++) {
      const mesh = new THREE.Mesh(this.sparkGeo, mat);
      mesh.position.set(x, y, z);
      group.add(mesh);
      const ang = Math.random() * Math.PI * 2;
      const spd = 1.4 + Math.random() * 3.2;
      sparks.push({
        vx: Math.cos(ang) * spd,
        vy: 1.6 + Math.random() * 2.8,
        vz: Math.sin(ang) * spd,
        grav: 9.5,
      });
    }
    group.userData.sparks = sparks;
    this.addFx(group, life, [mat]);
  }

  private spawnMotes(x: number, y: number, z: number, radius: number, count: number, life: number): void {
    for (let i = 0; i < count; i++) {
      const a = Math.random() * Math.PI * 2;
      const r = Math.random() * radius;
      this.spawnParticle(
        x + Math.cos(a) * r,
        y + Math.random() * 1.1,
        z + Math.sin(a) * r,
        i % 2 === 0 ? 0xd8a0ff : 0x7af0e8,
        0.06,
        0.1,
        life * (0.7 + Math.random() * 0.3),
        true,
        this.glowTex,
        0.12,
        0.8,
      );
    }
  }

  private spawnLightning(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    life: number,
    jitter = 0.22,
  ): void {
    const pts: THREE.Vector3[] = [];
    const segs = 8;
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const j = i === 0 || i === segs ? 0 : jitter;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + (Math.random() - 0.5) * j,
          y0 + (y1 - y0) * t + (Math.random() - 0.5) * j,
          z0 + (z1 - z0) * t + (Math.random() - 0.5) * j,
        ),
      );
    }
    const curve = new THREE.CatmullRomCurve3(pts);
    const geo = new THREE.TubeGeometry(curve, 12, 0.01, 4, false);
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.95;
    const mesh = new THREE.Mesh(geo, mat);
    this.addFx(mesh, life, [mat]);
  }

  private addFx(
    root: THREE.Object3D,
    life: number,
    mats: THREE.Material[],
    extra?: { fade?: boolean; spin?: number; grow?: number },
  ): void {
    if (this.fx.length >= MAX_FX) {
      const old = this.fx.shift();
      if (old) this.disposeFx(old);
    }
    this.scene.add(root);
    this.fx.push({
      root,
      life,
      maxLife: life,
      mats,
      fade: extra?.fade,
      spin: extra?.spin,
      grow: extra?.grow,
    });
  }

  private disposeFx(f: TimedFx): void {
    this.scene.remove(f.root);
    if (this.platePool.releaseObject(f.root)) return;
    f.root.traverse((obj) => {
      if (this.platePool.releaseObject(obj)) return;
      const geo = (obj as THREE.Mesh).geometry;
      if (
        geo &&
        geo !== this.hemiGeo &&
        geo !== this.sanctuaryGeo &&
        geo !== this.sphereGeo &&
        geo !== this.cylGeo &&
        geo !== this.coneGeo &&
        geo !== this.planeGeo &&
        geo !== this.sparkGeo
      ) {
        geo.dispose();
      }
    });
    for (const mat of f.mats) {
      if (!mat.userData.pooled) mat.dispose();
    }
  }
}

export function decodeT3Source(value: number): number {
  return value >= 1000 ? Math.round(value) - 1000 : -1;
}

export function isT3Shooter(kind: number): boolean {
  return (
    kind === UnitKind.Vulcan ||
    kind === UnitKind.Argus ||
    kind === UnitKind.NaniteWeaver ||
    kind === UnitKind.PrismObelisk ||
    kind === UnitKind.SanctumWarden ||
    kind === UnitKind.VeilCantor ||
    kind === UnitKind.UmbraBombard
  );
}
