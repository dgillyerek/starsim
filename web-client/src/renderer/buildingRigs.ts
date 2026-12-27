import * as THREE from 'three';
import { BuildingKind, Faction, UNIT_STRIDE, UnitKind } from '../simBridge';
import {
  _forgeCurNormal,
  _forgeOpenNormal,
  _forgeQActive,
  _forgeQAlign,
  _forgeQFinal,
  _forgeQIdentity,
  _forgeQOpen,
  _forgeQOrbit,
  _forgeQSpin,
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

  // Clear idle suspended railgun payload & calibration rings while bay is active or raised
  const showIdle = !active && rig.liftY < 0.04;
  for (const obj of rig.idlePayload) {
    obj.visible = showIdle;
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
      const rig = buildingVisuals.get(b.id)?.forgeRig;
      if (!rig) continue;

      const constructing = b.constructProgress < 0.999;
      const training = !constructing && b.queueLen > 0;

      if (rig.holdTimer > 0) {
        rig.holdTimer = Math.max(0, rig.holdTimer - dt);
      }

      let bestDistSq = Infinity;
      let exitUx = 0;
      let exitUy = 0;
      let hasExitUnit = false;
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

      const forging = training && b.trainProgress < 0.82 && rig.holdTimer <= 0 && !hasExitUnit;
      const forgingObelisk = forging && b.activeTrainKind === UnitKind.PrismObelisk;
      const wantOpen = !forging;

      const openRate = 2.4;
      const closeRate = 1.6;
      if (wantOpen) {
        rig.openBlend = Math.min(1, rig.openBlend + dt * openRate);
      } else {
        rig.openBlend = Math.max(0, rig.openBlend - dt * closeRate);
      }

      const obeliskRate = 2.8;
      if (forgingObelisk) {
        rig.obeliskBlend = Math.min(1, rig.obeliskBlend + dt * obeliskRate);
      } else {
        rig.obeliskBlend = Math.max(0, rig.obeliskBlend - dt * obeliskRate);
      }

      const t = rig.openBlend * rig.openBlend * (3 - 2 * rig.openBlend);
      const active = 1 - t;
      const obT = rig.obeliskBlend * rig.obeliskBlend * (3 - 2 * rig.obeliskBlend);
      const gyroActive = active * (1 - obT);

      if (obT > 0.001) {
        rig.obeliskPhase += dt * 2.2;
      } else if (rig.obeliskBlend <= 0) {
        rig.obeliskPhase = 0;
      }
      const stackCenterY = 1.0 + Math.sin(rig.obeliskPhase) * 0.36;

      for (const ring of rig.rings) {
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
          _forgeQFinal.slerp(ring.flatQuat, obT);
          ring.pivot.position.y = THREE.MathUtils.lerp(ring.baseY, stackCenterY + ring.stackOffsetY, obT);
        } else {
          ring.pivot.position.y = ring.baseY;
        }
        ring.pivot.quaternion.copy(_forgeQFinal);
      }

      if (rig.lightning) {
        rig.lightning.visible = t < 0.96;
        const fade = Math.max(0, 1 - t * 1.15);
        for (const entry of rig.lightningMaterials) {
          entry.mat.opacity = entry.baseOpacity * fade;
          entry.mat.emissiveIntensity = entry.baseEmissiveIntensity * fade;
        }
      }
    }
  }


