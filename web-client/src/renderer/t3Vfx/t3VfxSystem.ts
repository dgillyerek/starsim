import * as THREE from 'three';
import { PROJ_STRIDE, UnitKind, ZoneKind } from '../../simBridge';
import {
  createBeamMaterial,
  createBladeMaterial,
  createChoirRingMaterial,
  createCrackDecalMaterial,
  createFaradayDomeMaterial,
  createHexDomeMaterial,
  createPlasmaGlobMaterial,
  createRingBandMaterial,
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

interface LiveProj {
  root: THREE.Group;
  kind: number;
  trail: THREE.Sprite[];
}

const MAX_FX = 96;
const MAX_PARTICLES = 160;
const MAX_DEBRIS = 36;
const MAX_TRAIL = 8;

export class T3VfxSystem {
  private readonly scene: THREE.Scene;
  private readonly fx: TimedFx[] = [];
  private readonly particles: Particle[] = [];
  private readonly debris: Debris[] = [];
  private readonly liveProj = new Map<number, LiveProj>();
  private readonly zoneDomes = new Map<string, ZoneDome>();
  private readonly up = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();
  private readonly tmpPos = new THREE.Vector3();
  private readonly hemiGeo = new THREE.SphereGeometry(1, 32, 18, 0, Math.PI * 2, 0, Math.PI * 0.52);
  private readonly cylGeo = new THREE.CylinderGeometry(1, 1, 1, 12, 1, true);
  private readonly coneGeo = new THREE.ConeGeometry(1, 1, 10, 1, true);
  private readonly planeGeo = new THREE.PlaneGeometry(2, 2);
  private readonly sparkGeo = new THREE.SphereGeometry(0.045, 6, 5);
  private readonly shellBodyGeo = new THREE.CylinderGeometry(0.07, 0.085, 0.28, 10);
  private readonly shellNoseGeo = new THREE.ConeGeometry(0.07, 0.16, 10);
  private readonly globGeo = new THREE.SphereGeometry(1, 14, 12);
  private readonly debrisGeo = new THREE.BoxGeometry(0.11, 0.07, 0.09);
  private elapsed = 0;
  private readonly glowTex: THREE.CanvasTexture;
  private readonly smokeTex: THREE.CanvasTexture;
  private readonly fireTex: THREE.CanvasTexture;
  private readonly plasmaTex: THREE.CanvasTexture;
  private readonly sparkTex: THREE.CanvasTexture;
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
      color: 0x3a342c,
      roughness: 0.86,
      metalness: 0.12,
    });
    this.shellNoseGeo.translate(0, 0.2, 0);
    for (let i = 0; i < MAX_PARTICLES; i++) this.particles.push(this.makeParticle());
    for (let i = 0; i < MAX_DEBRIS; i++) this.debris.push(this.makeDebris());
  }

  spawnObeliskShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const startY = z + 1.28;
    const endY = tz + 0.18;
    this.spawnBeam(x, startY, y, tx, endY, ty, 0.46, 0.12);
    this.spawnJaggedBeam(x, startY, y, tx, endY, ty, 0.42);
    this.spawnFlash(x, startY, y, 0x7af6ff, 0.2, 0.78, 0.18);
    this.spawnStarburst(tx, tz, ty, 1.55, 0.5);
    for (let i = 0; i < 5; i++) {
      const j = 0.08 + i * 0.03;
      this.spawnLightning(
        x + (Math.random() - 0.5) * 0.08,
        startY - 0.06,
        y + (Math.random() - 0.5) * 0.08,
        tx + (Math.random() - 0.5) * 0.18,
        endY + 0.08,
        ty + (Math.random() - 0.5) * 0.18,
        i % 2 === 0 ? 0x9af8ff : 0x62f4ff,
        0.24,
        j,
      );
    }
    this.spawnSparks(tx, tz + 0.22, ty, 0x7af6ff, 14, 0.42);
    this.spawnParticleBurst(tx, tz + 0.2, ty, 0xb8fbff, 10, 0.35, 0.55, true, this.sparkTex);
  }

  spawnWardenSanctuary(x: number, z: number, y: number, radius: number): void {
    this.spawnDome(x, z, y, radius * 1.02, 'sanctuary', 5.0);
    this.spawnRingBand(x, z, y, radius * 0.78, 0x62f4ff, false, 0.75);
    this.spawnRingBand(x, z, y, radius * 1.02, 0xffd15c, true, 0.7);
    this.spawnFlash(x, z + 0.7, y, 0x7af6ff, 0.22, radius * 0.38, 0.22);
  }

  spawnWeaverShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnBlade(x, z + 0.72, y, tx, tz + 0.45, ty, 0.34);
    this.spawnFlash(x, z + 0.78, y, 0x9af8ff, 0.2, 0.85, 0.14);
    this.spawnSparks(tx, tz + 0.4, ty, 0x7af6ff, 6, 0.28);
  }

  spawnWeaverEmp(x: number, z: number, y: number, radius: number): void {
    this.spawnRingBand(x, z, y, radius * 0.42, 0x62f4ff, false, 0.7);
    this.spawnRingBand(x, z, y, radius * 0.68, 0xffd15c, true, 0.75);
    this.spawnRingBand(x, z, y, radius * 0.96, 0x7af6ff, false, 0.8);
    this.spawnFlash(x, z + 0.85, y, 0xdffcff, 0.32, radius * 0.55, 0.28);
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2;
      this.spawnLightning(
        x,
        z + 0.7,
        y,
        x + Math.cos(a) * radius * 0.9,
        z + 0.2,
        y + Math.sin(a) * radius * 0.9,
        i % 2 === 0 ? 0x62f4ff : 0xffe08a,
        0.28,
        0.16,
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
    this.spawnFlash(x + nx * 0.55, z + 1.12, y + nz * 0.55, 0xfff4d2, 0.22, 1.15, 0.12);
    this.spawnFlash(x + nx * 0.55, z + 1.12, y + nz * 0.55, 0xff8a22, 0.34, 1.55, 0.18);
    this.spawnParticleBurst(x + nx * 0.45, z + 1.05, y + nz * 0.45, 0x6a655c, 8, 1.7, 1.4, false, this.smokeTex);
    this.spawnParticleBurst(x + nx * 0.5, z + 1.1, y + nz * 0.5, 0xffb24a, 5, 0.28, 0.45, true, this.fireTex);
  }

  spawnVulcanImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(1.45, radius * 1.2);
    this.spawnFlash(x, z + 0.5, y, 0xfff1c0, 0.28, r * 0.7, 0.14);
    this.spawnFlash(x, z + 0.58, y, 0xff6a10, 0.4, r * 1.15, 0.32);
    this.spawnCrack(x, z, y, r * 1.15, 4.6);
    this.spawnParticleBurst(x, z + 0.45, y, 0xffc45a, 16, 0.85, 0.85, true, this.fireTex);
    this.spawnParticleBurst(x, z + 0.7, y, 0xff8a22, 12, 1.05, 1.05, true, this.fireTex);
    this.spawnParticleBurst(x, z + 0.85, y, 0x3a3630, 24, 2.2, 2.8, false, this.smokeTex);
    this.spawnParticleBurst(x, z + 1.35, y, 0x2a2824, 16, 2.5, 3.2, false, this.smokeTex);
    this.spawnSparks(x, z + 0.4, y, 0xffc45a, 22, 0.55);
    this.spawnSparks(x, z + 0.55, y, 0xff7a18, 12, 0.42);
    this.spawnDebrisBurst(x, z + 0.22, y, 16);
  }

  spawnArgusShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const px = (-dz / len) * 0.16;
    const pz = (dx / len) * 0.16;
    this.spawnFlash(x + px, z + 0.72, y + pz, 0xfff1c8, 0.16, 0.72, 0.08);
    this.spawnFlash(x - px, z + 0.72, y - pz, 0xffe2a0, 0.16, 0.72, 0.08);
    this.spawnTracer(x + px, z + 0.7, y + pz, tx, tz + 0.45, ty, 0xffd27a, 0.12);
    this.spawnTracer(x - px, z + 0.7, y - pz, tx, tz + 0.45, ty, 0xffc45a, 0.12);
  }

  spawnArgusFaraday(x: number, z: number, y: number, radius: number): void {
    this.spawnDome(x, z, y, radius * 1.04, 'faraday', 5.0);
    this.spawnRingBand(x, z, y, radius * 1.02, 0xffb24a, true, 0.7);
    this.spawnFlash(x, z + 0.9, y, 0xffb24a, 0.2, radius * 0.32, 0.22);
    for (let i = 0; i < 11; i++) {
      const a = (i / 11) * Math.PI * 2 + 0.15;
      this.spawnLightning(
        x + Math.cos(a) * radius * 0.12,
        z + radius * 0.82,
        y + Math.sin(a) * radius * 0.12,
        x + Math.cos(a) * radius * 0.98,
        z + 0.08,
        y + Math.sin(a) * radius * 0.98,
        0xffc45a,
        4.6,
        0.28,
      );
    }
  }

  spawnBombardShot(x: number, y: number, z: number): void {
    this.spawnFlash(x, z + 0.95, y, 0xffd6ff, 0.28, 1.2, 0.16);
    this.spawnFlash(x, z + 0.95, y, 0xd45aff, 0.36, 1.55, 0.2);
    this.spawnParticleBurst(x, z + 1.05, y, 0xc84aff, 6, 0.55, 0.7, true, this.plasmaTex);
  }

  spawnBombardImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(1.35, radius * 1.25);
    this.spawnTendrilSplash(x, z, y, r * 1.2, true, 1.15);
    this.spawnTendrilTubes(x, z, y, r * 1.05, true, 1.05);
    this.spawnFlash(x, z + 0.42, y, 0xff8ae8, 0.14, r * 0.32, 0.12);
    this.spawnFlash(x, z + 0.48, y, 0xff4ad4, 0.22, r * 0.62, 0.28);
    this.spawnParticleBurst(x, z + 0.4, y, 0xff6ae0, 12, 0.5, 0.7, true, this.plasmaTex);
    this.spawnParticleBurst(x, z + 0.55, y, 0x7af0e0, 6, 0.45, 0.6, true, this.glowTex);
    this.spawnMotes(x, z + 0.35, y, r * 0.8, 14, 1.1);
  }

  spawnCantorShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnFlash(x, z + 1.15, y, 0x7af6e8, 0.24, 1.05, 0.14);
    this.spawnTracer(x, z + 1.05, y, tx, tz + 0.45, ty, 0x5ef0dc, 0.16);
    this.spawnRingBand(x, z, y, 0.95, 0xd45aff, false, 0.28);
  }

  spawnChoirResonance(x: number, z: number, y: number, radius: number): void {
    this.spawnChoirRings(x, z, y, radius, 5.0);
    this.spawnTendrilSplash(x, z, y, radius * 0.98, false, 5.0);
    this.spawnTendrilTubes(x, z, y, radius * 0.9, false, 5.0);
    this.spawnFlash(x, z + 1.2, y, 0x9af8f0, 0.28, radius * 0.42, 0.32);
    this.spawnMotes(x, z + 0.4, y, radius, 22, 5.0);
  }

  spawnCantorImpact(x: number, z: number, y: number, radius: number): void {
    this.spawnTendrilSplash(x, z, y, Math.max(0.9, radius * 1.15), false, 0.55);
    this.spawnFlash(x, z + 0.4, y, 0x7af6e8, 0.22, 0.9, 0.16);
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
      if (kind === UnitKind.Vulcan && Math.random() < 0.55) {
        this.spawnParticle(wx, wy, wz, 0x5c574e, 0.28, 0.95, 1.5, false, this.smokeTex, 0.15, 0.55);
      } else if (kind === UnitKind.UmbraBombard && Math.random() < 0.7) {
        this.spawnParticle(wx, wy, wz, 0xff6ae8, 0.22, 0.7, 0.55, true, this.plasmaTex, 0.05, 0.2);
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
            ? createHexDomeMaterial(new THREE.Color(0x4ce8ff), new THREE.Color(0xffd27a))
            : createFaradayDomeMaterial();
        const mesh = new THREE.Mesh(this.hemiGeo, mat);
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
    for (const live of this.liveProj.values()) {
      live.root.traverse((obj) => {
        const mat = (obj as THREE.Mesh).material as THREE.ShaderMaterial | undefined;
        if (mat?.uniforms?.uTime) mat.uniforms.uTime.value = this.elapsed;
      });
    }
    for (const p of this.particles) {
      if (!p.active) continue;
      p.life -= dt;
      if (p.life <= 0) {
        p.active = false;
        p.sprite.visible = false;
        continue;
      }
      p.vy += p.rise * dt;
      p.vx *= 1 - p.drag * dt;
      p.vz *= 1 - p.drag * dt;
      p.sprite.position.x += p.vx * dt;
      p.sprite.position.y += p.vy * dt;
      p.sprite.position.z += p.vz * dt;
      const t = 1 - p.life / p.maxLife;
      const s = p.startScale + (p.endScale - p.startScale) * t;
      p.sprite.scale.setScalar(s);
      p.sprite.material.opacity = p.baseOpacity * (1 - t);
    }
    for (const d of this.debris) {
      if (!d.active) continue;
      d.life -= dt;
      if (d.life <= 0) {
        d.active = false;
        d.mesh.visible = false;
        continue;
      }
      d.vy -= 11 * dt;
      d.mesh.position.x += d.vx * dt;
      d.mesh.position.y = Math.max(0.04, d.mesh.position.y + d.vy * dt);
      d.mesh.position.z += d.vz * dt;
      d.mesh.rotation.x += d.rx * dt;
      d.mesh.rotation.y += d.ry * dt;
      d.mesh.rotation.z += d.rz * dt;
    }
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
    for (const live of this.liveProj.values()) this.disposeLiveProj(live);
    this.liveProj.clear();
    for (const dome of this.zoneDomes.values()) {
      this.scene.remove(dome.mesh);
      dome.mat.dispose();
    }
    this.zoneDomes.clear();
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
    this.scene.add(sprite);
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
    };
  }

  private makeDebris(): Debris {
    const mesh = new THREE.Mesh(this.debrisGeo, this.debrisMat);
    mesh.visible = false;
    mesh.castShadow = true;
    this.scene.add(mesh);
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
  ): void {
    const slot = this.particles.find((p) => !p.active);
    if (!slot) return;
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
    slot.sprite.position.set(x, y, z);
    slot.sprite.scale.setScalar(start);
    slot.sprite.material.map = map;
    slot.sprite.material.color.setHex(color);
    slot.sprite.material.blending = additive ? THREE.AdditiveBlending : THREE.NormalBlending;
    slot.sprite.material.opacity = opacity;
    slot.sprite.material.needsUpdate = true;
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
      d.mesh.position.set(x, y, z);
      d.mesh.scale.setScalar(0.7 + Math.random() * 1.1);
      const ang = Math.random() * Math.PI * 2;
      d.vx = Math.cos(ang) * (1.4 + Math.random() * 2.6);
      d.vy = 2.2 + Math.random() * 2.8;
      d.vz = Math.sin(ang) * (1.4 + Math.random() * 2.6);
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
      const mat = createPlasmaGlobMaterial();
      const glob = new THREE.Mesh(this.globGeo, mat);
      glob.scale.setScalar(0.16);
      const halo = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: this.plasmaTex,
          color: 0xff6ae8,
          transparent: true,
          opacity: 0.95,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      halo.scale.setScalar(1.15);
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
      wisp.position.y = -0.28;
      wisp.scale.set(0.55, 0.95, 1);
      root.add(glob, halo, wisp);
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
    live.trail[0].material.opacity = live.kind === UnitKind.Vulcan ? 0.72 : 0.85;
    live.trail[0].scale.setScalar(live.kind === UnitKind.Vulcan ? 0.62 : 0.55);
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

  private spawnJaggedBeam(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    life: number,
  ): void {
    const pts: THREE.Vector3[] = [];
    const segs = 10;
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const j = i === 0 || i === segs ? 0 : 0.12;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + (Math.random() - 0.5) * j,
          y0 + (y1 - y0) * t + (Math.random() - 0.5) * j,
          z0 + (z1 - z0) * t + (Math.random() - 0.5) * j,
        ),
      );
    }
    const curve = new THREE.CatmullRomCurve3(pts);
    const geo = new THREE.TubeGeometry(curve, 20, 0.07, 6, false);
    const mat = new THREE.MeshBasicMaterial({
      color: 0x7af6ff,
      transparent: true,
      opacity: 0.85,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.85;
    this.addFx(new THREE.Mesh(geo, mat), life, [mat]);
  }

  private spawnBeam(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    life: number,
    width: number,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    this.tmpDir.copy(end).sub(start);
    const len = Math.max(0.1, this.tmpDir.length());
    this.tmpDir.normalize();
    const quat = new THREE.Quaternion().setFromUnitVectors(this.up, this.tmpDir);
    const mid = start.clone().lerp(end, 0.5);
    const group = new THREE.Group();
    const outerMat = createBeamMaterial(false);
    const midMat = createBeamMaterial(false);
    const coreMat = createBeamMaterial(true);
    const outer = new THREE.Mesh(this.cylGeo, outerMat);
    outer.scale.set(width * 1.7, len, width * 1.7);
    const midMesh = new THREE.Mesh(this.cylGeo, midMat);
    midMesh.scale.set(width, len, width);
    const core = new THREE.Mesh(this.cylGeo, coreMat);
    core.scale.set(width * 0.22, len, width * 0.22);
    group.add(outer, midMesh, core);
    group.position.copy(mid);
    group.quaternion.copy(quat);
    this.addFx(group, life, [outerMat, midMat, coreMat]);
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
    const mesh = new THREE.Mesh(this.coneGeo, mat);
    mesh.scale.set(0.14, Math.max(len, 2.15), 0.045);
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
        ? createHexDomeMaterial(new THREE.Color(0x4ce8ff), new THREE.Color(0xffd27a))
        : createFaradayDomeMaterial();
    const mesh = new THREE.Mesh(this.hemiGeo, mat);
    mesh.position.set(x, z, y);
    mesh.scale.setScalar(radius);
    mesh.renderOrder = 3;
    this.addFx(mesh, life, [mat], { fade: true });
  }

  private spawnStarburst(x: number, z: number, y: number, radius: number, life: number): void {
    const mat = createStarburstMaterial();
    const mesh = new THREE.Mesh(this.planeGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.06, y);
    mesh.scale.setScalar(radius);
    this.addFx(mesh, life, [mat], { grow: 0.18 });
    this.spawnFlash(x, z + 0.28, y, 0xdffcff, 0.16, radius * 0.42, life * 0.55);
    this.spawnFlash(x, z + 0.22, y, 0x62f4ff, 0.2, radius * 0.7, life);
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
    const count = 9;
    for (let i = 0; i < count; i++) {
      const a = (i / count) * Math.PI * 2 + 0.2;
      const pts = [
        new THREE.Vector3(x, z + 0.06, y),
        new THREE.Vector3(x + Math.cos(a) * radius * 0.28, z + 0.1, y + Math.sin(a) * radius * 0.28),
        new THREE.Vector3(
          x + Math.cos(a + 0.18) * radius * 0.62,
          z + 0.08,
          y + Math.sin(a + 0.18) * radius * 0.62,
        ),
        new THREE.Vector3(x + Math.cos(a) * radius * 0.72, z + 0.05, y + Math.sin(a) * radius * 0.72),
      ];
      const curve = new THREE.CatmullRomCurve3(pts);
      const geo = new THREE.TubeGeometry(curve, 14, 0.07, 6, false);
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
    const geo = new THREE.TubeGeometry(curve, 12, 0.018, 4, false);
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
    f.root.traverse((obj) => {
      const geo = (obj as THREE.Mesh).geometry;
      if (
        geo &&
        geo !== this.hemiGeo &&
        geo !== this.cylGeo &&
        geo !== this.coneGeo &&
        geo !== this.planeGeo &&
        geo !== this.sparkGeo
      ) {
        geo.dispose();
      }
    });
    for (const mat of f.mats) mat.dispose();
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
