import * as THREE from 'three';
import { BuildingKind, Faction, ResourceKind, UnitKind } from '../simBridge';
import type { AttackPose, AttackStyle, TrainBayConfig } from './types';

/** Horizontal extent, in world units, so units read at SC2 scale next to a 5.24-wide HQ. */
export const UNIT_TARGET_WIDTH: Record<number, number> = {
  [UnitKind.Ranger]: 0.7,
  [UnitKind.Aegis]: 1.05,
  [UnitKind.Valkyrie]: 1.55,
  [UnitKind.Vulcan]: 2.05,
  [UnitKind.Argus]: 1.48,
  [UnitKind.VectorDrone]: 0.78,
  [UnitKind.Tessera]: 1.02,
  [UnitKind.NaniteWeaver]: 1.42,
  [UnitKind.PrismObelisk]: 1.22,
  [UnitKind.SanctumWarden]: 1.82,
  [UnitKind.RazorMite]: 0.42,
  [UnitKind.NyxLasher]: 0.74,
  [UnitKind.VesperSlinger]: 1.0,
  [UnitKind.MawLeviathan]: 2.43,
  [UnitKind.VeilCantor]: 1.78,
  [UnitKind.UmbraBombard]: 2.22,
  [UnitKind.ScavengerRig]: 1.17,
  [UnitKind.FabricatorDrone]: 1.14,
  [UnitKind.SporeForager]: 1.17,
};


export function attackStyleForKind(kind: number): AttackStyle {
  if (kind === UnitKind.Valkyrie || kind === UnitKind.Vulcan || kind === UnitKind.Aegis || kind === UnitKind.UmbraBombard) return 'heavy';
  if (kind === UnitKind.NyxLasher || kind === UnitKind.RazorMite || kind === UnitKind.MawLeviathan) {
    return 'melee';
  }
  if (
    kind === UnitKind.VectorDrone ||
    kind === UnitKind.Tessera ||
    kind === UnitKind.NaniteWeaver ||
    kind === UnitKind.PrismObelisk ||
    kind === UnitKind.SanctumWarden ||
    kind === UnitKind.VesperSlinger
  ) {
    return 'hover';
  }
  return 'ranged';
}

export function attackHoldDuration(kind: number): number {
  const style = attackStyleForKind(kind);
  if (style === 'heavy') return 0.58;
  if (style === 'melee') return 0.34;
  if (style === 'hover') return 0.44;
  return 0.38;
}

export function lerpAngle(from: number, to: number, t: number): number {
  let delta = to - from;
  while (delta > Math.PI) delta -= Math.PI * 2;
  while (delta < -Math.PI) delta += Math.PI * 2;
  return from + delta * t;
}

export function sampleAttackPose(kind: number, brace: number, shotAge: number): AttackPose {
  const style = attackStyleForKind(kind);
  const pose: AttackPose = { x: 0, y: 0, pitch: 0, roll: 0 };
  const bracing = THREE.MathUtils.clamp(brace, 0, 1);

  if (style === 'ranged') {
    pose.x -= bracing * 0.04;
    pose.y -= bracing * 0.03;
    pose.pitch += bracing * 0.07;
  } else if (style === 'heavy') {
    pose.x -= bracing * 0.05;
    pose.y -= bracing * 0.025;
    pose.pitch += bracing * 0.05;
  } else if (style === 'melee') {
    pose.x -= bracing * 0.06;
    pose.y -= bracing * 0.035;
    pose.pitch -= bracing * 0.1;
  } else {
    pose.y += bracing * 0.08;
    pose.x += bracing * 0.025;
  }

  if (shotAge < 0) return pose;

  const snap = shotAge < 0.045 ? shotAge / 0.045 : 1;
  if (style === 'ranged') {
    const rec = snap * Math.exp(-shotAge * 11.5);
    pose.x -= rec * 0.17;
    pose.pitch += rec * 0.24;
    pose.y += rec * 0.04;
    pose.roll += rec * 0.045;
  } else if (style === 'heavy') {
    const rec = snap * Math.exp(-shotAge * 6.0);
    const settle = Math.sin(Math.min(shotAge, 0.45) * 13.0) * rec;
    pose.x -= rec * 0.24;
    pose.pitch += rec * 0.16;
    pose.y += settle * 0.035;
    pose.roll += rec * 0.03;
  } else if (style === 'melee') {
    const lunge = snap * Math.exp(-shotAge * 8.5);
    const pull = shotAge > 0.09 ? Math.exp(-(shotAge - 0.09) * 11) : 0;
    const heavy = kind === UnitKind.MawLeviathan ? 1.25 : 1;
    pose.x += (lunge * 0.26 - pull * 0.07) * heavy;
    pose.pitch -= lunge * 0.18 * heavy;
    pose.roll += lunge * 0.14;
    pose.y += lunge * 0.025;
  } else {
    const surge = shotAge < 0.055 ? snap : Math.exp(-(shotAge - 0.055) * 8.5);
    const rec = shotAge > 0.055 ? Math.exp(-(shotAge - 0.055) * 9.2) : 0;
    pose.y += surge * 0.1;
    pose.x += surge * 0.09 - rec * 0.13;
    pose.pitch += rec * 0.13;
  }
  return pose;
}

