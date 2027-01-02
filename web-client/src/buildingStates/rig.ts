import * as THREE from 'three';
import { Faction } from '../simBridge';
import { BUILDING_GLB_HEIGHT, buildingModelKey } from '../renderer/config';
import type { BuildingStatePhase, BuildingStateRig, ClonedMatRecord } from './types';
import { applyBuildingBurnShader, createBuildingHologramShader } from './shaders';
import { buildDamageFx, buildFactionKit } from './kits';
import { smoothstep } from './shared';

const _charImpact0 = new THREE.Vector3();
const _charImpact1 = new THREE.Vector3();
const _charImpact2 = new THREE.Vector3();

function cloneOwnedMaterials(root: THREE.Object3D, clipPlane: THREE.Plane): ClonedMatRecord[] {
  const records: ClonedMatRecord[] = [];
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    const src = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    const cloned = src.map((m) => {
      const cm = m.clone();
      cm.clippingPlanes = [clipPlane];
      cm.clipShadows = false;
      const rec: ClonedMatRecord = { mat: cm };
      const std = cm as THREE.MeshStandardMaterial;
      if (std.color) rec.color = std.color.clone();
      if (std.emissive) rec.emissive = std.emissive.clone();
      if (typeof std.emissiveIntensity === 'number') rec.emissiveIntensity = std.emissiveIntensity;
      rec.opacity = cm.opacity;
      if (typeof std.roughness === 'number') rec.roughness = std.roughness;
      if (typeof std.metalness === 'number') rec.metalness = std.metalness;
      rec.burn = applyBuildingBurnShader(cm) ?? undefined;
      records.push(rec);
      return cm;
    });
    mesh.material = Array.isArray(mesh.material) ? cloned : cloned[0];
  });
  return records;
}

function applyChar(
  records: ClonedMatRecord[],
  amount: number,
  worldX: number,
  worldY: number,
  worldZ: number,
  radius: number,
): void {
  _charImpact0.set(worldX + radius * 0.42, worldY + radius * 0.38, worldZ + radius * 0.12);
  _charImpact1.set(worldX - radius * 0.18, worldY + radius * 0.62, worldZ - radius * 0.22);
  _charImpact2.set(worldX + radius * 0.08, worldY + radius * 0.28, worldZ - radius * 0.36);
  for (const rec of records) {
    const mat = rec.mat as THREE.MeshStandardMaterial;
    if (rec.color && mat.color) mat.color.copy(rec.color);
    if (rec.emissive && mat.emissive) mat.emissive.copy(rec.emissive);
    if (typeof rec.emissiveIntensity === 'number' && typeof mat.emissiveIntensity === 'number') {
      mat.emissiveIntensity = rec.emissiveIntensity;
    }
    if (typeof rec.roughness === 'number' && typeof mat.roughness === 'number') {
      mat.roughness = rec.roughness;
    }
    if (rec.burn) {
      rec.burn.uBurn.value = amount;
      rec.burn.uImpact0.value.copy(_charImpact0);
      rec.burn.uImpact1.value.copy(_charImpact1);
      rec.burn.uImpact2.value.copy(_charImpact2);
      rec.burn.uImpactRadius.value = radius * (0.34 + amount * 0.16);
    }
  }
}

function buildingHeight(faction: number, kind: number, radius: number): number {
  const key = buildingModelKey(faction, kind);
  const glbH = key ? BUILDING_GLB_HEIGHT[key] : undefined;
  return (glbH ?? 1.1) * radius;
}

function constructionReveal(faction: number, progress: number): number {
  if (faction === Faction.Vanguard) {
    if (progress < 0.58) return 0;
    return smoothstep(0.58, 0.97, progress);
  }
  if (faction === Faction.Axiom) {
    return 0.18 + 0.82 * smoothstep(0.22, 0.97, progress);
  }
  return 0.16 + 0.84 * smoothstep(0.04, 0.97, progress);
}

