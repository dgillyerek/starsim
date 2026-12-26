import * as THREE from 'three';
import { BuildingKind, Faction, UNIT_STRIDE, UnitKind } from '../simBridge';
import {
  _forgeCurNormal,
  _forgeOpenNormal,
  _forgeQActive,
  _forgeQAlign,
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


export function updateVanguardGantryRig(
    rig: VanguardGantryBuildingRig,
    active: boolean,
    progress: number,
    elapsedSec: number,
    dt: number,
  ): void {
    const targetLift = active ? 1.0 : 0.0;
    const ramp = dt > 0 ? Math.min(1.0, dt * 2.6) : 1.0;
    rig.liftT += (targetLift - rig.liftT) * ramp;
    if (Math.abs(targetLift - rig.liftT) < 0.002) rig.liftT = targetLift;

    const e = rig.liftT * rig.liftT * (3.0 - 2.0 * rig.liftT);
    // Raise overhead bridge + telescoping hydraulic/steel struts cleanly above Valkyrie, Vulcan, and Argus
    rig.bridgeLift.position.y = rig.bridgeBaseY + e * 0.62;

    // Clear idle suspended railgun payload & calibration rings while bay is occupied by unit construction
    const showIdle = rig.liftT < 0.14;
    for (const obj of rig.idlePayload) {
      obj.visible = showIdle;
    }

    // Articulate the 4 concept-art side-mounted robotic welding arms from their idle pose
    const p = Math.max(0.0, Math.min(1.0, progress));
    const weldingActive = active && rig.liftT > 0.35 && p > 0.04 && p < 0.93;
    const retractOut = p >= 0.91 ? Math.min(1.0, (p - 0.91) / 0.06) : 0.0;
    const armBlend = active ? e * (1.0 - retractOut) : e;

    for (const arm of rig.arms) {
      const pitchSign = -arm.side; // +1 for left (-1), -1 for right (+1): rotates arm upward around Z
      const phase = elapsedSec * 2.1 + arm.index * 1.55;
      const sweepYaw = Math.sin(phase) * 0.26;
      const sweepPitch = Math.cos(phase * 1.35) * 0.08;
      // Track rising construction seam from lower chassis (-0.28 rad) up to upper hull (+0.48 rad)
      const seamPitch = (-0.28 + p * 0.76 + sweepPitch) * pitchSign;
      // Pull arms slightly outward around the strider hull so torch tips ride the outer weld seam cleanly
      const elbowFlex = (0.22 + 0.18 * Math.sin(phase * 0.9) - p * 0.12) * pitchSign;

      arm.shoulder.rotation.set(0, sweepYaw * armBlend, seamPitch * armBlend);
      arm.elbow.rotation.set(0, -sweepYaw * 0.45 * armBlend, elbowFlex * armBlend);

      const flicker = 0.78 + 0.22 * Math.sin(elapsedSec * 33.0 + arm.index * 4.7);
      arm.flash.visible = weldingActive;
      arm.flash.scale.setScalar(0.22 * flicker);
    }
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

      let foundForgeUnit = false;
      let bestDistSq = Infinity;
      let exitUx = 0;
      let exitUy = 0;
      let hasExitUnit = false;
      for (let i = 0; i < unitCount; i++) {
        const off = i * UNIT_STRIDE;
        const team = Math.round(unitData[off + 1]);
        if (team !== b.team) continue;
        const ukind = Math.round(unitData[off + 2]);
        const ux = unitData[off + 3];
        const uy = unitData[off + 4];
        const urad = unitData[off + 12];
        const dx = ux - b.x;
        const dy = uy - b.y;
        const maxR = b.radius + urad + 0.55;
        const d2 = dx * dx + dy * dy;
        if (d2 > maxR * maxR) continue;
        const isForgeUnit = ukind === UnitKind.NaniteWeaver || ukind === UnitKind.SanctumWarden;
        if ((isForgeUnit && !foundForgeUnit) || (isForgeUnit === foundForgeUnit && d2 < bestDistSq)) {
          foundForgeUnit = isForgeUnit;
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
      const wantOpen = !forging;

      const openRate = 2.4;
      const closeRate = 1.6;
      if (wantOpen) {
        rig.openBlend = Math.min(1, rig.openBlend + dt * openRate);
      } else {
        rig.openBlend = Math.max(0, rig.openBlend - dt * closeRate);
      }

      const t = rig.openBlend * rig.openBlend * (3 - 2 * rig.openBlend);
      const active = 1 - t;

      for (const ring of rig.rings) {
        ring.orbitAngle += dt * ring.orbitSpeed * active;
        ring.spinAngle += dt * ring.spinSpeed * active;
        _forgeQOrbit.setFromAxisAngle(_forgeUp, ring.orbitAngle);
        _forgeQSpin.setFromAxisAngle(ring.restNormal, ring.spinAngle);
        _forgeQActive.copy(_forgeQOrbit).multiply(_forgeQSpin);
        _forgeCurNormal.copy(ring.restNormal).applyQuaternion(_forgeQOrbit);
        const s = Math.sin(ring.openTiltRad);
        const c = Math.cos(ring.openTiltRad);
        _forgeOpenNormal.set(-rig.exitDirLocal.x * s, c, -rig.exitDirLocal.z * s).normalize();
        _forgeQOpen.setFromUnitVectors(_forgeCurNormal, _forgeOpenNormal);
        _forgeQAlign.copy(_forgeQIdentity).slerp(_forgeQOpen, t);
        ring.pivot.quaternion.copy(_forgeQAlign).multiply(_forgeQActive);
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


