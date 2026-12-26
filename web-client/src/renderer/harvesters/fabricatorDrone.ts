import * as THREE from 'three';
import type { UnitVisual } from '../types';
import type { HarvesterAttachContext, HarvesterUpdateContext } from './scavengerRig';

export function attachFabricatorDroneFx(ctx: HarvesterAttachContext): UnitVisual['harvesterRig'] {
  const { model, modelRoot, mkLocalBeam, textures } = ctx;
  const harvestPrefabs = ctx.harvestPrefabs;
  let harvesterRig: UnitVisual['harvesterRig'];
  const ensurePlasmaSwirlTex = () => {
    if (!textures.plasmaSwirlTex) {
      textures.ensureResourceFxTextures();
    }
    return textures.plasmaSwirlTex!;
  };
      const aPrefab = harvestPrefabs.get('axiom_harvest');
      const aClone = aPrefab ? aPrefab.clone(true) : new THREE.Group();
      const ferriteHalo = aClone.getObjectByName('FerriteHalo') ?? new THREE.Group();
      const plasmaRings = aClone.getObjectByName('PlasmaRings') ?? new THREE.Group();
      const resonancePrism = aClone.getObjectByName('ResonanceCradle') ?? new THREE.Group();
      ferriteHalo.visible = false;
      plasmaRings.visible = false;
      resonancePrism.visible = false;
      model.add(aClone);

      const ferriteBeamLCore = mkLocalBeam(0xd8fcff, 0.005, 0.95);
      const ferriteBeamLGlow = mkLocalBeam(0x22e0ff, 0.013, 0.26);
      const ferriteBeamRCore = mkLocalBeam(0xd8fcff, 0.005, 0.95);
      const ferriteBeamRGlow = mkLocalBeam(0x22e0ff, 0.013, 0.26);

      const flareGeo = new THREE.SphereGeometry(0.032, 8, 6);
      const flareMat = new THREE.MeshBasicMaterial({
        color: 0x7af6ff,
        transparent: true,
        opacity: 0.92,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const ferriteFlareL = new THREE.Mesh(flareGeo, flareMat);
      const ferriteFlareR = new THREE.Mesh(flareGeo, flareMat);
      ferriteFlareL.visible = false;
      ferriteFlareR.visible = false;
      modelRoot.add(ferriteFlareL, ferriteFlareR);

      const ferriteStream = new THREE.Group();
      const streamGeo = new THREE.OctahedronGeometry(0.03, 0);
      const streamMat = new THREE.MeshStandardMaterial({
        color: 0xf0b242,
        emissive: 0xa86814,
        emissiveIntensity: 0.95,
        metalness: 0.88,
        roughness: 0.2,
      });
      for (let k = 0; k < 6; k++) {
        ferriteStream.add(new THREE.Mesh(streamGeo, streamMat));
      }
      ferriteStream.visible = false;
      modelRoot.add(ferriteStream);

      const plasmaVortex = new THREE.Mesh(
        new THREE.CylinderGeometry(0.16, 0.42, 1.25, 16, 1, true),
        new THREE.MeshBasicMaterial({
          map: ensurePlasmaSwirlTex(),
          color: 0x4ef0ff,
          transparent: true,
          opacity: 0.72,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      plasmaVortex.position.set(0, -0.52, 0);
      plasmaVortex.visible = false;
      model.add(plasmaVortex);

      // 10 wireframe lattice segments (6 arm-to-cradle + 4 cradle-to-crystal)
      const latticeSegCount = 10;
      const latticeGeo = new THREE.BufferGeometry();
      latticeGeo.setAttribute(
        'position',
        new THREE.BufferAttribute(new Float32Array(latticeSegCount * 2 * 3), 3),
      );
      latticeGeo.setAttribute(
        'color',
        new THREE.BufferAttribute(new Float32Array(latticeSegCount * 2 * 3), 3),
      );
      const resonanceLattice = new THREE.LineSegments(
        latticeGeo,
        new THREE.LineBasicMaterial({
          vertexColors: true,
          transparent: true,
          opacity: 0.78,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      resonanceLattice.visible = false;
      modelRoot.add(resonanceLattice);

      // Two dynamic 12-segment harmonic strands from dorsal crystal to spire
      const arcSegs = 12;
      const mkHarmonicArc = (color: number, opacity: number) => {
        const g = new THREE.BufferGeometry();
        g.setAttribute(
          'position',
          new THREE.BufferAttribute(new Float32Array((arcSegs + 1) * 3), 3),
        );
        const line = new THREE.Line(
          g,
          new THREE.LineBasicMaterial({
            color,
            transparent: true,
            opacity,
            blending: THREE.AdditiveBlending,
            depthWrite: false,
          }),
        );
        line.visible = false;
        modelRoot.add(line);
        return line;
      };
      const resonanceArcMagenta = mkHarmonicArc(0xf264ff, 0.95);
      const resonanceArcCyan = mkHarmonicArc(0x42ecff, 0.62);

      const resonanceSpireFlare = new THREE.Mesh(
        new THREE.SphereGeometry(0.038, 8, 6),
        new THREE.MeshBasicMaterial({
          color: 0xf062ff,
          transparent: true,
          opacity: 0.9,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      resonanceSpireFlare.visible = false;
      modelRoot.add(resonanceSpireFlare);

      harvesterRig = {
        axiom: {
          ferriteHalo,
          ferriteBeamLCore,
          ferriteBeamLGlow,
          ferriteBeamRCore,
          ferriteBeamRGlow,
          ferriteFlareL,
          ferriteFlareR,
          ferriteStream,
          plasmaRings,
          plasmaVortex,
          resonancePrism,
          resonanceLattice,
          resonanceArcMagenta,
          resonanceArcCyan,
          resonanceSpireFlare,
        },
      };

  return harvesterRig;
}

export function updateFabricatorDroneFx(ctx: HarvesterUpdateContext): void {
  const {
    vis,
    id,
    isActive,
    resCode,
    foundNode,
    fluxAnchor,
    ix,
    iy,
    iz,
    dt,
    elapsedSec,
    transforms,
    anchor,
    worldToModelLocal,
    placeBeam,
    placeModelSiphon,
  } = ctx;
  if (!vis.harvesterRig?.axiom) return;
  let { harvOffsetX, harvOffsetY, harvPitchZ, harvYawExtra } = transforms;
          const a = vis.harvesterRig.axiom;
          a.ferriteHalo.visible = resCode === 1;
          if (a.ferriteHalo.visible) a.ferriteHalo.rotation.y += dt * 2.1;

          if (isActive && resCode === 1) {
            harvOffsetY = 0.48 * vis.bodyFit;
            harvPitchZ = -0.18;
            harvYawExtra = Math.sin(elapsedSec * 1.6 + id) * 0.10;
            let oreTarget: THREE.Vector3;
            if (foundNode) {
              const dx = foundNode.x - ix;
              const dz = foundNode.y - iy;
              const dist = Math.hypot(dx, dz);
              const pullDist = 0.32 * foundNode.radius;
              const pull = dist > pullDist + 0.05 ? pullDist / dist : 0;
              oreTarget = worldToModelLocal(
                foundNode.x - dx * pull,
                foundNode.z + 0.45 * foundNode.radius,
                foundNode.y - dz * pull,
                harvOffsetX,
                harvOffsetY,
                harvPitchZ,
                harvYawExtra,
              );
            } else {
              oreTarget = new THREE.Vector3(1.1, 0.36, 0);
            }
            const sweep = Math.sin(elapsedSec * 3.2 + id) * 0.08;
            const hitL = new THREE.Vector3(oreTarget.x, oreTarget.y, oreTarget.z + sweep);
            const hitR = new THREE.Vector3(oreTarget.x, oreTarget.y, oreTarget.z - sweep * 0.8);
            const armL = anchor(0.69, 0.185, 0.45);
            const armR = anchor(0.69, 0.185, -0.45);
            const home = anchor(0.05, 0.12, 0);
            placeBeam(a.ferriteBeamLCore, armL.x, armL.y, armL.z, hitL.x, hitL.y, hitL.z);
            placeBeam(a.ferriteBeamLGlow, armL.x, armL.y, armL.z, hitL.x, hitL.y, hitL.z);
            placeBeam(a.ferriteBeamRCore, armR.x, armR.y, armR.z, hitR.x, hitR.y, hitR.z);
            placeBeam(a.ferriteBeamRGlow, armR.x, armR.y, armR.z, hitR.x, hitR.y, hitR.z);
            a.ferriteFlareL.visible = true;
            a.ferriteFlareR.visible = true;
            a.ferriteFlareL.position.copy(hitL);
            a.ferriteFlareR.position.copy(hitR);
            const flScale = 0.85 + Math.sin(elapsedSec * 24 + id) * 0.25;
            a.ferriteFlareL.scale.setScalar(flScale);
            a.ferriteFlareR.scale.setScalar(flScale);
            a.ferriteStream.visible = true;
            for (let k = 0; k < a.ferriteStream.children.length; k++) {
              const t = (elapsedSec * 1.2 + k / a.ferriteStream.children.length) % 1;
              const child = a.ferriteStream.children[k];
              child.position.set(
                THREE.MathUtils.lerp(oreTarget.x, home.x, t),
                THREE.MathUtils.lerp(oreTarget.y - 0.04, home.y, t) + Math.sin(t * Math.PI) * 0.16,
                THREE.MathUtils.lerp(oreTarget.z, home.z, t) + Math.sin(t * 8 + k) * 0.07,
              );
              child.rotation.y += dt * 3;
            }
          } else {
            a.ferriteBeamLCore.visible = false;
            a.ferriteBeamLGlow.visible = false;
            a.ferriteBeamRCore.visible = false;
            a.ferriteBeamRGlow.visible = false;
            a.ferriteFlareL.visible = false;
            a.ferriteFlareR.visible = false;
            a.ferriteStream.visible = false;
          }

          a.plasmaRings.visible = isActive && resCode === 2;
          a.plasmaVortex.visible = isActive && resCode === 2;
          if (isActive && resCode === 2) {
            const craterH = (foundNode?.radius ?? fluxAnchor?.radius ?? 1.0) * 1.15;
            const craterY = (foundNode?.z ?? fluxAnchor?.z ?? iz) + craterH * 0.28;
            placeModelSiphon(a.plasmaVortex, 1.25, 0.10, craterY);
            a.plasmaVortex.rotation.y += dt * 5.5;
            for (let k = 0; k < a.plasmaRings.children.length; k++) {
              const rp = 1.0 + Math.sin(elapsedSec * 6.5 - k * 1.4 + id) * 0.16;
              a.plasmaRings.children[k].scale.set(rp, rp, 1);
            }
          } else {
            a.plasmaVortex.position.set(0, -0.52, 0);
            a.plasmaVortex.scale.set(1, 1, 1);
            a.plasmaVortex.quaternion.identity();
          }

          a.resonancePrism.visible = resCode === 3;
          if (resCode === 3 && !isActive) {
            a.resonancePrism.rotation.y += dt * 1.8;
            a.resonancePrism.position.set(0.80, 0.42, 0);
          }
          if (isActive && resCode === 3) {
            harvOffsetY = 0.60 * vis.bodyFit;
            a.resonancePrism.rotation.y += dt * 1.8;
            const cx = 0.92;
            const cy = 0.36 + Math.sin(elapsedSec * 4.5 + id) * 0.04;
            a.resonancePrism.position.set(cx, cy, 0);

            const armL = anchor(0.69, 0.185, 0.45);
            const armR = anchor(0.69, 0.185, -0.45);
            const crTop = anchor(cx, cy + 0.24, 0);
            const crBot = anchor(cx, cy - 0.24, 0);
            const crL = anchor(cx, cy, 0.18);
            const crR = anchor(cx, cy, -0.18);
            const crown = anchor(0, 0.80, 0);

            const spireTarget = foundNode
              ? worldToModelLocal(
                  foundNode.x,
                  foundNode.z + 1.20 * foundNode.radius,
                  foundNode.y,
                  harvOffsetX,
                  harvOffsetY,
                  harvPitchZ,
                  harvYawExtra,
                )
              : new THREE.Vector3(1.25, 0.88, 0);
            const cryBase = foundNode
              ? worldToModelLocal(
                  foundNode.x,
                  foundNode.z + 0.50 * foundNode.radius,
                  foundNode.y,
                  harvOffsetX,
                  harvOffsetY,
                  harvPitchZ,
                  harvYawExtra,
                )
              : new THREE.Vector3(1.15, 0.28, 0);
            const cryMid = foundNode
              ? worldToModelLocal(
                  foundNode.x,
                  foundNode.z + 0.85 * foundNode.radius,
                  foundNode.y,
                  harvOffsetX,
                  harvOffsetY,
                  harvPitchZ,
                  harvYawExtra,
                )
              : new THREE.Vector3(1.15, 0.54, 0);

            // Update wireframe containment lattice (arm tips -> cradle -> crystal)
            const latPos = a.resonanceLattice.geometry.getAttribute('position') as THREE.BufferAttribute;
            const latCol = a.resonanceLattice.geometry.getAttribute('color') as THREE.BufferAttribute;
            const cCyan = [0.26, 0.93, 1.0];
            const cGold = [1.0, 0.85, 0.44];
            let si = 0;
            const writeSeg = (
              p0: THREE.Vector3, c0: number[],
              x1: number, y1: number, z1: number, c1: number[],
            ) => {
              latPos.setXYZ(si, p0.x, p0.y, p0.z);
              latCol.setXYZ(si, c0[0], c0[1], c0[2]);
              si++;
              latPos.setXYZ(si, x1, y1, z1);
              latCol.setXYZ(si, c1[0], c1[1], c1[2]);
              si++;
            };
            // Left arm -> cradle
            writeSeg(armL, cCyan, crTop.x, crTop.y, crTop.z, cGold);
            writeSeg(armL, cCyan, crBot.x, crBot.y, crBot.z, cGold);
            writeSeg(armL, cCyan, crL.x, crL.y, crL.z, cGold);
            // Right arm -> cradle
            writeSeg(armR, cCyan, crTop.x, crTop.y, crTop.z, cGold);
            writeSeg(armR, cCyan, crBot.x, crBot.y, crBot.z, cGold);
            writeSeg(armR, cCyan, crR.x, crR.y, crR.z, cGold);
            // Cradle -> crystal base/lower spire
            writeSeg(crTop, cGold, cryMid.x, cryMid.y, cryMid.z, cCyan);
            writeSeg(crBot, cGold, cryBase.x, cryBase.y, cryBase.z, cCyan);
            writeSeg(crL, cGold, cryBase.x, cryBase.y, cryBase.z + 0.06, cCyan);
            writeSeg(crR, cGold, cryBase.x, cryBase.y, cryBase.z - 0.06, cCyan);
            latPos.needsUpdate = true;
            latCol.needsUpdate = true;
            a.resonanceLattice.visible = true;

            // Update twin crackling harmonic resonance arcs (dorsal crystal -> floating spire)
            const arcDir = spireTarget.clone().sub(crown);
            const upRef = Math.abs(arcDir.clone().normalize().y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0);
            const perpA = arcDir.clone().cross(upRef).normalize();
            const perpB = arcDir.clone().cross(perpA).normalize();
            const updateArc = (line: THREE.Line, amp: number, freq: number, phaseShift: number) => {
              const attr = line.geometry.getAttribute('position') as THREE.BufferAttribute;
              const segs = attr.count - 1;
              for (let k = 0; k <= segs; k++) {
                const t = k / segs;
                const env = Math.sin(t * Math.PI);
                const waveA = Math.sin(t * freq + elapsedSec * 14 + phaseShift + id) * amp * env;
                const waveB = Math.cos(t * (freq * 1.4) - elapsedSec * 18 + phaseShift * 1.7) * (amp * 0.65) * env;
                const px = THREE.MathUtils.lerp(crown.x, spireTarget.x, t) + perpA.x * waveA + perpB.x * waveB;
                const py = THREE.MathUtils.lerp(crown.y, spireTarget.y, t) + perpA.y * waveA + perpB.y * waveB;
                const pz = THREE.MathUtils.lerp(crown.z, spireTarget.z, t) + perpA.z * waveA + perpB.z * waveB;
                attr.setXYZ(k, px, py, pz);
              }
              attr.needsUpdate = true;
              line.visible = true;
            };
            updateArc(a.resonanceArcMagenta, 0.048, 11.0, 0);
            updateArc(a.resonanceArcCyan, 0.064, 15.0, 2.2);

            a.resonanceSpireFlare.position.copy(spireTarget);
            a.resonanceSpireFlare.scale.setScalar(0.85 + Math.sin(elapsedSec * 20 + id) * 0.28);
            a.resonanceSpireFlare.visible = true;
          } else {
            a.resonanceLattice.visible = false;
            a.resonanceArcMagenta.visible = false;
            a.resonanceArcCyan.visible = false;
            a.resonanceSpireFlare.visible = false;
          }

  transforms.harvOffsetX = harvOffsetX;
  transforms.harvOffsetY = harvOffsetY;
  transforms.harvPitchZ = harvPitchZ;
  transforms.harvYawExtra = harvYawExtra;
}