function hologramOpacity(faction: number, progress: number): number {
  if (faction === Faction.Vanguard) {
    const fadeIn = smoothstep(0.18, 0.30, progress);
    const fadeOut = 1 - smoothstep(0.80, 0.97, progress);
    return fadeIn * fadeOut;
  }
  if (faction === Faction.Axiom) {
    const fadeOut = 1 - smoothstep(0.58, 0.97, progress);
    return 0.95 * fadeOut;
  }
  return 0;
}

function kitOpacityStage(faction: number, progress: number): { foundation: number; assembly: number } {
  if (faction === Faction.Vanguard) {
    return {
      foundation: 1 - smoothstep(0.88, 1.0, progress),
      assembly: smoothstep(0.18, 0.30, progress) * (1 - smoothstep(0.86, 0.98, progress)),
    };
  }
  if (faction === Faction.Axiom) {
    return {
      foundation: 1 - smoothstep(0.55, 0.92, progress),
      assembly: 1 - smoothstep(0.80, 0.98, progress),
    };
  }
  return {
    foundation: 1 - smoothstep(0.42, 0.88, progress),
    assembly: smoothstep(0.18, 0.36, progress) * (1 - smoothstep(0.78, 0.96, progress)),
  };
}

export function attachBuildingStateRig(
  root: THREE.Group,
  model: THREE.Object3D | null,
  faction: number,
  kind: number,
  radius: number,
  stagePrefabs?: Partial<Record<'construct_early' | 'construct_mid' | 'damaged', THREE.Object3D>>,
): BuildingStateRig {
  const clipPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1e6);
  const holoClipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 1e6);
  const cloned = model ? cloneOwnedMaterials(model, clipPlane) : [];
  const ownedMats: THREE.Material[] = cloned.map((c) => c.mat);

  let holo: THREE.Object3D | null = null;
  const holoMats: THREE.ShaderMaterial[] = [];
  if (model) {
    holo = model.clone(true);
    holo.name = 'buildingHologram';
    const shader = createBuildingHologramShader(faction);
    shader.clippingPlanes = [holoClipPlane];
    holoMats.push(shader);
    ownedMats.push(shader);
    const holoDepth = faction === Faction.Vanguard
      ? new THREE.MeshDepthMaterial({
          depthPacking: THREE.RGBADepthPacking,
          clippingPlanes: [holoClipPlane],
        })
      : null;
    if (holoDepth) ownedMats.push(holoDepth);
    holo.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      mesh.castShadow = faction === Faction.Vanguard;
      mesh.receiveShadow = faction === Faction.Vanguard;
      mesh.material = shader;
      if (holoDepth) mesh.customDepthMaterial = holoDepth;
    });
    holo.visible = false;
    root.add(holo);
  }

  const kit = buildFactionKit(faction, kind, radius);
  root.add(kit.group);
  const damage = buildDamageFx(faction, radius);
  root.add(damage.group);

  const stageModels: BuildingStateRig['stageModels'] = {};
  if (stagePrefabs) {
    for (const stage of ['construct_early', 'construct_mid', 'damaged'] as const) {
      const prefab = stagePrefabs[stage];
      if (!prefab) continue;
      const clone = prefab.clone(true);
      clone.name = `buildingStage_${stage}`;
      clone.visible = false;
      if (model) {
        clone.scale.copy(model.scale);
        clone.rotation.copy(model.rotation);
        clone.position.copy(model.position);
      }
      root.add(clone);
      stageModels[stage] = clone;
    }
  }

  return {
    root,
    faction,
    kind,
    radius,
    model,
    modelBaseY: model ? model.position.y : 0,
    stageModels,
    holo,
    kit: kit.group,
    damageFx: damage.group,
    clipPlane,
    holoClipPlane,
    ownedMats,
    cloned,
    holoMats,
    weldArms: kit.weldArms,
    nanites: kit.nanites,
    sparks: kit.sparks,
    flames: damage.flames,
    smokes: damage.smokes,
    drips: damage.drips,
    workLights: kit.workLights,
    dropIn: kit.dropIn,
    lastPhase: 'complete',
  };
}