export function factionForUnitKind(kind: number): number {
  if (
    kind === UnitKind.Ranger ||
    kind === UnitKind.Aegis ||
    kind === UnitKind.Valkyrie ||
    kind === UnitKind.Vulcan ||
    kind === UnitKind.Argus ||
    kind === UnitKind.ScavengerRig
  ) {
    return Faction.Vanguard;
  }
  if (
    kind === UnitKind.VectorDrone ||
    kind === UnitKind.Tessera ||
    kind === UnitKind.NaniteWeaver ||
    kind === UnitKind.RazorMite ||
    kind === UnitKind.PrismObelisk ||
    kind === UnitKind.SanctumWarden ||
    kind === UnitKind.FabricatorDrone
  ) {
    return Faction.Axiom;
  }
  return Faction.Xenovir;
}

export function muzzleColorForKind(kind: number): number {
  const faction = factionForUnitKind(kind);
  if (faction === Faction.Vanguard) return 0xffe2a0;
  if (faction === Faction.Axiom) return 0x62f4ff;
  if (kind === UnitKind.UmbraBombard) return 0xd45aff;
  return 0x2df5c8;
}

export const WRECK_MODEL_PATHS: Partial<Record<number, string>> = {
  [UnitKind.Ranger]: '/assets/models/vanguard_ranger_wreck.glb',
  [UnitKind.Aegis]: '/assets/models/vanguard_aegis_wreck.glb',
  [UnitKind.Valkyrie]: '/assets/models/vanguard_valkyrie_wreck.glb',
  [UnitKind.VectorDrone]: '/assets/models/axiom_vector_wreck.glb',
  [UnitKind.Tessera]: '/assets/models/axiom_tessera_wreck.glb',
  [UnitKind.NaniteWeaver]: '/assets/models/axiom_weaver_wreck.glb',
  [UnitKind.NyxLasher]: '/assets/models/xenovir_nyx_wreck.glb',
  [UnitKind.VesperSlinger]: '/assets/models/xenovir_vesper_wreck.glb',
  [UnitKind.MawLeviathan]: '/assets/models/xenovir_maw_wreck.glb',
};

export function isHeavyWreckKind(kind: number): boolean {
  return kind === UnitKind.Valkyrie || kind === UnitKind.NaniteWeaver || kind === UnitKind.MawLeviathan;
}

