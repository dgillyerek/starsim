import { ingestSimEvents as dispatchSimEvents } from './simEventVfx';
import * as THREE from 'three';
import { Faction } from '../simBridge';
import type {
  BuildingVisual,
  FxBeam,
  FxDome,
  FxLightning,
  FxRing,
  FxSlash,
  FxTracer,
  PooledLight,
  RenderedBuildingInfo,
} from './types';
import type { VfxTextureCache } from './vfxTextures';
import { T3VfxSystem } from './t3Vfx';
import { T12VfxSystem } from './t12Vfx';

interface InstSpark {
  px: number;
  py: number;
  pz: number;
  vx: number;
  vy: number;
  vz: number;
  gravity: number;
  life: number;
  maxLife: number;
  baseScale: number;
  r: number;
  g: number;
  b: number;
}

interface InstQuad {
  px: number;
  py: number;
  pz: number;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
  rise: number;
  r: number;
  g: number;
  b: number;
}

const MAX_INST_SPARKS = 260;
const MAX_INST_FLASHES = 140;
const MAX_INST_SMOKES = 48;

export interface VfxCallbacks {
  getFactionForTeam: (team: number) => number;
  addScreenShake: (amount: number) => void;
  triggerAttackFromEvent: (
    team: number,
    ax: number,
    ay: number,
    unitKind: number,
    tx: number,
    ty: number,
  ) => void;
  getLastBuildings?: () => Map<number, RenderedBuildingInfo>;
  getBuildingVisuals?: () => Map<number, BuildingVisual>;
  getDeathYaw?: (diedKind: number, x: number, y: number) => number;
  spawnUnitWreck?: (diedKind: number, x: number, z: number, y: number, yaw: number) => void;
}

export class VfxSystem {
  private readonly scene: THREE.Scene;
  private readonly textures: VfxTextureCache;
  private readonly callbacks: VfxCallbacks;

  private tracers: FxTracer[] = [];
  private lightnings: FxLightning[] = [];
  private beams: FxBeam[] = [];
  private rings: FxRing[] = [];
  private bursts: InstSpark[] = [];
  private flashes: InstQuad[] = [];
  private domes: FxDome[] = [];
  private slashes: FxSlash[] = [];
  private smokes: InstQuad[] = [];
  private decals: FxRing[] = [];
  private pooledLights: PooledLight[] = [];
  private nextLightIdx = 0;
  readonly t3: T3VfxSystem;
  readonly t12: T12VfxSystem;

  private sparkGeo = new THREE.CylinderGeometry(0.012, 0.032, 1.0, 5);
  private boltGeo = new THREE.CylinderGeometry(0.045, 0.022, 1.0, 6);
  private cylGeo = new THREE.CylinderGeometry(0.08, 0.08, 1, 8);
  private ringGeo = new THREE.RingGeometry(0.84, 1.0, 28);
  private quadGeo = new THREE.PlaneGeometry(2, 2);
  private domeGeo = new THREE.SphereGeometry(1, 20, 14);
  private readonly upVec = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();
  private readonly tmpPos = new THREE.Vector3();
  private readonly tmpScale = new THREE.Vector3();
  private readonly tmpQuat = new THREE.Quaternion();
  private readonly tmpMat4 = new THREE.Matrix4();
  private readonly tmpColor = new THREE.Color();
  private readonly sparkInstanced: THREE.InstancedMesh;
  private readonly flashInstanced: THREE.InstancedMesh;
  private readonly smokeInstanced: THREE.InstancedMesh;

