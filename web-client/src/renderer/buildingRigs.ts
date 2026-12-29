import * as THREE from 'three';
import { BuildingKind, Faction, UNIT_STRIDE, UnitKind } from '../simBridge';
import {
  BUILDING_TRAIN_BAYS,
  _forgeAxisZ,
  _forgeCurNormal,
  _forgeOpenNormal,
  _forgeQActive,
  _forgeQAlign,
  _forgeQFinal,
  _forgeQIdentity,
  _forgeQOpen,
  _forgeQOrbit,
  _forgeQSpin,
  _forgeQWarden,
  _forgeQWardenSpin,
  _forgeQWardenTilt,
  _forgeQWardenYaw,
  _forgeTargetDir,
  _forgeUp,
} from './config';
import type {
  BuildingVisual,
  RenderedBuildingInfo,
  VanguardGantryBuildingRig,
} from './types';

export function isHeroBuildingKind(kind: number): boolean {
    return (
      kind === BuildingKind.CommandHQ ||
      kind === BuildingKind.DropArmory ||
      kind === BuildingKind.StriderGantry ||
      kind === BuildingKind.ChassisCompiler ||
      kind === BuildingKind.SingularityForge ||
      kind === BuildingKind.GestationPolyp ||
      kind === BuildingKind.ChrysalisPit
    );
  }

  export function createHeroBounceLight(faction: number, kind: number, radius: number): THREE.PointLight | null {
    if (!isHeroBuildingKind(kind)) return null;

    let color = 0x38e8ff;
    if (faction === Faction.Vanguard) {
      color = 0xffaa44;
    } else if (faction === Faction.Xenovir) {
      color = kind === BuildingKind.CommandHQ ? 0x66d8ff : 0xe855ff;
    }

    const isHq = kind === BuildingKind.CommandHQ;
    const isT3 =
      kind === BuildingKind.StriderGantry ||
      kind === BuildingKind.SingularityForge ||
      kind === BuildingKind.ChrysalisPit;
    const isAxiomHq = faction === Faction.Axiom && kind === BuildingKind.CommandHQ;
    const isPit = kind === BuildingKind.ChrysalisPit;
    const height = radius * (isAxiomHq ? 0.93 : isHq ? 0.92 : isPit ? 0.22 : isT3 ? 0.78 : 0.64);
    // Viewer crystal bounce is 0.78 / 1.05 / decay 2.3 at GLB scale 1; HQ radius scales those units.
    const intensity = isAxiomHq ? 0.78 * radius * radius : isHq ? 3.6 : isPit ? 1.55 : isT3 ? 2.9 : 2.5;
    if (isAxiomHq) color = 0x24dcff;
    if (isPit) color = 0xc45cff;
    const distance = isAxiomHq
      ? Math.max(2.4, 1.05 * radius)
      : isPit
        ? Math.max(1.8, radius * 0.92)
        : Math.max(6.5, radius * 2.55);
    const decay = isAxiomHq ? 2.3 : 2;
    const light = new THREE.PointLight(color, intensity, distance, decay);
    light.position.set(0, height, 0);
    light.castShadow = false;
    light.name = 'heroBounceLight';
    return light;
  }


export const GANTRY_BRIDGE_UNDERSIDE_LOCAL = 1.062;
export const GANTRY_BAY_FLOOR_LOCAL = 0.138;
export const GANTRY_CLEARANCE_MARGIN_LOCAL = 0.12;
export const GANTRY_MAX_LIFT_LOCAL = 0.62;
const GANTRY_LIFT_SPEED = 0.72;

export function computeGantryTargetLiftLocal(unitModelHeight: number, bldgRadius: number): number {
  const unitHeightLocal = unitModelHeight / Math.max(0.01, bldgRadius);
  const needed = GANTRY_BAY_FLOOR_LOCAL + unitHeightLocal + GANTRY_CLEARANCE_MARGIN_LOCAL - GANTRY_BRIDGE_UNDERSIDE_LOCAL;
  return Math.min(GANTRY_MAX_LIFT_LOCAL, Math.max(0, needed));
}

export interface VanguardGantryRigState {
  platformReady: boolean;
  effectiveProgress: number;
}