export const MODEL_PATHS: Record<number, string> = {
  [UnitKind.Ranger]: '/assets/models/vanguard_ranger.glb',
  [UnitKind.Aegis]: '/assets/models/vanguard_aegis.glb',
  [UnitKind.Valkyrie]: '/assets/models/vanguard_valkyrie.glb',
  [UnitKind.Vulcan]: '/assets/models/vanguard_vulcan.glb',
  [UnitKind.Argus]: '/assets/models/vanguard_argus.glb',
  [UnitKind.VectorDrone]: '/assets/models/axiom_vector.glb',
  [UnitKind.Tessera]: '/assets/models/axiom_tessera.glb',
  [UnitKind.NaniteWeaver]: '/assets/models/axiom_weaver.glb',
  [UnitKind.PrismObelisk]: '/assets/models/axiom_obelisk.glb',
  [UnitKind.SanctumWarden]: '/assets/models/axiom_warden.glb',
  [UnitKind.RazorMite]: '/assets/models/axiom_mite.glb',
  [UnitKind.NyxLasher]: '/assets/models/xenovir_nyx.glb',
  [UnitKind.VesperSlinger]: '/assets/models/xenovir_vesper.glb',
  [UnitKind.MawLeviathan]: '/assets/models/xenovir_maw.glb',
  [UnitKind.VeilCantor]: '/assets/models/xenovir_cantor.glb',
  [UnitKind.UmbraBombard]: '/assets/models/xenovir_bombard.glb',
  [UnitKind.ScavengerRig]: '/assets/models/vanguard_scavenger.glb',
  [UnitKind.FabricatorDrone]: '/assets/models/axiom_fabricator.glb',
  [UnitKind.SporeForager]: '/assets/models/xenovir_forager.glb',
};


export const BUILDING_TRAIN_BAYS: Record<string, TrainBayConfig> = {
  vanguard_gantry: { offset: [0.0, 0.138, 0.0], scaleMul: 0.96, style: 'gantry' },
  vanguard_armory: { offset: [0.0, 0.0, 0.0], scaleMul: 1.0, style: 'drop_pod' },
  vanguard_hq: { offset: [0.76, 0.08, 0.0], scaleMul: 0.85, style: 'gantry' },
  axiom_forge: { offset: [0.0, 0.28, 0.0], scaleMul: 0.96, style: 'hologram', embedded: true },
  axiom_compiler: { offset: [0.0, 0.135, 0.0], scaleMul: 0.9, style: 'hologram', embedded: true },
  axiom_hq: { offset: [0.68, 0.18, 0.0], scaleMul: 0.84, style: 'hologram' },
  xenovir_pit: { offset: [0.0, 0.15, 0.0], scaleMul: 1.0, style: 'cocoon', embedded: true },
  xenovir_polyp: { offset: [0.36, 0.11, 0.45], scaleMul: 0.92, style: 'cocoon', embedded: true },
  xenovir_hq: { offset: [0.66, 0.14, 0.0], scaleMul: 0.85, style: 'cocoon' },
};


export const BUILDING_MODEL_PATHS: Record<string, string> = {
  vanguard_hq: '/assets/models/vanguard_hq_ares_lander.glb',
  vanguard_armory: '/assets/models/vanguard_t12_drop_armory.glb',
  vanguard_gantry: '/assets/models/vanguard_t3_strider_gantry.glb',
  axiom_hq: '/assets/models/axiom_hq_consensus_spire.glb',
  axiom_compiler: '/assets/models/axiom_t12_chassis_compiler.glb',
  axiom_forge: '/assets/models/axiom_t3_singularity_forge.glb',
  axiom_pylon: '/assets/models/axiom_siphon_pylon.glb',
  xenovir_tendril: '/assets/models/xenovir_bloom_tendril.glb',
  xenovir_hq: '/assets/models/xenovir_hq_brood_ark.glb',
  xenovir_polyp: '/assets/models/xenovir_t12_gestation_polyp.glb',
  xenovir_pit: '/assets/models/xenovir_t3_chrysalis_pit.glb',
  axiom_sentinel: '/assets/models/axiom_turret_sentinel.glb',
  vanguard_bastion: '/assets/models/vanguard_turret_bastion.glb',
  xenovir_spine: '/assets/models/xenovir_turret_spine.glb',
  vanguard_depot: '/assets/models/vanguard_supply_depot.glb',
  axiom_capacitor: '/assets/models/axiom_supply_capacitor.glb',
  xenovir_node: '/assets/models/xenovir_supply_node.glb',
};

export const BUILDING_RUIN_MODEL_PATHS: Record<string, string> = Object.fromEntries(
  Object.entries(BUILDING_MODEL_PATHS).map(([key, path]) => [key, path.replace(/\.glb$/, '_ruin.glb')]),
);

