import * as THREE from 'three';
import type { UnitVisual } from '../types';
import type { VfxTextureCache } from '../vfxTextures';

export interface HarvesterAttachContext {
  model: THREE.Object3D;
  modelRoot: THREE.Object3D;
  mkLocalBeam: (color: number, radius?: number, opacity?: number) => THREE.Mesh;
  harvestPrefabs: Map<string, THREE.Group>;
  textures: VfxTextureCache;
}

export interface HarvesterUpdateContext {
  vis: UnitVisual;
  id: number;
  isActive: boolean;
  resCode: number;
  fillRatio: number;
  foundNode: import('../types').RenderedResourceInfo | undefined;
  fluxAnchor: { x: number; y: number; z: number; radius: number; amountRatio: number } | undefined;
  ix: number;
  iy: number;
  iz: number;
  rampLift: number;
  hoverBob: number;
  dt: number;
  elapsedSec: number;
  transforms: {
    harvOffsetX: number;
    harvOffsetY: number;
    harvPitchZ: number;
    harvYawExtra: number;
    harvWorldX: number;
    harvWorldZ: number;
  };
  anchor: (x: number, y: number, z: number) => THREE.Vector3;
  worldToModelLocal: (
    wx: number,
    wy: number,
    wz: number,
    ox: number,
    oy: number,
    pitchZ: number,
    yawExtra: number,
  ) => THREE.Vector3;
  placeBeam: (
    mesh: THREE.Mesh,
    fromX: number,
    fromY: number,
    fromZ: number,
    toX: number,
    toY: number,
    toZ: number,
  ) => void;
  placeModelSiphon: (
    mesh: THREE.Mesh,
    authoredHeight: number,
    topModelY: number,
    craterWorldY: number,
  ) => void;
}

