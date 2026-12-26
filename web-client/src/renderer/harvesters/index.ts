import * as THREE from 'three';
import { UnitKind } from '../../simBridge';
import type { RenderedResourceInfo, UnitVisual } from '../types';
import type { VfxTextureCache } from '../vfxTextures';
import {
  attachScavengerRigFx,
  updateScavengerRigFx,
  type HarvesterAttachContext,
  type HarvesterUpdateContext,
} from './scavengerRig';
import { attachFabricatorDroneFx, updateFabricatorDroneFx } from './fabricatorDrone';
import { attachSporeForagerFx, updateSporeForagerFx } from './sporeForager';

export type { HarvesterAttachContext, HarvesterUpdateContext };

export function attachHarvesterFx(
  kind: number,
  model: THREE.Object3D,
  modelRoot: THREE.Object3D,
  mkLocalBeam: (color: number, radius?: number, opacity?: number) => THREE.Mesh,
  harvestPrefabs: Map<string, THREE.Group>,
  textures: VfxTextureCache,
): UnitVisual['harvesterRig'] | undefined {
  const ctx: HarvesterAttachContext = { model, modelRoot, mkLocalBeam, harvestPrefabs, textures };
  if (kind === UnitKind.ScavengerRig) return attachScavengerRigFx(ctx);
  if (kind === UnitKind.FabricatorDrone) return attachFabricatorDroneFx(ctx);
  if (kind === UnitKind.SporeForager) return attachSporeForagerFx(ctx);
  return undefined;
}

export interface UpdateHarvesterFrameParams {
  vis: UnitVisual;
  id: number;
  kind: number;
  formMode: number;
  harvestNodeId: number;
  abilityCdRatio: number;
  harvestOwner: Map<number, number>;
  lastResources: Map<number, RenderedResourceInfo>;
  ix: number;
  iy: number;
  iz: number;
  iyaw: number;
  rampLift: number;
  hoverBob: number;
  dt: number;
  elapsedSec: number;
  transforms: HarvesterUpdateContext['transforms'];
}