export function buildingModelKey(faction: number, kind: number): string | null {
  if (faction === Faction.Vanguard) {
    if (kind === BuildingKind.CommandHQ) return 'vanguard_hq';
    if (kind === BuildingKind.DropArmory) return 'vanguard_armory';
    if (kind === BuildingKind.StriderGantry) return 'vanguard_gantry';
    if (kind === BuildingKind.VanguardBastion) return 'vanguard_bastion';
    if (kind === BuildingKind.VanguardSupplyDepot) return 'vanguard_depot';
  } else if (faction === Faction.Axiom) {
    if (kind === BuildingKind.CommandHQ) return 'axiom_hq';
    if (kind === BuildingKind.ChassisCompiler) return 'axiom_compiler';
    if (kind === BuildingKind.SingularityForge) return 'axiom_forge';
    if (kind === BuildingKind.SiphonPylon) return 'axiom_pylon';
    if (kind === BuildingKind.AxiomSentinel) return 'axiom_sentinel';
    if (kind === BuildingKind.AxiomSupplyCapacitor) return 'axiom_capacitor';
  } else if (faction === Faction.Xenovir) {
    if (kind === BuildingKind.CommandHQ) return 'xenovir_hq';
    if (kind === BuildingKind.GestationPolyp) return 'xenovir_polyp';
    if (kind === BuildingKind.ChrysalisPit) return 'xenovir_pit';
    if (kind === BuildingKind.BloomTendril) return 'xenovir_tendril';
    if (kind === BuildingKind.XenovirSpine) return 'xenovir_spine';
    if (kind === BuildingKind.XenovirSupplyNode) return 'xenovir_node';
  }
  return null;
}

/** GLB height at scale 1. Multiplied by building.radius (normalized extent 2.0). */
export const BUILDING_GLB_HEIGHT: Record<string, number> = {
  vanguard_hq: 1.42,
  vanguard_armory: 0.95,
  vanguard_gantry: 1.374,
  axiom_hq: 1.586,
  axiom_compiler: 1.398,
  axiom_forge: 1.744,
  axiom_pylon: 1.432,
  xenovir_tendril: 2.0,
  xenovir_hq: 1.084,
  xenovir_polyp: 1.493,
  xenovir_pit: 0.732,
  axiom_sentinel: 2.03,
  vanguard_bastion: 1.38,
  xenovir_spine: 2.38,
  vanguard_depot: 0.946,
  axiom_capacitor: 1.582,
  xenovir_node: 1.529,
};

export function buildingHpOffset(kind: number, faction: number, radius: number): number {
  const key = buildingModelKey(faction, kind);
  const glbH = key ? BUILDING_GLB_HEIGHT[key] : undefined;
  if (glbH) return glbH * radius + 0.28;
  if (kind === BuildingKind.SiphonPylon) return 2.15;
  if (kind === BuildingKind.BloomTendril) return 1.85;
  return radius * 0.9 + 0.4;
}

/** Cyan inlays and lightning arcs are emissive FX; they should not cast or receive shadows. */
export function isAxiomForgeFxMesh(mesh: THREE.Mesh): boolean {
  let node: THREE.Object3D | null = mesh;
  while (node) {
    if (/^AxiomForge_(?:.+Cyan|Lightning)$/.test(node.name)) return true;
    node = node.parent;
  }
  const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
  return mats.some((mat) => typeof mat?.name === 'string' && mat.name.startsWith('Axiom_Cyan'));
}


export const _forgeUp = new THREE.Vector3(0, 1, 0);
export const _forgeAxisZ = new THREE.Vector3(0, 0, 1);
export const _forgeCurNormal = new THREE.Vector3();
export const _forgeOpenNormal = new THREE.Vector3();
export const _forgeTargetDir = new THREE.Vector3();
export const _forgeQOrbit = new THREE.Quaternion();
export const _forgeQSpin = new THREE.Quaternion();
export const _forgeQActive = new THREE.Quaternion();
export const _forgeQOpen = new THREE.Quaternion();
export const _forgeQAlign = new THREE.Quaternion();
export const _forgeQFinal = new THREE.Quaternion();
export const _forgeQIdentity = new THREE.Quaternion();
export const _forgeQWardenSpin = new THREE.Quaternion();
export const _forgeQWardenTilt = new THREE.Quaternion();
export const _forgeQWardenYaw = new THREE.Quaternion();
export const _forgeQWarden = new THREE.Quaternion();