export function attachScavengerRigFx(ctx: HarvesterAttachContext): UnitVisual['harvesterRig'] {
  const { model } = ctx;
  const harvestPrefabs = ctx.harvestPrefabs;
  let harvesterRig: UnitVisual['harvesterRig'];
      // High-detail PBR Ferrite Alloy chunks extracted from resource_ferrite_alloy.glb
      const ferriteCargo = new THREE.Group();
      const ferriteChunks: THREE.Object3D[] = [];
      const fPrefab = harvestPrefabs.get('vanguard_ferrite');
      if (fPrefab) {
        const clone = fPrefab.clone(true);
        for (let k = 0; k < 5; k++) {
          const ch = clone.getObjectByName(`OreChunk_${k}`);
          if (ch) {
            ch.userData = {
              baseY: ch.position.y,
              baseScaleX: ch.scale.x,
              baseScaleY: ch.scale.y,
              baseScaleZ: ch.scale.z,
            };
            ferriteChunks.push(ch);
          }
        }
        ferriteCargo.add(clone);
      }
      ferriteCargo.visible = false;
      model.add(ferriteCargo);

      // Subtle glowing cyan emitter ring at front drill head
      const drillGlow = new THREE.Mesh(
        new THREE.SphereGeometry(0.11, 10, 8),
        new THREE.MeshBasicMaterial({
          color: 0x38ecff,
          transparent: true,
          opacity: 0.72,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      drillGlow.position.set(1.04, 0.24, 0);
      drillGlow.visible = false;
      model.add(drillGlow);

      // High-detail frosted-steel cryo-tank + corrugated siphon hose + bolted capture bell
      const pPrefab = harvestPrefabs.get('vanguard_plasma');
      const pClone = pPrefab ? pPrefab.clone(true) : new THREE.Group();
      const plasmaTank = pClone.getObjectByName('PlasmaTank') ?? new THREE.Group();
      const plasmaFluid = pClone.getObjectByName('PlasmaFluid') as THREE.Mesh | undefined;
      if (plasmaFluid) {
        plasmaFluid.userData = { baseY: plasmaFluid.position.y, baseScaleY: plasmaFluid.scale.y };
        plasmaFluid.material = new THREE.MeshBasicMaterial({ color: 0x3beeff });
      }
      const plasmaShroud = pClone.getObjectByName('CaptureBell') ?? new THREE.Group();
      plasmaTank.visible = false;
      plasmaShroud.visible = false;
      model.add(pClone);

      // High-detail real copper-mesh Faraday cage + TRELLIS.2 crystal shards + wound-coil grapple
      const rPrefab = harvestPrefabs.get('vanguard_resonance');
      const rClone = rPrefab ? rPrefab.clone(true) : new THREE.Group();
      const resonanceCage = rClone.getObjectByName('FaradayCage') ?? new THREE.Group();
      const resonanceShards: THREE.Object3D[] = [];
      for (let k = 0; k < 3; k++) {
        const sh = rClone.getObjectByName(`Shard_${k}`);
        if (sh) {
          sh.userData = {
            baseScaleX: sh.scale.x,
            baseScaleY: sh.scale.y,
            baseScaleZ: sh.scale.z,
          };
          resonanceShards.push(sh);
        }
      }
      const resonanceGrapple = rClone.getObjectByName('FaradayGrapple') ?? new THREE.Group();
      resonanceCage.visible = false;
      resonanceGrapple.visible = false;
      model.add(rClone);

      harvesterRig = {
        vanguard: {
          ferriteCargo,
          ferriteChunks,
          drillGlow,
          plasmaTank,
          plasmaFluid,
          plasmaShroud,
          resonanceCage,
          resonanceShards,
          resonanceGrapple,
        },
      };

  return harvesterRig;
}

export function updateScavengerRigFx(ctx: HarvesterUpdateContext): void {
  const { vis, id, isActive, resCode, fillRatio, dt, elapsedSec, transforms } = ctx;
  if (!vis.harvesterRig?.vanguard) return;
  const v = vis.harvesterRig.vanguard;
  let { harvOffsetX, harvPitchZ } = transforms;
          v.ferriteCargo.visible = resCode === 1;
          if (v.ferriteCargo.visible) {
            for (let k = 0; k < v.ferriteChunks.length; k++) {
              const ore = v.ferriteChunks[k];
              const baseY = (ore.userData.baseY as number) ?? 0.66;
              const sx = (ore.userData.baseScaleX as number) ?? 1.0;
              const sy = (ore.userData.baseScaleY as number) ?? 1.0;
              const sz = (ore.userData.baseScaleZ as number) ?? 1.0;
              const p = THREE.MathUtils.clamp((fillRatio - k * 0.16) / 0.28, 0, 1);
              ore.visible = p > 0.01;
              ore.scale.set(sx * p, sy * p, sz * p);
              ore.position.y = baseY - (1 - p) * 0.14;
            }
          }
          v.drillGlow.visible = isActive && resCode === 1;
          if (v.drillGlow.visible) {
            const dp = 0.85 + Math.sin(elapsedSec * 28 + id) * 0.25;
            v.drillGlow.scale.setScalar(dp);
            harvOffsetX = Math.sin(elapsedSec * 42 + id) * 0.03;
            harvPitchZ = -0.05 + Math.sin(elapsedSec * 36 + id) * 0.035;
          }

          v.plasmaTank.visible = resCode === 2;
          if (v.plasmaTank.visible && v.plasmaFluid) {
            const baseY = (v.plasmaFluid.userData.baseY as number) ?? 0.79;
            const baseSy = (v.plasmaFluid.userData.baseScaleY as number) ?? 1.0;
            const p = Math.max(0.04, fillRatio);
            v.plasmaFluid.visible = fillRatio > 0.02;
            v.plasmaFluid.scale.y = baseSy * p;
            v.plasmaFluid.position.y = baseY - 0.071 * (1 - p);
          }
          v.plasmaShroud.visible = isActive && resCode === 2;
          if (v.plasmaShroud.visible) {
            harvPitchZ = -0.015 + Math.sin(elapsedSec * 5 + id) * 0.012;
          }

          v.resonanceCage.visible = resCode === 3;
          v.resonanceGrapple.visible = isActive && resCode === 3;
          if (v.resonanceCage.visible) {
            for (let k = 0; k < v.resonanceShards.length; k++) {
              const shard = v.resonanceShards[k];
              const sx = (shard.userData.baseScaleX as number) ?? 1.0;
              const sy = (shard.userData.baseScaleY as number) ?? 1.0;
              const sz = (shard.userData.baseScaleZ as number) ?? 1.0;
              const p = THREE.MathUtils.clamp((fillRatio - k * 0.28) / 0.34, 0, 1);
              shard.visible = p > 0.01;
              shard.scale.set(sx * p, sy * p, sz * p);
              shard.rotation.y += dt * (k % 2 === 0 ? 2.1 : -2.5);
            }
          }
          if (isActive && resCode === 3) {
            harvPitchZ = 0.03 + Math.sin(elapsedSec * 4 + id) * 0.02;
          }
  transforms.harvOffsetX = harvOffsetX;
  transforms.harvPitchZ = harvPitchZ;
}