export function updateHarvesterFx(params: UpdateHarvesterFrameParams): void {
  const {
    vis,
    id,
    kind,
    formMode,
    harvestNodeId,
    abilityCdRatio,
    harvestOwner,
    lastResources,
    ix,
    iy,
    iz,
    iyaw: facing,
    rampLift,
    hoverBob,
    dt,
    elapsedSec,
    transforms,
  } = params;
  if (!vis.harvesterRig) return;
  let { harvOffsetX, harvOffsetY, harvPitchZ, harvYawExtra, harvWorldX, harvWorldZ } = transforms;
        const claimedActive = formMode >= 11 && formMode <= 13;
        const exclusive =
          claimedActive &&
          harvestNodeId > 0 &&
          harvestOwner.get(harvestNodeId) === id &&
          lastResources.has(harvestNodeId);
        const isActive = exclusive;
        const resCode = isActive ? formMode - 10 : formMode >= 11 && formMode <= 13 ? 0 : formMode; // 1=Alloy, 2=Flux, 3=Resonance, 0=Idle
        if (abilityCdRatio > 0.005) {
          vis.harvestFill = THREE.MathUtils.clamp(abilityCdRatio, 0, 1);
        } else if (isActive) {
          const fillDur = kind === UnitKind.ScavengerRig ? 2.25 : 2.0;
          vis.harvestFill = Math.min(1, (vis.harvestFill ?? 0) + dt / fillDur);
        } else if (resCode >= 1 && resCode <= 3) {
          vis.harvestFill = 1.0;
        } else {
          vis.harvestFill = 0.0;
        }
        const fillRatio = vis.harvestFill;

        // Aim beams at the node the simulation says this harvester occupies.
        let foundNode: RenderedResourceInfo | undefined;
        if (isActive) {
          const assigned = lastResources.get(harvestNodeId);
          if (assigned && assigned.kind === resCode - 1) {
            foundNode = assigned;
          }
        }

        // Axiom and Xenovir harvest Flux from above the vent. The sim still parks
        // them on the solid rim, so the renderer slides the mesh onto the crater.
        const overFluxHarvester =
          kind === UnitKind.FabricatorDrone || kind === UnitKind.SporeForager;
        const wantOverFlux = overFluxHarvester && isActive && resCode === 2 && !!foundNode;
        if (foundNode && wantOverFlux) {
          vis.harvestAnchor = {
            x: foundNode.x,
            y: foundNode.y,
            z: foundNode.z,
            radius: foundNode.radius,
            amountRatio: foundNode.amountRatio,
          };
        }
        vis.harvestPose = THREE.MathUtils.damp(vis.harvestPose ?? 0, wantOverFlux ? 1 : 0, 11, dt);
        if (vis.harvestPose < 0.01 && !wantOverFlux) {
          vis.harvestPose = 0;
          vis.harvestAnchor = undefined;
        }
        const fluxAnchor = vis.harvestAnchor;
        const fluxPose = overFluxHarvester ? vis.harvestPose : 0;
        const craterScale = fluxAnchor ? 0.45 + 0.55 * fluxAnchor.amountRatio : 1;
        const craterH = fluxAnchor ? 1.03 * fluxAnchor.radius * craterScale : 0.9;
        if (fluxPose > 0 && fluxAnchor) {
          harvWorldX = (fluxAnchor.x - ix) * fluxPose;
          harvWorldZ = (fluxAnchor.y - iy) * fluxPose;
          if (kind === UnitKind.FabricatorDrone) {
            harvOffsetY = Math.max(1.25 * vis.bodyFit, craterH + 0.42) * fluxPose;
          } else {
            harvOffsetY = Math.max(0.58, craterH * 0.78) * fluxPose;
            harvPitchZ = (-0.22 + Math.sin(elapsedSec * 5 + id) * 0.05) * fluxPose;
          }
        }

        const visOriginX = ix + harvWorldX;
        const visOriginZ = iy + harvWorldZ;

        const worldToModelLocal = (
          wx: number,
          wy: number,
          wz: number,
          offX: number,
          offY: number,
          pitchZ: number,
          yawExtra: number,
        ): THREE.Vector3 => {
          const v = new THREE.Vector3(
            wx - visOriginX - offX,
            wy - iz - hoverBob - offY,
            wz - visOriginZ,
          );
          const invQ = new THREE.Quaternion()
            .setFromEuler(new THREE.Euler(0, -facing + yawExtra, pitchZ, 'XYZ'))
            .invert();
          return v.applyQuaternion(invQ);
        };

        // Body anchors were authored on the unscaled GLB. Map them onto the fitted mesh.
        const anchor = (x: number, y: number, z: number) =>
          new THREE.Vector3(
            vis.bodyOffset.x + x * vis.bodyFit,
            vis.bodyOffset.y + y * vis.bodyFit,
            vis.bodyOffset.z + z * vis.bodyFit,
          );
        const placeBeam = (mesh: THREE.Mesh, fromX: number, fromY: number, fromZ: number, toX: number, toY: number, toZ: number) => {
          const from = new THREE.Vector3(fromX, fromY, fromZ);
          const to = new THREE.Vector3(toX, toY, toZ);
          const dir = to.clone().sub(from);
          const len = dir.length();
          if (len < 0.05) {
            mesh.visible = false;
            return;
          }
          mesh.visible = true;
          mesh.position.copy(from).lerp(to, 0.5);
          mesh.scale.set(1, len, 1);
          mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
        };
        const placeModelSiphon = (
          mesh: THREE.Mesh,
          authoredHeight: number,
          topModelY: number,
          craterWorldY: number,
        ) => {
          const botRootY = craterWorldY - iz - rampLift - hoverBob - harvOffsetY;
          const botModelY = (botRootY - vis.bodyOffset.y) / Math.max(0.001, vis.bodyFit);
          const topY = topModelY;
          const len = Math.max(0.18, topY - botModelY);
          mesh.position.set(0, (topY + botModelY) * 0.5, 0);
          mesh.scale.set(1, len / authoredHeight, 1);
          mesh.quaternion.identity();
        };


  transforms.harvOffsetX = harvOffsetX;
  transforms.harvOffsetY = harvOffsetY;
  transforms.harvPitchZ = harvPitchZ;
  transforms.harvYawExtra = harvYawExtra;
  transforms.harvWorldX = harvWorldX;
  transforms.harvWorldZ = harvWorldZ;

  const ctx: HarvesterUpdateContext = {
    vis,
    id,
    isActive,
    resCode,
    fillRatio,
    foundNode,
    fluxAnchor,
    ix,
    iy,
    iz,
    rampLift,
    hoverBob,
    dt,
    elapsedSec,
    transforms,
    anchor,
    worldToModelLocal,
    placeBeam,
    placeModelSiphon,
  };

  if (vis.harvesterRig.vanguard) {
    updateScavengerRigFx(ctx);
  } else if (vis.harvesterRig.axiom) {
    updateFabricatorDroneFx(ctx);
  } else if (vis.harvesterRig.xenovir) {
    updateSporeForagerFx(ctx);
  }
}