  constructor(scene: THREE.Scene, textures: VfxTextureCache, callbacks: VfxCallbacks) {
    this.scene = scene;
    this.textures = textures;
    this.callbacks = callbacks;
    this.t3 = new T3VfxSystem(scene);
    this.t12 = new T12VfxSystem(scene);

    const sparkMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    this.sparkInstanced = new THREE.InstancedMesh(this.sparkGeo, sparkMat, MAX_INST_SPARKS);
    this.sparkInstanced.count = 0;
    this.sparkInstanced.frustumCulled = false;
    this.sparkInstanced.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.scene.add(this.sparkInstanced);

    const flashMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      map: this.getVfxGlowTex(),
      transparent: true,
      opacity: 0.9,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
    });
    this.flashInstanced = new THREE.InstancedMesh(this.quadGeo, flashMat, MAX_INST_FLASHES);
    this.flashInstanced.count = 0;
    this.flashInstanced.frustumCulled = false;
    this.flashInstanced.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.scene.add(this.flashInstanced);

    const smokeMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      map: this.getVfxGlowTex(),
      transparent: true,
      opacity: 0.5,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
    this.smokeInstanced = new THREE.InstancedMesh(this.quadGeo, smokeMat, MAX_INST_SMOKES);
    this.smokeInstanced.count = 0;
    this.smokeInstanced.frustumCulled = false;
    this.smokeInstanced.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.scene.add(this.smokeInstanced);

    this.setupPooledLights();
  }

  syncT3Zones(zoneData: Float32Array, zoneCount: number, stride: number, elapsedSec: number): void {
    this.t3.syncZones(zoneData, zoneCount, stride, elapsedSec);
  }

  syncT3Projectiles(projData: Float32Array, projCount: number, alpha: number): void {
    this.t3.syncProjectiles(projData, projCount, alpha);
    this.t12.syncProjectiles(projData, projCount, alpha);
  }

  syncT12Status(unitData: Float32Array, unitCount: number, alpha: number, elapsedSec: number): void {
    this.t12.syncStatus(unitData, unitCount, alpha, elapsedSec);
  }

  private getVfxGlowTex(): THREE.CanvasTexture { return this.textures.getVfxGlowTex(); }
  private getVfxRingTex(): THREE.CanvasTexture { return this.textures.getVfxRingTex(); }
  private getVfxScorchTex(): THREE.CanvasTexture { return this.textures.getVfxScorchTex(); }
  private getVfxSlashTex(): THREE.CanvasTexture { return this.textures.getVfxSlashTex(); }
  private getVfxHexTex(): THREE.CanvasTexture { return this.textures.getVfxHexTex(); }
  private getVfxChevronTex(): THREE.CanvasTexture { return this.textures.getVfxChevronTex(); }

  private setupPooledLights(): void {
    for (let i = 0; i < 3; i++) {
      const light = new THREE.PointLight(0xffffff, 0, 14, 2);
      light.position.set(0, -10, 0);
      this.scene.add(light);
      this.pooledLights.push({
        light,
        life: 0,
        maxLife: 0.25,
        baseIntensity: 0,
      });
    }
  }


  triggerLight(
    x: number,
    y: number,
    z: number,
    colorHex: number,
    intensity: number,
    duration: number,
  ): void {
    let slot = this.pooledLights.find((p) => p.life <= 0);
    if (!slot) {
      slot = this.pooledLights[this.nextLightIdx % this.pooledLights.length];
      this.nextLightIdx++;
    }
    slot.light.color.setHex(colorHex);
    slot.light.position.set(x, y, z);
    slot.light.intensity = intensity;
    slot.baseIntensity = intensity;
    slot.life = duration;
    slot.maxLife = duration;
  }


  spawnGroundPing(x: number, y: number, colorHex: number, z = 0.05): void {
    const mat = new THREE.MeshBasicMaterial({
      color: colorHex,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.ringGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.08, y);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: 0.36,
      maxLife: 0.36,
      startScale: 0.85,
      endScale: 0.1,
    });
  }


  ingestSimEvents(data: Float32Array, count: number, getTerrainZ: (x: number, y: number) => number): void {
    dispatchSimEvents(this, this.textures, this.callbacks, data, count, getTerrainZ);
  }

  spawnRailBeam(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    const dir = end.clone().sub(start);
    const len = Math.max(0.1, dir.length());
    dir.normalize();
    const quat = new THREE.Quaternion().setFromUnitVectors(this.upVec, dir);
    const mid = start.clone().lerp(end, 0.5);

    // Outer plasma glow sheath
    const outerMat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.68,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const outerMesh = new THREE.Mesh(this.cylGeo, outerMat);
    outerMesh.scale.set(2.8, len, 2.8);
    outerMesh.position.copy(mid);
    outerMesh.quaternion.copy(quat);
    this.scene.add(outerMesh);
    this.beams.push({ mesh: outerMesh, life: 0.34, maxLife: 0.34, baseScale: 2.8 });

    // Inner blinding white-hot rail core
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 1.0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const coreMesh = new THREE.Mesh(this.cylGeo, coreMat);
    coreMesh.scale.set(0.95, len, 0.95);
    coreMesh.position.copy(mid);
    coreMesh.quaternion.copy(quat);
    this.scene.add(coreMesh);
    this.beams.push({ mesh: coreMesh, life: 0.24, maxLife: 0.24, baseScale: 0.95 });

    // Muzzle blast flare + 4 sonic shockwave rings along the rail path
    this.spawnFlashSprite(x0, y0, z0, 0xffffff, 0.55, 2.4, 0.16);
    this.spawnFlashSprite(x0, y0, z0, color, 0.85, 3.2, 0.24);
    for (let k = 1; k <= 4; k++) {
      const t = k * 0.2;
      const p = start.clone().lerp(end, t);
      this.spawnRing(p.x, p.y - 0.5, p.z, 1.1 + k * 0.18, color, 0.22 + k * 0.03);
    }
    this.spawnSparkBurst(x0, y0, z0, color, 8, 5.5, 11, 1.15);
  }

  spawnTracer(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    dur: number,
    widthScale = 1.0,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    const dir = end.clone().sub(start);
    const len = Math.max(0.05, dir.length());
    dir.normalize();

    const group = new THREE.Group();
    group.position.copy(start).lerp(end, 0.5);
    group.quaternion.setFromUnitVectors(this.upVec, dir);

    const outer = new THREE.Mesh(
      this.boltGeo,
      new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.72,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    outer.scale.set(1.65 * widthScale, len, 1.65 * widthScale);
    group.add(outer);

    const core = new THREE.Mesh(
      this.boltGeo,
      new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.96,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    core.scale.set(0.62 * widthScale, len * 0.96, 0.62 * widthScale);
    group.add(core);

    this.scene.add(group);
    this.tracers.push({ group, life: dur, maxLife: dur, baseScale: 1.0 });
  }

  spawnLightningArc(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    dur: number,
  ): void {
    const segs = 6;
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const j = i === 0 || i === segs ? 0 : 0.28;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + (Math.random() - 0.5) * j,
          y0 + (y1 - y0) * t + (Math.random() - 0.5) * j,
          z0 + (z1 - z0) * t + (Math.random() - 0.5) * j,
        ),
      );
    }
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    const mat = new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity: 0.98,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const line = new THREE.Line(geo, mat);
    this.scene.add(line);
    this.lightnings.push({ line, life: dur, maxLife: dur });
  }

  spawnRing(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxRingTex(),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.09, z);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: dur,
      maxLife: dur,
      startScale: 0.2,
      endScale: radius,
    });
  }

  spawnFlashSprite(
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
  ): void {
    if (this.flashes.length >= MAX_INST_FLASHES) return;
    this.tmpColor.setHex(color);
    this.flashes.push({
      px: x,
      py: y,
      pz: z,
      life: dur,
      maxLife: dur,
      startScale,
      endScale,
      rise: 0,
      r: this.tmpColor.r,
      g: this.tmpColor.g,
      b: this.tmpColor.b,
    });
  }

  spawnEnergyDome(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.36,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.domeGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.setScalar(0.2);
    this.scene.add(mesh);
    this.domes.push({ mesh, life: dur, maxLife: dur, startScale: 0.2, endScale: radius });
  }

  spawnSlashArc(
    x: number,
    y: number,
    z: number,
    tx: number,
    ty: number,
    tz: number,
    color: number,
    radius: number,
    dur: number,
  ): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxSlashTex(),
      transparent: true,
      opacity: 0.95,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.position.set((x + tx) * 0.5, (y + ty) * 0.5, (z + tz) * 0.5);
    const yaw = Math.atan2(tz - z, tx - x);
    mesh.rotation.set(-Math.PI * 0.42, 0, -yaw);
    mesh.scale.setScalar(radius * 0.65);
    this.scene.add(mesh);
    this.slashes.push({
      mesh,
      life: dur,
      maxLife: dur,
      spin: Math.random() < 0.5 ? 2.6 : -2.6,
      startScale: radius * 0.65,
      endScale: radius * 1.15,
    });
  }

  spawnScorchDecal(x: number, y: number, z: number, radius: number, color: number): void {
    if (this.decals.length > 48) {
      const old = this.decals.shift()!;
      this.scene.remove(old.mesh);
      (old.mesh.material as THREE.Material).dispose();
    }
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxScorchTex(),
      transparent: true,
      opacity: 0.58,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.rotation.z = Math.random() * Math.PI * 2;
    mesh.position.set(x, y + 0.04, z);
    mesh.scale.setScalar(radius);
    this.scene.add(mesh);
    this.decals.push({ mesh, life: 5.5, maxLife: 5.5, startScale: radius, endScale: radius });
  }

  spawnSmokePuff(
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
    rise: number,
  ): void {
    if (this.smokes.length >= MAX_INST_SMOKES) return;
    this.tmpColor.setHex(color);
    this.smokes.push({
      px: x,
      py: y,
      pz: z,
      life: dur,
      maxLife: dur,
      startScale,
      endScale,
      rise,
      r: this.tmpColor.r,
      g: this.tmpColor.g,
      b: this.tmpColor.b,
    });
  }

  spawnSmokeTrail(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    count: number,
  ): void {
    for (let i = 1; i <= count; i++) {
      const t = i / (count + 1);
      this.spawnSmokePuff(
        x0 + (x1 - x0) * t,
        y0 + (y1 - y0) * t,
        z0 + (z1 - z0) * t,
        color,
        0.28,
        0.85,
        0.38 + i * 0.03,
        0.55,
      );
    }
  }

  spawnMappedPulse(
    x: number,
    y: number,
    z: number,
    radius: number,
    color: number,
    dur: number,
    map: THREE.CanvasTexture,
  ): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.09, z);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: dur,
      maxLife: dur,
      startScale: 0.2,
      endScale: radius,
    });
  }

  spawnHexRipple(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    this.spawnMappedPulse(x, y, z, radius, color, dur, this.getVfxHexTex());
  }

  spawnChevronPulse(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    this.spawnMappedPulse(x, y, z, radius, color, dur, this.getVfxChevronTex());
  }

  spawnFactionHitImpact(faction: number, x: number, z: number, y: number): void {
    if (faction === Faction.Vanguard) {
      this.spawnFlashSprite(x, z + 0.55, y, 0xfff1c8, 0.16, 0.72, 0.09);
      this.spawnFlashSprite(x, z + 0.55, y, 0xff9a32, 0.26, 1.05, 0.14);
      this.spawnSparkBurst(x, z + 0.52, y, 0xffc45a, 7, 4.8, 16, 0.95);
      this.spawnSparkBurst(x, z + 0.48, y, 0x8a8478, 3, 3.2, 18, 0.7);
    } else if (faction === Faction.Axiom) {
      this.spawnFlashSprite(x, z + 0.55, y, 0xffffff, 0.14, 0.62, 0.08);
      this.spawnFlashSprite(x, z + 0.55, y, 0x52f4ff, 0.24, 0.95, 0.13);
      this.spawnHexRipple(x, z + 0.08, y, 0.72, 0x62f4ff, 0.2);
      this.spawnSparkBurst(x, z + 0.52, y, 0xffd15c, 4, 3.6, 12, 0.75);
    } else {
      this.spawnFlashSprite(x, z + 0.55, y, 0x2df5c8, 0.18, 0.78, 0.1);
      this.spawnFlashSprite(x, z + 0.52, y, 0xd45aff, 0.22, 0.9, 0.13);
      this.spawnSparkBurst(x, z + 0.5, y, 0x2df5c8, 6, 4.0, 12, 0.9);
      this.spawnSmokePuff(x, z + 0.42, y, 0x7a2cff, 0.22, 0.7, 0.28, 0.25);
    }
  }

  spawnFactionDeath(faction: number, x: number, z: number, y: number, radius: number): void {
    const deathR = Math.max(0.85, radius * 1.6);
    if (faction === Faction.Vanguard) {
      this.spawnFlashSprite(x, z + 0.5, y, 0xfff1c8, 0.45, 2.2, 0.20);
      this.spawnFlashSprite(x, z + 0.55, y, 0xff9a32, 0.35, 1.8, 0.26);
      this.spawnChevronPulse(x, z, y, deathR, 0xffb24a, 0.30);
      this.spawnScorchDecal(x, z, y, 0.85, 0x2a1c12);
      this.spawnSparkBurst(x, z + 0.45, y, 0xffb852, 10, 5.2, 14, 1.2);
      this.spawnSparkBurst(x, z + 0.45, y, 0x8a8478, 6, 4.0, 16, 0.9);
      this.spawnSmokePuff(x, z + 0.55, y, 0x2c2824, 0.45, 1.45, 0.7, 0.55);
      this.spawnSmokePuff(x, z + 0.7, y, 0xff8a32, 0.22, 0.7, 0.4, 0.35);
      this.triggerLight(x, z + 0.9, y, 0xffae4a, 3.6, 0.18);
    } else if (faction === Faction.Axiom) {
      this.spawnFlashSprite(x, z + 0.5, y, 0xdffaff, 0.4, 1.9, 0.18);
      this.spawnFlashSprite(x, z + 0.55, y, 0x52f4ff, 0.32, 1.6, 0.24);
      this.spawnHexRipple(x, z, y, deathR, 0x62f4ff, 0.32);
      this.spawnHexRipple(x, z + 0.08, y, deathR * 0.7, 0xffd15c, 0.24);
      this.spawnSparkBurst(x, z + 0.45, y, 0x7dffe8, 10, 4.8, 11, 1.05);
      this.spawnSparkBurst(x, z + 0.5, y, 0xffd15c, 6, 3.8, 10, 0.85);
      this.triggerLight(x, z + 0.9, y, 0x52f4ff, 3.4, 0.18);
    } else {
      this.spawnFlashSprite(x, z + 0.5, y, 0x2df5c8, 0.42, 2.0, 0.20);
      this.spawnFlashSprite(x, z + 0.55, y, 0xd45aff, 0.35, 1.8, 0.26);
      this.spawnRing(x, z, y, deathR, 0xd45aff, 0.30);
      this.spawnScorchDecal(x, z, y, 0.9, 0x2a1438);
      this.spawnSparkBurst(x, z + 0.45, y, 0xd45aff, 10, 5.0, 11, 1.15);
      this.spawnSparkBurst(x, z + 0.4, y, 0x2df5c8, 8, 4.2, 9, 1.0);
      this.spawnSmokePuff(x, z + 0.5, y, 0x6a28c8, 0.42, 1.35, 0.55, 0.32);
      this.triggerLight(x, z + 0.9, y, 0xd45aff, 3.6, 0.18);
    }
  }

  spawnSparkBurst(
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    speed: number,
    gravity: number,
    scale = 1.0,
  ): void {
    if (this.bursts.length >= MAX_INST_SPARKS) return;
    this.tmpColor.setHex(color);
    const cr = this.tmpColor.r;
    const cg = this.tmpColor.g;
    const cb = this.tmpColor.b;
    const avail = Math.min(count, MAX_INST_SPARKS - this.bursts.length);
    for (let i = 0; i < avail; i++) {
      const ang = Math.random() * Math.PI * 2;
      const spd = (0.4 + Math.random() * 0.85) * speed;
      const life = 0.22 + Math.random() * 0.18;
      this.bursts.push({
        px: x,
        py: y,
        pz: z,
        vx: Math.cos(ang) * spd,
        vy: 1.6 + Math.random() * speed * 0.7,
        vz: Math.sin(ang) * spd,
        gravity,
        life,
        maxLife: life,
        baseScale: scale,
        r: cr,
        g: cg,
        b: cb,
      });
    }
  }


  stepVfx(dt: number, cameraQuat?: THREE.Quaternion): void {
    this.t3.step(dt);
    this.t12.step(dt);
    for (const pl of this.pooledLights) {
      if (pl.life > 0) {
        pl.life -= dt;
        pl.light.intensity = pl.life <= 0 ? 0 : pl.baseIntensity * (pl.life / pl.maxLife);
      }
    }

    for (let i = this.beams.length - 1; i >= 0; i--) {
      const b = this.beams[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.scene.remove(b.mesh);
        (b.mesh.material as THREE.Material).dispose();
        this.beams.splice(i, 1);
      } else {
        const p = b.life / b.maxLife;
        (b.mesh.material as THREE.MeshBasicMaterial).opacity = p;
        b.mesh.scale.x = b.baseScale * (0.25 + 0.75 * p);
        b.mesh.scale.z = b.baseScale * (0.25 + 0.75 * p);
      }
    }

    for (let i = this.tracers.length - 1; i >= 0; i--) {
      const tr = this.tracers[i];
      tr.life -= dt;
      if (tr.life <= 0) {
        this.scene.remove(tr.group);
        tr.group.traverse((o) => {
          const mat = (o as THREE.Mesh).material;
          if (mat && !Array.isArray(mat)) mat.dispose();
        });
        this.tracers.splice(i, 1);
      } else {
        const p = tr.life / tr.maxLife;
        tr.group.children.forEach((child, idx) => {
          const m = child as THREE.Mesh;
          (m.material as THREE.MeshBasicMaterial).opacity = p * (idx === 0 ? 0.72 : 0.98);
        });
        tr.group.scale.set(0.35 + 0.65 * p, 1, 0.35 + 0.65 * p);
      }
    }

    for (let i = this.lightnings.length - 1; i >= 0; i--) {
      const ln = this.lightnings[i];
      ln.life -= dt;
      if (ln.life <= 0) {
        this.scene.remove(ln.line);
        ln.line.geometry.dispose();
        (ln.line.material as THREE.Material).dispose();
        this.lightnings.splice(i, 1);
      } else {
        (ln.line.material as THREE.LineBasicMaterial).opacity = ln.life / ln.maxLife;
      }
    }

    for (let i = this.rings.length - 1; i >= 0; i--) {
      const r = this.rings[i];
      r.life -= dt;
      if (r.life <= 0) {
        this.scene.remove(r.mesh);
        (r.mesh.material as THREE.Material).dispose();
        this.rings.splice(i, 1);
      } else {
        const p = 1 - r.life / r.maxLife;
        const ease = 1 - (1 - p) * (1 - p);
        const s = r.startScale + (r.endScale - r.startScale) * ease;
        r.mesh.scale.setScalar(s);
        (r.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.92;
      }
    }

    let flashCount = 0;
    for (let i = this.flashes.length - 1; i >= 0; i--) {
      const f = this.flashes[i];
      f.life -= dt;
      if (f.life <= 0) {
        this.flashes[i] = this.flashes[this.flashes.length - 1];
        this.flashes.pop();
        continue;
      }
      const p = 1 - f.life / f.maxLife;
      const fade = 1 - p;
      const s = (f.startScale + (f.endScale - f.startScale) * (1 - fade * fade)) * Math.max(0.15, fade);
      this.tmpPos.set(f.px, f.py, f.pz);
      this.tmpScale.set(s, s, 1);
      if (cameraQuat) this.tmpQuat.copy(cameraQuat);
      else this.tmpQuat.identity();
      this.tmpMat4.compose(this.tmpPos, this.tmpQuat, this.tmpScale);
      this.flashInstanced.setMatrixAt(flashCount, this.tmpMat4);
      this.tmpColor.setRGB(f.r * fade, f.g * fade, f.b * fade);
      this.flashInstanced.setColorAt(flashCount, this.tmpColor);
      flashCount++;
    }
    this.flashInstanced.count = flashCount;
    if (flashCount > 0) {
      this.flashInstanced.instanceMatrix.needsUpdate = true;
      if (this.flashInstanced.instanceColor) this.flashInstanced.instanceColor.needsUpdate = true;
    }

    for (let i = this.domes.length - 1; i >= 0; i--) {
      const d = this.domes[i];
      d.life -= dt;
      if (d.life <= 0) {
        this.scene.remove(d.mesh);
        (d.mesh.material as THREE.Material).dispose();
        this.domes.splice(i, 1);
      } else {
        const p = 1 - d.life / d.maxLife;
        const ease = 1 - (1 - p) * (1 - p);
        d.mesh.scale.setScalar(d.startScale + (d.endScale - d.startScale) * ease);
        (d.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.36;
      }
    }

    for (let i = this.slashes.length - 1; i >= 0; i--) {
      const sl = this.slashes[i];
      sl.life -= dt;
      if (sl.life <= 0) {
        this.scene.remove(sl.mesh);
        (sl.mesh.material as THREE.Material).dispose();
        this.slashes.splice(i, 1);
      } else {
        const p = 1 - sl.life / sl.maxLife;
        sl.mesh.scale.setScalar(sl.startScale + (sl.endScale - sl.startScale) * p);
        sl.mesh.rotation.z += sl.spin * dt;
        (sl.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.95;
      }
    }

    let sparkCount = 0;
    for (let i = this.bursts.length - 1; i >= 0; i--) {
      const b = this.bursts[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.bursts[i] = this.bursts[this.bursts.length - 1];
        this.bursts.pop();
        continue;
      }
      b.vy -= b.gravity * dt;
      b.px += b.vx * dt;
      b.py = Math.max(0.05, b.py + b.vy * dt);
      b.pz += b.vz * dt;
      this.tmpDir.set(b.vx, b.vy, b.vz);
      const spd = this.tmpDir.length();
      if (spd > 0.05) {
        this.tmpDir.divideScalar(spd);
        this.tmpQuat.setFromUnitVectors(this.upVec, this.tmpDir);
      } else {
        this.tmpQuat.identity();
      }
      const fade = b.life / b.maxLife;
      const sx = b.baseScale * (0.5 + 0.5 * fade);
      this.tmpPos.set(b.px, b.py, b.pz);
      this.tmpScale.set(sx, Math.max(0.14, spd * 0.095 * b.baseScale), sx);
      this.tmpMat4.compose(this.tmpPos, this.tmpQuat, this.tmpScale);
      this.sparkInstanced.setMatrixAt(sparkCount, this.tmpMat4);
      this.tmpColor.setRGB(b.r * fade, b.g * fade, b.b * fade);
      this.sparkInstanced.setColorAt(sparkCount, this.tmpColor);
      sparkCount++;
    }
    this.sparkInstanced.count = sparkCount;
    if (sparkCount > 0) {
      this.sparkInstanced.instanceMatrix.needsUpdate = true;
      if (this.sparkInstanced.instanceColor) this.sparkInstanced.instanceColor.needsUpdate = true;
    }

    for (let i = this.decals.length - 1; i >= 0; i--) {
      const d = this.decals[i];
      d.life -= dt;
      if (d.life <= 0) {
        this.scene.remove(d.mesh);
        (d.mesh.material as THREE.Material).dispose();
        this.decals.splice(i, 1);
      } else if (d.life < 1.2) {
        (d.mesh.material as THREE.MeshBasicMaterial).opacity = (d.life / 1.2) * 0.58;
      }
    }

    let smokeCount = 0;
    for (let i = this.smokes.length - 1; i >= 0; i--) {
      const s = this.smokes[i];
      s.life -= dt;
      if (s.life <= 0) {
        this.smokes[i] = this.smokes[this.smokes.length - 1];
        this.smokes.pop();
        continue;
      }
      const p = 1 - s.life / s.maxLife;
      const fade = 1 - p;
      s.py += s.rise * dt;
      const sc = (s.startScale + (s.endScale - s.startScale) * p) * Math.max(0.15, fade);
      this.tmpPos.set(s.px, s.py, s.pz);
      this.tmpScale.set(sc, sc, 1);
      if (cameraQuat) this.tmpQuat.copy(cameraQuat);
      else this.tmpQuat.identity();
      this.tmpMat4.compose(this.tmpPos, this.tmpQuat, this.tmpScale);
      this.smokeInstanced.setMatrixAt(smokeCount, this.tmpMat4);
      this.tmpColor.setRGB(s.r, s.g, s.b);
      this.smokeInstanced.setColorAt(smokeCount, this.tmpColor);
      smokeCount++;
    }
    this.smokeInstanced.count = smokeCount;
    if (smokeCount > 0) {
      this.smokeInstanced.instanceMatrix.needsUpdate = true;
      if (this.smokeInstanced.instanceColor) this.smokeInstanced.instanceColor.needsUpdate = true;
    }
  }


  clear(): void {
    for (const t of this.tracers) {
      this.scene.remove(t.group);
      t.group.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mat = (obj as THREE.Mesh).material;
          if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
          else (mat as THREE.Material).dispose();
        }
      });
    }
    this.tracers = [];
    for (const l of this.lightnings) {
      this.scene.remove(l.line);
      l.line.geometry.dispose();
      (l.line.material as THREE.Material).dispose();
    }
    this.lightnings = [];
    for (const b of this.beams) {
      this.scene.remove(b.mesh);
      (b.mesh.material as THREE.Material).dispose();
    }
    this.beams = [];
    for (const r of this.rings) {
      this.scene.remove(r.mesh);
      (r.mesh.material as THREE.Material).dispose();
    }
    this.rings = [];
    for (const d of this.decals) {
      this.scene.remove(d.mesh);
      (d.mesh.material as THREE.Material).dispose();
    }
    this.decals = [];
    this.bursts.length = 0;
    this.sparkInstanced.count = 0;
    this.flashes.length = 0;
    this.flashInstanced.count = 0;
    for (const dm of this.domes) {
      this.scene.remove(dm.mesh);
      (dm.mesh.material as THREE.Material).dispose();
    }
    this.domes = [];
    for (const sl of this.slashes) {
      this.scene.remove(sl.mesh);
      (sl.mesh.material as THREE.Material).dispose();
    }
    this.slashes = [];
    this.smokes.length = 0;
    this.smokeInstanced.count = 0;
    this.t3.clear();
    this.t12.clear();
  }
}