export function buildingHpBarWidth(kind: number): number {
  if (kind === BuildingKind.CommandHQ) return 62;
  if (
    kind === BuildingKind.DropArmory ||
    kind === BuildingKind.StriderGantry ||
    kind === BuildingKind.ChassisCompiler ||
    kind === BuildingKind.SingularityForge ||
    kind === BuildingKind.GestationPolyp ||
    kind === BuildingKind.ChrysalisPit
  ) {
    return 44;
  }
  if (
    kind === BuildingKind.AxiomSentinel ||
    kind === BuildingKind.VanguardBastion ||
    kind === BuildingKind.XenovirSpine ||
    kind === BuildingKind.VanguardSupplyDepot ||
    kind === BuildingKind.AxiomSupplyCapacitor ||
    kind === BuildingKind.XenovirSupplyNode
  ) {
    return 36;
  }
  return 28;
}

export const RESOURCE_MODEL_PATHS: Record<number, string> = {
  [ResourceKind.Alloy]: '/assets/models/resource_ferrite_alloy.glb',
  [ResourceKind.Flux]: '/assets/models/resource_plasma_flux.glb',
  [ResourceKind.Resonance]: '/assets/models/resource_resonance_crystal.glb',
};

export const HARVEST_MODEL_PATHS: Record<string, string> = {
  vanguard_ferrite: '/assets/models/harvest/vanguard_cargo_ferrite.glb',
  vanguard_plasma: '/assets/models/harvest/vanguard_rig_plasma.glb',
  vanguard_resonance: '/assets/models/harvest/vanguard_rig_resonance.glb',
  axiom_harvest: '/assets/models/harvest/axiom_rig_harvest.glb',
  xenovir_harvest: '/assets/models/harvest/xenovir_rig_harvest.glb',
};

export const FACTION_UNIT_KINDS: Record<number, number[]> = {
  [Faction.Vanguard]: [UnitKind.Ranger, UnitKind.Aegis, UnitKind.Valkyrie, UnitKind.Vulcan, UnitKind.Argus, UnitKind.ScavengerRig],
  [Faction.Axiom]: [UnitKind.VectorDrone, UnitKind.Tessera, UnitKind.NaniteWeaver, UnitKind.PrismObelisk, UnitKind.SanctumWarden, UnitKind.RazorMite, UnitKind.FabricatorDrone],
  [Faction.Xenovir]: [UnitKind.NyxLasher, UnitKind.VesperSlinger, UnitKind.MawLeviathan, UnitKind.VeilCantor, UnitKind.UmbraBombard, UnitKind.SporeForager],
};

export const FACTION_BUILDING_KEYS: Record<number, string[]> = {
  [Faction.Vanguard]: ['vanguard_hq', 'vanguard_armory', 'vanguard_gantry', 'vanguard_bastion', 'vanguard_depot'],
  [Faction.Axiom]: ['axiom_hq', 'axiom_compiler', 'axiom_forge', 'axiom_pylon', 'axiom_sentinel', 'axiom_capacitor'],
  [Faction.Xenovir]: ['xenovir_hq', 'xenovir_polyp', 'xenovir_pit', 'xenovir_tendril', 'xenovir_spine', 'xenovir_node'],
};

export const FACTION_HARVEST_KEYS: Record<number, string[]> = {
  [Faction.Vanguard]: ['vanguard_ferrite', 'vanguard_plasma', 'vanguard_resonance'],
  [Faction.Axiom]: ['axiom_harvest'],
  [Faction.Xenovir]: ['xenovir_harvest'],
};

export const ALL_FACTIONS = [Faction.Vanguard, Faction.Axiom, Faction.Xenovir];
export const LEVEL_GLB_URL = '/assets/levels/sector09.glb';
export const SKYBOX_URL = '/assets/textures/sector09/sector09_skybox.png';