function applyBreakage(rig: BuildingStateRig, hpRatio: number, damaged: boolean): void {
  if (!rig.model) return;
  const tier = !damaged ? 0 : hpRatio < 0.33 ? 2 : hpRatio < 0.66 ? 1 : 0;
  if (rig.lastBreakTier === tier && rig.lastDamaged === damaged) return;
  rig.lastBreakTier = tier;
  rig.lastDamaged = damaged;
  rig.model.traverse((obj) => {
    const n = obj.name.toLowerCase();
    const breakable = n.includes('glow') || n.includes('crystal') || n.includes('sac') || n.includes('embryo');
    if (!breakable) return;
    if (obj.userData._breakBaseVisible === undefined) obj.userData._breakBaseVisible = obj.visible;
    obj.visible = tier >= 2 ? false : Boolean(obj.userData._breakBaseVisible);
  });
  const debris = rig.damageFx.userData.breakDebris as THREE.Object3D[] | undefined;
  if (debris) {
    for (let i = 0; i < debris.length; i++) {
      debris[i].visible = tier >= 1 && (tier >= 2 || i < 2);
    }
  }
  const breaches = rig.damageFx.userData.breaches as THREE.Object3D[] | undefined;
  if (breaches) {
    for (let i = 0; i < breaches.length; i++) {
      breaches[i].visible = damaged && (hpRatio < 0.5 || i < 2);
    }
  }
}

