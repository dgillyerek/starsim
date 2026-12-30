import * as THREE from 'three';
import { UnitKind, ZoneKind } from '../../simBridge';
import {
  createBeamMaterial,
  createBladeMaterial,
  createChoirRingMaterial,
  createCrackDecalMaterial,
  createFaradayDomeMaterial,
  createHexDomeMaterial,
  createRingBandMaterial,
  createStarburstMaterial,
  createTendrilMaterial,
} from './shaders';

interface TimedFx {
  root: THREE.Object3D;
  life: number;
  maxLife: number;
  fade?: boolean;
  spin?: number;
  grow?: number;
  mats: THREE.Material[];
}

interface ZoneDome {
  key: string;
  mesh: THREE.Mesh;
  mat: THREE.ShaderMaterial;
  kind: number;
}

const MAX_FX = 72;

export class T3VfxSystem {
  private readonly scene: THREE.Scene;
  private readonly fx: TimedFx[] = [];
  private readonly zoneDomes = new Map<string, ZoneDome>();
  private readonly up = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();
  private readonly hemiGeo = new THREE.SphereGeometry(1, 28, 16, 0, Math.PI * 2, 0, Math.PI * 0.52);
  private readonly cylGeo = new THREE.CylinderGeometry(1, 1, 1, 12, 1, true);
  private readonly coneGeo = new THREE.ConeGeometry(1, 1, 10, 1, true);
  private readonly planeGeo = new THREE.PlaneGeometry(2, 2);
  private readonly sparkGeo = new THREE.SphereGeometry(0.045, 6, 5);
  private elapsed = 0;
  private readonly glowTex: THREE.CanvasTexture;

  constructor(scene: THREE.Scene) {
    this.scene = scene;
    this.glowTex = makeGlowTexture();
  }

  spawnObeliskShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const startY = z + 1.28;
    const endY = tz + 0.18;
    this.spawnBeam(x, startY, y, tx, endY, ty, 0.42, 0.11);
    this.spawnFlash(x, startY, y, 0x7af6ff, 0.18, 0.72, 0.16);
    this.spawnStarburst(tx, tz, ty, 1.35, 0.46);
    this.spawnLightning(x, startY - 0.08, y, tx, endY + 0.12, ty, 0x9af8ff, 0.22);
    this.spawnLightning(x + 0.08, startY - 0.18, y - 0.06, tx + 0.12, endY + 0.2, ty - 0.1, 0x62f4ff, 0.2);
    this.spawnLightning(x - 0.06, startY - 0.12, y + 0.08, tx - 0.1, endY + 0.16, ty + 0.12, 0xdffcff, 0.18);
    this.spawnSparks(tx, tz + 0.22, ty, 0x7af6ff, 10, 0.38);
  }

  spawnWardenSanctuary(x: number, z: number, y: number, radius: number): void {
    this.spawnDome(x, z, y, radius * 1.02, 'sanctuary', 5.0);
    this.spawnRingBand(x, z, y, radius * 0.92, 0x62f4ff, false, 0.7);
    this.spawnRingBand(x, z, y, radius * 1.08, 0xffd15c, true, 0.62);
    this.spawnFlash(x, z + 0.7, y, 0x7af6ff, 0.22, radius * 0.38, 0.22);
  }

  spawnWeaverShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnBlade(x, z + 0.72, y, tx, tz + 0.45, ty, 0.28);
    this.spawnFlash(x, z + 0.78, y, 0x9af8ff, 0.22, 0.95, 0.14);
    this.spawnSparks(tx, tz + 0.4, ty, 0x7af6ff, 6, 0.28);
  }

  spawnWeaverEmp(x: number, z: number, y: number, radius: number): void {
    this.spawnRingBand(x, z, y, radius * 0.55, 0x62f4ff, false, 0.55);
    this.spawnRingBand(x, z, y, radius * 0.82, 0xffd15c, true, 0.62);
    this.spawnRingBand(x, z, y, radius * 1.08, 0x7af6ff, false, 0.7);
    this.spawnFlash(x, z + 0.85, y, 0xdffcff, 0.45, radius * 0.85, 0.3);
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
    this.spawnFlash(x + nx * 0.55, z + 1.12, y + nz * 0.55, 0xfff1c8, 0.28, 1.35, 0.12);
    this.spawnFlash(x + nx * 0.55, z + 1.12, y + nz * 0.55, 0xff9a32, 0.42, 1.85, 0.18);
    this.spawnSmoke(x + nx * 0.4, z + 1.05, y + nz * 0.4, 0.55, 0.7);
    this.spawnSmoke(x - nz * 0.18, z + 0.95, y + nx * 0.18, 0.4, 0.62);
  }

  spawnVulcanImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(1.35, radius * 1.15);
    this.spawnFlash(x, z + 0.55, y, 0xffe0a0, 0.32, r * 0.85, 0.16);
    this.spawnFlash(x, z + 0.62, y, 0xff6a10, 0.48, r * 1.35, 0.36);
    this.spawnFlash(x, z + 0.95, y, 0xffb24a, 0.28, r * 0.95, 0.28);
    this.spawnFireball(x, z + 0.62, y, r * 0.95);
    this.spawnFireball(x + 0.22, z + 0.92, y - 0.12, r * 0.55);
    this.spawnFireball(x - 0.18, z + 0.84, y + 0.14, r * 0.5);
    this.spawnFireball(x + 0.04, z + 1.15, y + 0.02, r * 0.38);
    this.spawnCrack(x, z, y, r * 1.05, 4.2);
    this.spawnSparks(x, z + 0.4, y, 0xffc45a, 22, 0.55);
    this.spawnSparks(x, z + 0.55, y, 0xff7a18, 12, 0.42);
    this.spawnDebris(x, z + 0.25, y, 18);
    this.spawnSmoke(x, z + 0.7, y, 0.85, 1.15);
    this.spawnSmoke(x + 0.28, z + 1.15, y - 0.18, 1.05, 1.35);
    this.spawnSmoke(x - 0.22, z + 1.45, y + 0.22, 0.95, 1.45);
    this.spawnSmoke(x + 0.05, z + 1.7, y + 0.05, 0.8, 1.55);
  }

  spawnArgusShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    const dx = tx - x;
    const dz = ty - y;
    const len = Math.max(0.01, Math.hypot(dx, dz));
    const px = (-dz / len) * 0.16;
    const pz = (dx / len) * 0.16;
    this.spawnFlash(x + px, z + 0.72, y + pz, 0xfff1c8, 0.16, 0.72, 0.08);
    this.spawnFlash(x - px, z + 0.72, y - pz, 0xffe2a0, 0.16, 0.72, 0.08);
    this.spawnTracer(x + px, z + 0.7, y + pz, tx, tz + 0.45, ty, 0xffd27a, 0.11);
    this.spawnTracer(x - px, z + 0.7, y - pz, tx, tz + 0.45, ty, 0xffc45a, 0.11);
  }

  spawnArgusFaraday(x: number, z: number, y: number, radius: number): void {
    this.spawnDome(x, z, y, radius * 1.04, 'faraday', 5.0);
    this.spawnRingBand(x, z, y, radius * 1.02, 0xffb24a, true, 0.65);
    this.spawnFlash(x, z + 0.9, y, 0xffb24a, 0.22, radius * 0.36, 0.22);
    for (let i = 0; i < 9; i++) {
      const a = (i / 9) * Math.PI * 2 + 0.2;
      this.spawnBolt(
        x + Math.cos(a) * radius * 0.15,
        z + radius * 0.78,
        y + Math.sin(a) * radius * 0.15,
        x + Math.cos(a) * radius * 0.96,
        z + 0.1,
        y + Math.sin(a) * radius * 0.96,
        0xffc45a,
        0.38,
      );
    }
  }

  spawnBombardShot(x: number, y: number, z: number): void {
    this.spawnFlash(x, z + 0.95, y, 0xffd6ff, 0.32, 1.35, 0.16);
    this.spawnFlash(x, z + 0.95, y, 0xd45aff, 0.4, 1.7, 0.2);
    this.spawnSmoke(x, z + 1.05, y, 0.42, 0.55, 0x8a2cff);
  }

  spawnBombardImpact(x: number, z: number, y: number, radius: number): void {
    const r = Math.max(1.25, radius * 1.2);
    this.spawnTendrilSplash(x, z, y, r * 1.15, true, 0.95);
    this.spawnFlash(x, z + 0.45, y, 0xffd6ff, 0.18, r * 0.42, 0.12);
    this.spawnFlash(x, z + 0.5, y, 0xff4ad4, 0.28, r * 0.85, 0.28);
    this.spawnSparks(x, z + 0.35, y, 0xff6ae0, 12, 0.4);
    this.spawnSparks(x, z + 0.3, y, 0x4ef6e0, 6, 0.36);
  }

  spawnCantorShot(x: number, y: number, z: number, tx: number, ty: number, tz: number): void {
    this.spawnFlash(x, z + 1.15, y, 0x7af6e8, 0.24, 1.05, 0.14);
    this.spawnTracer(x, z + 1.05, y, tx, tz + 0.45, ty, 0x5ef0dc, 0.16);
    this.spawnRingBand(x, z, y, 0.95, 0xd45aff, false, 0.28);
  }

  spawnChoirResonance(x: number, z: number, y: number, radius: number): void {
    this.spawnChoirRings(x, z, y, radius, 5.0);
    this.spawnTendrilSplash(x, z, y, radius * 0.92, false, 5.0);
    this.spawnFlash(x, z + 1.2, y, 0x9af8f0, 0.35, radius * 0.55, 0.32);
    this.spawnMotes(x, z + 0.4, y, radius, 18, 5.0);
  }

  spawnCantorImpact(x: number, z: number, y: number, radius: number): void {
    this.spawnTendrilSplash(x, z, y, Math.max(0.9, radius * 1.15), false, 0.55);
    this.spawnFlash(x, z + 0.4, y, 0x7af6e8, 0.22, 0.9, 0.16);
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
        if ('opacity' in anyMat && !anyMat.uniforms) anyMat.opacity = (f.fade === false ? 1 : p) * (anyMat.userData.baseOpacity ?? 1);
      }
      const smoke = f.root.userData.smoke as { rise: number } | undefined;
      if (smoke) f.root.position.y += smoke.rise * dt;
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
    for (const dome of this.zoneDomes.values()) {
      this.scene.remove(dome.mesh);
      dome.mat.dispose();
    }
    this.zoneDomes.clear();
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
    const coreMat = createBeamMaterial(true);
    const outer = new THREE.Mesh(this.cylGeo, outerMat);
    outer.scale.set(width, len, width);
    const core = new THREE.Mesh(this.cylGeo, coreMat);
    core.scale.set(width * 0.38, len, width * 0.38);
    group.add(outer, core);
    group.position.copy(mid);
    group.quaternion.copy(quat);
    this.addFx(group, life, [outerMat, coreMat]);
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
    const len = Math.max(0.4, this.tmpDir.length());
    this.tmpDir.normalize();
    const quat = new THREE.Quaternion().setFromUnitVectors(this.up, this.tmpDir);
    const mat = createBladeMaterial();
    const mesh = new THREE.Mesh(this.coneGeo, mat);
    mesh.scale.set(0.22, Math.max(len, 1.6), 0.09);
    mesh.position.copy(start).lerp(end, 0.5);
    mesh.quaternion.copy(quat);
    this.addFx(mesh, life, [mat]);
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
    mesh.scale.set(0.035, len, 0.035);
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
    core.scale.set(0.014, len * 0.98, 0.014);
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
    inner.scale.setScalar(radius * 0.42);
    mid.scale.setScalar(radius * 0.7);
    outer.scale.setScalar(radius * 1.02);
    const group = new THREE.Group();
    group.add(inner, mid, outer);
    this.addFx(group, life, [innerMat, midMat, outerMat], { spin: 0.35 });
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
    this.addFx(mesh, life, [mat], { grow: 0.12 });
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
    sprite.userData.endScale = end;
    sprite.userData.startScale = start;
    this.addFx(sprite, life, [mat], { grow: (end - start) / Math.max(0.001, start) });
  }

  private spawnSmoke(x: number, y: number, z: number, start: number, life: number, color = 0x4a453c): void {
    const mat = new THREE.SpriteMaterial({
      color,
      map: this.glowTex,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
    });
    mat.userData.baseOpacity = 0.72;
    const sprite = new THREE.Sprite(mat);
    sprite.position.set(x, y, z);
    sprite.scale.setScalar(start);
    sprite.userData.smoke = { rise: 0.55 };
    this.addFx(sprite, life, [mat], { grow: 1.1 });
  }

  private spawnSparks(x: number, y: number, z: number, color: number, count: number, life: number): void {
    const group = new THREE.Group();
    const mats: THREE.Material[] = [];
    const sparks: { vx: number; vy: number; vz: number; grav: number }[] = [];
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 1,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 1;
    mats.push(mat);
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
    this.addFx(group, life, mats);
  }

  private spawnFireball(x: number, y: number, z: number, radius: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color: 0xff8a28,
      transparent: true,
      opacity: 0.85,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.85;
    const mesh = new THREE.Mesh(this.sparkGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.setScalar(radius / 0.045);
    this.addFx(mesh, 0.28, [mat], { grow: 0.55 });
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0xffe2a0,
      transparent: true,
      opacity: 0.9,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    coreMat.userData.baseOpacity = 0.9;
    const core = new THREE.Mesh(this.sparkGeo, coreMat);
    core.position.set(x, y + 0.05, z);
    core.scale.setScalar((radius * 0.45) / 0.045);
    this.addFx(core, 0.18, [coreMat], { grow: 0.35 });
  }

  private spawnDebris(x: number, y: number, z: number, count: number): void {
    const group = new THREE.Group();
    const mat = new THREE.MeshBasicMaterial({ color: 0x3a342c });
    mat.userData.baseOpacity = 1;
    const sparks: { vx: number; vy: number; vz: number; grav: number }[] = [];
    const geo = new THREE.BoxGeometry(0.08, 0.05, 0.06);
    for (let i = 0; i < count; i++) {
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(x, y, z);
      mesh.scale.setScalar(1.6 + Math.random() * 1.4);
      group.add(mesh);
      const ang = Math.random() * Math.PI * 2;
      sparks.push({
        vx: Math.cos(ang) * (1.2 + Math.random() * 2.4),
        vy: 2.0 + Math.random() * 2.6,
        vz: Math.sin(ang) * (1.2 + Math.random() * 2.4),
        grav: 11,
      });
    }
    group.userData.sparks = sparks;
    this.addFx(group, 0.55, [mat]);
  }

  private spawnMotes(x: number, y: number, z: number, radius: number, count: number, life: number): void {
    const group = new THREE.Group();
    const mat = new THREE.MeshBasicMaterial({
      color: 0xd8a0ff,
      transparent: true,
      opacity: 0.9,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.9;
    const sparks: { vx: number; vy: number; vz: number; grav: number }[] = [];
    for (let i = 0; i < count; i++) {
      const mesh = new THREE.Mesh(this.sparkGeo, mat);
      const a = Math.random() * Math.PI * 2;
      const r = Math.random() * radius;
      mesh.position.set(x + Math.cos(a) * r, y + Math.random() * 1.1, z + Math.sin(a) * r);
      group.add(mesh);
      sparks.push({ vx: (Math.random() - 0.5) * 0.25, vy: 0.18 + Math.random() * 0.22, vz: (Math.random() - 0.5) * 0.25, grav: -0.02 });
    }
    group.userData.sparks = sparks;
    this.addFx(group, life, [mat]);
  }

  private spawnBolt(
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
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.92;
    const mesh = new THREE.Mesh(this.cylGeo, mat);
    mesh.scale.set(0.028, len, 0.028);
    mesh.position.copy(start).lerp(end, 0.5);
    mesh.quaternion.copy(quat);
    this.addFx(mesh, life, [mat]);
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
  ): void {
    const pts: THREE.Vector3[] = [];
    const segs = 7;
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const j = i === 0 || i === segs ? 0 : 0.22;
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
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    mat.userData.baseOpacity = 0.95;
    const line = new THREE.Line(geo, mat);
    line.userData.disposeGeo = geo;
    this.addFx(line, life, [mat]);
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
      if (geo && geo !== this.hemiGeo && geo !== this.cylGeo && geo !== this.coneGeo && geo !== this.planeGeo && geo !== this.sparkGeo) {
        geo.dispose();
      }
    });
    for (const mat of f.mats) mat.dispose();
  }
}

function makeGlowTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const ctx = c.getContext('2d')!;
  const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  g.addColorStop(0.0, 'rgba(255,255,255,1)');
  g.addColorStop(0.22, 'rgba(255,255,255,0.82)');
  g.addColorStop(0.55, 'rgba(255,255,255,0.22)');
  g.addColorStop(1.0, 'rgba(255,255,255,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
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