export function updateVanguardGantryRig(
  rig: VanguardGantryBuildingRig,
  active: boolean,
  unitKind: number,
  targetLiftLocal: number,
  progress: number,
  elapsedSec: number,
  dt: number,
): VanguardGantryRigState {
  const desiredLift = active ? targetLiftLocal : 0.0;
  const diff = desiredLift - rig.liftY;
  const step = dt > 0 ? dt * GANTRY_LIFT_SPEED : Math.abs(diff);
  if (Math.abs(diff) <= step) {
    rig.liftY = desiredLift;
  } else {
    rig.liftY += Math.sign(diff) * step;
  }

  // Raise overhead bridge only as high as needed to clear the unit being constructed
  rig.bridgeLift.position.y = rig.bridgeBaseY + rig.liftY;

  // Keep the bay empty: hide the idle railgun, hoist cables, and calibration rings
  // whether the gantry is waiting, constructing, or returning from a finished/cancelled queue.
  for (const obj of rig.idlePayload) {
    obj.visible = false;
  }

  // Reset construction gate when training stops, switches unit kind, or begins a new unit
  if (!active || unitKind !== rig.readyUnitKind || progress < rig.lastTrainProgress - 0.05) {
    rig.readyUnitKind = active ? unitKind : -1;
    rig.constructionStartProgress = -1;
  }
  rig.lastTrainProgress = active ? progress : 0;

  const platformReady = active && rig.liftY >= targetLiftLocal - 0.02;
  if (platformReady && rig.constructionStartProgress < 0) {
    rig.constructionStartProgress = progress;
  }

  const effectiveProgress = !platformReady
    ? 0
    : THREE.MathUtils.clamp(
        (progress - rig.constructionStartProgress) / Math.max(0.05, 1.0 - rig.constructionStartProgress),
        0,
        1,
      );

  const workTarget = platformReady ? 1.0 : 0.0;
  const workRamp = dt > 0 ? Math.min(1.0, dt * 3.8) : 1.0;
  rig.workBlend += (workTarget - rig.workBlend) * workRamp;
  if (Math.abs(workTarget - rig.workBlend) < 0.002) rig.workBlend = workTarget;

  // Articulate the 4 concept-art side-mounted robotic welding arms from their idle pose
  const weldingActive = platformReady && effectiveProgress > 0.04 && effectiveProgress < 0.93;
  const retractOut = effectiveProgress >= 0.91 ? Math.min(1.0, (effectiveProgress - 0.91) / 0.06) : 0.0;
  const armBlend = rig.workBlend * (1.0 - retractOut);

  for (const arm of rig.arms) {
    const pitchSign = -arm.side; // +1 for left (-1), -1 for right (+1): rotates arm upward around Z
    const phase = elapsedSec * 2.1 + arm.index * 1.55;
    const sweepYaw = Math.sin(phase) * 0.26;
    const sweepPitch = Math.cos(phase * 1.35) * 0.08;
    // Track rising construction seam from lower chassis (-0.28 rad) up to upper hull (+0.48 rad)
    const seamPitch = (-0.28 + effectiveProgress * 0.76 + sweepPitch) * pitchSign;
    // Pull arms slightly outward around the strider hull so torch tips ride the outer weld seam cleanly
    const elbowFlex = (0.22 + 0.18 * Math.sin(phase * 0.9) - effectiveProgress * 0.12) * pitchSign;

    arm.shoulder.rotation.set(0, sweepYaw * armBlend, seamPitch * armBlend);
    arm.elbow.rotation.set(0, -sweepYaw * 0.45 * armBlend, elbowFlex * armBlend);

    const flicker = 0.78 + 0.22 * Math.sin(elapsedSec * 33.0 + arm.index * 4.7);
    arm.flash.visible = weldingActive;
    arm.flash.scale.setScalar(0.22 * flicker);
  }

  return { platformReady, effectiveProgress };
}