export function updateBuildingStateRig(
  rig: BuildingStateRig,
  constructProgress: number,
  hpRatio: number,
  elapsedSec: number,
  worldY: number,
): void {
  const constructing = constructProgress < 0.999;
  const damaged = !constructing && hpRatio < 0.72;
  const phase: BuildingStatePhase = constructing ? 'constructing' : damaged ? 'damaged' : 'complete';
  rig.lastPhase = phase;

  const height = buildingHeight(rig.faction, rig.kind, rig.radius);

  // Vanguard Orbital Drop-In animation path
  if (rig.faction === Faction.Vanguard && rig.dropIn) {
    const drop = rig.dropIn;
    rig.clipPlane.constant = 1e6;
    rig.holoClipPlane.constant = 1e6;

    for (const [k, m] of Object.entries(rig.stageModels)) {
      if (m) m.visible = !constructing && damaged && k === 'damaged';
    }

    const p = constructing ? Math.max(0, Math.min(1, constructProgress)) : 1;
    if (constructing) {
      rig.kit.visible = true;
      rig.kit.scale.setScalar(1);

      // Beacon lock-on (0.0 -> 0.56)
      drop.beaconGroup.visible = p < 0.96;
      const beamOn = p < 0.55;
      drop.beaconBeam.visible = beamOn;
      if (beamOn) {
        const beamFade = p < 0.35 ? 1 : 1 - smoothstep(0.35, 0.55, p);
        const pulse = 0.72 + Math.sin(elapsedSec * 14) * 0.28;
        const beamMat = drop.beaconBeam.material as THREE.MeshBasicMaterial;
        beamMat.opacity = 0.55 * beamFade * pulse;
        const beamScale = 0.65 + beamFade * 0.45 + Math.sin(elapsedSec * 9) * 0.08;
        drop.beaconBeam.scale.set(beamScale, 1, beamScale);
      }
      const ringMat = drop.beaconRing.material as THREE.MeshBasicMaterial;
      ringMat.opacity = (p < 0.56 ? 0.82 : 0.82 * (1 - smoothstep(0.56, 0.94, p))) * (0.78 + Math.sin(elapsedSec * 8) * 0.22);
      const ringScale = 0.94 + Math.sin(elapsedSec * 5) * 0.06;
      drop.beaconRing.scale.setScalar(ringScale);
      for (let i = 0; i < drop.beaconStrobes.length; i++) {
        const strobe = drop.beaconStrobes[i];
        const flash = Math.sin(elapsedSec * 18 + i * 1.57) > 0 ? 1 : 0.2;
        strobe.material.opacity = flash * (1 - smoothstep(0.75, 0.96, p));
      }

      // Faint landing silhouette hologram on the ground during lock-on
      if (rig.holo) {
        const holoOp = (1 - smoothstep(0.18, 0.45, p)) * 0.45;
        rig.holo.visible = holoOp > 0.02;
        for (const mat of rig.holoMats) {
          mat.uniforms.uTime.value = elapsedSec;
          mat.uniforms.uOpacity.value = holoOp;
          mat.uniforms.uReveal.value = 1;
          mat.uniforms.uMinY.value = worldY;
          mat.uniforms.uMaxY.value = worldY + height;
        }
      }

      // Orbital descent (0.06 -> 0.56) with ease-out retro-braking & hydraulic settle bounce
      const descending = p >= 0.06;
      let dropAltitude = 0;
      if (p < 0.56) {
        const t = Math.max(0, Math.min(1, (p - 0.06) / 0.50));
        const eased = 1 - Math.pow(1 - t, 3);
        dropAltitude = (1 - eased) * 26.0;
      } else if (p < 0.64) {
        const bt = (p - 0.56) / 0.08;
        dropAltitude = Math.sin(bt * Math.PI) * 0.14 * (1 - bt);
      }
      const retractOffset = p > 0.82 ? -smoothstep(0.82, 0.96, p) * rig.radius * 0.25 : 0;

      if (rig.model) {
        rig.model.visible = descending;
        rig.model.position.y = rig.modelBaseY + dropAltitude;
        rig.model.rotation.z = 0;
      }
      drop.descentGroup.visible = descending && p < 0.96;
      drop.descentGroup.position.y = dropAltitude + retractOffset;

      // Retro-thruster flames & burn light
      const flamesOn = p >= 0.06 && p < 0.64;
      const burnStrength = !flamesOn
        ? 0
        : p < 0.32
          ? 0.55 + smoothstep(0.06, 0.32, p) * 0.45
          : p < 0.56
            ? 1.0
            : 1 - smoothstep(0.56, 0.64, p);
      for (let i = 0; i < drop.flames.length; i++) {
        const fl = drop.flames[i];
        fl.visible = flamesOn;
        if (flamesOn) {
          const flick = 0.82 + Math.sin(elapsedSec * 42 + i * 2.1) * 0.24;
          fl.scale.set(0.85 + burnStrength * 0.35, burnStrength * flick, 0.85 + burnStrength * 0.35);
          (fl.material as THREE.MeshBasicMaterial).opacity = (i % 2 === 0 ? 0.85 : 0.95) * burnStrength;
        }
      }
      drop.burnLight.intensity = burnStrength * smoothstep(0.18, 0.54, p) * 2.8;

      // Touchdown shockwave ring (0.56 -> 0.80)
      const shockOn = p >= 0.56 && p < 0.80;
      drop.shockwaveRing.visible = shockOn;
      if (shockOn) {
        const st = (p - 0.56) / 0.24;
        const r = rig.radius * (0.7 + st * 1.8);
        drop.shockwaveRing.scale.setScalar(r);
        (drop.shockwaveRing.material as THREE.MeshBasicMaterial).opacity = (1 - st) * 0.85;
      }

      // Dust puffs (0.44 -> 0.88)
      const dustOn = p >= 0.44 && p < 0.88;
      for (let i = 0; i < drop.dustPuffs.length; i++) {
        const puff = drop.dustPuffs[i];
        puff.visible = dustOn;
        if (dustOn) {
          const dt = (p - 0.44) / 0.44;
          const a = (i / drop.dustPuffs.length) * Math.PI * 2 + dt * 0.2;
          const dist = rig.radius * (0.6 + dt * 1.3);
          puff.position.set(Math.cos(a) * dist, rig.radius * (0.18 + dt * 0.55), Math.sin(a) * dist);
          puff.scale.setScalar(rig.radius * (0.55 + dt * 0.65));
          puff.material.opacity = Math.sin(dt * Math.PI) * 0.62;
        }
      }

      // Hinged fairing petals unfold outward after touchdown (0.58 -> 0.86)
      const unfold = smoothstep(0.58, 0.86, p);
      for (const petal of drop.petals) {
        petal.rotation.x = unfold * Math.PI * 0.46;
      }
    } else {
      rig.kit.visible = false;
      drop.burnLight.intensity = 0;
      if (rig.holo) rig.holo.visible = false;
      if (rig.model) {
        rig.model.position.y = rig.modelBaseY;
        rig.model.visible = !rig.stageModels.damaged || !damaged;
        const charAmt = damaged ? Math.min(1, (1 - smoothstep(0.18, 0.72, hpRatio)) * 1.05) : 0;
        if (rig.lastCharAmt === undefined || Math.abs(rig.lastCharAmt - charAmt) > 0.005) {
          rig.lastCharAmt = charAmt;
          applyChar(rig.cloned, charAmt, rig.root.position.x, worldY, rig.root.position.z, rig.radius);
        }
        if (damaged) {
          for (const rec of rig.cloned) {
            if (rec.burn) rec.burn.uBurnTime.value = elapsedSec;
          }
        }
        applyBreakage(rig, hpRatio, damaged);
        rig.model.rotation.z = damaged ? 0.03 * (1 - hpRatio) : 0;
      }
    }
  } else {
  const reveal = constructing ? constructionReveal(rig.faction, constructProgress) : 1;
  const clipY = worldY + Math.max(0.02, height * reveal);
  rig.clipPlane.constant = constructing && reveal < 0.995 ? clipY : 1e6;
  rig.holoClipPlane.constant =
    (rig.faction === Faction.Axiom && reveal > 0.22) || (rig.faction === Faction.Vanguard && reveal > 0.02)
      ? -(worldY + height * Math.max(0.12, reveal - 0.04))
      : 1e6;

  const stageKey =
    constructing && constructProgress < 0.34
      ? 'construct_early'
      : constructing && constructProgress < 0.78
        ? 'construct_mid'
        : damaged
          ? 'damaged'
          : null;
  const stageModel = stageKey ? rig.stageModels[stageKey] : undefined;
  for (const model of Object.values(rig.stageModels)) {
    if (model) model.visible = model === stageModel;
  }

  if (rig.model) {
    const showSolid = (!constructing || reveal > 0.02) && !stageModel;
    rig.model.visible = showSolid;
    const charAmt = damaged ? Math.min(1, (1 - smoothstep(0.18, 0.72, hpRatio)) * 1.05) : 0;
    if (rig.lastCharAmt === undefined || Math.abs(rig.lastCharAmt - charAmt) > 0.005) {
      rig.lastCharAmt = charAmt;
      applyChar(rig.cloned, charAmt, rig.root.position.x, worldY, rig.root.position.z, rig.radius);
    }
    if (damaged) {
      for (const rec of rig.cloned) {
        if (rec.burn) rec.burn.uBurnTime.value = elapsedSec;
      }
    }
    applyBreakage(rig, hpRatio, damaged);
    if (damaged) {
      rig.model.rotation.z = (rig.faction === Faction.Axiom ? 0.07 : 0.03) * (1 - hpRatio);
      if (rig.faction === Faction.Xenovir) {
        rig.model.traverse((obj) => {
          const n = obj.name.toLowerCase();
          if (n.includes('sac') || n.includes('membrane') || n.includes('embryo')) {
            obj.scale.setScalar(0.62 + hpRatio * 0.28);
          }
        });
      }
    } else {
      rig.model.rotation.z = 0;
    }
  }

  const holoOp = constructing ? hologramOpacity(rig.faction, constructProgress) : 0;
  if (rig.holo) {
    rig.holo.visible = holoOp > 0.03 && !stageModel;
    for (const mat of rig.holoMats) {
      mat.uniforms.uTime.value = elapsedSec;
      mat.uniforms.uOpacity.value = holoOp;
      mat.uniforms.uReveal.value = 1;
      mat.uniforms.uMinY.value = worldY;
      mat.uniforms.uMaxY.value = worldY + height;
    }
  }

  const stages = kitOpacityStage(rig.faction, constructing ? constructProgress : 1);
  rig.kit.visible = constructing && !stageModel;
  if (constructing) {
    rig.kit.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (mesh.isMesh && mesh.material && !Array.isArray(mesh.material)) {
        const mat = mesh.material as THREE.Material & { opacity?: number; transparent?: boolean };
        if (mat.transparent) mat.opacity = Math.max(mat.opacity ?? 1, 0.2);
      }
    });
    rig.kit.scale.setScalar(0.92 + 0.08 * stages.foundation);
    const assemblyOn = stages.assembly > 0.05;
    for (const child of rig.kit.children) {
      if (child.userData.stage === 'assembly') child.visible = assemblyOn;
      if (child.userData.stage === 'foundation') {
        child.visible = rig.faction !== Faction.Xenovir || constructProgress < 0.42;
      }
      if (child.userData.stage === 'growth') {
        child.visible = constructProgress > 0.22 && constructProgress < 0.82;
      }
    }
    for (const arm of rig.weldArms) {
      arm.visible = assemblyOn;
      const shoulder = arm.userData.shoulder as THREE.Group | undefined;
      const elbow = arm.userData.elbow as THREE.Group | undefined;
      const flash = arm.userData.flash as THREE.Sprite | undefined;
      if (shoulder) shoulder.rotation.z = Math.sin(elapsedSec * 2.4 + arm.position.x) * 0.35;
      if (elbow) elbow.rotation.z = -0.55 + Math.sin(elapsedSec * 3.1 + arm.position.z) * 0.28;
      if (flash) {
        flash.visible = assemblyOn;
        flash.material.opacity = assemblyOn ? 0.35 + Math.abs(Math.sin(elapsedSec * 14 + arm.position.x)) * 0.6 : 0;
      }
    }
    for (let i = 0; i < rig.nanites.length; i++) {
      const d = rig.nanites[i];
      d.visible = assemblyOn || constructProgress < 0.8;
      const a = elapsedSec * (0.7 + i * 0.13) + i * 1.3;
      const rr = rig.radius * (0.42 + 0.18 * Math.sin(elapsedSec * 1.4 + i));
      d.position.set(Math.cos(a) * rr, rig.radius * (0.28 + constructProgress * 0.7 + 0.08 * Math.sin(a * 2)), Math.sin(a) * rr);
      d.rotation.y = a;
    }
    for (let i = 0; i < rig.sparks.length; i++) {
      const sp = rig.sparks[i];
      const on = rig.faction === Faction.Xenovir ? constructProgress > 0.05 : assemblyOn;
      sp.visible = on;
      const pulse = 0.25 + Math.abs(Math.sin(elapsedSec * 9 + i * 1.7)) * 0.7;
      sp.material.opacity = on ? pulse : 0;
      if (rig.faction === Faction.Xenovir) {
        const a = elapsedSec * 0.6 + i;
        sp.position.set(Math.cos(a) * rig.radius * 0.4, rig.radius * (0.35 + constructProgress * 0.6), Math.sin(a * 1.3) * rig.radius * 0.35);
      }
    }
    for (const light of rig.workLights) {
      light.intensity = 0.35 + stages.assembly * 0.55;
    }
    if (rig.faction === Faction.Xenovir) {
      for (const child of rig.kit.children) {
        const mesh = child as THREE.Mesh;
        if (mesh.isMesh && mesh.material && (mesh.material as THREE.ShaderMaterial).uniforms?.uTime) {
          (mesh.material as THREE.ShaderMaterial).uniforms.uTime.value = elapsedSec;
          (mesh.material as THREE.ShaderMaterial).uniforms.uOpacity.value = stages.foundation;
        }
      }
    }
  }
  }

  const severity = damaged ? 1 - hpRatio / 0.72 : 0;
  rig.damageFx.visible = damaged && !rig.stageModels.damaged;
  const scorch = rig.damageFx.userData.scorch as THREE.Mesh | undefined;
  if (scorch) {
    (scorch.material as THREE.MeshBasicMaterial).opacity = damaged ? 0.45 + severity * 0.4 : 0;
  }
  const scorchMarks = rig.damageFx.userData.scorchMarks as THREE.Sprite[] | undefined;
  if (scorchMarks) {
    for (const mark of scorchMarks) {
      mark.visible = damaged;
      mark.material.opacity = damaged ? 0.4 + severity * 0.35 : 0;
    }
  }
  const slimePool = rig.damageFx.userData.slimePool as THREE.Mesh | undefined;
  if (slimePool) {
    (slimePool.material as THREE.MeshBasicMaterial).opacity = damaged ? 0.28 + severity * 0.4 : 0;
  }
  const impactLocal: Array<[number, number, number]> = [
    [0.42, 0.38, 0.12],
    [-0.18, 0.62, -0.22],
    [0.08, 0.28, -0.36],
  ];
  for (let i = 0; i < rig.flames.length; i++) {
    const fl = rig.flames[i];
    const on = damaged && i < (hpRatio < 0.33 ? 3 : 2);
    fl.visible = on;
    const pulse = 0.55 + Math.sin(elapsedSec * (8 + i) + i) * 0.22;
    fl.material.opacity = on ? (0.62 + severity * 0.28) * pulse : 0;
    fl.scale.setScalar(rig.radius * (0.10 + severity * 0.04) * (0.9 + pulse * 0.1));
    const hit = impactLocal[i % impactLocal.length];
    fl.position.set(hit[0] * rig.radius, hit[1] * rig.radius + Math.sin(elapsedSec * 5 + i) * 0.03, hit[2] * rig.radius);
  }
  for (let i = 0; i < rig.smokes.length; i++) {
    const sm = rig.smokes[i];
    const hit = impactLocal[i % impactLocal.length];
    sm.visible = damaged;
    sm.material.color.setHex(0x8b9096);
    sm.material.opacity = damaged ? 0.38 + severity * 0.28 : 0;
    sm.position.set(
      hit[0] * rig.radius * 0.7,
      hit[1] * rig.radius + 0.35 + ((elapsedSec * 0.22 + i * 0.17) % 0.7),
      hit[2] * rig.radius * 0.7,
    );
    sm.scale.setScalar(rig.radius * (0.55 + severity * 0.28 + i * 0.06));
  }
  for (let i = 0; i < rig.drips.length; i++) {
    const drip = rig.drips[i];
    drip.visible = damaged;
    (drip.material as THREE.MeshBasicMaterial).opacity = damaged ? 0.35 + severity * 0.3 : 0;
    drip.position.y = rig.radius * 0.18 + Math.sin(elapsedSec * 1.6 + i) * 0.03;
  }
}

export function disposeBuildingStateRig(rig: BuildingStateRig): void {
  for (const mat of rig.ownedMats) mat.dispose();
  rig.ownedMats.length = 0;
  rig.kit.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh) {
      mesh.geometry?.dispose();
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const m of mats) m?.dispose();
    }
    const spr = obj as THREE.Sprite;
    if (spr.isSprite) spr.material.dispose();
    const light = obj as THREE.PointLight;
    if (light.isPointLight) light.dispose();
  });
  rig.damageFx.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh) {
      mesh.geometry?.dispose();
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const m of mats) m?.dispose();
    }
    const spr = obj as THREE.Sprite;
    if (spr.isSprite) spr.material.dispose();
  });
}
