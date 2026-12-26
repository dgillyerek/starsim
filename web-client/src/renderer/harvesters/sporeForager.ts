import * as THREE from 'three';
import type { UnitVisual } from '../types';
import type { HarvesterAttachContext, HarvesterUpdateContext } from './scavengerRig';

export function attachSporeForagerFx(ctx: HarvesterAttachContext): UnitVisual['harvesterRig'] {
  const { model, mkLocalBeam, textures, harvestPrefabs } = ctx;
  let harvesterRig: UnitVisual['harvesterRig'];
      const xPrefab = harvestPrefabs.get('xenovir_harvest');
      const xClone = xPrefab ? xPrefab.clone(true) : new THREE.Group();
      const oldSacs = xClone.getObjectByName('AbdomenSacs');
      if (oldSacs) oldSacs.visible = false;
      const gillGlow = xClone.getObjectByName('GillVents') ?? new THREE.Group();

      // Discreet under-abdomen bioluminescent sacs tucked beneath the rear carapace
      const abdomenMat = new THREE.MeshStandardMaterial({
        color: 0x1b7a74,
        emissive: 0x104a46,
        emissiveIntensity: 0.30,
        transparent: true,
        opacity: 0.24,
        roughness: 0.24,
        metalness: 0.06,
      });
      const abdomenGlow = new THREE.Group();
      abdomenGlow.position.set(-0.56, 0.31, 0);
      const podDefs: Array<[number, number, number, number, number, number, number]> = [
        [0.10, 0.02, 0.125, 0.062, 1.15, 0.85, 0.80],
        [0.10, 0.02, -0.125, 0.062, 1.15, 0.85, 0.80],
        [-0.02, 0.00, 0.118, 0.068, 1.20, 0.88, 0.82],
        [-0.02, 0.00, -0.118, 0.068, 1.20, 0.88, 0.82],
        [-0.13, -0.01, 0.088, 0.052, 1.15, 0.85, 0.78],
        [-0.13, -0.01, -0.088, 0.052, 1.15, 0.85, 0.78],
        [-0.02, -0.045, 0, 0.065, 1.35, 0.72, 0.95],
      ];
      for (const [px, py, pz, r, sx, sy, sz] of podDefs) {
        const pod = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 10), abdomenMat);
        pod.position.set(px, py, pz);
        pod.scale.set(sx, sy, sz);
        abdomenGlow.add(pod);
      }
      gillGlow.visible = false;
      model.add(xClone);
      model.add(abdomenGlow);

      const acidPool = new THREE.Mesh(
        new THREE.CircleGeometry(0.46, 18),
        new THREE.MeshBasicMaterial({
          map: textures.acidPoolTex,
          color: 0x45ffcb,
          transparent: true,
          opacity: 0.82,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
          side: THREE.DoubleSide,
        }),
      );
      acidPool.rotation.x = -Math.PI / 2;
      acidPool.position.set(0.92, 0.08, 0);
      acidPool.visible = false;
      model.add(acidPool);

      const acidStream = mkLocalBeam(0x28f0c8, 0.055, 0.78);

      const plasmaColumn = new THREE.Mesh(
        new THREE.CylinderGeometry(0.24, 0.44, 0.78, 14, 1, true),
        new THREE.MeshBasicMaterial({
          map: textures.plasmaSwirlTex,
          color: 0x42eeff,
          transparent: true,
          opacity: 0.65,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      plasmaColumn.position.set(0.24, -0.10, 0);
      plasmaColumn.visible = false;
      model.add(plasmaColumn);

      const dorsalGlow = new THREE.Mesh(
        new THREE.ConeGeometry(0.20, 0.44, 8),
        new THREE.MeshBasicMaterial({
          color: 0xe04dff,
          transparent: true,
          opacity: 0.48,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      dorsalGlow.position.set(0.0, 0.90, 0);
      dorsalGlow.visible = false;
      model.add(dorsalGlow);

      const tendrilL = mkLocalBeam(0xe04dff, 0.028, 0.86);
      const tendrilR = mkLocalBeam(0xaa44ff, 0.024, 0.82);

      harvesterRig = {
        xenovir: {
          abdomenGlow,
          abdomenMat,
          acidPool,
          acidStream,
          gillGlow,
          plasmaColumn,
          dorsalGlow,
          tendrilL,
          tendrilR,
        },
      };

  return harvesterRig;
}

export function updateSporeForagerFx(ctx: HarvesterUpdateContext): void {
  const {
    vis,
    id,
    isActive,
    resCode,
    fillRatio,
    foundNode,
    fluxAnchor,
    iz,
    dt,
    elapsedSec,
    transforms,
    anchor,
    worldToModelLocal,
    placeBeam,
    placeModelSiphon,
  } = ctx;
  if (!vis.harvesterRig?.xenovir) return;
  let { harvOffsetX, harvOffsetY, harvPitchZ, harvYawExtra } = transforms;
          const x = vis.harvesterRig.xenovir;
          const pulse = Math.sin(elapsedSec * 5.5 + id) * (0.02 + fillRatio * 0.03);
          const f = fillRatio;
          const emptyCol = new THREE.Color(0x1b7a74);
          const emptyEm = new THREE.Color(0x104a46);
          const applyAbdomenFill = (targetColor: number, targetEmissive: number) => {
            x.abdomenMat.color.copy(emptyCol).lerp(new THREE.Color(targetColor), f);
            x.abdomenMat.emissive.copy(emptyEm).lerp(new THREE.Color(targetEmissive), f);
            x.abdomenMat.opacity = THREE.MathUtils.lerp(0.22, 0.78, f);
            x.abdomenMat.emissiveIntensity = THREE.MathUtils.lerp(0.30, 0.95, f);
            const sacScale = THREE.MathUtils.lerp(0.68, 1.04, f) + pulse;
            x.abdomenGlow.scale.set(sacScale, sacScale, sacScale);
          };

          if (resCode === 1) {
            applyAbdomenFill(0xd88e22, 0xa85e0e);
            x.acidPool.visible = isActive;
            x.gillGlow.visible = false;
            x.plasmaColumn.visible = false;
            x.dorsalGlow.visible = false;
            x.tendrilL.visible = false;
            x.tendrilR.visible = false;
            if (isActive) {
              const chomp = Math.abs(Math.sin(elapsedSec * 7 + id));
              harvPitchZ = -0.18 - chomp * 0.14;
              harvOffsetX = Math.sin(elapsedSec * 7 + id) * 0.06;
              x.acidPool.scale.setScalar(1.0 + Math.sin(elapsedSec * 8) * 0.18);
              const acidFrom = anchor(0.78, 0.36, 0);
              const acidTo = anchor(0.92, 0.08, 0);
              placeBeam(x.acidStream, acidFrom.x, acidFrom.y, acidFrom.z, acidTo.x, acidTo.y, acidTo.z);
            } else {
              x.acidStream.visible = false;
            }
          } else if (resCode === 2) {
            applyAbdomenFill(0x28d6f0, 0x109ec8);
            x.acidPool.visible = false;
            x.acidStream.visible = false;
            x.gillGlow.visible = isActive;
            x.plasmaColumn.visible = isActive;
            x.dorsalGlow.visible = false;
            x.tendrilL.visible = false;
            x.tendrilR.visible = false;
            if (isActive) {
              const craterH = (foundNode?.radius ?? fluxAnchor?.radius ?? 1.0) * 1.15;
              const craterY = (foundNode?.z ?? fluxAnchor?.z ?? iz) + craterH * 0.22;
              placeModelSiphon(x.plasmaColumn, 0.78, 0.18, craterY);
              x.plasmaColumn.rotation.y += dt * 4.2;
              const gp = 1.0 + Math.sin(elapsedSec * 8 + id) * 0.25;
              x.gillGlow.scale.set(1, gp, 1);
            } else {
              x.plasmaColumn.position.set(0.24, -0.10, 0);
              x.plasmaColumn.scale.set(1, 1, 1);
              x.plasmaColumn.quaternion.identity();
            }
          } else if (resCode === 3) {
            applyAbdomenFill(0xc83ee8, 0x8e1ec4);
            x.acidPool.visible = false;
            x.acidStream.visible = false;
            x.gillGlow.visible = false;
            x.plasmaColumn.visible = false;
            x.dorsalGlow.visible = isActive;
            if (isActive) {
              harvOffsetY = 0.18 * vis.bodyFit;
              harvPitchZ = 0.34 + Math.sin(elapsedSec * 4.5 + id) * 0.06;
              const wave = Math.sin(elapsedSec * 7 + id) * 0.14;
              const tendL = anchor(0.76, 0.56, 0.14);
              const tendR = anchor(0.76, 0.56, -0.14);
              const tL = foundNode
                ? worldToModelLocal(
                    foundNode.x,
                    foundNode.z + 0.82 * foundNode.radius,
                    foundNode.y,
                    harvOffsetX,
                    harvOffsetY,
                    harvPitchZ,
                    harvYawExtra,
                  )
                : new THREE.Vector3(1.1, 0.72, 0);
              const tR = foundNode
                ? worldToModelLocal(
                    foundNode.x,
                    foundNode.z + 0.56 * foundNode.radius,
                    foundNode.y,
                    harvOffsetX,
                    harvOffsetY,
                    harvPitchZ,
                    harvYawExtra,
                  )
                : new THREE.Vector3(1.1, 0.48, 0);
              placeBeam(x.tendrilL, tendL.x, tendL.y, tendL.z, tL.x, tL.y, tL.z + wave);
              placeBeam(x.tendrilR, tendR.x, tendR.y, tendR.z, tR.x, tR.y, tR.z - wave);
              const dp = 1.0 + Math.sin(elapsedSec * 9 + id) * 0.22;
              x.dorsalGlow.scale.setScalar(dp);
            } else {
              x.tendrilL.visible = false;
              x.tendrilR.visible = false;
            }
          } else {
            x.abdomenMat.color.copy(emptyCol);
            x.abdomenMat.emissive.copy(emptyEm);
            x.abdomenMat.opacity = 0.22;
            x.abdomenMat.emissiveIntensity = 0.30;
            x.abdomenGlow.scale.setScalar(0.68);
            x.acidPool.visible = false;
            x.acidStream.visible = false;
            x.gillGlow.visible = false;
            x.plasmaColumn.visible = false;
            x.dorsalGlow.visible = false;
            x.tendrilL.visible = false;
            x.tendrilR.visible = false;
          }

  transforms.harvOffsetX = harvOffsetX;
  transforms.harvOffsetY = harvOffsetY;
  transforms.harvPitchZ = harvPitchZ;
  transforms.harvYawExtra = harvYawExtra;
}
