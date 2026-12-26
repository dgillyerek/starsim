import * as THREE from 'three';
import { Faction, PROJ_STRIDE, UnitKind } from '../simBridge';
import { factionForUnitKind } from './config';
import type { ProjVisual } from './types';
import type { VfxTextureCache } from './vfxTextures';

export class ProjectileManager {
  private readonly scene: THREE.Scene;
  private readonly textures: VfxTextureCache;
  readonly projVisuals = new Map<number, ProjVisual>();

  private sphereGeo = new THREE.SphereGeometry(1, 10, 8);
  private octaGeo = new THREE.OctahedronGeometry(1, 0);
  private tailConeGeo = new THREE.ConeGeometry(0.18, 1.0, 8);
  private readonly upVec = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();

  constructor(scene: THREE.Scene, textures: VfxTextureCache) {
    this.scene = scene;
    this.textures = textures;
  }

  syncProjectiles(
    projData: Float32Array,
    projCount: number,
    alpha: number,
    elapsedSec: number,
  ): void {
    const activeProjs = new Set<number>();
    for (let i = 0; i < projCount; i++) {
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

      activeProjs.add(pid);
      let pv = this.projVisuals.get(pid);
      if (!pv) {
        const faction = factionForUnitKind(kind);
        const isVesper = kind === UnitKind.VesperSlinger;
        const isBombard = kind === UnitKind.UmbraBombard;
        const isAxiom = faction === Faction.Axiom;
        const glowCol = isVesper || isBombard ? 0xd45aff : isAxiom ? 0x52f4ff : 0x2df5c8;
        const tailCol = isVesper || isBombard ? 0xc84aff : isAxiom ? 0x3ec8ff : 0x2df5c8;
        const group = new THREE.Group();

        const core = new THREE.Mesh(
          isAxiom ? this.octaGeo : this.sphereGeo,
          new THREE.MeshBasicMaterial({ color: isVesper || isBombard ? 0xffd6ff : 0xffffff }),
        );
        core.scale.setScalar(rad * (isBombard ? 1.12 : isVesper ? 0.95 : isAxiom ? 0.82 : 0.78));
        group.add(core);

        const halo = new THREE.Sprite(
          new THREE.SpriteMaterial({
            color: glowCol,
            map: this.textures.getVfxGlowTex(),
            transparent: true,
            opacity: 0.92,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          }),
        );
        halo.scale.setScalar(rad * (isBombard ? 6.4 : isVesper ? 5.6 : isAxiom ? 4.6 : 4.8));
        group.add(halo);

        const tail = new THREE.Mesh(
          this.tailConeGeo,
          new THREE.MeshBasicMaterial({
            color: tailCol,
            transparent: true,
            opacity: 0.62,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          }),
        );
        tail.scale.set(
          rad * (isBombard ? 1.35 : isVesper ? 1.15 : isAxiom ? 0.85 : 1.35),
          rad * (isBombard ? 7.2 : isVesper ? 6.4 : isAxiom ? 6.8 : 4.6),
          rad * (isBombard ? 1.35 : isVesper ? 1.15 : isAxiom ? 0.85 : 1.35),
        );
        tail.position.y = -rad * (isBombard ? 3.5 : isVesper ? 3.1 : isAxiom ? 3.3 : 2.2);
        tail.rotation.x = Math.PI;
        group.add(tail);

        this.scene.add(group);
        pv = { group, halo, tail, core };
        this.projVisuals.set(pid, pv);
      }
      pv.group.position.set(
        px + (x - px) * alpha,
        pz + (z - pz) * alpha,
        py + (y - py) * alpha,
      );
      this.tmpDir.set(x - px, z - pz, y - py);
      if (this.tmpDir.lengthSq() > 1e-6) {
        this.tmpDir.normalize();
        pv.group.quaternion.setFromUnitVectors(this.upVec, this.tmpDir);
      }
      const pulse = 0.9 + Math.sin(elapsedSec * 22 + pid) * 0.14;
      const haloMul =
        kind === UnitKind.UmbraBombard
          ? 6.4
          : kind === UnitKind.VesperSlinger
            ? 5.6
            : factionForUnitKind(kind) === Faction.Axiom
              ? 4.6
              : 4.8;
      pv.halo.scale.setScalar(rad * haloMul * pulse);
    }
    for (const [pid, pv] of this.projVisuals.entries()) {
      if (!activeProjs.has(pid)) {
        this.scene.remove(pv.group);
        pv.group.traverse((o) => {
          const mat = (o as THREE.Mesh).material;
          if (mat && !Array.isArray(mat)) mat.dispose();
        });
        this.projVisuals.delete(pid);
      }
    }
  }

  clear(): void {
    for (const pv of this.projVisuals.values()) {
      this.scene.remove(pv.group);
      (pv.halo.material as THREE.Material).dispose();
      (pv.tail.material as THREE.Material).dispose();
      (pv.core.material as THREE.Material).dispose();
    }
    this.projVisuals.clear();
  }
}