export function updateSingularityForgeRigs(
  buildingVisuals: Map<number, BuildingVisual>,
  lastBuildings: Map<number, RenderedBuildingInfo>,
  unitData: Float32Array,
  unitCount: number,
  dt: number,
): void {
    for (const b of lastBuildings.values()) {
      if (b.kind !== BuildingKind.SingularityForge) continue;
      const vis = buildingVisuals.get(b.id);
      const rig = vis?.forgeRig;
      if (!rig) continue;

      if (vis?.trainPreview && vis.trainPreview.kind === UnitKind.PrismObelisk) {
        rig.obeliskHeightLocal = vis.trainPreview.modelHeight / Math.max(0.01, b.radius);
      }

      const constructing = b.constructProgress < 0.999;
      const training = !constructing && b.queueLen > 0;

      if (rig.holdTimer > 0) {
        rig.holdTimer = Math.max(0, rig.holdTimer - dt);
      }

      let bestDistSq = Infinity;
      let exitUx = 0;
      let exitUy = 0;
      let hasExitUnit = false;
      let hasExitObelisk = false;
      let hasExitWarden = false;
      for (let i = 0; i < unitCount; i++) {
        const off = i * UNIT_STRIDE;
        const team = Math.round(unitData[off + 1]);
        if (team !== b.team) continue;
        const ukind = Math.round(unitData[off + 2]);
        if (ukind !== UnitKind.NaniteWeaver && ukind !== UnitKind.PrismObelisk && ukind !== UnitKind.SanctumWarden) continue;
        const ux = unitData[off + 3];
        const uy = unitData[off + 4];
        const urad = unitData[off + 12];
        const dx = ux - b.x;
        const dy = uy - b.y;
        const maxR = Math.max(0.1, b.radius + urad - 0.12);
        const d2 = dx * dx + dy * dy;
        if (d2 > maxR * maxR) continue;
        if (ukind === UnitKind.PrismObelisk) {
          hasExitObelisk = true;
        }
        if (ukind === UnitKind.SanctumWarden) {
          hasExitWarden = true;
        }
        if (d2 < bestDistSq) {
          bestDistSq = d2;
          exitUx = dx;
          exitUy = dy;
          hasExitUnit = true;
        }
      }

      if (hasExitUnit) {
        if (Math.hypot(exitUx, exitUy) > 0.08) {
          const sign = b.team === 0 ? 1 : -1;
          _forgeTargetDir.set(exitUx * sign, 0, exitUy * sign).normalize();
          rig.exitDirLocal.lerp(_forgeTargetDir, Math.min(1, dt * 8.0)).normalize();
        }
      } else if (rig.openBlend > 0.95) {
        _forgeTargetDir.set(1, 0, 0);
        rig.exitDirLocal.lerp(_forgeTargetDir, Math.min(1, dt * 2.5)).normalize();
      }

      const trainingObelisk = training && b.activeTrainKind === UnitKind.PrismObelisk;
      const trainingWarden = training && b.activeTrainKind === UnitKind.SanctumWarden;
      const forging = trainingObelisk
        ? rig.holdTimer <= 0 && !hasExitUnit
        : trainingWarden
          ? b.trainProgress < 0.86 && rig.holdTimer <= 0 && !hasExitUnit
          : training && b.trainProgress < 0.82 && rig.holdTimer <= 0 && !hasExitUnit;
      const forgingObelisk = forging && trainingObelisk;
      const forgingWarden = forging && trainingWarden;
      if (hasExitObelisk) {
        rig.obeliskExitHold = Math.max(rig.obeliskExitHold, 0.15);
      }
      if (rig.obeliskExitHold > 0 && !hasExitObelisk) {
        rig.obeliskExitHold = Math.max(0, rig.obeliskExitHold - dt);
      }
      if (hasExitWarden) {
        rig.wardenExitHold = Math.max(rig.wardenExitHold, 0.15);
      }
      if (rig.wardenExitHold > 0 && !hasExitWarden) {
        rig.wardenExitHold = Math.max(0, rig.wardenExitHold - dt);
      }
      const raisingForObelisk = hasExitObelisk || (rig.obeliskExitHold > 0 && !forging);
      const wantObeliskFlat = forgingObelisk || raisingForObelisk;
      const raisingForWarden =
        (trainingWarden && b.trainProgress >= 0.86) ||
        hasExitWarden ||
        (rig.wardenExitHold > 0 && !forging) ||
        (rig.holdTimer > 0 && rig.wardenBlend > 0.1 && !trainingObelisk && !forging);
      const wantWardenTriad = forgingWarden || raisingForWarden;
      const wantOpen =
        (training && !trainingObelisk && !trainingWarden && b.trainProgress >= 0.82) ||
        (hasExitUnit && !hasExitObelisk && !hasExitWarden) ||
        (rig.holdTimer > 0 && !raisingForObelisk && !raisingForWarden && rig.wardenBlend < 0.05);

      const openRate = 2.4;
      const closeRate = 1.6;
      if (wantOpen) {
        rig.openBlend = Math.min(1, rig.openBlend + dt * openRate);
      } else {
        rig.openBlend = Math.max(0, rig.openBlend - dt * closeRate);
      }

      if (forging) {
        rig.lightningBlend = Math.min(1, rig.lightningBlend + dt * 2.4);
      } else {
        rig.lightningBlend = Math.max(0, rig.lightningBlend - dt * 2.8);
      }

      const obeliskRate = 2.8;
      if (wantObeliskFlat) {
        rig.obeliskBlend = Math.min(1, rig.obeliskBlend + dt * obeliskRate);
      } else {
        rig.obeliskBlend = Math.max(0, rig.obeliskBlend - dt * obeliskRate);
      }

      if (raisingForObelisk) {
        rig.obeliskRaiseBlend = Math.min(1, rig.obeliskRaiseBlend + dt * 3.0);
      } else if (forgingObelisk) {
        rig.obeliskRaiseBlend = Math.max(0, rig.obeliskRaiseBlend - dt * 3.0);
      } else if (rig.obeliskBlend <= 0.001) {
        rig.obeliskRaiseBlend = 0;
      }

      const wardenRate = 2.8;
      if (wantWardenTriad) {
        rig.wardenBlend = Math.min(1, rig.wardenBlend + dt * wardenRate);
      } else {
        rig.wardenBlend = Math.max(0, rig.wardenBlend - dt * wardenRate);
      }

      if (raisingForWarden) {
        rig.wardenRaiseBlend = Math.min(1, rig.wardenRaiseBlend + dt * 3.0);
      } else if (forgingWarden) {
        rig.wardenRaiseBlend = Math.max(0, rig.wardenRaiseBlend - dt * 3.0);
      } else if (rig.wardenBlend <= 0.001) {
        rig.wardenRaiseBlend = 0;
      }

      const t = rig.openBlend * rig.openBlend * (3 - 2 * rig.openBlend);
      const active = 1 - t;
      const obT = rig.obeliskBlend * rig.obeliskBlend * (3 - 2 * rig.obeliskBlend);
      const raiseT = rig.obeliskRaiseBlend * rig.obeliskRaiseBlend * (3 - 2 * rig.obeliskRaiseBlend);
      const wardenT = rig.wardenBlend * rig.wardenBlend * (3 - 2 * rig.wardenBlend);
      const wRaiseT = rig.wardenRaiseBlend * rig.wardenRaiseBlend * (3 - 2 * rig.wardenRaiseBlend);
      const gyroActive = active * (1 - obT) * (1 - wardenT) * (forging ? 1.0 : 0.62);

      if (wardenT > 0.001) {
        rig.wardenOrbitYaw += dt * (0.55 * (1 - wRaiseT * 0.45)) * wardenT;
        rig.wardenPulsePhase += dt * 2.8 * wardenT;
      }

      const MIN_RING_GAP = 0.13;
      const bay = BUILDING_TRAIN_BAYS.axiom_forge;
      const platformY = bay.offset[1];
      const minY = platformY + 0.07;
      const maxY = platformY + rig.obeliskHeightLocal;
      const ringCount = rig.rings.length;
      const effectiveMaxY = Math.max(minY + MIN_RING_GAP * Math.max(0, ringCount - 1) + 0.05, maxY);
      const liveObeliskBaseLocal = (0.45 + bay.offset[1] + 0.04) / Math.max(0.01, b.radius);
      const liveObeliskTopLocal = liveObeliskBaseLocal + rig.obeliskHeightLocal / Math.max(0.1, bay.scaleMul);
      const clearBottomY = Math.max(maxY, liveObeliskTopLocal) + 0.20;

      if (rig.obeliskBlend <= 0) {
        rig.obeliskSimInit = false;
      } else if (obT > 0.001) {
        if (!rig.obeliskSimInit) {
          const span = effectiveMaxY - minY;
          for (let i = 0; i < ringCount; i++) {
            const frac = ringCount > 1 ? (i + 0.5) / ringCount : 0.5;
            const lo = minY + i * MIN_RING_GAP;
            const hi = effectiveMaxY - (ringCount - 1 - i) * MIN_RING_GAP;
            rig.rings[i].obeliskY = THREE.MathUtils.clamp(minY + frac * span, lo, hi);
            rig.rings[i].obeliskVelY = rig.rings[i].obeliskInitVelY;
          }
          rig.obeliskSimInit = true;
        }
        if (raiseT < 0.99) {
          const simDt = Math.min(dt, 0.05) * (1 - raiseT);
          for (const ring of rig.rings) {
            ring.obeliskY += ring.obeliskVelY * simDt;
          }
          for (let pass = 0; pass < 2; pass++) {
            for (let i = 0; i < ringCount - 1; i++) {
              const lower = rig.rings[i];
              const upper = rig.rings[i + 1];
              const overlap = lower.obeliskY + MIN_RING_GAP - upper.obeliskY;
              if (overlap > 0) {
                lower.obeliskY -= overlap * 0.5;
                upper.obeliskY += overlap * 0.5;
                lower.obeliskVelY = -Math.abs(lower.obeliskVelY);
                upper.obeliskVelY = Math.abs(upper.obeliskVelY);
              }
            }
            for (let i = 0; i < ringCount; i++) {
              const ring = rig.rings[i];
              const lo = minY + i * MIN_RING_GAP;
              const hi = effectiveMaxY - (ringCount - 1 - i) * MIN_RING_GAP;
              if (ring.obeliskY < lo) {
                ring.obeliskY = lo;
                ring.obeliskVelY = Math.abs(ring.obeliskVelY);
              } else if (ring.obeliskY > hi) {
                ring.obeliskY = hi;
                ring.obeliskVelY = -Math.abs(ring.obeliskVelY);
              }
            }
          }
        }
      }

      for (let i = 0; i < rig.rings.length; i++) {
        const ring = rig.rings[i];
        ring.orbitAngle += dt * ring.orbitSpeed * gyroActive;
        ring.spinAngle += dt * ring.spinSpeed * gyroActive;
        _forgeQOrbit.setFromAxisAngle(_forgeUp, ring.orbitAngle);
        _forgeQSpin.setFromAxisAngle(ring.restNormal, ring.spinAngle);
        _forgeQActive.copy(_forgeQOrbit).multiply(_forgeQSpin);
        _forgeCurNormal.copy(ring.restNormal).applyQuaternion(_forgeQOrbit);
        const s = Math.sin(ring.openTiltRad);
        const c = Math.cos(ring.openTiltRad);
        _forgeOpenNormal.set(-rig.exitDirLocal.x * s, c, -rig.exitDirLocal.z * s).normalize();
        _forgeQOpen.setFromUnitVectors(_forgeCurNormal, _forgeOpenNormal);
        _forgeQAlign.copy(_forgeQIdentity).slerp(_forgeQOpen, t);
        _forgeQFinal.copy(_forgeQAlign).multiply(_forgeQActive);
        if (obT > 0) {
          const raisedY = clearBottomY + ring.raiseStackOffsetY;
          const targetY = THREE.MathUtils.lerp(ring.obeliskY, raisedY, raiseT);
          _forgeQFinal.slerp(ring.flatQuat, obT);
          ring.pivot.position.y = THREE.MathUtils.lerp(ring.baseY, targetY, obT);
        } else {
          ring.pivot.position.y = ring.baseY;
        }
        if (wardenT > 0) {
          ring.wardenSpinAngle += dt * ring.spinSpeed * 1.65 * wardenT * (1 - wRaiseT * 0.4);
          const azimuth = rig.wardenOrbitYaw + (i * 2 * Math.PI) / 3;
          const orbitR = THREE.MathUtils.lerp(0.62 + Math.sin(rig.wardenPulsePhase) * 0.035, 0.92, wRaiseT);
          const targetX = Math.cos(azimuth) * orbitR;
          const targetZ = -Math.sin(azimuth) * orbitR;
          const triadY = ring.baseY - 0.20;
          const raisedY = ring.baseY + 0.34;
          const targetWardenY = THREE.MathUtils.lerp(triadY, raisedY, wRaiseT);
          ring.pivot.position.x = THREE.MathUtils.lerp(0, targetX, wardenT);
          ring.pivot.position.z = THREE.MathUtils.lerp(0, targetZ, wardenT);
          ring.pivot.position.y = THREE.MathUtils.lerp(ring.pivot.position.y, targetWardenY, wardenT);
          const tiltAngle = THREE.MathUtils.lerp(-0.96, 0.35, wRaiseT);
          _forgeQWardenSpin.setFromAxisAngle(_forgeUp, ring.wardenSpinAngle);
          _forgeQWardenTilt.setFromAxisAngle(_forgeAxisZ, tiltAngle);
          _forgeQWardenYaw.setFromAxisAngle(_forgeUp, azimuth);
          _forgeQWarden.copy(_forgeQWardenYaw).multiply(_forgeQWardenTilt).multiply(_forgeQWardenSpin).multiply(ring.flatQuat);
          _forgeQFinal.slerp(_forgeQWarden, wardenT);
          const targetScale = THREE.MathUtils.lerp(1.0, THREE.MathUtils.lerp(0.78, 0.82, wRaiseT), wardenT);
          ring.pivot.scale.setScalar(targetScale);
        } else {
          ring.pivot.position.x = 0;
          ring.pivot.position.z = 0;
          ring.pivot.scale.setScalar(1);
        }
        ring.pivot.quaternion.copy(_forgeQFinal);
      }

      if (rig.lightning) {
        const lt = rig.lightningBlend * rig.lightningBlend * (3 - 2 * rig.lightningBlend);
        rig.lightning.visible = lt > 0.02;
        for (const entry of rig.lightningMaterials) {
          entry.mat.opacity = entry.baseOpacity * lt;
          entry.mat.emissiveIntensity = entry.baseEmissiveIntensity * lt;
        }
      }
    }
  }


