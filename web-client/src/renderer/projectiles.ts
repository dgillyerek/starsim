import * as THREE from 'three';
import { Faction, PROJ_STRIDE, UnitKind } from '../simBridge';
import { factionForUnitKind } from './config';
import type { VfxTextureCache } from './vfxTextures';

const MAX_PROJECTILES = 256;

/**
 * Instanced projectile renderer — collapses all active projectiles into
 * 4 draw calls total (sphere cores, octahedron Axiom cores, additive halos, tail cones)
 * with zero per-projectile mesh/material allocations or disposals.
 */
export class ProjectileManager {
  private readonly sphereCores: THREE.InstancedMesh;
  private readonly octaCores: THREE.InstancedMesh;
  private readonly halos: THREE.InstancedMesh;
  private readonly tails: THREE.InstancedMesh;

  private readonly upVec = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();
  private readonly tmpQuat = new THREE.Quaternion();
  private readonly tmpPos = new THREE.Vector3();
  private readonly tmpTailPos = new THREE.Vector3();
  private readonly tmpTailOff = new THREE.Vector3();
  private readonly tmpScale = new THREE.Vector3();
  private readonly tmpMat = new THREE.Matrix4();
  private readonly tmpColor = new THREE.Color();

  constructor(scene: THREE.Scene, textures: VfxTextureCache) {
    const sphereGeo = new THREE.SphereGeometry(1, 10, 8);
    const octaGeo = new THREE.OctahedronGeometry(1, 0);
    const haloGeo = new THREE.PlaneGeometry(1, 1);
    const tailGeo = new THREE.ConeGeometry(0.18, 1.0, 8);
    tailGeo.rotateX(Math.PI);

    const coreMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    const haloMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      map: textures.getVfxGlowTex(),
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
    });
    const tailMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.62,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });

    this.sphereCores = new THREE.InstancedMesh(sphereGeo, coreMat, MAX_PROJECTILES);
    this.octaCores = new THREE.InstancedMesh(octaGeo, coreMat, MAX_PROJECTILES);
    this.halos = new THREE.InstancedMesh(haloGeo, haloMat, MAX_PROJECTILES);
    this.tails = new THREE.InstancedMesh(tailGeo, tailMat, MAX_PROJECTILES);

    for (const m of [this.sphereCores, this.octaCores, this.halos, this.tails]) {
      m.count = 0;
      m.frustumCulled = false;
      scene.add(m);
    }
  }

  syncProjectiles(
    projData: Float32Array,
    projCount: number,
    alpha: number,
    elapsedSec: number,
    cameraQuat?: THREE.Quaternion,
  ): void {
    let sphereIdx = 0;
    let octaIdx = 0;
    let haloIdx = 0;
    let tailIdx = 0;
    const count = Math.min(projCount, MAX_PROJECTILES);

    for (let i = 0; i < count; i++) {
      const off = i * PROJ_STRIDE;
      const pid = Math.round(projData[off]);
      const kind = Math.round(projData[off + 2]);
      const x = projData[off + 3];
      const y = projData[off + 4];
      const z = projData[off + 5];
      const px = projData[off + 6];
      const py = projData[off + 7];
      const pz = projData[off + 8];
      const rad = projData[off + 9];

      const faction = factionForUnitKind(kind);
      const isVesper = kind === UnitKind.VesperSlinger;
      const isBombard = kind === UnitKind.UmbraBombard;
      const isVulcan = kind === UnitKind.Vulcan;
      const isObelisk = kind === UnitKind.PrismObelisk;
      const isWeaver = kind === UnitKind.NaniteWeaver;
      const isCantor = kind === UnitKind.VeilCantor;
      const isAxiom = faction === Faction.Axiom;
      if (
        isObelisk ||
        isVulcan ||
        isBombard ||
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.VesperSlinger ||
        kind === 210 ||
        kind === 211
      ) continue;

      this.tmpPos.set(px + (x - px) * alpha, pz + (z - pz) * alpha, py + (y - py) * alpha);
      this.tmpDir.set(x - px, z - pz, y - py);
      if (this.tmpDir.lengthSq() > 1e-6) {
        this.tmpDir.normalize();
        this.tmpQuat.setFromUnitVectors(this.upVec, this.tmpDir);
      } else {
        this.tmpQuat.identity();
      }

      // Core
      const coreScale = rad * (isBombard ? 1.55 : isVulcan ? 1.35 : isVesper ? 0.95 : isObelisk ? 0.42 : isWeaver ? 0.7 : isAxiom ? 0.82 : 0.78);
      if (isVulcan) {
        this.tmpScale.set(coreScale * 0.55, coreScale * 2.35, coreScale * 0.55);
      } else if (isBombard) {
        this.tmpScale.set(coreScale * 1.15, coreScale * 0.92, coreScale * 1.15);
      } else {
        this.tmpScale.setScalar(coreScale);
      }
      this.tmpMat.compose(this.tmpPos, this.tmpQuat, this.tmpScale);
      this.tmpColor.setHex(
        isVulcan ? 0x9a9488 : isBombard ? 0xff4adf : isVesper ? 0xffd6ff : isCantor ? 0xd8fff8 : 0xffffff,
      );
      if (isAxiom && !isVulcan) {
        this.octaCores.setMatrixAt(octaIdx, this.tmpMat);
        this.octaCores.setColorAt(octaIdx, this.tmpColor);
        octaIdx++;
      } else {
        this.sphereCores.setMatrixAt(sphereIdx, this.tmpMat);
        this.sphereCores.setColorAt(sphereIdx, this.tmpColor);
        sphereIdx++;
      }

      // Additive Halo billboard
      const pulse = 0.9 + Math.sin(elapsedSec * 22 + pid) * 0.14;
      const haloMul = isBombard ? 4.4 : isVulcan ? 1.15 : isVesper ? 5.6 : isObelisk ? 2.2 : isWeaver ? 4.2 : isCantor ? 5.2 : isAxiom ? 4.6 : 4.8;
      this.tmpScale.setScalar(rad * haloMul * pulse);
      this.tmpMat.compose(this.tmpPos, cameraQuat ?? this.tmpQuat, this.tmpScale);
      this.tmpColor.setHex(
        isVulcan ? 0xff9a32 : isVesper || isBombard ? 0xd45aff : isCantor ? 0x5ef0dc : isAxiom ? 0x52f4ff : 0x2df5c8,
      );
      this.halos.setMatrixAt(haloIdx, this.tmpMat);
      this.halos.setColorAt(haloIdx, this.tmpColor);
      haloIdx++;

      // Tail Cone
      const tailW = rad * (isBombard ? 2.35 : isVulcan ? 1.15 : isVesper ? 1.15 : isObelisk ? 0.45 : isAxiom ? 0.85 : 1.35);
      const tailLen = rad * (isBombard ? 11.2 : isVulcan ? 9.4 : isVesper ? 6.4 : isObelisk ? 3.2 : isAxiom ? 6.8 : 4.6);
      const tailBack = rad * (isBombard ? 4.4 : isVulcan ? 4.0 : isVesper ? 3.1 : isAxiom ? 3.3 : 2.2);
      this.tmpTailOff.set(0, -tailBack, 0).applyQuaternion(this.tmpQuat);
      this.tmpTailPos.copy(this.tmpPos).add(this.tmpTailOff);
      this.tmpScale.set(tailW, tailLen, tailW);
      this.tmpMat.compose(this.tmpTailPos, this.tmpQuat, this.tmpScale);
      this.tmpColor.setHex(
        isVulcan ? 0x8a8478 : isVesper || isBombard ? 0xc84aff : isCantor ? 0x3ad8c8 : isAxiom ? 0x3ec8ff : 0x2df5c8,
      );
      this.tails.setMatrixAt(tailIdx, this.tmpMat);
      this.tails.setColorAt(tailIdx, this.tmpColor);
      tailIdx++;
    }

    this.sphereCores.count = sphereIdx;
    this.octaCores.count = octaIdx;
    this.halos.count = haloIdx;
    this.tails.count = tailIdx;
    for (const m of [this.sphereCores, this.octaCores, this.halos, this.tails]) {
      if (m.count > 0) {
        m.instanceMatrix.needsUpdate = true;
        if (m.instanceColor) m.instanceColor.needsUpdate = true;
      }
    }
  }

  clear(): void {
    this.sphereCores.count = 0;
    this.octaCores.count = 0;
    this.halos.count = 0;
    this.tails.count = 0;
  }
}
