import * as THREE from 'three';
import { GLTFLoader, type GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import {
  ArenaBounds,
  BUILDING_STRIDE,
  BuildingKind,
  EVENT_STRIDE,
  Faction,
  isHarvesterKind,
  LINK_STRIDE,
  OBSTACLE_STRIDE,
  PROJ_STRIDE,
  RESOURCE_STRIDE,
  ResourceKind,
  SimEventKind,
  TRAIN_QUEUE_CAP,
  UNIT_STRIDE,
  UnitKind,
  ZONE_STRIDE,
  ZoneKind,
  ORDER_QUEUE_STRIDE,
} from './simBridge';

export interface RenderedResourceInfo {
  id: number;
  kind: number;
  x: number;
  y: number;
  z: number;
  radius: number;
  amountRatio: number;
  claimedBy: number;
}

export interface RenderedBuildingInfo {
  id: number;
  team: number;
  faction: number;
  kind: number;
  x: number;
  y: number;
  z: number;
  radius: number;
  hpRatio: number;
  shieldRatio: number;
  targetNodeId: number;
  trainProgress: number;
  queueLen: number;
  activeTrainKind: number;
  queue: number[];
  constructProgress: number;
  rallySet: boolean;
  rallyX: number;
  rallyY: number;
  rallyNodeId: number;
  builderId: number;
}

export interface RenderedUnitInfo {
  id: number;
  team: number;
  kind: number;
  x: number;
  y: number;
  z: number;
  radius: number;
  hpRatio: number;
  shieldRatio: number;
  buffActive: boolean;
  abilityCdRatio: number;
  formMode: number;
  meshLinks: number;
}

export interface RenderedObstacleInfo {
  x: number;
  y: number;
  radius: number;
}

export interface RenderedZoneInfo {
  kind: number;
  team: number;
  x: number;
  y: number;
  radius: number;
}

interface UnitVisual {
  root: THREE.Group;
  modelRoot: THREE.Object3D;
  legL?: THREE.Object3D;
  legR?: THREE.Object3D;
  weapon?: THREE.Object3D;
  turret?: THREE.Object3D;
  shieldNode?: THREE.Object3D;
  coreNode?: THREE.Object3D;
  ringNode?: THREE.Object3D;
  platesNode?: THREE.Object3D;
  clawL?: THREE.Object3D;
  clawR?: THREE.Object3D;
  sacNode?: THREE.Object3D;
  ventsNode?: THREE.Object3D;
  cargoMesh?: THREE.Mesh;
  harvesterRig?: {
    vanguard?: {
      ferriteCargo: THREE.Group;
      ferriteChunks: THREE.Object3D[];
      drillGlow: THREE.Mesh;
      plasmaTank: THREE.Object3D;
      plasmaFluid?: THREE.Mesh;
      plasmaShroud: THREE.Object3D;
      resonanceCage: THREE.Object3D;
      resonanceShards: THREE.Object3D[];
      resonanceGrapple: THREE.Object3D;
    };
    axiom?: {
      ferriteHalo: THREE.Object3D;
      ferriteBeamLCore: THREE.Mesh;
      ferriteBeamLGlow: THREE.Mesh;
      ferriteBeamRCore: THREE.Mesh;
      ferriteBeamRGlow: THREE.Mesh;
      ferriteFlareL: THREE.Mesh;
      ferriteFlareR: THREE.Mesh;
      ferriteStream: THREE.Group;
      plasmaRings: THREE.Object3D;
      plasmaVortex: THREE.Mesh;
      resonancePrism: THREE.Object3D;
      resonanceLattice: THREE.LineSegments;
      resonanceArcMagenta: THREE.Line;
      resonanceArcCyan: THREE.Line;
      resonanceSpireFlare: THREE.Mesh;
    };
    xenovir?: {
      abdomenGlow: THREE.Object3D;
      abdomenMat: THREE.MeshStandardMaterial;
      acidPool: THREE.Mesh;
      acidStream: THREE.Mesh;
      gillGlow: THREE.Object3D;
      plasmaColumn: THREE.Mesh;
      dorsalGlow: THREE.Mesh;
      tendrilL: THREE.Mesh;
      tendrilR: THREE.Mesh;
    };
  };
  harvestFill: number;
  /** 0..1 blend for Axiom/Xenovir sliding onto a Flux vent while harvesting. */
  harvestPose: number;
  harvestAnchor?: { x: number; y: number; z: number; radius: number; amountRatio: number };
  selRing: THREE.Mesh;
  holdRing: THREE.Mesh;
  buffHalo: THREE.Mesh;
  flashTargets: THREE.Mesh[];
  flashRestoreMats: (THREE.Material | THREE.Material[])[];
  flashTimer: number;
  lastHealth: number;
  team: number;
  kind: number;
  recoil: number;
  mixer?: THREE.AnimationMixer;
  actions?: {
    idle?: THREE.AnimationAction;
    walk?: THREE.AnimationAction;
    attack?: THREE.AnimationAction;
  };
  activeActionName?: string;
  visualHeight: number;
  /** Uniform scale applied to the unit mesh, and the offset that recenters it. */
  bodyFit: number;
  bodyOffset: THREE.Vector3;
  visualFacing: number;
  facingReady: boolean;
  prevAnimState: number;
  brace: number;
  shotAge: number;
  attackHold: number;
  aimYaw: number;
  hasAim: boolean;
  muzzleFlash?: THREE.Mesh;
}

interface ProjVisual {
  group: THREE.Group;
  halo: THREE.Sprite;
  tail: THREE.Mesh;
  core: THREE.Mesh;
}

interface FxBeam {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  baseScale: number;
}

interface FxTracer {
  group: THREE.Group;
  life: number;
  maxLife: number;
  baseScale: number;
}

interface FxLightning {
  line: THREE.Line;
  life: number;
  maxLife: number;
}

interface FxRing {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
}

interface FxBurst {
  mesh: THREE.Mesh;
  vx: number;
  vy: number;
  vz: number;
  gravity: number;
  life: number;
  maxLife: number;
  baseScale: number;
}

interface FxFlash {
  sprite: THREE.Sprite;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
}

interface FxDome {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
}

interface FxSlash {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  spin: number;
  startScale: number;
  endScale: number;
}

interface FxSmoke {
  sprite: THREE.Sprite;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
  rise: number;
}

interface PooledLight {
  light: THREE.PointLight;
  life: number;
  maxLife: number;
  baseIntensity: number;
}

interface HpBarDom {
  root: HTMLDivElement;
  shieldFill: HTMLDivElement;
  hpFill: HTMLDivElement;
}

/** Horizontal extent, in world units, so units read at SC2 scale next to a 5.24-wide HQ. */
const UNIT_TARGET_WIDTH: Record<number, number> = {
  [UnitKind.Ranger]: 0.7,
  [UnitKind.Aegis]: 1.05,
  [UnitKind.Valkyrie]: 1.55,
  [UnitKind.VectorDrone]: 0.78,
  [UnitKind.Tessera]: 1.02,
  [UnitKind.NaniteWeaver]: 1.42,
  [UnitKind.RazorMite]: 0.42,
  [UnitKind.NyxLasher]: 0.74,
  [UnitKind.VesperSlinger]: 1.0,
  [UnitKind.MawLeviathan]: 2.43,
  [UnitKind.ScavengerRig]: 1.17,
  [UnitKind.FabricatorDrone]: 1.14,
  [UnitKind.SporeForager]: 1.17,
};

type AttackStyle = 'ranged' | 'heavy' | 'melee' | 'hover';

interface AttackPose {
  x: number;
  y: number;
  pitch: number;
  roll: number;
}

function attackStyleForKind(kind: number): AttackStyle {
  if (kind === UnitKind.Valkyrie || kind === UnitKind.Aegis) return 'heavy';
  if (kind === UnitKind.NyxLasher || kind === UnitKind.RazorMite || kind === UnitKind.MawLeviathan) {
    return 'melee';
  }
  if (
    kind === UnitKind.VectorDrone ||
    kind === UnitKind.Tessera ||
    kind === UnitKind.NaniteWeaver ||
    kind === UnitKind.VesperSlinger
  ) {
    return 'hover';
  }
  return 'ranged';
}

function attackHoldDuration(kind: number): number {
  const style = attackStyleForKind(kind);
  if (style === 'heavy') return 0.58;
  if (style === 'melee') return 0.34;
  if (style === 'hover') return 0.44;
  return 0.38;
}

function lerpAngle(from: number, to: number, t: number): number {
  let delta = to - from;
  while (delta > Math.PI) delta -= Math.PI * 2;
  while (delta < -Math.PI) delta += Math.PI * 2;
  return from + delta * t;
}

function sampleAttackPose(kind: number, brace: number, shotAge: number): AttackPose {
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

function factionForUnitKind(kind: number): number {
  if (kind <= UnitKind.Valkyrie || kind === UnitKind.ScavengerRig) return Faction.Vanguard;
  if (kind <= UnitKind.RazorMite || kind === UnitKind.FabricatorDrone) return Faction.Axiom;
  return Faction.Xenovir;
}

function muzzleColorForKind(kind: number): number {
  const faction = factionForUnitKind(kind);
  if (faction === Faction.Vanguard) return 0xffe2a0;
  if (faction === Faction.Axiom) return 0x62f4ff;
  return 0x2df5c8;
}

const MODEL_PATHS: Record<number, string> = {
  [UnitKind.Ranger]: '/assets/models/vanguard_ranger.glb',
  [UnitKind.Aegis]: '/assets/models/vanguard_aegis.glb',
  [UnitKind.Valkyrie]: '/assets/models/vanguard_valkyrie.glb',
  [UnitKind.VectorDrone]: '/assets/models/axiom_vector.glb',
  [UnitKind.Tessera]: '/assets/models/axiom_tessera.glb',
  [UnitKind.NaniteWeaver]: '/assets/models/axiom_weaver.glb',
  [UnitKind.RazorMite]: '/assets/models/axiom_mite.glb',
  [UnitKind.NyxLasher]: '/assets/models/xenovir_nyx.glb',
  [UnitKind.VesperSlinger]: '/assets/models/xenovir_vesper.glb',
  [UnitKind.MawLeviathan]: '/assets/models/xenovir_maw.glb',
  [UnitKind.ScavengerRig]: '/assets/models/vanguard_scavenger.glb',
  [UnitKind.FabricatorDrone]: '/assets/models/axiom_fabricator.glb',
  [UnitKind.SporeForager]: '/assets/models/xenovir_forager.glb',
};

type TrainBayStyle = 'gantry' | 'hologram' | 'cocoon';

interface TrainBayConfig {
  /** Normalized offset relative to building radius: [forwardX, upY, sideZ]. */
  offset: [number, number, number];
  scaleMul: number;
  style: TrainBayStyle;
}

const BUILDING_TRAIN_BAYS: Record<string, TrainBayConfig> = {
  vanguard_gantry: { offset: [0.0, 0.22, 0.0], scaleMul: 1.0, style: 'gantry' },
  vanguard_armory: { offset: [0.42, 0.08, 0.0], scaleMul: 0.92, style: 'gantry' },
  vanguard_hq: { offset: [0.76, 0.08, 0.0], scaleMul: 0.85, style: 'gantry' },
  axiom_forge: { offset: [0.0, 0.28, 0.0], scaleMul: 0.96, style: 'hologram' },
  axiom_compiler: { offset: [0.36, 0.16, 0.0], scaleMul: 0.9, style: 'hologram' },
  axiom_hq: { offset: [0.68, 0.18, 0.0], scaleMul: 0.84, style: 'hologram' },
  xenovir_pit: { offset: [0.0, 0.16, 0.0], scaleMul: 0.92, style: 'cocoon' },
  xenovir_polyp: { offset: [0.34, 0.12, 0.0], scaleMul: 0.9, style: 'cocoon' },
  xenovir_hq: { offset: [0.66, 0.14, 0.0], scaleMul: 0.85, style: 'cocoon' },
};

interface BuildingTrainPreview {
  kind: number;
  style: TrainBayStyle;
  root: THREE.Group;
  solidModel: THREE.Object3D;
  upperModel?: THREE.Object3D;
  upperShaderMat?: THREE.ShaderMaterial;
  scanRing: THREE.Mesh;
  scanFlare?: THREE.Sprite;
  scanCoreDisc?: THREE.Mesh;
  basePadRing?: THREE.Mesh;
  baseGlowDisc?: THREE.Mesh;
  projectionBeam?: THREE.Mesh;
  motes?: THREE.Points;
  moteSeeds?: Float32Array;
  cocoon?: THREE.Mesh;
  clipPlane: THREE.Plane;
  upperClipPlane: THREE.Plane;
  baseModelY: number;
  modelHeight: number;
  sparkTimer: number;
}

const BUILDING_MODEL_PATHS: Record<string, string> = {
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
};

function buildingModelKey(faction: number, kind: number): string | null {
  if (faction === Faction.Vanguard) {
    if (kind === BuildingKind.CommandHQ) return 'vanguard_hq';
    if (kind === BuildingKind.DropArmory) return 'vanguard_armory';
    if (kind === BuildingKind.StriderGantry) return 'vanguard_gantry';
  } else if (faction === Faction.Axiom) {
    if (kind === BuildingKind.CommandHQ) return 'axiom_hq';
    if (kind === BuildingKind.ChassisCompiler) return 'axiom_compiler';
    if (kind === BuildingKind.SingularityForge) return 'axiom_forge';
    if (kind === BuildingKind.SiphonPylon) return 'axiom_pylon';
  } else if (faction === Faction.Xenovir) {
    if (kind === BuildingKind.CommandHQ) return 'xenovir_hq';
    if (kind === BuildingKind.GestationPolyp) return 'xenovir_polyp';
    if (kind === BuildingKind.ChrysalisPit) return 'xenovir_pit';
    if (kind === BuildingKind.BloomTendril) return 'xenovir_tendril';
  }
  return null;
}

/** GLB height at scale 1. Multiplied by building.radius (normalized extent 2.0). */
const BUILDING_GLB_HEIGHT: Record<string, number> = {
  vanguard_hq: 1.42,
  vanguard_armory: 0.927,
  vanguard_gantry: 1.374,
  axiom_hq: 1.586,
  axiom_compiler: 1.398,
  axiom_forge: 1.744,
  axiom_pylon: 1.432,
  xenovir_tendril: 2.0,
  xenovir_hq: 1.084,
  xenovir_polyp: 1.493,
  xenovir_pit: 0.732,
};

function buildingHpOffset(kind: number, faction: number, radius: number): number {
  const key = buildingModelKey(faction, kind);
  const glbH = key ? BUILDING_GLB_HEIGHT[key] : undefined;
  if (glbH) return glbH * radius + 0.28;
  if (kind === BuildingKind.SiphonPylon) return 2.15;
  if (kind === BuildingKind.BloomTendril) return 1.85;
  return radius * 0.9 + 0.4;
}

/** Cyan inlays and lightning arcs are emissive FX; they should not cast or receive shadows. */
function isAxiomForgeFxMesh(mesh: THREE.Mesh): boolean {
  let node: THREE.Object3D | null = mesh;
  while (node) {
    if (/^AxiomForge_(?:.+Cyan|Lightning)$/.test(node.name)) return true;
    node = node.parent;
  }
  const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
  return mats.some((mat) => typeof mat?.name === 'string' && mat.name.startsWith('Axiom_Cyan'));
}

function buildingHpBarWidth(kind: number): number {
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
  return 28;
}

const RESOURCE_MODEL_PATHS: Record<number, string> = {
  [ResourceKind.Alloy]: '/assets/models/resource_ferrite_alloy.glb',
  [ResourceKind.Flux]: '/assets/models/resource_plasma_flux.glb',
  [ResourceKind.Resonance]: '/assets/models/resource_resonance_crystal.glb',
};

const HARVEST_MODEL_PATHS: Record<string, string> = {
  vanguard_ferrite: '/assets/models/harvest/vanguard_cargo_ferrite.glb',
  vanguard_plasma: '/assets/models/harvest/vanguard_rig_plasma.glb',
  vanguard_resonance: '/assets/models/harvest/vanguard_rig_resonance.glb',
  axiom_harvest: '/assets/models/harvest/axiom_rig_harvest.glb',
  xenovir_harvest: '/assets/models/harvest/xenovir_rig_harvest.glb',
};

const FACTION_UNIT_KINDS: Record<number, number[]> = {
  [Faction.Vanguard]: [UnitKind.Ranger, UnitKind.Aegis, UnitKind.Valkyrie, UnitKind.ScavengerRig],
  [Faction.Axiom]: [UnitKind.VectorDrone, UnitKind.Tessera, UnitKind.NaniteWeaver, UnitKind.RazorMite, UnitKind.FabricatorDrone],
  [Faction.Xenovir]: [UnitKind.NyxLasher, UnitKind.VesperSlinger, UnitKind.MawLeviathan, UnitKind.SporeForager],
};

const FACTION_BUILDING_KEYS: Record<number, string[]> = {
  [Faction.Vanguard]: ['vanguard_hq', 'vanguard_armory', 'vanguard_gantry'],
  [Faction.Axiom]: ['axiom_hq', 'axiom_compiler', 'axiom_forge', 'axiom_pylon'],
  [Faction.Xenovir]: ['xenovir_hq', 'xenovir_polyp', 'xenovir_pit', 'xenovir_tendril'],
};

const FACTION_HARVEST_KEYS: Record<number, string[]> = {
  [Faction.Vanguard]: ['vanguard_ferrite', 'vanguard_plasma', 'vanguard_resonance'],
  [Faction.Axiom]: ['axiom_harvest'],
  [Faction.Xenovir]: ['xenovir_harvest'],
};

const ALL_FACTIONS = [Faction.Vanguard, Faction.Axiom, Faction.Xenovir];
const LEVEL_GLB_URL = '/assets/levels/sector09.glb';
const SKYBOX_URL = '/assets/textures/sector09/sector09_skybox.png';

export interface AssetLoadTick {
  phase: 'map' | 'models';
  filesLoaded: number;
  filesTotal: number;
  bytesLoaded: number;
  bytesTotal: number;
  modelFilesLoaded: number;
  modelFilesTotal: number;
}

interface FileProgress {
  loaded: number;
  total: number;
  done: boolean;
}

/** Tuned Axiom HQ crystal colors from the isolated Consensus Spire viewer. */
const AXIOM_HQ_CRYSTAL = {
  coreColor: '#72f8ff',
  midColor: '#14b4e8',
  edgeColor: '#06569c',
  ridgeColor: '#c8ffff',
  coreBoost: 1.58,
} as const;

function addBarycentricCoords(geom: THREE.BufferGeometry): THREE.BufferGeometry {
  const nonIdx = geom.index ? geom.toNonIndexed() : geom.clone();
  const count = nonIdx.attributes.position.count;
  const bary = new Float32Array(count * 3);
  for (let i = 0; i < count; i += 3) {
    bary[(i + 0) * 3 + 0] = 1;
    bary[(i + 0) * 3 + 1] = 0;
    bary[(i + 0) * 3 + 2] = 0;
    bary[(i + 1) * 3 + 0] = 0;
    bary[(i + 1) * 3 + 1] = 1;
    bary[(i + 1) * 3 + 2] = 0;
    bary[(i + 2) * 3 + 0] = 0;
    bary[(i + 2) * 3 + 1] = 0;
    bary[(i + 2) * 3 + 2] = 1;
  }
  nonIdx.setAttribute('aBary', new THREE.BufferAttribute(bary, 3));
  nonIdx.computeVertexNormals();
  return nonIdx;
}

function createAxiomHqCrystalAuraTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  const gradient = ctx.createRadialGradient(128, 128, 4, 128, 128, 124);
  gradient.addColorStop(0.0, 'rgba(90, 245, 255, 0.30)');
  gradient.addColorStop(0.32, 'rgba(28, 210, 250, 0.15)');
  gradient.addColorStop(0.68, 'rgba(15, 160, 220, 0.06)');
  gradient.addColorStop(1.0, 'rgba(0, 100, 180, 0.0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createAxiomHqCrystalLayers(crystalNode: THREE.Object3D, auraTex: THREE.CanvasTexture): void {
  const backMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.BackSide,
    uniforms: {
      uDeepColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.edgeColor) },
      uMidColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.midColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.ridgeColor) },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vBary = aBary;
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uDeepColor;
      uniform vec3 uMidColor;
      uniform vec3 uRidgeColor;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vec3 N = normalize(cross(dFdx(vWorldPos), dFdy(vWorldPos)));
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        vec3 col = mix(uDeepColor, uMidColor, 0.25 + 0.60 * ndv);
        gl_FragColor = vec4(col, 0.92);
      }
    `,
  });

  const frontMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: true,
    fog: false,
    side: THREE.FrontSide,
    uniforms: {
      uCoreColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.coreColor) },
      uMidColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.midColor) },
      uEdgeColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.edgeColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.ridgeColor) },
      uCoreBoost: { value: AXIOM_HQ_CRYSTAL.coreBoost },
      uLightDir: { value: new THREE.Vector3(0.45, 0.55, 0.70).normalize() },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vBary = aBary;
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vCenterWorld = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
        vWorldScale = length(modelMatrix[0].xyz);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uCoreColor;
      uniform vec3 uMidColor;
      uniform vec3 uEdgeColor;
      uniform vec3 uRidgeColor;
      uniform float uCoreBoost;
      uniform vec3 uLightDir;
      varying vec3 vBary;
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vec3 N = normalize(cross(dFdx(vWorldPos), dFdy(vWorldPos)));
        vec3 V = normalize(cameraPosition - vWorldPos);
        float NdotV = clamp(abs(dot(N, V)), 0.0, 1.0);
        float NdotL = clamp(dot(N, uLightDir), 0.0, 1.0);
        float NdotL2 = clamp(dot(N, normalize(vec3(-0.70, 0.30, 0.65))), 0.0, 1.0);
        float NdotL3 = clamp(dot(N, normalize(vec3(0.15, -0.75, 0.64))), 0.0, 1.0);

        float facetShade = 0.24 + 0.82 * NdotL + 0.20 * NdotL2 + 0.24 * NdotL3;

        vec3 rel = vWorldPos - vCenterWorld;
        vec3 perp = rel - V * dot(rel, V);
        float s = max(vWorldScale, 0.0001);
        float rx = perp.x / (0.115 * s);
        float ry = (perp.y + 0.015 * s) / (0.185 * s);
        float rz = perp.z / (0.115 * s);
        float coreMask = exp(-2.3 * (rx * rx + ry * ry + rz * rz));

        vec3 body = mix(uEdgeColor, uMidColor, smoothstep(0.05, 0.85, NdotV * 0.52 + NdotL * 0.48));
        body *= facetShade;
        body = mix(body, uCoreColor * uCoreBoost, clamp(coreMask * 0.92, 0.0, 0.92));

        vec3 d = fwidth(vBary);
        vec3 sharpEdge = smoothstep(vec3(0.0), d * 1.35, vBary);
        float ridgeSharp = 1.0 - min(min(sharpEdge.x, sharpEdge.y), sharpEdge.z);
        float frontWeight = smoothstep(0.25, 0.85, NdotV);

        vec3 H = normalize(uLightDir + V);
        float spec = pow(max(dot(N, H), 0.0), 36.0) * 0.85;
        float fresnel = pow(1.0 - NdotV, 2.5) * 0.30;

        vec3 finalCol = body + uRidgeColor * (ridgeSharp * 0.44 * frontWeight + spec * 0.75 + fresnel * 0.85);
        float alpha = mix(0.68, 0.96, clamp(coreMask * 0.60 + (1.0 - NdotV) * 0.45, 0.0, 1.0));
        gl_FragColor = vec4(finalCol, alpha);
      }
    `,
  });

  const coreHaloMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    depthTest: true,
    fog: false,
    blending: THREE.AdditiveBlending,
    side: THREE.FrontSide,
    uniforms: {
      uCoreColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.coreColor) },
      uBoost: { value: AXIOM_HQ_CRYSTAL.coreBoost * 0.24 },
    },
    vertexShader: `
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vCenterWorld = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
        vWorldScale = length(modelMatrix[0].xyz);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uCoreColor;
      uniform float uBoost;
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 rel = vWorldPos - vCenterWorld;
        vec3 perp = rel - V * dot(rel, V);
        float s = max(vWorldScale, 0.0001);
        float rx = perp.x / (0.095 * s);
        float ry = (perp.y + 0.015 * s) / (0.155 * s);
        float rz = perp.z / (0.095 * s);
        float g = exp(-3.2 * (rx * rx + ry * ry + rz * rz));
        gl_FragColor = vec4(uCoreColor * uBoost * g, g);
      }
    `,
  });

  const origMeshes: THREE.Mesh[] = [];
  crystalNode.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) origMeshes.push(child as THREE.Mesh);
  });
  for (const cm of origMeshes) {
    const baryGeom = addBarycentricCoords(cm.geometry);
    cm.geometry = baryGeom;
    cm.material = frontMat;
    cm.castShadow = false;
    cm.receiveShadow = false;
    cm.renderOrder = 2;
    cm.userData.axiomHqOwned = true;

    const backMesh = new THREE.Mesh(baryGeom, backMat);
    backMesh.renderOrder = 1;
    backMesh.userData.axiomHqOwned = true;
    cm.add(backMesh);

    const innerCore = new THREE.Mesh(baryGeom, coreHaloMat);
    innerCore.scale.setScalar(1.01);
    innerCore.renderOrder = 3;
    innerCore.userData.axiomHqOwned = true;
    cm.add(innerCore);

    const auraSprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: auraTex,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        depthTest: true,
        fog: false,
      }),
    );
    auraSprite.scale.set(0.64, 0.84, 1.0);
    auraSprite.renderOrder = 4;
    auraSprite.userData.axiomHqOwned = true;
    cm.add(auraSprite);
  }
}

/** Isolated Chassis Compiler viewer crystal colors / blending. */
const AXIOM_COMPILER_CRYSTAL = {
  coreColor: '#9cfbff',
  midColor: '#28c8f5',
  edgeColor: '#0d6eb8',
  ridgeColor: '#c8ffff',
  frontRidgeColor: '#e2ffff',
  coreBoost: 1.55,
} as const;

function createAxiomCompilerCrystalAuraTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  const gradient = ctx.createRadialGradient(128, 128, 4, 128, 128, 124);
  gradient.addColorStop(0.0, 'rgba(120, 250, 255, 0.36)');
  gradient.addColorStop(0.35, 'rgba(36, 215, 255, 0.16)');
  gradient.addColorStop(0.70, 'rgba(18, 165, 230, 0.05)');
  gradient.addColorStop(1.0, 'rgba(0, 100, 180, 0.0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createAxiomCompilerCrystalLayers(crystalNode: THREE.Object3D, auraTex: THREE.CanvasTexture): void {
  const backMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.BackSide,
    uniforms: {
      uDeepColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.edgeColor) },
      uMidColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.midColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.ridgeColor) },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      void main() {
        vBary = aBary;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uDeepColor;
      uniform vec3 uMidColor;
      uniform vec3 uRidgeColor;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      void main() {
        vec3 N = normalize(cross(dFdx(vWorldPos), dFdy(vWorldPos)));
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        vec3 d = fwidth(vBary);
        vec3 a3 = smoothstep(vec3(0.0), d * 1.4, vBary);
        float edge = 1.0 - min(min(a3.x, a3.y), a3.z);
        vec3 col = mix(uDeepColor, uMidColor, 0.30 + 0.55 * ndv);
        col = mix(col, uRidgeColor, edge * 0.45);
        gl_FragColor = vec4(col, 0.42);
      }
    `,
  });

  const frontMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.FrontSide,
    uniforms: {
      uCoreColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.coreColor) },
      uMidColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.midColor) },
      uEdgeColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.edgeColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.frontRidgeColor) },
      uCoreBoost: { value: AXIOM_COMPILER_CRYSTAL.coreBoost },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vBary = aBary;
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uCoreColor;
      uniform vec3 uMidColor;
      uniform vec3 uEdgeColor;
      uniform vec3 uRidgeColor;
      uniform float uCoreBoost;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vec3 N = normalize(cross(dFdx(vWorldPos), dFdy(vWorldPos)));
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        float fres = pow(1.0 - ndv, 2.0);

        vec3 d = fwidth(vBary);
        vec3 a3 = smoothstep(vec3(0.0), d * 1.7, vBary);
        float ridge = 1.0 - min(min(a3.x, a3.y), a3.z);

        float rDist = length(vec3(vLocalPos.x * 1.15, vLocalPos.y * 0.72, vLocalPos.z * 1.15));
        float core = exp(-rDist * rDist * 48.0);

        float scan = 0.94 + 0.06 * sin(vLocalPos.y * 140.0);

        vec3 col = mix(uEdgeColor, uMidColor, 0.35 + 0.65 * ndv);
        col = mix(col, uCoreColor * uCoreBoost, core * 0.65);
        col += uMidColor * fres * 0.42;
        col = mix(col, uRidgeColor * 1.55, ridge * 0.82);
        col *= scan;

        float alpha = clamp(0.24 + 0.24 * fres + 0.26 * core + 0.38 * ridge, 0.0, 0.84);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });

  const meshes: THREE.Mesh[] = [];
  crystalNode.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) meshes.push(child as THREE.Mesh);
  });
  for (const cm of meshes) {
    const baryGeom = addBarycentricCoords(cm.geometry);
    cm.geometry = baryGeom;
    cm.material = frontMat;
    cm.castShadow = false;
    cm.receiveShadow = false;
    cm.renderOrder = 2;
    cm.userData.axiomCompilerOwned = true;

    const backMesh = new THREE.Mesh(baryGeom, backMat);
    backMesh.renderOrder = 1;
    backMesh.userData.axiomCompilerOwned = true;
    cm.add(backMesh);

    const auraSprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: auraTex,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        depthTest: true,
        fog: false,
      }),
    );
    auraSprite.scale.set(0.58, 0.72, 1.0);
    auraSprite.renderOrder = 3;
    auraSprite.userData.axiomCompilerOwned = true;
    cm.add(auraSprite);
  }
}

function createAxiomCompilerHoloRingMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uMidColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.midColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.frontRidgeColor) },
      uCoreColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.coreColor) },
    },
    vertexShader: `
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uMidColor;
      uniform vec3 uRidgeColor;
      uniform vec3 uCoreColor;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;
      void main() {
        vec3 N = normalize(vWorldNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        float fres = pow(1.0 - ndv, 1.65);
        float scan = 0.92 + 0.08 * sin(vLocalPos.y * 140.0 + vLocalPos.x * 36.0);
        vec3 col = mix(uMidColor, uRidgeColor, 0.28 + 0.72 * fres);
        col = mix(col, uCoreColor, fres * 0.35);
        col *= scan * 1.28;
        float alpha = clamp(0.34 + 0.52 * fres, 0.0, 0.90);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function applyAxiomCompilerHoloRings(ringsNode: THREE.Object3D): void {
  const mat = createAxiomCompilerHoloRingMaterial();
  const meshes: THREE.Mesh[] = [];
  ringsNode.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) meshes.push(child as THREE.Mesh);
  });
  for (const mesh of meshes) {
    mesh.geometry = mesh.geometry.clone();
    mesh.material = mat;
    mesh.castShadow = false;
    mesh.receiveShadow = false;
    mesh.renderOrder = 2;
    mesh.userData.axiomCompilerOwned = true;
  }
}

/** Isolated Siphon Pylon viewer jewel-crystal colors. */
const AXIOM_PYLON_CRYSTAL = {
  coreColor: '#dcffff',
  midColor: '#0e9ae4',
  edgeColor: '#053e88',
  ridgeColor: '#a8f0ff',
  coreBoost: 1.55,
} as const;

function createAxiomPylonCrystalAuraTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  const gradient = ctx.createRadialGradient(128, 128, 4, 128, 128, 124);
  gradient.addColorStop(0.0, 'rgba(55, 225, 255, 0.26)');
  gradient.addColorStop(0.35, 'rgba(36, 215, 255, 0.16)');
  gradient.addColorStop(0.70, 'rgba(18, 165, 230, 0.05)');
  gradient.addColorStop(1.0, 'rgba(0, 100, 180, 0.0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createAxiomPylonCrystalLayers(crystalNode: THREE.Object3D, auraTex: THREE.CanvasTexture): void {
  const backMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.BackSide,
    uniforms: {
      uDeepColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.edgeColor) },
      uMidColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.midColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.ridgeColor) },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      void main() {
        vBary = aBary;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uDeepColor;
      uniform vec3 uMidColor;
      uniform vec3 uRidgeColor;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      void main() {
        vec3 N = normalize(cross(dFdx(vWorldPos), dFdy(vWorldPos)));
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        vec3 d = fwidth(vBary);
        vec3 a3 = smoothstep(vec3(0.0), d * 1.4, vBary);
        float edge = 1.0 - min(min(a3.x, a3.y), a3.z);
        vec3 col = mix(uDeepColor, uMidColor, 0.30 + 0.55 * ndv);
        col = mix(col, uRidgeColor, edge * 0.45);
        gl_FragColor = vec4(col, 0.42);
      }
    `,
  });

  const frontMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.FrontSide,
    uniforms: {
      uCoreColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.coreColor) },
      uMidColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.midColor) },
      uEdgeColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.edgeColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.ridgeColor) },
      uCoreBoost: { value: AXIOM_PYLON_CRYSTAL.coreBoost },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vBary = aBary;
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uCoreColor;
      uniform vec3 uMidColor;
      uniform vec3 uEdgeColor;
      uniform vec3 uRidgeColor;
      uniform float uCoreBoost;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vec3 N = normalize(cross(dFdx(vWorldPos), dFdy(vWorldPos)));
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        float fres = pow(1.0 - ndv, 2.0);

        vec3 d = fwidth(vBary);
        vec3 a3 = smoothstep(vec3(0.0), d * 1.7, vBary);
        float ridge = 1.0 - min(min(a3.x, a3.y), a3.z);

        vec3 localV = V;
        vec3 perp = vLocalPos - localV * dot(vLocalPos, localV);
        float rRay = length(vec3(perp.x * 1.12, perp.y * 0.88, perp.z * 1.12));
        float core = exp(-rRay * rRay * 265.0);
        float midCore = exp(-rRay * rRay * 44.0);

        float fLight1 = clamp(dot(N, normalize(vec3(-0.45, 0.70, 0.55))), 0.0, 1.0);
        float fLight2 = clamp(dot(N, normalize(vec3(0.60, 0.35, 0.70))), 0.0, 1.0);
        float facetShade = 0.20 + 0.55 * fLight1 + 0.25 * fLight2;

        float vein1 = abs(sin(vLocalPos.x * 64.0 + vLocalPos.y * 42.0 + vLocalPos.z * 31.0));
        float vein2 = abs(cos(vLocalPos.x * 38.0 - vLocalPos.y * 56.0 + vLocalPos.z * 48.0));
        float sparkle = pow(vein1 * vein2, 1.4);

        vec3 col = mix(uEdgeColor, uMidColor, clamp(facetShade + 0.32 * sparkle, 0.0, 1.0));
        col = mix(col, uMidColor * 1.45, midCore * 0.65);
        col = mix(col, uCoreColor * uCoreBoost, clamp(core * 0.98, 0.0, 1.0));
        col += uMidColor * fres * 0.24;
        col = mix(col, uRidgeColor * 1.35, ridge * 0.55);

        float alpha = clamp(0.88 + 0.08 * fres + 0.12 * core, 0.0, 0.99);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });

  const meshes: THREE.Mesh[] = [];
  crystalNode.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) meshes.push(child as THREE.Mesh);
  });
  for (const cm of meshes) {
    const baryGeom = addBarycentricCoords(cm.geometry);
    cm.geometry = baryGeom;
    cm.material = frontMat;
    cm.castShadow = false;
    cm.receiveShadow = false;
    cm.renderOrder = 2;
    cm.userData.axiomPylonOwned = true;

    const backMesh = new THREE.Mesh(baryGeom, backMat);
    backMesh.renderOrder = 1;
    backMesh.userData.axiomPylonOwned = true;
    cm.add(backMesh);

    const auraSprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: auraTex,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        depthTest: true,
        fog: false,
      }),
    );
    auraSprite.scale.set(0.46, 0.58, 1.0);
    auraSprite.renderOrder = 3;
    auraSprite.userData.axiomPylonOwned = true;
    cm.add(auraSprite);
  }
}

type ResourceVisual = {
  root: THREE.Group;
  core: THREE.Object3D;
  ring?: THREE.Object3D;
  glow?: THREE.Sprite;
  vapor?: THREE.Points;
  radius: number;
  kind: number;
};

export class RtsRenderer {
  readonly scene: THREE.Scene;
  readonly camera: THREE.PerspectiveCamera;
  readonly renderer: THREE.WebGLRenderer;
  private composer: EffectComposer;
  private bloomPass: UnrealBloomPass;
  private microWearMap: THREE.CanvasTexture;

  private modelPrefabs = new Map<number, THREE.Group>();
  private modelAnimations = new Map<number, THREE.AnimationClip[]>();
  private buildingPrefabs = new Map<string, THREE.Group>();
  private axiomHqCrystalAuraTex?: THREE.CanvasTexture;
  private axiomCompilerCrystalAuraTex?: THREE.CanvasTexture;
  private axiomPylonCrystalAuraTex?: THREE.CanvasTexture;
  private resourcePrefabs = new Map<number, THREE.Group>();
  private harvestPrefabs = new Map<string, THREE.Group>();
  private plasmaSwirlTex?: THREE.CanvasTexture;
  private acidPoolTex?: THREE.CanvasTexture;
  private plasmaVaporTex?: THREE.CanvasTexture;
  private resourceGlowTex = new Map<number, THREE.CanvasTexture>();
  private levelGroup = new THREE.Group();
  private relayFloatNode?: THREE.Object3D;
  private relayArcsNode?: THREE.Object3D;
  private relayLight?: THREE.PointLight;
  private coreHaloSprite?: THREE.Sprite;
  private coreSpireMesh?: THREE.Mesh;
  private skyDome?: THREE.Mesh;
  private skyReady: Promise<void> = Promise.resolve();
  private readonly gltfLoader = new GLTFLoader();
  private readonly texLoader = new THREE.TextureLoader();
  private readonly gltfJobs = new Map<string, Promise<GLTF>>();
  private mapLoadPromise: Promise<void> | null = null;
  private sharedModelsPromise: Promise<void> | null = null;
  private mapReady = false;
  private pendingTextureLoads: Promise<void>[] = [];
  private loadFiles = new Map<string, FileProgress>();
  private loadPhase: 'map' | 'models' = 'map';
  private loadListener: ((tick: AssetLoadTick) => void) | null = null;
  private basinMistMeshes: THREE.Mesh[] = [];
  private terrainRaycastMeshes: THREE.Object3D[] = [];
  private unitVisuals = new Map<number, UnitVisual>();
  private projVisuals = new Map<number, ProjVisual>();
  private resourceGroup = new THREE.Group();
  private resourceVisuals = new Map<number, ResourceVisual>();
  private buildingGroup = new THREE.Group();
  private buildingVisuals = new Map<
    number,
    {
      root: THREE.Group;
      spin?: THREE.Object3D;
      orb?: THREE.Object3D;
      orbBaseY?: number;
      gimbalOuter?: THREE.Object3D;
      gimbalInner?: THREE.Object3D;
      baseRing: THREE.Mesh;
      footprint: THREE.Mesh;
      scaffold: THREE.Mesh;
      damageSmoke: THREE.Sprite;
      damageEmber: THREE.Sprite;
      team: number;
      kind: number;
      faction: number;
      trainPreview?: BuildingTrainPreview;
    }
  >();
  private overlayGroup = new THREE.Group();
  private overlayLines: THREE.Line[] = [];
  private overlayMarkers: THREE.Mesh[] = [];
  private placementGhost: THREE.Mesh | null = null;
  private sunLight!: THREE.DirectionalLight;
  private bounds: ArenaBounds = {
    halfW: 60,
    halfH: 42,
    basinEdgeX: 20,
    plateauEdgeX: 32,
    rampYMin: 14,
    rampYMax: 24,
  };
  private zoneGroup = new THREE.Group();
  private zoneMeshes: THREE.Mesh[] = [];
  private linkLines!: THREE.LineSegments;
  private dustPoints!: THREE.Points;

  private tracers: FxTracer[] = [];
  private lightnings: FxLightning[] = [];
  private beams: FxBeam[] = [];
  private rings: FxRing[] = [];
  private bursts: FxBurst[] = [];
  private flashes: FxFlash[] = [];
  private domes: FxDome[] = [];
  private slashes: FxSlash[] = [];
  private smokes: FxSmoke[] = [];
  private decals: FxRing[] = [];
  private pooledLights: PooledLight[] = [];
  private nextLightIdx = 0;
  private teamFactions: [number, number] = [Faction.Vanguard, Faction.Xenovir];

  private vfxGlowTex?: THREE.CanvasTexture;
  private vfxRingTex?: THREE.CanvasTexture;
  private vfxStreakTex?: THREE.CanvasTexture;
  private vfxScorchTex?: THREE.CanvasTexture;
  private vfxSlashTex?: THREE.CanvasTexture;
  private vfxHexTex?: THREE.CanvasTexture;
  private vfxChevronTex?: THREE.CanvasTexture;
  private vfxBlastPadTex?: THREE.CanvasTexture;
  private vfxPlinthTex?: THREE.CanvasTexture;
  private vfxMyceliumTex?: THREE.CanvasTexture;
  private sparkGeo = new THREE.CylinderGeometry(0.012, 0.032, 1.0, 5);
  private boltGeo = new THREE.CylinderGeometry(0.045, 0.022, 1.0, 6);
  private tailConeGeo = new THREE.ConeGeometry(0.18, 1.0, 8);
  private quadGeo = new THREE.PlaneGeometry(2, 2);
  private domeGeo = new THREE.SphereGeometry(1, 20, 14);
  private readonly upVec = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();

  private hpLayer: HTMLElement;
  private hpBars = new Map<number, HpBarDom>();
  private alwaysShowHp = false;

  camTarget = new THREE.Vector3(-46, 2.0, 0);
  camDist = 28;
  camYaw = 0;
  camPitch = THREE.MathUtils.degToRad(56);
  private screenShake = 0;

  private ringGeo = new THREE.RingGeometry(0.84, 1.0, 28);
  private thinRingGeo = new THREE.RingGeometry(0.92, 1.04, 24);
  private holdGeo = new THREE.RingGeometry(0.66, 0.78, 6);
  private shadowDiscGeo = new THREE.CircleGeometry(1, 16);
  private sphereGeo = new THREE.SphereGeometry(1, 10, 8);
  private octaGeo = new THREE.OctahedronGeometry(1, 0);
  private cylGeo = new THREE.CylinderGeometry(0.08, 0.08, 1, 8);

  private matShadowDisc = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 1.0,
    depthWrite: false,
  });
  private matHitFlash = new THREE.MeshBasicMaterial({ color: 0xeafbff });

  readonly lastRenderedUnits = new Map<number, RenderedUnitInfo>();
  readonly lastObstacles: RenderedObstacleInfo[] = [];
  readonly lastZones: RenderedZoneInfo[] = [];
  readonly lastResources = new Map<number, RenderedResourceInfo>();
  readonly lastBuildings = new Map<number, RenderedBuildingInfo>();

  constructor(canvas: HTMLCanvasElement, hpLayer: HTMLElement) {
    this.hpLayer = hpLayer;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x161e33);
    this.scene.fog = new THREE.FogExp2(0x192238, 0.0038);

    const w = canvas.clientWidth || window.innerWidth;
    const h = canvas.clientHeight || window.innerHeight;
    this.scene.add(this.overlayGroup);
    this.camera = new THREE.PerspectiveCamera(38, w / h, 0.5, 520);

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      powerPreference: 'high-performance',
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    this.renderer.setSize(w, h, false);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.localClippingEnabled = true;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;

    // Procedural twilight sci-fi studio -> PMREM IBL for brushed metals, obsidian, and glossy PBR
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    pmrem.compileCubemapShader();
    const envScene = this.createTwilightStudioEnvScene();
    const envTex = pmrem.fromScene(envScene, 0.035, 0.1, 40).texture;
    this.scene.environment = envTex;
    this.scene.environmentIntensity = 1.0;
    this.disposeEnvScene(envScene);
    pmrem.dispose();

    this.microWearMap = this.createMicroWearTexture();
    this.matShadowDisc.map = this.createSoftShadowTexture();

    // Selective HDR bloom: emissive crystals/prisms halo cleanly; grey deck and UI stay unbloomed
    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.30, 0.34, 1.22);
    this.composer.addPass(this.bloomPass);
    this.composer.addPass(new OutputPass());

    this.setupSkyDome();
    this.setupLighting();
    this.setupPooledLights();
    this.setupMeshLinkLines();
    this.setupAtmosphereDust();
    this.setupBasinMist();

    this.scene.add(this.levelGroup);
    this.scene.add(this.resourceGroup);
    this.scene.add(this.buildingGroup);
    this.scene.add(this.zoneGroup);
    this.updateCameraTransform();
  }

  private createTwilightStudioEnvScene(): THREE.Scene {
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(0x121a2c);

    const sky = new THREE.Mesh(
      new THREE.SphereGeometry(16, 32, 20),
      new THREE.ShaderMaterial({
        side: THREE.BackSide,
        depthWrite: false,
        fog: false,
        vertexShader: `
          varying vec3 vDir;
          void main() {
            vDir = position;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
        fragmentShader: `
          varying vec3 vDir;
          void main() {
            vec3 n = normalize(vDir);
            float h = n.y;
            vec3 zenith = vec3(0.07, 0.12, 0.24);
            vec3 slate = vec3(0.16, 0.22, 0.34);
            vec3 horizon = vec3(0.30, 0.28, 0.34);
            vec3 ground = vec3(0.035, 0.038, 0.048);
            vec3 col = mix(ground, horizon, smoothstep(-0.42, 0.02, h));
            col = mix(col, slate, smoothstep(0.02, 0.38, h));
            col = mix(col, zenith, smoothstep(0.38, 0.92, h));
            float dusk = pow(max(0.0, 1.0 - abs(h) * 2.4), 2.0) * max(0.0, n.x * 0.55 + 0.45);
            col += vec3(0.42, 0.22, 0.08) * dusk * 0.55;
            gl_FragColor = vec4(col, 1.0);
          }
        `,
      }),
    );
    envScene.add(sky);

    const addCard = (
      color: THREE.ColorRepresentation,
      intensity: number,
      size: [number, number],
      pos: [number, number, number],
      rot: [number, number, number],
    ) => {
      const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, fog: false });
      mat.color.set(color).multiplyScalar(intensity);
      const card = new THREE.Mesh(new THREE.PlaneGeometry(size[0], size[1]), mat);
      card.position.set(pos[0], pos[1], pos[2]);
      card.rotation.set(rot[0], rot[1], rot[2]);
      envScene.add(card);
    };

    // Warm amber horizon bounce cards for gold/obsidian fill
    addCard(0xffb060, 3.4, [10.5, 2.4], [0.0, 0.35, -11.2], [0.0, 0.0, 0.0]);
    addCard(0xff9a48, 2.6, [8.4, 2.0], [10.6, 0.15, 2.4], [0.0, -Math.PI * 0.5, 0.0]);
    addCard(0xffc078, 2.2, [7.6, 1.8], [-10.4, 0.2, -1.6], [0.0, Math.PI * 0.5, 0.0]);
    addCard(0xffaa55, 1.8, [9.0, 1.6], [1.2, 0.05, 11.0], [0.0, Math.PI, 0.0]);

    // Crisp cyan/white overhead specular strips for metallic highlights
    addCard(0xf4fbff, 9.5, [11.5, 0.22], [0.4, 9.4, 0.2], [Math.PI * 0.5, 0.0, 0.18]);
    addCard(0x7aefff, 8.2, [9.8, 0.16], [-1.6, 8.8, -2.4], [Math.PI * 0.5, 0.0, -0.42]);
    addCard(0xffffff, 7.4, [6.4, 0.12], [3.2, 8.2, 3.1], [Math.PI * 0.5, 0.0, 0.72]);
    addCard(0x9af6ff, 6.0, [4.8, 0.10], [-3.8, 7.6, 2.6], [Math.PI * 0.5, 0.0, -0.9]);

    const key = new THREE.Mesh(
      new THREE.SphereGeometry(0.55, 12, 8),
      new THREE.MeshBasicMaterial({ color: 0xeaf6ff, fog: false }),
    );
    (key.material as THREE.MeshBasicMaterial).color.multiplyScalar(12.0);
    key.position.set(4.6, 8.8, 3.4);
    envScene.add(key);

    return envScene;
  }

  private disposeEnvScene(envScene: THREE.Scene): void {
    envScene.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      mesh.geometry.dispose();
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const mat of mats) mat.dispose();
    });
  }

  private calibrateLoadedPbrMaterial(mat: THREE.Material, envMapIntensity: number): void {
    if (mat instanceof THREE.MeshStandardMaterial) {
      // Keep GLTFLoader emissiveIntensity / normalScale; only tune IBL response.
      mat.envMapIntensity = envMapIntensity;
    }
  }

  /** Lift resource-node albedo/emissive ~15% so dark rock bases read against terrain. */
  private brightenResourceNodeMaterial(mat: THREE.Material): void {
    const brightness = 1.15;
    if (mat instanceof THREE.MeshStandardMaterial) {
      mat.color.multiplyScalar(brightness);
      if (mat.emissiveIntensity > 0 && mat.emissive.r + mat.emissive.g + mat.emissive.b > 0.001) {
        mat.emissiveIntensity *= brightness;
      }
      return;
    }
    if ('color' in mat && (mat as THREE.MeshBasicMaterial).color instanceof THREE.Color) {
      (mat as THREE.MeshBasicMaterial).color.multiplyScalar(brightness);
    }
  }

  private isHeroBuildingKind(kind: number): boolean {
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

  private createHeroBounceLight(faction: number, kind: number, radius: number): THREE.PointLight | null {
    if (!this.isHeroBuildingKind(kind)) return null;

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
    const height = radius * (isAxiomHq ? 0.93 : isHq ? 0.92 : isT3 ? 0.78 : 0.64);
    // Viewer crystal bounce is 0.78 / 1.05 / decay 2.3 at GLB scale 1; HQ radius scales those units.
    const intensity = isAxiomHq ? 0.78 * radius * radius : isHq ? 3.6 : isT3 ? 2.9 : 2.5;
    if (isAxiomHq) color = 0x24dcff;
    const distance = isAxiomHq ? Math.max(2.4, 1.05 * radius) : Math.max(6.5, radius * 2.55);
    const decay = isAxiomHq ? 2.3 : 2;
    const light = new THREE.PointLight(color, intensity, distance, decay);
    light.position.set(0, height, 0);
    light.castShadow = false;
    light.name = 'heroBounceLight';
    return light;
  }

  private disposeTrainPreview(preview: BuildingTrainPreview): void {
    preview.root.traverse((obj) => {
      const m = obj as THREE.Mesh;
      if (m.isMesh || (obj as THREE.Sprite).isSprite || (obj as THREE.Points).isPoints) {
        const mats = Array.isArray(m.material) ? m.material : [m.material];
        for (const mat of mats) {
          if (mat) mat.dispose();
        }
      }
    });
    if (preview.projectionBeam) {
      preview.projectionBeam.geometry.dispose();
    }
    if (preview.motes) {
      preview.motes.geometry.dispose();
    }
    if (preview.root.parent) {
      preview.root.parent.remove(preview.root);
    }
  }

  private getTrainBayConfig(faction: number, kind: number): TrainBayConfig {
    const key = buildingModelKey(faction, kind);
    if (key && BUILDING_TRAIN_BAYS[key]) {
      return BUILDING_TRAIN_BAYS[key];
    }
    const style: TrainBayStyle =
      faction === Faction.Axiom ? 'hologram' : faction === Faction.Xenovir ? 'cocoon' : 'gantry';
    return { offset: [0.45, 0.12, 0.0], scaleMul: 0.88, style };
  }

  private createTrainPreview(
    unitKind: number,
    faction: number,
    bldgKind: number,
    team: number,
  ): BuildingTrainPreview | null {
    const prefab = this.modelPrefabs.get(unitKind);
    if (!prefab) return null;

    const bay = this.getTrainBayConfig(faction, bldgKind);
    const clipPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
    const upperClipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const root = new THREE.Group();
    const targetW = (UNIT_TARGET_WIDTH[unitKind] ?? 0.9) * bay.scaleMul;

    const solidModel = SkeletonUtils.clone(prefab);
    solidModel.updateMatrixWorld(true);
    const rawBox = new THREE.Box3().setFromObject(solidModel);
    const rawSize = rawBox.getSize(new THREE.Vector3());
    const maxHoriz = Math.max(0.01, rawSize.x, rawSize.z);
    const s = targetW / maxHoriz;
    const baseModelY = -rawBox.min.y * s;
    solidModel.scale.setScalar(s);
    solidModel.position.y = baseModelY;
    solidModel.rotation.y = team === 0 ? 0 : Math.PI;
    solidModel.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        const srcMats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        const cloned = srcMats.map((m) => {
          const cm = m.clone();
          cm.clippingPlanes = [clipPlane];
          cm.clipShadows = true;
          cm.needsUpdate = true;
          return cm;
        });
        mesh.material = Array.isArray(mesh.material) ? cloned : cloned[0];
      }
    });
    root.add(solidModel);

    // Non-wireframe upper half: primer steel for Vanguard, Fresnel ice-cyan crystal glass for Axiom.
    let upperModel: THREE.Object3D | undefined;
    let upperShaderMat: THREE.ShaderMaterial | undefined;
    if (bay.style === 'gantry' || bay.style === 'hologram') {
      let upperMat: THREE.Material;
      if (bay.style === 'gantry') {
        upperMat = new THREE.MeshStandardMaterial({
          color: 0x2b333e,
          roughness: 0.72,
          metalness: 0.68,
          clippingPlanes: [upperClipPlane],
          clipShadows: true,
        });
      } else {
        upperShaderMat = new THREE.ShaderMaterial({
          uniforms: {
            uSeamY: { value: 0 },
            uTime: { value: 0 },
          },
          vertexShader: `
            varying vec3 vWorldPos;
            varying vec3 vWorldNormal;
            void main() {
              vec4 wp = modelMatrix * vec4(position, 1.0);
              vWorldPos = wp.xyz;
              vWorldNormal = normalize(mat3(modelMatrix) * normal);
              gl_Position = projectionMatrix * viewMatrix * wp;
            }
          `,
          fragmentShader: `
            uniform float uSeamY;
            uniform float uTime;
            varying vec3 vWorldPos;
            varying vec3 vWorldNormal;
            void main() {
              if (vWorldPos.y < uSeamY) discard;
              vec3 viewDir = normalize(cameraPosition - vWorldPos);
              float fresnel = pow(1.0 - abs(dot(normalize(vWorldNormal), viewDir)), 2.1);
              float distAbove = max(0.0, vWorldPos.y - uSeamY);
              float seamBand = exp(-distAbove * 14.0);
              float pulse = 0.92 + 0.08 * sin(uTime * 3.5 + vWorldPos.y * 8.0);
              vec3 interior = vec3(0.16, 0.68, 0.92);
              vec3 rim = vec3(0.84, 0.98, 1.0);
              vec3 goldSeam = vec3(1.0, 0.90, 0.58) * seamBand * 0.75;
              vec3 col = mix(interior, rim, fresnel) * pulse + goldSeam;
              float alpha = clamp(0.16 + fresnel * 0.68 + seamBand * 0.45, 0.0, 0.95);
              gl_FragColor = vec4(col, alpha);
            }
          `,
          transparent: true,
          depthWrite: false,
          side: THREE.FrontSide,
        });
        upperMat = upperShaderMat;
      }
      upperModel = SkeletonUtils.clone(prefab);
      upperModel.scale.setScalar(s);
      upperModel.position.y = baseModelY;
      upperModel.rotation.y = team === 0 ? 0 : Math.PI;
      upperModel.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mesh = obj as THREE.Mesh;
          mesh.material = upperMat;
          mesh.castShadow = bay.style === 'gantry';
          mesh.receiveShadow = bay.style === 'gantry';
        }
      });
      root.add(upperModel);
    }

    const modelHeight = Math.max(0.65, rawSize.y * s);
    // Restrained scan ring ONLY for Axiom hard-light printing (hidden for Vanguard & Xenovir).
    const ringMat = new THREE.MeshBasicMaterial({
      color: 0x62f2ff,
      map: this.getVfxRingTex(),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const scanRing = new THREE.Mesh(this.quadGeo, ringMat);
    scanRing.rotation.x = -Math.PI / 2;
    scanRing.scale.setScalar(Math.max(0.36, targetW * 0.58));
    scanRing.visible = bay.style === 'hologram';
    root.add(scanRing);

    let scanFlare: THREE.Sprite | undefined;
    let scanCoreDisc: THREE.Mesh | undefined;
    let basePadRing: THREE.Mesh | undefined;
    let baseGlowDisc: THREE.Mesh | undefined;
    let projectionBeam: THREE.Mesh | undefined;
    let motes: THREE.Points | undefined;
    let moteSeeds: Float32Array | undefined;

    if (bay.style === 'hologram') {
      scanCoreDisc = new THREE.Mesh(
        this.quadGeo,
        new THREE.MeshBasicMaterial({
          color: 0xffe6a3,
          map: this.getVfxGlowTex(),
          transparent: true,
          opacity: 0.36,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
          side: THREE.DoubleSide,
        }),
      );
      scanCoreDisc.rotation.x = -Math.PI / 2;
      scanCoreDisc.scale.setScalar(targetW * 0.72);
      root.add(scanCoreDisc);

      scanFlare = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: this.getVfxStreakTex(),
          color: 0xffffff,
          transparent: true,
          opacity: 0.92,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      scanFlare.scale.set(targetW * 2.35, targetW * 0.42, 1);
      root.add(scanFlare);

      basePadRing = new THREE.Mesh(
        this.quadGeo,
        new THREE.MeshBasicMaterial({
          color: 0x46ecff,
          map: this.getVfxRingTex(),
          transparent: true,
          opacity: 0.78,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
          side: THREE.DoubleSide,
        }),
      );
      basePadRing.rotation.x = -Math.PI / 2;
      basePadRing.position.y = 0.03;
      basePadRing.scale.setScalar(targetW * 0.85);
      root.add(basePadRing);

      baseGlowDisc = new THREE.Mesh(
        this.quadGeo,
        new THREE.MeshBasicMaterial({
          color: 0x9cf7ff,
          map: this.getVfxGlowTex(),
          transparent: true,
          opacity: 0.52,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
          side: THREE.DoubleSide,
        }),
      );
      baseGlowDisc.rotation.x = -Math.PI / 2;
      baseGlowDisc.position.y = 0.02;
      baseGlowDisc.scale.setScalar(targetW * 0.78);
      root.add(baseGlowDisc);

      projectionBeam = new THREE.Mesh(
        new THREE.CylinderGeometry(targetW * 0.40, targetW * 0.24, 1, 20, 1, true),
        new THREE.MeshBasicMaterial({
          color: 0x3ce4ff,
          transparent: true,
          opacity: 0.13,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
          side: THREE.DoubleSide,
        }),
      );
      projectionBeam.position.y = 0.25;
      root.add(projectionBeam);

      const MOTE_COUNT = 28;
      const motePositions = new Float32Array(MOTE_COUNT * 3);
      const moteColors = new Float32Array(MOTE_COUNT * 3);
      moteSeeds = new Float32Array(MOTE_COUNT * 4);
      const goldColor = new THREE.Color(0xffd46a);
      const cyanColor = new THREE.Color(0x7cf4ff);
      for (let i = 0; i < MOTE_COUNT; i++) {
        moteSeeds[i * 4 + 0] = Math.random() * Math.PI * 2;
        moteSeeds[i * 4 + 1] = Math.random();
        moteSeeds[i * 4 + 2] = Math.random();
        moteSeeds[i * 4 + 3] = 0.28 + Math.random() * 0.36;
        const c = Math.random() < 0.6 ? goldColor : cyanColor;
        moteColors[i * 3 + 0] = c.r;
        moteColors[i * 3 + 1] = c.g;
        moteColors[i * 3 + 2] = c.b;
      }
      const moteGeo = new THREE.BufferGeometry();
      moteGeo.setAttribute('position', new THREE.BufferAttribute(motePositions, 3));
      moteGeo.setAttribute('color', new THREE.BufferAttribute(moteColors, 3));
      motes = new THREE.Points(
        moteGeo,
        new THREE.PointsMaterial({
          map: this.getVfxGlowTex(),
          size: Math.max(0.08, targetW * 0.11),
          vertexColors: true,
          transparent: true,
          opacity: 0.88,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
          sizeAttenuation: true,
        }),
      );
      root.add(motes);
    }

    let cocoon: THREE.Mesh | undefined;
    if (bay.style === 'cocoon') {
      const sacMat = new THREE.MeshStandardMaterial({
        color: 0x2a143e,
        emissive: 0x16b88e,
        emissiveIntensity: 0.48,
        roughness: 0.25,
        metalness: 0.08,
        transparent: true,
        opacity: 0.68,
        side: THREE.DoubleSide,
        depthWrite: false,
      });
      cocoon = new THREE.Mesh(this.domeGeo, sacMat);
      cocoon.position.y = modelHeight * 0.48;
      cocoon.scale.set(targetW * 0.58, modelHeight * 0.58, targetW * 0.58);
      root.add(cocoon);
    }

    return {
      kind: unitKind,
      style: bay.style,
      root,
      solidModel,
      upperModel,
      upperShaderMat,
      scanRing,
      scanFlare,
      scanCoreDisc,
      basePadRing,
      baseGlowDisc,
      projectionBeam,
      motes,
      moteSeeds,
      cocoon,
      clipPlane,
      upperClipPlane,
      baseModelY,
      modelHeight,
      sparkTimer: 0,
    };
  }

  private syncBuildingTrainPreview(
    vis: { root: THREE.Group; trainPreview?: BuildingTrainPreview },
    faction: number,
    bldgKind: number,
    team: number,
    bldgX: number,
    bldgY: number,
    bldgZ: number,
    bldgRadius: number,
    active: boolean,
    trainKind: number,
    trainProgress: number,
    elapsedSec: number,
    dt: number,
  ): void {
    if (!active || trainKind < 0) {
      if (vis.trainPreview) {
        this.disposeTrainPreview(vis.trainPreview);
        vis.trainPreview = undefined;
      }
      return;
    }

    const bay = this.getTrainBayConfig(faction, bldgKind);
    if (!vis.trainPreview || vis.trainPreview.kind !== trainKind) {
      if (vis.trainPreview) {
        this.disposeTrainPreview(vis.trainPreview);
        vis.trainPreview = undefined;
      }
      const created = this.createTrainPreview(trainKind, faction, bldgKind, team);
      if (!created) return;
      vis.trainPreview = created;
      vis.root.add(created.root);
    }

    const preview = vis.trainPreview;
    const facingDir = team === 0 ? 1 : -1;
    const ox = bay.offset[0] * bldgRadius * facingDir;
    const oy = bay.offset[1] * bldgRadius;
    const oz = bay.offset[2] * bldgRadius * facingDir;
    preview.root.position.set(ox, oy, oz);

    const p = Math.max(0.02, Math.min(1.0, trainProgress));
    const targetW = (UNIT_TARGET_WIDTH[trainKind] ?? 0.9) * bay.scaleMul;
    let seamLocalY = p * preview.modelHeight;
    let seamWorldY = bldgZ + oy + seamLocalY;

    if (preview.style === 'hologram') {
      const hoverOffset = 0.09 + Math.sin(elapsedSec * 2.8) * 0.04;
      preview.solidModel.position.y = preview.baseModelY + hoverOffset;
      if (preview.upperModel) {
        preview.upperModel.position.y = preview.baseModelY + hoverOffset;
      }
      seamLocalY = hoverOffset + p * preview.modelHeight;
      seamWorldY = bldgZ + oy + seamLocalY;
      preview.clipPlane.normal.set(0, -1, 0);
      preview.clipPlane.constant = seamWorldY;
      preview.upperClipPlane.normal.set(0, 1, 0);
      preview.upperClipPlane.constant = -seamWorldY;
      if (preview.upperShaderMat) {
        preview.upperShaderMat.uniforms.uSeamY.value = seamWorldY;
        preview.upperShaderMat.uniforms.uTime.value = elapsedSec;
      }

      preview.scanRing.visible = true;
      preview.scanRing.position.y = seamLocalY;
      const pulse = 0.96 + Math.sin(elapsedSec * 7.5) * 0.05;
      preview.scanRing.scale.setScalar(Math.max(0.36, targetW * 0.58) * pulse);
      preview.scanRing.rotation.z += dt * 1.8;

      if (preview.scanCoreDisc) {
        preview.scanCoreDisc.position.y = seamLocalY;
        preview.scanCoreDisc.scale.setScalar(targetW * 0.72 * (0.95 + Math.sin(elapsedSec * 6.0) * 0.05));
      }
      if (preview.scanFlare) {
        preview.scanFlare.position.y = seamLocalY;
        const shimmer = 1.0 + Math.sin(elapsedSec * 9.0) * 0.06;
        preview.scanFlare.scale.set(targetW * 2.35 * shimmer, targetW * 0.42, 1);
      }
      if (preview.basePadRing) {
        preview.basePadRing.rotation.z -= dt * 0.55;
        preview.basePadRing.scale.setScalar(targetW * 0.85 * (0.96 + Math.sin(elapsedSec * 3.2) * 0.04));
      }
      if (preview.projectionBeam) {
        const beamH = Math.max(0.05, seamLocalY);
        preview.projectionBeam.scale.y = beamH;
        preview.projectionBeam.position.y = beamH * 0.5;
      }
      if (preview.motes && preview.moteSeeds) {
        const posAttr = preview.motes.geometry.getAttribute('position') as THREE.BufferAttribute;
        const arr = posAttr.array as Float32Array;
        const seeds = preview.moteSeeds;
        const count = seeds.length / 4;
        for (let i = 0; i < count; i++) {
          const baseAngle = seeds[i * 4 + 0];
          const radiusNorm = seeds[i * 4 + 1];
          const phase = seeds[i * 4 + 2];
          const speed = seeds[i * 4 + 3];
          const t = (elapsedSec * speed + phase) % 1.0;
          const ang = baseAngle + elapsedSec * (0.35 + speed * 0.5);
          const rad = targetW * (0.28 + radiusNorm * 0.45);
          arr[i * 3 + 0] = Math.cos(ang) * rad;
          arr[i * 3 + 1] = seamLocalY - 0.10 + t * 0.52;
          arr[i * 3 + 2] = Math.sin(ang) * rad;
        }
        posAttr.needsUpdate = true;
      }
    } else {
      preview.clipPlane.normal.set(0, -1, 0);
      preview.clipPlane.constant = seamWorldY;
      preview.upperClipPlane.normal.set(0, 1, 0);
      preview.upperClipPlane.constant = -seamWorldY;
      preview.scanRing.visible = false;
    }

    if (preview.cocoon) {
      const throb = 0.94 + Math.sin(elapsedSec * 4.4) * 0.06;
      preview.cocoon.scale.set(
        targetW * 0.58 * throb,
        preview.modelHeight * 0.58 * throb,
        targetW * 0.58 * throb,
      );
      (preview.cocoon.material as THREE.MeshStandardMaterial).opacity = 0.16 + (1 - p) * 0.56;
    }

    if (preview.style === 'gantry') {
      preview.sparkTimer -= dt;
      if (preview.sparkTimer <= 0) {
        preview.sparkTimer = 0.16 + Math.random() * 0.12;
        const side = Math.random() < 0.5 ? -1 : 1;
        const weldX = bldgX + ox + (Math.random() - 0.5) * targetW * 0.5;
        const weldZ = bldgY + oz + side * targetW * 0.28;
        const armX = bldgX + ox + side * targetW * 0.62;
        const armY = bldgZ + oy + preview.modelHeight * 0.95;
        const armZ = bldgY + oz + side * targetW * 0.58;
        this.spawnTracer(armX, armY, armZ, weldX, seamWorldY, weldZ, 0xffe2a0, 0.08, 0.45);
        this.spawnFlashSprite(weldX, seamWorldY, weldZ, 0xfff1c8, 0.1, 0.34, 0.07);
        this.spawnSparkBurst(weldX, seamWorldY, weldZ, 0xffb84a, 2, 2.2, 12, 0.55);
      }
    } else if (preview.style === 'hologram') {
      preview.sparkTimer -= dt;
      if (preview.sparkTimer <= 0) {
        preview.sparkTimer = 0.22 + Math.random() * 0.1;
        this.spawnHexRipple(bldgX + ox, bldgZ + oy + 0.04, bldgY + oz, targetW * 0.7, 0x52f4ff, 0.22);
        this.spawnSparkBurst(bldgX + ox, seamWorldY, bldgY + oz, 0xffd15c, 2, 1.6, 8, 0.45);
      }
    } else if (preview.style === 'cocoon') {
      preview.sparkTimer -= dt;
      if (preview.sparkTimer <= 0) {
        preview.sparkTimer = 0.28 + Math.random() * 0.12;
        this.spawnMappedPulse(bldgX + ox, bldgZ + 0.04, bldgY + oz, targetW * 0.85, 0x7dffd4, 0.3, this.getVfxMyceliumTex());
        this.spawnSmokePuff(bldgX + ox, bldgZ + oy + preview.modelHeight * 0.4, bldgY + oz, 0x7a2cff, 0.18, 0.5, 0.32, 0.18);
      }
    }
  }

  private disposeBuildingVisual(vis: {
    root: THREE.Group;
    trainPreview?: BuildingTrainPreview;
    damageSmoke?: THREE.Sprite;
    damageEmber?: THREE.Sprite;
  }): void {
    if (vis.trainPreview) {
      this.disposeTrainPreview(vis.trainPreview);
      vis.trainPreview = undefined;
    }
    vis.damageSmoke?.material.dispose();
    vis.damageEmber?.material.dispose();
    const disposedGeo = new Set<THREE.BufferGeometry>();
    const disposedMat = new Set<THREE.Material>();
    vis.root.traverse((obj) => {
      const light = obj as THREE.PointLight;
      if (light.isPointLight) light.dispose();
      if (!obj.userData?.axiomHqOwned && !obj.userData?.axiomCompilerOwned && !obj.userData?.axiomPylonOwned) return;
      const mesh = obj as THREE.Mesh;
      const sprite = obj as THREE.Sprite;
      if (mesh.isMesh && mesh.geometry && !disposedGeo.has(mesh.geometry)) {
        mesh.geometry.dispose();
        disposedGeo.add(mesh.geometry);
      }
      if (mesh.isMesh || sprite.isSprite) {
        const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        for (const mat of mats) {
          if (!mat || disposedMat.has(mat)) continue;
          disposedMat.add(mat);
          mat.dispose();
        }
      }
    });
    this.buildingGroup.remove(vis.root);
  }

  private getAxiomHqCrystalAuraTex(): THREE.CanvasTexture {
    if (!this.axiomHqCrystalAuraTex) {
      this.axiomHqCrystalAuraTex = createAxiomHqCrystalAuraTexture();
    }
    return this.axiomHqCrystalAuraTex;
  }

  private getAxiomCompilerCrystalAuraTex(): THREE.CanvasTexture {
    if (!this.axiomCompilerCrystalAuraTex) {
      this.axiomCompilerCrystalAuraTex = createAxiomCompilerCrystalAuraTexture();
    }
    return this.axiomCompilerCrystalAuraTex;
  }

  private getAxiomPylonCrystalAuraTex(): THREE.CanvasTexture {
    if (!this.axiomPylonCrystalAuraTex) {
      this.axiomPylonCrystalAuraTex = createAxiomPylonCrystalAuraTexture();
    }
    return this.axiomPylonCrystalAuraTex;
  }

  private setupSkyDome(): void {
    // Load real generated twilight ringed-planet equirectangular skybox (2048x1024)
    const skyTex = this.loadTrackedTexture(SKYBOX_URL);
    skyTex.colorSpace = THREE.SRGBColorSpace;
    skyTex.wrapS = THREE.RepeatWrapping;
    skyTex.wrapT = THREE.ClampToEdgeWrapping;
    skyTex.minFilter = THREE.LinearFilter;
    skyTex.magFilter = THREE.LinearFilter;
    this.skyReady = this.pendingTextureLoads[this.pendingTextureLoads.length - 1] ?? Promise.resolve();

    const mat = new THREE.MeshBasicMaterial({
      map: skyTex,
      side: THREE.BackSide,
      fog: false,
      depthWrite: false,
    });
    this.skyDome = new THREE.Mesh(new THREE.SphereGeometry(410, 40, 24), mat);
    // Align planetary ring arc squarely across the northern horizon (-Z)
    this.skyDome.rotation.y = Math.PI * 0.5;
    this.scene.add(this.skyDome);
  }

  private fbmPixel(x: number, y: number, seed: number): number {
    const hash = (ix: number, iy: number) => {
      const n = Math.sin(ix * 127.1 + iy * 311.7 + seed * 74.7) * 43758.5453;
      return n - Math.floor(n);
    };
    const vnoise = (px: number, py: number) => {
      const ix = Math.floor(px);
      const iy = Math.floor(py);
      const fx = px - ix;
      const fy = py - iy;
      const ux = fx * fx * (3 - 2 * fx);
      const uy = fy * fy * (3 - 2 * fy);
      const a = hash(ix, iy);
      const b = hash(ix + 1, iy);
      const c = hash(ix, iy + 1);
      const d = hash(ix + 1, iy + 1);
      return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
    };
    let val = 0;
    let amp = 0.5;
    let freq = 1;
    for (let o = 0; o < 4; o++) {
      val += amp * vnoise(x * freq, y * freq);
      freq *= 2.04;
      amp *= 0.5;
    }
    return val;
  }

  private emitLoadTick(): void {
    if (!this.loadListener) return;
    let filesLoaded = 0;
    let bytesLoaded = 0;
    let bytesTotal = 0;
    let modelFilesLoaded = 0;
    let modelFilesTotal = 0;
    for (const [url, file] of this.loadFiles.entries()) {
      if (file.done) filesLoaded++;
      bytesLoaded += file.loaded;
      bytesTotal += Math.max(file.total, file.loaded);
      if (url.endsWith('.glb') && url !== LEVEL_GLB_URL) {
        modelFilesTotal++;
        if (file.done) modelFilesLoaded++;
      }
    }
    this.loadListener({
      phase: this.loadPhase,
      filesLoaded,
      filesTotal: this.loadFiles.size,
      bytesLoaded,
      bytesTotal,
      modelFilesLoaded,
      modelFilesTotal,
    });
  }

  private beginLoadFile(url: string): void {
    if (!this.loadFiles.has(url)) {
      this.loadFiles.set(url, { loaded: 0, total: 0, done: false });
    }
  }

  private updateLoadFile(url: string, loaded: number, total: number): void {
    const file = this.loadFiles.get(url) ?? { loaded: 0, total: 0, done: false };
    file.loaded = loaded;
    if (total > 0) file.total = total;
    this.loadFiles.set(url, file);
    this.emitLoadTick();
  }

  private finishLoadFile(url: string): void {
    const file = this.loadFiles.get(url) ?? { loaded: 0, total: 0, done: false };
    file.done = true;
    if (file.total <= 0) file.total = file.loaded;
    file.loaded = Math.max(file.loaded, file.total);
    this.loadFiles.set(url, file);
    this.emitLoadTick();
  }

  private loadTrackedTexture(url: string): THREE.Texture {
    this.beginLoadFile(url);
    let resolveReady: () => void = () => undefined;
    let rejectReady: (err: unknown) => void = () => undefined;
    const ready = new Promise<void>((resolve, reject) => {
      resolveReady = resolve;
      rejectReady = reject;
    });
    this.pendingTextureLoads.push(ready);
    return this.texLoader.load(
      url,
      () => {
        this.finishLoadFile(url);
        resolveReady();
      },
      (ev) => {
        this.updateLoadFile(url, ev.loaded, ev.total);
      },
      (err) => {
        rejectReady(new Error(`Failed to load texture ${url}: ${String(err)}`));
      },
    );
  }

  private loadPbrSet(
    _texLoader: THREE.TextureLoader,
    name: string,
    maxAniso: number,
  ): {
    map: THREE.Texture;
    normal: THREE.Texture;
    rough: THREE.Texture;
  } {
    const base = `/assets/textures/sector09/${name}`;
    const cfg = (tex: THREE.Texture, srgb: boolean) => {
      if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.RepeatWrapping;
      tex.anisotropy = maxAniso;
      return tex;
    };
    return {
      map: cfg(this.loadTrackedTexture(`${base}_albedo.png`), true),
      normal: cfg(this.loadTrackedTexture(`${base}_normal.png`), false),
      rough: cfg(this.loadTrackedTexture(`${base}_roughness.png`), false),
    };
  }

  private loadBakedMap(
    _texLoader: THREE.TextureLoader,
    filename: string,
    srgb: boolean,
  ): THREE.Texture {
    const tex = this.loadTrackedTexture(`/assets/textures/sector09/${filename}`);
    tex.flipY = false; // Align directly to glTF TEXCOORD_1 (LightMap UV2)
    tex.channel = 1;
    tex.wrapS = THREE.ClampToEdgeWrapping;
    tex.wrapT = THREE.ClampToEdgeWrapping;
    if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  private createRadialGlowTexture(innerRgba: string, midRgba: string, outerRgba: string): THREE.CanvasTexture {
    const size = 128;
    const cv = document.createElement('canvas');
    cv.width = cv.height = size;
    const ctx = cv.getContext('2d')!;
    const half = size * 0.5;
    const grad = ctx.createRadialGradient(half, half, 0, half, half, half);
    grad.addColorStop(0.0, innerRgba);
    grad.addColorStop(0.35, midRgba);
    grad.addColorStop(1.0, outerRgba);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  private createMicroWearTexture(): THREE.CanvasTexture {
    const size = 256;
    const cv = document.createElement('canvas');
    cv.width = cv.height = size;
    const ctx = cv.getContext('2d')!;
    ctx.fillStyle = '#808080';
    ctx.fillRect(0, 0, size, size);
    for (let i = 0; i < 900; i++) {
      const x = (i * 73 + 11) % size;
      const y = (i * 139 + 29) % size;
      ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.12)' : 'rgba(0,0,0,0.12)';
      ctx.fillRect(x, y, 2 + (i % 5), 1);
    }
    const t = new THREE.CanvasTexture(cv);
    t.wrapS = THREE.RepeatWrapping;
    t.wrapT = THREE.RepeatWrapping;
    return t;
  }

  private createSoftShadowTexture(): THREE.CanvasTexture {
    const size = 128;
    const cv = document.createElement('canvas');
    cv.width = cv.height = size;
    const ctx = cv.getContext('2d')!;
    const half = size * 0.5;
    const grad = ctx.createRadialGradient(half, half, 0, half, half, half);
    grad.addColorStop(0.0, 'rgba(4, 7, 13, 0.42)');
    grad.addColorStop(0.55, 'rgba(4, 7, 13, 0.24)');
    grad.addColorStop(1.0, 'rgba(4, 7, 13, 0.0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  private loadGltf(url: string): Promise<GLTF> {
    const existing = this.gltfJobs.get(url);
    if (existing) return existing;
    this.beginLoadFile(url);
    const job = new Promise<GLTF>((resolve, reject) => {
      this.gltfLoader.load(
        url,
        (gltf) => {
          this.finishLoadFile(url);
          resolve(gltf);
        },
        (ev) => {
          this.updateLoadFile(url, ev.loaded, ev.total);
        },
        (err) => {
          this.gltfJobs.delete(url);
          reject(new Error(`Failed to load ${url}: ${String(err)}`));
        },
      );
    });
    this.gltfJobs.set(url, job);
    return job;
  }

  async loadAssets(): Promise<void> {
    await this.loadFactions(ALL_FACTIONS);
  }

  hasMatchupAssets(playerFaction: number, enemyFaction: number): boolean {
    return this.mapReady && this.hasFactionAssets(playerFaction) && this.hasFactionAssets(enemyFaction) && this.resourcePrefabs.size >= 3;
  }

  async loadMatchupAssets(
    playerFaction: number,
    enemyFaction: number,
    onProgress?: (tick: AssetLoadTick) => void,
  ): Promise<void> {
    await this.loadFactions([playerFaction, enemyFaction], onProgress);
  }

  private async loadFactions(
    factions: number[],
    onProgress?: (tick: AssetLoadTick) => void,
  ): Promise<void> {
    this.loadListener = onProgress ?? null;
    const sky = this.loadFiles.get(SKYBOX_URL);
    this.loadFiles.clear();
    if (sky) this.loadFiles.set(SKYBOX_URL, sky);
    this.loadPhase = this.mapReady ? 'models' : 'map';
    this.emitLoadTick();
    try {
      const mapJob = this.ensureMapAssets().then(() => {
        this.mapReady = true;
        this.loadPhase = 'models';
        this.emitLoadTick();
      });
      const modelJob = Promise.all([this.ensureSharedModels(), this.ensureFactionModels(factions)]);
      await Promise.all([mapJob, modelJob]);
    } finally {
      this.loadListener = null;
    }
  }

  async warmUnusedFactions(activeFactions: number[]): Promise<void> {
    const missing = ALL_FACTIONS.filter((f) => !activeFactions.includes(f));
    if (missing.length === 0) return;
    await this.ensureSharedModels();
    await this.ensureFactionModels(missing);
  }

  compileScene(): void {
    this.renderer.compile(this.scene, this.camera);
  }

  private hasFactionAssets(faction: number): boolean {
    const units = FACTION_UNIT_KINDS[faction] ?? [];
    const buildings = FACTION_BUILDING_KEYS[faction] ?? [];
    const harvest = FACTION_HARVEST_KEYS[faction] ?? [];
    return (
      units.every((kind) => this.modelPrefabs.has(kind)) &&
      buildings.every((key) => this.buildingPrefabs.has(key)) &&
      harvest.every((key) => this.harvestPrefabs.has(key))
    );
  }

  private async ensureMapAssets(): Promise<void> {
    if (!this.mapLoadPromise) {
      this.mapLoadPromise = this.loadMapAssets();
    }
    await this.mapLoadPromise;
  }

  private async loadMapAssets(): Promise<void> {
    const texLoader = this.texLoader;
    const maxAniso = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());

    const basinSet = this.loadPbrSet(texLoader, 'basin_deck', maxAniso);
    const plateauSet = this.loadPbrSet(texLoader, 'plateau_plate', maxAniso);
    const rampSet = this.loadPbrSet(texLoader, 'ramp_grate', maxAniso);
    const cliffSet = this.loadPbrSet(texLoader, 'basalt_cliff', maxAniso);
    this.terrainPbr = {
      basin: basinSet.map,
      plateau: plateauSet.map,
      ramp: rampSet.map,
      cliff: cliffSet.map,
      plateauNormal: plateauSet.normal,
      plateauRough: plateauSet.rough,
    };
    const dirtSet = this.loadPbrSet(texLoader, 'volcanic_dirt', maxAniso);
    const concreteSet = this.loadPbrSet(texLoader, 'struct_concrete', maxAniso);
    const steelSet = this.loadPbrSet(texLoader, 'struct_steel', maxAniso);

    const terrainAo = this.loadBakedMap(texLoader, 'sector09_terrain_ao.png', false);
    const terrainLm = this.loadBakedMap(texLoader, 'sector09_terrain_lightmap.png', true);
    const archAo = this.loadBakedMap(texLoader, 'sector09_arch_ao.png', false);
    const archLm = this.loadBakedMap(texLoader, 'sector09_arch_lightmap.png', true);
    const macroMap = this.loadBakedMap(texLoader, 'sector09_macro.png', true);
    const splatMap = this.loadBakedMap(texLoader, 'sector09_splat.png', false);

    const applyTerrainSplatAndMacro = (mat: THREE.MeshStandardMaterial) => {
      mat.customProgramCacheKey = () => 'sector09-terrain-splat-macro-v2';
      mat.onBeforeCompile = (shader) => {
        shader.uniforms.uMacroMap = { value: macroMap };
        shader.uniforms.uSplatMap = { value: splatMap };
        shader.uniforms.uDirtMap = { value: dirtSet.map };
        shader.uniforms.uPlatMap = { value: plateauSet.map };
        shader.uniforms.uBasinMap = { value: basinSet.map };
        shader.uniforms.uCliffMap = { value: cliffSet.map };
        shader.fragmentShader = shader.fragmentShader
          .replace(
            '#include <lightmap_pars_fragment>',
            `#include <lightmap_pars_fragment>
            uniform sampler2D uMacroMap;
            uniform sampler2D uSplatMap;
            uniform sampler2D uDirtMap;
            uniform sampler2D uPlatMap;
            uniform sampler2D uBasinMap;
            uniform sampler2D uCliffMap;`,
          )
          .replace(
            '#include <map_fragment>',
            `#include <map_fragment>
            #if defined(USE_LIGHTMAP) && defined(USE_MAP)
              vec4 splat = texture2D( uSplatMap, vLightMapUv );
              vec3 cDirt  = texture2D( uDirtMap,  vMapUv * 1.15 ).rgb;
              vec3 cPlat  = texture2D( uPlatMap,  vMapUv * 0.85 ).rgb;
              vec3 cBasin = texture2D( uBasinMap, vMapUv * 0.90 ).rgb;
              vec3 cCliff = texture2D( uCliffMap, vMapUv * 0.65 ).rgb;
              // Subtle height/contrast-biased blending so volcanic dirt settles into concrete seams
              float hDirt  = dot(cDirt,  vec3(0.3, 0.59, 0.11));
              float hPlat  = dot(cPlat,  vec3(0.3, 0.59, 0.11));
              float hBasin = dot(cBasin, vec3(0.3, 0.59, 0.11));
              float hCliff = dot(cCliff, vec3(0.3, 0.59, 0.11));
              vec4 hw = vec4(
                splat.r * (0.45 + hDirt),
                splat.g * (0.45 + hPlat),
                splat.b * (0.45 + hBasin),
                splat.a * (0.45 + hCliff)
              );
              float hwMax = max(max(hw.r, hw.g), max(hw.b, hw.a));
              hw = max(hw - vec4(hwMax * 0.35), vec4(0.0));
              hw /= max(1e-4, hw.r + hw.g + hw.b + hw.a);
              vec3 blended = cDirt * hw.r + cPlat * hw.g + cBasin * hw.b + cCliff * hw.a;
              diffuseColor.rgb = mix( diffuseColor.rgb, blended, 0.82 );
              vec4 macroSample = texture2D( uMacroMap, vLightMapUv );
              diffuseColor.rgb = mix( diffuseColor.rgb, macroSample.rgb, macroSample.a );
            #endif`,
          );
      };
    };

    const loadLevel = this.loadGltf(LEVEL_GLB_URL).then(async (gltf) => {
      await Promise.all([...this.pendingTextureLoads, this.skyReady]);
      const root = gltf.scene;
      const clonedMatCache = new Map<string, THREE.Material>();

      root.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mesh = obj as THREE.Mesh;
          const isTerrain = mesh.name.includes('Terrain');
          const isRampDeck = mesh.name.includes('RampDeck');
          if (mesh.name === 'RelayCore_Orb') {
            // Hide hard opaque sphere; soft additive plasma halo + ribbons + arcs form the core burst
            mesh.visible = false;
            return;
          }
          if (mesh.name.includes('RelayCore')) {
            mesh.geometry.computeVertexNormals();
          }
          mesh.receiveShadow = true;
          mesh.castShadow = !isTerrain;
          if (isTerrain || isRampDeck) {
            this.terrainRaycastMeshes.push(mesh);
          }

          const srcMats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          const hasUv1 = Boolean(mesh.geometry.attributes.uv1);
          const isHeroScanMesh = mesh.name.startsWith('HeroEnv_') && srcMats.some((m) => m instanceof THREE.MeshStandardMaterial && m.name.startsWith('HeroEnv_'));
          const outMats = srcMats.map((origMat) => {
            if (!(origMat instanceof THREE.MeshStandardMaterial)) return origMat;
            // Preserve embedded baked PBR textures from real 3D photogrammetry cliff/boulder scans
            if (isHeroScanMesh || origMat.name.startsWith('HeroEnv_')) {
              const scanKey = `SCAN_${origMat.name}`;
              const cachedScan = clonedMatCache.get(scanKey);
              if (cachedScan) return cachedScan;
              const sm = origMat.clone();
              sm.roughness = 0.90;
              sm.metalness = 0.05;
              sm.envMapIntensity = 0.68;
              if (sm.normalMap) sm.normalScale.set(1.25, 1.25);
              sm.needsUpdate = true;
              clonedMatCache.set(scanKey, sm);
              return sm;
            }
            const useLm = isTerrain || hasUv1;
            const cacheKey = `${origMat.name}_${isTerrain ? 'T' : useLm ? 'A' : 'P'}`;
            const cached = clonedMatCache.get(cacheKey);
            if (cached) return cached;

            const mat = origMat.clone();
            const aoTex = isTerrain ? terrainAo : archAo;
            const lmTex = isTerrain ? terrainLm : archLm;

            if (mat.name === 'BasinDeck') {
              mat.color.setHex(0xb4beca);
              mat.map = basinSet.map;
              mat.normalMap = basinSet.normal;
              mat.normalScale.set(1.15, 1.15);
              mat.roughnessMap = basinSet.rough;
              mat.roughness = 0.72;
              mat.metalness = 0.22;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.80;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 1.55 : 1.50;
                mat.envMapIntensity = 0.90;
              } else {
                mat.envMapIntensity = 1.05;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'PlateauPlate') {
              mat.color.setHex(0xffffff);
              mat.map = plateauSet.map;
              mat.normalMap = plateauSet.normal;
              mat.normalScale.set(1.08, 1.08);
              mat.roughnessMap = plateauSet.rough;
              mat.roughness = 0.88;
              mat.metalness = 0.12;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.82;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 2.08 : 1.88;
                mat.envMapIntensity = 0.88;
              } else {
                mat.envMapIntensity = 1.12;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'RampGrate') {
              mat.color.setHex(0xe8eef6);
              mat.map = rampSet.map;
              mat.normalMap = rampSet.normal;
              mat.normalScale.set(1.40, 1.40);
              mat.roughnessMap = rampSet.rough;
              mat.roughness = 0.54;
              mat.metalness = 0.52;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.72;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 2.15 : 2.15;
                mat.envMapIntensity = 1.48;
              } else {
                mat.envMapIntensity = 1.48;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'BasaltCliff' || mat.name === 'StructBasalt') {
              mat.color.setHex(0xffffff);
              mat.map = cliffSet.map;
              mat.normalMap = cliffSet.normal;
              mat.normalScale.set(1.50, 1.50);
              mat.roughnessMap = cliffSet.rough;
              mat.roughness = 0.94;
              mat.metalness = 0.05;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.84;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = isTerrain ? 1.72 : 1.55;
                mat.envMapIntensity = 0.70;
              } else {
                mat.envMapIntensity = 1.05;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'DirtGround') {
              mat.color.setHex(0xffffff);
              mat.map = dirtSet.map;
              mat.normalMap = dirtSet.normal;
              mat.normalScale.set(1.30, 1.30);
              mat.roughnessMap = dirtSet.rough;
              mat.roughness = 0.95;
              mat.metalness = 0.03;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.80;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.85;
                mat.envMapIntensity = 0.58;
              } else {
                mat.envMapIntensity = 0.98;
              }
              if (isTerrain) applyTerrainSplatAndMacro(mat);
              mat.needsUpdate = true;
            } else if (mat.name === 'StructConcrete') {
              mat.color.setHex(0xffffff);
              mat.map = concreteSet.map;
              mat.normalMap = concreteSet.normal;
              mat.normalScale.set(0.95, 0.95);
              mat.roughnessMap = concreteSet.rough;
              mat.roughness = 0.88;
              mat.metalness = 0.08;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.80;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.62;
                mat.envMapIntensity = 0.74;
              } else {
                mat.envMapIntensity = 1.15;
              }
              mat.needsUpdate = true;
            } else if (mat.name === 'StructSteel' || mat.name === 'StructTrim') {
              mat.color.setHex(mat.name === 'StructTrim' ? 0xe4eaf4 : 0xd0d8e4);
              mat.map = steelSet.map;
              mat.normalMap = steelSet.normal;
              mat.normalScale.set(0.90, 0.90);
              mat.roughnessMap = steelSet.rough;
              mat.roughness = mat.name === 'StructTrim' ? 0.52 : 0.60;
              mat.metalness = 0.72;
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.76;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.62;
                mat.envMapIntensity = 1.24;
              } else {
                mat.envMapIntensity = 1.32;
              }
              mat.needsUpdate = true;
            } else if (mat.name === 'StructObsidian') {
              if (useLm) {
                mat.aoMap = aoTex;
                mat.aoMapIntensity = 0.78;
                mat.lightMap = lmTex;
                mat.lightMapIntensity = 1.45;
                mat.envMapIntensity = 1.15;
              } else {
                mat.envMapIntensity = 1.25;
              }
              mat.needsUpdate = true;
            } else if (mat.name === 'RelayObsidian') {
              mat.color.setHex(0x6c7c92);
              mat.map = cliffSet.map;
              mat.normalMap = cliffSet.normal;
              mat.normalScale.set(0.95, 0.95);
              mat.roughnessMap = cliffSet.rough;
              mat.roughness = 0.42;
              mat.metalness = 0.35;
              mat.envMapIntensity = 0.92;
              mat.needsUpdate = true;
            } else if (mat.name === 'GlowCyan') {
              mat.emissive.setRGB(0.06, 0.72, 1.0);
              mat.emissiveIntensity = 1.25;
              mat.toneMapped = false;
            } else if (mat.name === 'RelayArc') {
              mat.emissive.setRGB(0.22, 0.85, 1.0);
              mat.emissiveIntensity = 1.85;
              mat.toneMapped = false;
            } else if (mat.name === 'GlowAmber') {
              mat.emissiveIntensity = 2.6;
              mat.toneMapped = false;
            }

            clonedMatCache.set(cacheKey, mat);
            return mat;
          });

          mesh.material = Array.isArray(mesh.material) ? outMats : outMats[0];
        }
      });

      this.relayFloatNode = root.getObjectByName('RelayCore_Float');
      this.relayArcsNode = root.getObjectByName('RelayCore_Arcs');
      this.levelGroup.add(root);

      // Soft feathered plasma orb burst (replaces hard opaque sphere!)
      const cyanGlowTex = this.createRadialGlowTexture(
        'rgba(245, 255, 255, 1.0)',
        'rgba(32, 200, 255, 0.62)',
        'rgba(8, 110, 180, 0.0)',
      );
      const haloMat = new THREE.SpriteMaterial({
        map: cyanGlowTex,
        color: 0x4cdbff,
        transparent: true,
        opacity: 0.92,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      this.coreHaloSprite = new THREE.Sprite(haloMat);
      this.coreHaloSprite.position.set(0, 4.6, 0);
      this.coreHaloSprite.scale.set(4.8, 4.8, 1);
      this.levelGroup.add(this.coreHaloSprite);

      // Soft tapered wispy cyan plasma ribbons (avoids hard straight laser-tube look)
      const spireTex = (() => {
        const cv = document.createElement('canvas');
        cv.width = 128;
        cv.height = 256;
        const ctx = cv.getContext('2d')!;
        const img = ctx.createImageData(128, 256);
        for (let y = 0; y < 256; y++) {
          const v = y / 255; // 0=top, 1=bottom
          const vert = Math.pow(Math.sin(Math.pow(1 - v, 0.62) * Math.PI), 1.35) * (1 - v * 0.25);
          const widthScale = 0.45 + 0.75 * v;
          for (let x = 0; x < 128; x++) {
            const u = ((x / 127) * 2 - 1) / widthScale;
            const horiz = Math.exp(-u * u * 4.2);
            const wisp = 0.55 + 0.45 * this.fbmPixel(x * 0.08, y * 0.04, 31.4);
            const a = Math.max(0, Math.min(1, vert * horiz * wisp));
            const i = (y * 128 + x) * 4;
            img.data[i] = Math.round(90 + 130 * horiz);
            img.data[i + 1] = Math.round(212 + 38 * horiz);
            img.data[i + 2] = 255;
            img.data[i + 3] = Math.round(a * 165);
          }
        }
        ctx.putImageData(img, 0, 0);
        const t = new THREE.CanvasTexture(cv);
        t.colorSpace = THREE.SRGBColorSpace;
        return t;
      })();
      const ribbonMat = new THREE.MeshBasicMaterial({
        map: spireTex,
        transparent: true,
        opacity: 0.30,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const spireGeo = new THREE.PlaneGeometry(3.2, 12.2);
      this.coreSpireMesh = new THREE.Mesh(spireGeo, ribbonMat);
      this.coreSpireMesh.position.set(0, 7.6, 0);
      this.levelGroup.add(this.coreSpireMesh);
      const ribbonB = new THREE.Mesh(spireGeo, ribbonMat);
      ribbonB.position.set(0, 7.6, 0);
      ribbonB.rotation.y = Math.PI * 0.5;
      this.levelGroup.add(ribbonB);
      const ribbonC = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 10.8), ribbonMat);
      ribbonC.position.set(0, 7.2, 0);
      ribbonC.rotation.y = Math.PI * 0.25;
      this.levelGroup.add(ribbonC);

      // Crisp pinpoint ivory-amber lantern cores (baked lightmap + point lights handle golden deck pools!)
      const amberGlowTex = this.createRadialGlowTexture(
        'rgba(255, 246, 212, 0.98)',
        'rgba(255, 164, 58, 0.52)',
        'rgba(255, 92, 14, 0.0)',
      );
      const addAmberHalo = (x: number, y: number, z: number, scale: number) => {
        const sp = new THREE.Sprite(
          new THREE.SpriteMaterial({
            map: amberGlowTex,
            transparent: true,
            opacity: 0.92,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          }),
        );
        sp.position.set(x, y, z);
        sp.scale.set(scale, scale, 1);
        this.levelGroup.add(sp);
      };
      const invS2 = 0.70710678;
      for (const sx of [-1, 1]) {
        for (const sy of [-1, 1]) {
          const ux = sx * invS2;
          const uy = sy * invS2;
          const tx = -uy;
          const ty = ux;
          for (const sideS of [-1, 1]) {
            // Corner & mid-span diagonal bridge sconces (24 crisp pinpoint lanterns)
            addAmberHalo(ux * 19.88 + tx * sideS * 4.60, 1.24, uy * 19.88 + ty * sideS * 4.60, 0.72);
            addAmberHalo(ux * 26.00 + tx * sideS * 4.60, 2.84, uy * 26.00 + ty * sideS * 4.60, 0.68);
            addAmberHalo(ux * 32.12 + tx * sideS * 4.60, 4.44, uy * 32.12 + ty * sideS * 4.60, 0.74);
          }
        }
        // Inner bastion parapet pinpoint lanterns along chasm lip
        for (const lz of [-13.0, -7.8, -2.6, 2.6, 7.8, 13.0]) {
          addAmberHalo(sx * 32.0, 4.92, lz, 0.70);
        }
        // Outer bastion corner pinpoint lanterns
        for (const sy of [-1, 1]) {
          for (const lx of [22.0, 29.0, 36.0, 43.0, 50.0]) {
            addAmberHalo(sx * lx, 4.92, sy * 36.5, 0.66);
          }
        }
      }

      this.renderer.shadowMap.needsUpdate = true;
    });

    await Promise.all([loadLevel, Promise.all(this.pendingTextureLoads), this.skyReady]);
  }

  private async ensureSharedModels(): Promise<void> {
    if (!this.sharedModelsPromise) {
      this.sharedModelsPromise = this.loadSharedModels();
    }
    await this.sharedModelsPromise;
  }

  private async loadSharedModels(): Promise<void> {
    await Promise.all(
      Object.entries(RESOURCE_MODEL_PATHS).map(async ([key, url]) => {
        const gltf = await this.loadGltf(url);
        const seenMats = new Set<THREE.Material>();
        gltf.scene.traverse((obj) => {
          if ((obj as THREE.Mesh).isMesh) {
            const m = obj as THREE.Mesh;
            const mats = Array.isArray(m.material) ? m.material : [m.material];
            const isTransparent = mats.some((mat) => mat.transparent === true);
            m.castShadow = !isTransparent;
            m.receiveShadow = !isTransparent;
            for (const mat of mats) {
              if (seenMats.has(mat)) continue;
              seenMats.add(mat);
              this.calibrateLoadedPbrMaterial(mat, 1.28);
              this.brightenResourceNodeMaterial(mat);
            }
          }
        });
        this.resourcePrefabs.set(Number(key), gltf.scene);
      }),
    );
  }

  private async ensureFactionModels(factions: number[]): Promise<void> {
    const unique = [...new Set(factions)];
    const jobs: Promise<void>[] = [];
    for (const faction of unique) {
      for (const kind of FACTION_UNIT_KINDS[faction] ?? []) {
        jobs.push(this.loadUnitModel(kind));
      }
      for (const key of FACTION_BUILDING_KEYS[faction] ?? []) {
        jobs.push(this.loadBuildingModel(key));
      }
      for (const key of FACTION_HARVEST_KEYS[faction] ?? []) {
        jobs.push(this.loadHarvestModel(key));
      }
    }
    await Promise.all(jobs);
  }

  /** Lift dark Xenovir chitin so forward units and harvesters read clearly against Sector 09. */
  private brightenXenovirUnitMaterial(mat: THREE.Material, kind: number): void {
    if (!(mat instanceof THREE.MeshStandardMaterial)) return;
    const isVesper = kind === UnitKind.VesperSlinger;
    const mult = isVesper ? 1.65 : 2.05;
    mat.color.multiplyScalar(mult);
    mat.envMapIntensity = 2.15;
    mat.roughness = Math.min(mat.roughness, 0.55);
    mat.metalness = Math.min(mat.metalness, 0.35);
    const hasEmissive =
      Boolean(mat.emissiveMap) ||
      (mat.emissiveIntensity > 0 && mat.emissive.r + mat.emissive.g + mat.emissive.b > 0.001);
    if (hasEmissive) {
      mat.emissiveIntensity = Math.max(mat.emissiveIntensity * 1.6, 0.9);
    } else {
      mat.emissive.setHex(0x2d1646);
      mat.emissiveIntensity = 0.55;
    }
    mat.needsUpdate = true;
  }

  private async loadUnitModel(kind: number): Promise<void> {
    if (this.modelPrefabs.has(kind)) return;
    const url = MODEL_PATHS[kind];
    if (!url) throw new Error(`Missing unit model path for kind ${kind}`);
    const gltf = await this.loadGltf(url);
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        m.castShadow = m.name === 'Torso' || m.name === 'Chassis' || m.name === 'Cockpit' || m.name === 'Body' || m.name === 'Hull' || m.name === 'Bell';
        m.receiveShadow = true;
        if (m.material instanceof THREE.MeshStandardMaterial) {
          if (m.material.emissiveIntensity === 0) {
            m.material.bumpMap = this.microWearMap;
            m.material.bumpScale = 0.018;
          }
          this.calibrateLoadedPbrMaterial(m.material, 1.32);
          if (
            kind === UnitKind.NyxLasher ||
            kind === UnitKind.VesperSlinger ||
            kind === UnitKind.MawLeviathan ||
            kind === UnitKind.SporeForager
          ) {
            this.brightenXenovirUnitMaterial(m.material, kind);
          }
          const maxAniso = this.renderer.capabilities.getMaxAnisotropy();
          for (const tex of [m.material.map, m.material.normalMap, m.material.roughnessMap]) {
            if (tex) {
              tex.anisotropy = maxAniso;
              tex.needsUpdate = true;
            }
          }
        }
      }
    });
    this.modelPrefabs.set(kind, gltf.scene);
    this.modelAnimations.set(kind, gltf.animations || []);
  }

  private async loadBuildingModel(key: string): Promise<void> {
    if (this.buildingPrefabs.has(key)) return;
    const url = BUILDING_MODEL_PATHS[key];
    if (!url) throw new Error(`Missing building model path for ${key}`);
    const gltf = await this.loadGltf(url);
    const maxAniso = this.renderer.capabilities.getMaxAnisotropy();
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        const forgeFx = key === 'axiom_forge' && isAxiomForgeFxMesh(m);
        m.castShadow = !forgeFx;
        m.receiveShadow = !forgeFx;
        const mats = Array.isArray(m.material) ? m.material : [m.material];
        for (const mat of mats) {
          this.calibrateLoadedPbrMaterial(mat, 1.38);
          if (mat instanceof THREE.MeshStandardMaterial) {
            for (const tex of [mat.map, mat.normalMap, mat.roughnessMap, mat.metalnessMap, mat.emissiveMap]) {
              if (tex) {
                tex.anisotropy = maxAniso;
                tex.minFilter = THREE.LinearMipmapLinearFilter;
                tex.needsUpdate = true;
              }
            }
            if (mat.normalMap) {
              mat.normalScale.set(1.25, 1.25);
            }
            if (key === 'axiom_hq') {
              if (mat.name === 'Axiom_CyanGlow') {
                mat.emissiveIntensity = 1.55;
              } else if (mat.name === 'Axiom_NodeCyan') {
                mat.emissiveIntensity = 1.42;
              }
            }
          }
        }
      }
    });
    this.buildingPrefabs.set(key, gltf.scene);
  }

  private async loadHarvestModel(key: string): Promise<void> {
    if (this.harvestPrefabs.has(key)) return;
    const url = HARVEST_MODEL_PATHS[key];
    if (!url) throw new Error(`Missing harvest model path for ${key}`);
    const gltf = await this.loadGltf(url);
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        m.castShadow = true;
        m.receiveShadow = true;
        if (m.material instanceof THREE.MeshStandardMaterial) {
          m.material.envMapIntensity = 1.2;
        }
      }
    });
    this.harvestPrefabs.set(key, gltf.scene);
  }

  private setupLighting(): void {
    const hemi = new THREE.HemisphereLight(0x7f9ad0, 0x10141e, 0.30);
    this.scene.add(hemi);

    this.sunLight = new THREE.DirectionalLight(0xd4e4ff, 1.58);
    this.sunLight.position.set(30, 38, 24);
    this.sunLight.castShadow = true;
    this.sunLight.shadow.mapSize.width = 2048;
    this.sunLight.shadow.mapSize.height = 2048;
    this.sunLight.shadow.camera.near = 8;
    this.sunLight.shadow.camera.far = 140;
    const d = 48;
    this.sunLight.shadow.camera.left = -d;
    this.sunLight.shadow.camera.right = d;
    this.sunLight.shadow.camera.top = d;
    this.sunLight.shadow.camera.bottom = -d;
    this.sunLight.shadow.bias = -0.0004;
    this.sunLight.shadow.normalBias = 0.04;
    this.scene.add(this.sunLight);
    this.scene.add(this.sunLight.target);

    const rim = new THREE.DirectionalLight(0x78a4ee, 0.84);
    rim.position.set(-48, 22, -38);
    this.scene.add(rim);

    // Central Orbital Relay Core cyan glow (tight localized pool — keeps outer octagon dark charcoal slate)
    this.relayLight = new THREE.PointLight(0x22d2ff, 7.5, 28, 1.8);
    this.relayLight.position.set(0, 4.4, 0);
    this.scene.add(this.relayLight);

    // Warm tungsten pools along all 4 diagonal bridges & inner bastion parapets
    for (const sx of [-1, 1]) {
      for (const sy of [-1, 1]) {
        const bridgeLight = new THREE.PointLight(0xff9434, 6.2, 20, 1.65);
        bridgeLight.position.set(sx * 18.4, 3.2, sy * 18.4);
        this.scene.add(bridgeLight);
      }
      const parapetLight = new THREE.PointLight(0xff9838, 4.8, 18, 1.65);
      parapetLight.position.set(sx * 32.0, 4.9, 0);
      this.scene.add(parapetLight);
    }
  }

  private setupPooledLights(): void {
    for (let i = 0; i < 3; i++) {
      const light = new THREE.PointLight(0xffffff, 0, 14, 2);
      light.position.set(0, -10, 0);
      this.scene.add(light);
      this.pooledLights.push({
        light,
        life: 0,
        maxLife: 0.25,
        baseIntensity: 0,
      });
    }
  }

  private setupMeshLinkLines(): void {
    const maxVerts = 256;
    const pos = new Float32Array(maxVerts * 3);
    const col = new Float32Array(maxVerts * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
    geo.setDrawRange(0, 0);
    const mat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.72,
    });
    this.linkLines = new THREE.LineSegments(geo, mat);
    this.linkLines.frustumCulled = false;
    this.scene.add(this.linkLines);
  }

  private setupAtmosphereDust(): void {
    const count = 260;
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 168;
      pos[i * 3 + 1] = 0.6 + Math.random() * 6.5;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 128;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const mat = new THREE.PointsMaterial({
      color: 0x7acbff,
      size: 0.14,
      transparent: true,
      opacity: 0.38,
    });
    this.dustPoints = new THREE.Points(geo, mat);
    this.scene.add(this.dustPoints);
  }

  private setupBasinMist(): void {
    const buildPuffTex = (rgb: [number, number, number], maxAlpha: number, seed: number) => {
      const size = 256;
      const cv = document.createElement('canvas');
      cv.width = cv.height = size;
      const ctx = cv.getContext('2d')!;
      const img = ctx.createImageData(size, size);
      const half = size * 0.5;
      for (let y = 0; y < size; y++) {
        for (let x = 0; x < size; x++) {
          const dx = (x - half) / half;
          const dy = (y - half) / half;
          const r = Math.hypot(dx, dy);
          const falloff = Math.max(0, 1 - r);
          const smooth = falloff * falloff * (3 - 2 * falloff);
          const wisp = this.fbmPixel(x * 0.028, y * 0.028, seed);
          const alpha = Math.max(0, Math.min(1, smooth * (wisp * 1.45 - 0.14)));
          const idx = (y * size + x) * 4;
          img.data[idx] = rgb[0];
          img.data[idx + 1] = rgb[1];
          img.data[idx + 2] = rgb[2];
          img.data[idx + 3] = Math.round(alpha * maxAlpha);
        }
      }
      ctx.putImageData(img, 0, 0);
      const t = new THREE.CanvasTexture(cv);
      t.colorSpace = THREE.SRGBColorSpace;
      return t;
    };

    // STRICTLY hollow chasm mist ring: ZERO mist over the central octagon deck (r < 19.8)!
    const smokyTex = buildPuffTex([126, 152, 186], 150, 17.3);
    const cyanWispTex = buildPuffTex([84, 198, 240], 125, 43.1);

    const numRing = 28;
    for (let i = 0; i < numRing; i++) {
      const ang = (i / numRing) * Math.PI * 2;
      const isInner = i % 2 === 0;
      const r = isInner ? 23.6 : 27.6;
      const y = isInner ? -1.8 - (i % 3) * 0.85 : -1.05 - (i % 4) * 0.75;
      const sz = isInner ? 12.5 : 15.0;
      const mat = new THREE.MeshBasicMaterial({
        map: isInner ? cyanWispTex : smokyTex,
        transparent: true,
        opacity: isInner ? 0.34 : 0.44,
        depthWrite: false,
        blending: THREE.NormalBlending,
      });
      const m = new THREE.Mesh(new THREE.PlaneGeometry(sz, sz), mat);
      m.rotation.x = -Math.PI / 2;
      m.rotation.z = i * 1.37;
      m.position.set(Math.cos(ang) * r, y, Math.sin(ang) * r);
      this.scene.add(m);
      this.basinMistMeshes.push(m);
    }

    // Extra deep swirling chasm vapor tucked tightly in the N/S void pockets (never overlapping octagon!)
    for (const sx of [-1, 1]) {
      for (const sz of [-25.5, 25.5]) {
        const m = new THREE.Mesh(
          new THREE.PlaneGeometry(16.0, 14.0),
          new THREE.MeshBasicMaterial({
            map: smokyTex,
            transparent: true,
            opacity: 0.48,
            depthWrite: false,
            blending: THREE.NormalBlending,
          }),
        );
        m.rotation.x = -Math.PI / 2;
        m.rotation.z = sx * sz * 0.1;
        m.position.set(sx * 9.5, -1.55, sz);
        this.scene.add(m);
        this.basinMistMeshes.push(m);
      }
      // Side chasm pockets directly beneath inner bastion walls
      for (const sz of [-8.0, 8.0]) {
        const mSide = new THREE.Mesh(
          new THREE.PlaneGeometry(13.0, 16.0),
          new THREE.MeshBasicMaterial({
            map: cyanWispTex,
            transparent: true,
            opacity: 0.30,
            depthWrite: false,
            blending: THREE.NormalBlending,
          }),
        );
        mSide.rotation.x = -Math.PI / 2;
        mSide.position.set(sx * 26.2, -2.1, sz);
        this.scene.add(mSide);
        this.basinMistMeshes.push(mSide);
      }
    }
  }

  private triggerLight(
    x: number,
    y: number,
    z: number,
    colorHex: number,
    intensity: number,
    duration: number,
  ): void {
    let slot = this.pooledLights.find((p) => p.life <= 0);
    if (!slot) {
      slot = this.pooledLights[this.nextLightIdx % this.pooledLights.length];
      this.nextLightIdx++;
    }
    slot.light.color.setHex(colorHex);
    slot.light.position.set(x, y, z);
    slot.light.intensity = intensity;
    slot.baseIntensity = intensity;
    slot.life = duration;
    slot.maxLife = duration;
  }

  setObstacles(data: Float32Array, count: number): void {
    this.lastObstacles.length = 0;
    for (let i = 0; i < count; i++) {
      const off = i * OBSTACLE_STRIDE;
      this.lastObstacles.push({
        x: data[off],
        y: data[off + 1],
        radius: data[off + 2],
      });
    }
  }

  setAlwaysShowHp(v: boolean): void {
    this.alwaysShowHp = v;
  }

  resize(width: number, height: number): void {
    if (width <= 0 || height <= 0) return;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
    this.composer.setSize(width, height);
    this.bloomPass.setSize(width, height);
  }

  setArenaBounds(bounds: ArenaBounds): void {
    this.bounds = bounds;
  }

  setMatchupFactions(playerFaction: number, enemyFaction: number): void {
    this.teamFactions = [playerFaction, enemyFaction];
  }

  private factionForTeam(team: number): number {
    return this.teamFactions[team === 0 ? 0 : 1] ?? Faction.Vanguard;
  }

  panCamera(dx: number, dz: number): void {
    const limX = Math.max(20, this.bounds.halfW - 4);
    const limY = Math.max(16, this.bounds.halfH - 4);
    this.camTarget.x = THREE.MathUtils.clamp(this.camTarget.x + dx, -limX, limX);
    this.camTarget.z = THREE.MathUtils.clamp(this.camTarget.z + dz, -limY, limY);
    this.updateCameraTransform();
  }

  centerCamera(x: number, y: number): void {
    const limX = Math.max(20, this.bounds.halfW - 4);
    const limY = Math.max(16, this.bounds.halfH - 4);
    this.camTarget.set(
      THREE.MathUtils.clamp(x, -limX, limX),
      2.0,
      THREE.MathUtils.clamp(y, -limY, limY),
    );
    this.updateCameraTransform();
  }

  zoomCamera(delta: number): void {
    this.camDist = THREE.MathUtils.clamp(this.camDist + delta, 11, 95);
    this.updateCameraTransform();
  }

  toggleShowcaseAngle(_focus?: { x: number; y: number }): void {
    const heroView = this.camDist > 42 && Math.abs(this.camTarget.x) < 10;
    if (heroView) {
      // Return to tactical RTS view on West Command Bastion
      this.camDist = 28;
      this.camPitch = THREE.MathUtils.degToRad(56);
      this.camTarget.set(-46, 2.0, 0);
    } else {
      // Exact sector09_keyart.jpg Hero Composition Framing (full West & East bastions + north radar mesas + ringed skybox!)
      this.camDist = 86;
      this.camPitch = THREE.MathUtils.degToRad(29);
      this.camTarget.set(0, 3.2, -3.0);
    }
    this.updateCameraTransform();
  }

  private updateCameraTransform(): void {
    const horiz = Math.cos(this.camPitch) * this.camDist;
    const vert = Math.sin(this.camPitch) * this.camDist;
    const sx = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
    const sz = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
    this.camera.position.set(
      this.camTarget.x + Math.sin(this.camYaw) * horiz + sx,
      this.camTarget.y + vert,
      this.camTarget.z + Math.cos(this.camYaw) * horiz + sz,
    );
    this.camera.lookAt(this.camTarget.x, this.camTarget.y, this.camTarget.z);
    if (this.sunLight) {
      this.sunLight.target.position.set(this.camTarget.x, 0, this.camTarget.z);
      this.sunLight.position.set(this.camTarget.x + 30, 38, this.camTarget.z + 24);
      this.sunLight.target.updateMatrixWorld();
    }
    if (this.skyDome) {
      this.skyDome.position.set(this.camTarget.x, 0, this.camTarget.z);
    }
  }

  getViewportGroundBounds(): { minX: number; maxX: number; minZ: number; maxZ: number } | null {
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const ray = new THREE.Raycaster();
    const hit = new THREE.Vector3();
    const corners = [
      new THREE.Vector2(-1, -1),
      new THREE.Vector2(1, -1),
      new THREE.Vector2(1, 1),
      new THREE.Vector2(-1, 1),
    ];
    let minX = Infinity;
    let maxX = -Infinity;
    let minZ = Infinity;
    let maxZ = -Infinity;
    let any = false;
    for (const c of corners) {
      ray.setFromCamera(c, this.camera);
      if (ray.ray.intersectPlane(plane, hit)) {
        any = true;
        minX = Math.min(minX, hit.x);
        maxX = Math.max(maxX, hit.x);
        minZ = Math.min(minZ, hit.z);
        maxZ = Math.max(maxZ, hit.z);
      }
    }
    return any ? { minX, maxX, minZ, maxZ } : null;
  }

  screenToGround(clientX: number, clientY: number): THREE.Vector2 | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
    const ndcY = -((clientY - rect.top) / rect.height) * 2 + 1;
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(new THREE.Vector2(ndcX, ndcY), this.camera);

    if (this.gridTerrainMesh && this.gridTerrainMesh.visible) {
      const hits = raycaster.intersectObject(this.gridTerrainMesh, false);
      if (hits.length > 0) {
        return new THREE.Vector2(hits[0].point.x, hits[0].point.z);
      }
    } else if (this.terrainRaycastMeshes.length > 0) {
      const hits = raycaster.intersectObjects(this.terrainRaycastMeshes, false);
      if (hits.length > 0) {
        return new THREE.Vector2(hits[0].point.x, hits[0].point.z);
      }
    }

    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const hit = new THREE.Vector3();
    if (raycaster.ray.intersectPlane(plane, hit)) {
      return new THREE.Vector2(hit.x, hit.z);
    }
    return null;
  }

  worldToScreen(wx: number, wy: number, wz: number): { x: number; y: number; visible: boolean } {
    const v = new THREE.Vector3(wx, wy, wz);
    v.project(this.camera);
    const rect = this.renderer.domElement.getBoundingClientRect();
    return {
      x: (v.x * 0.5 + 0.5) * rect.width,
      y: (-v.y * 0.5 + 0.5) * rect.height,
      visible: v.z >= -1 && v.z <= 1,
    };
  }

  spawnGroundPing(x: number, y: number, colorHex: number, z = 0.05): void {
    const mat = new THREE.MeshBasicMaterial({
      color: colorHex,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.ringGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.08, y);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: 0.36,
      maxLife: 0.36,
      startScale: 0.85,
      endScale: 0.1,
    });
  }

  private getVfxGlowTex(): THREE.CanvasTexture {
    if (!this.vfxGlowTex) {
      const s = 128;
      const c = document.createElement('canvas');
      c.width = s;
      c.height = s;
      const ctx = c.getContext('2d')!;
      const g = ctx.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
      g.addColorStop(0.0, 'rgba(255,255,255,1.0)');
      g.addColorStop(0.22, 'rgba(255,255,255,0.82)');
      g.addColorStop(0.55, 'rgba(255,255,255,0.22)');
      g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      this.vfxGlowTex = new THREE.CanvasTexture(c);
    }
    return this.vfxGlowTex;
  }

  private getVfxRingTex(): THREE.CanvasTexture {
    if (!this.vfxRingTex) {
      const s = 256;
      const c = document.createElement('canvas');
      c.width = s;
      c.height = s;
      const ctx = c.getContext('2d')!;
      const g = ctx.createRadialGradient(s / 2, s / 2, s * 0.22, s / 2, s / 2, s * 0.5);
      g.addColorStop(0.0, 'rgba(255,255,255,0.0)');
      g.addColorStop(0.52, 'rgba(255,255,255,0.16)');
      g.addColorStop(0.76, 'rgba(255,255,255,0.96)');
      g.addColorStop(0.86, 'rgba(255,255,255,0.55)');
      g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      this.vfxRingTex = new THREE.CanvasTexture(c);
    }
    return this.vfxRingTex;
  }

  private getVfxStreakTex(): THREE.CanvasTexture {
    if (!this.vfxStreakTex) {
      const w = 256;
      const h = 64;
      const c = document.createElement('canvas');
      c.width = w;
      c.height = h;
      const ctx = c.getContext('2d')!;
      // Horizontal cyan-white anamorphic light blade
      const hg = ctx.createLinearGradient(0, h / 2, w, h / 2);
      hg.addColorStop(0.0, 'rgba(92,234,255,0.0)');
      hg.addColorStop(0.2, 'rgba(92,234,255,0.45)');
      hg.addColorStop(0.45, 'rgba(255,228,154,0.92)');
      hg.addColorStop(0.5, 'rgba(255,255,255,1.0)');
      hg.addColorStop(0.55, 'rgba(255,228,154,0.92)');
      hg.addColorStop(0.8, 'rgba(92,234,255,0.45)');
      hg.addColorStop(1.0, 'rgba(92,234,255,0.0)');
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      ctx.fillStyle = hg;
      ctx.fillRect(0, h / 2 - 2.5, w, 5);
      ctx.globalAlpha = 0.45;
      ctx.fillRect(0, h / 2 - 7, w, 14);
      ctx.restore();
      // Warm gold-white radial core flare
      const rg = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, h * 0.48);
      rg.addColorStop(0.0, 'rgba(255,255,255,1.0)');
      rg.addColorStop(0.28, 'rgba(255,228,154,0.85)');
      rg.addColorStop(0.62, 'rgba(92,234,255,0.38)');
      rg.addColorStop(1.0, 'rgba(92,234,255,0.0)');
      ctx.fillStyle = rg;
      ctx.fillRect(0, 0, w, h);
      this.vfxStreakTex = new THREE.CanvasTexture(c);
    }
    return this.vfxStreakTex;
  }

  private getVfxScorchTex(): THREE.CanvasTexture {
    if (!this.vfxScorchTex) {
      const s = 256;
      const c = document.createElement('canvas');
      c.width = s;
      c.height = s;
      const ctx = c.getContext('2d')!;
      const g = ctx.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s * 0.48);
      g.addColorStop(0.0, 'rgba(10,8,14,0.92)');
      g.addColorStop(0.45, 'rgba(255,255,255,0.48)');
      g.addColorStop(0.78, 'rgba(255,255,255,0.14)');
      g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      // Organic blast streaks
      for (let i = 0; i < 18; i++) {
        const a = (i / 18) * Math.PI * 2 + Math.random() * 0.3;
        const len = s * (0.28 + Math.random() * 0.19);
        ctx.strokeStyle = 'rgba(255,255,255,0.22)';
        ctx.lineWidth = 4 + Math.random() * 8;
        ctx.beginPath();
        ctx.moveTo(s / 2, s / 2);
        ctx.lineTo(s / 2 + Math.cos(a) * len, s / 2 + Math.sin(a) * len);
        ctx.stroke();
      }
      this.vfxScorchTex = new THREE.CanvasTexture(c);
    }
    return this.vfxScorchTex;
  }

  private getVfxSlashTex(): THREE.CanvasTexture {
    if (!this.vfxSlashTex) {
      const s = 256;
      const c = document.createElement('canvas');
      c.width = s;
      c.height = s;
      const ctx = c.getContext('2d')!;
      ctx.translate(s / 2, s / 2);
      ctx.strokeStyle = 'rgba(255,255,255,0.98)';
      ctx.lineCap = 'round';
      for (let layer = 0; layer < 4; layer++) {
        ctx.lineWidth = 24 - layer * 5;
        ctx.globalAlpha = 0.22 + layer * 0.22;
        ctx.beginPath();
        ctx.arc(0, 0, s * 0.35, -Math.PI * 0.42, Math.PI * 0.42);
        ctx.stroke();
      }
      this.vfxSlashTex = new THREE.CanvasTexture(c);
    }
    return this.vfxSlashTex;
  }

  private makeCanvasTex(size: number, draw: (ctx: CanvasRenderingContext2D, s: number) => void): THREE.CanvasTexture {
    const c = document.createElement('canvas');
    c.width = size;
    c.height = size;
    const ctx = c.getContext('2d')!;
    draw(ctx, size);
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  private getVfxHexTex(): THREE.CanvasTexture {
    if (!this.vfxHexTex) {
      this.vfxHexTex = this.makeCanvasTex(256, (ctx, s) => {
        ctx.clearRect(0, 0, s, s);
        ctx.translate(s / 2, s / 2);
        const hex = (r: number) => {
          ctx.beginPath();
          for (let i = 0; i < 6; i++) {
            const a = (Math.PI / 3) * i - Math.PI / 6;
            const x = Math.cos(a) * r;
            const y = Math.sin(a) * r;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          }
          ctx.closePath();
        };
        ctx.strokeStyle = 'rgba(255,255,255,0.95)';
        ctx.lineWidth = 10;
        hex(s * 0.42);
        ctx.stroke();
        ctx.lineWidth = 4;
        ctx.globalAlpha = 0.7;
        hex(s * 0.28);
        ctx.stroke();
        ctx.globalAlpha = 0.45;
        for (let i = 0; i < 6; i++) {
          const a = (Math.PI / 3) * i - Math.PI / 6;
          ctx.beginPath();
          ctx.moveTo(Math.cos(a) * s * 0.12, Math.sin(a) * s * 0.12);
          ctx.lineTo(Math.cos(a) * s * 0.42, Math.sin(a) * s * 0.42);
          ctx.stroke();
        }
      });
    }
    return this.vfxHexTex;
  }

  private getVfxChevronTex(): THREE.CanvasTexture {
    if (!this.vfxChevronTex) {
      this.vfxChevronTex = this.makeCanvasTex(256, (ctx, s) => {
        ctx.clearRect(0, 0, s, s);
        ctx.translate(s / 2, s / 2);
        ctx.strokeStyle = 'rgba(255,255,255,0.96)';
        ctx.lineJoin = 'miter';
        ctx.lineCap = 'butt';
        for (const [y, w] of [
          [-18, 78],
          [22, 78],
        ] as const) {
          ctx.lineWidth = 16;
          ctx.beginPath();
          ctx.moveTo(-w, y - 28);
          ctx.lineTo(0, y + 18);
          ctx.lineTo(w, y - 28);
          ctx.stroke();
        }
        ctx.globalAlpha = 0.55;
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.arc(0, 0, s * 0.42, 0, Math.PI * 2);
        ctx.stroke();
      });
    }
    return this.vfxChevronTex;
  }

  private getVfxBlastPadTex(): THREE.CanvasTexture {
    if (!this.vfxBlastPadTex) {
      this.vfxBlastPadTex = this.makeCanvasTex(256, (ctx, s) => {
        ctx.clearRect(0, 0, s, s);
        ctx.translate(s / 2, s / 2);
        ctx.fillStyle = 'rgba(28, 32, 38, 0.92)';
        ctx.beginPath();
        for (let i = 0; i < 8; i++) {
          const a = (Math.PI / 4) * i - Math.PI / 8;
          const x = Math.cos(a) * s * 0.46;
          const y = Math.sin(a) * s * 0.46;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.fill();
        ctx.strokeStyle = 'rgba(255, 176, 64, 0.85)';
        ctx.lineWidth = 8;
        ctx.stroke();
        ctx.strokeStyle = 'rgba(70, 150, 210, 0.55)';
        ctx.lineWidth = 3;
        ctx.beginPath();
        for (let i = 0; i < 8; i++) {
          const a = (Math.PI / 4) * i - Math.PI / 8;
          const x = Math.cos(a) * s * 0.38;
          const y = Math.sin(a) * s * 0.38;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.stroke();
        ctx.fillStyle = 'rgba(255, 168, 48, 0.9)';
        for (let i = 0; i < 8; i++) {
          const a = (Math.PI / 4) * i;
          ctx.beginPath();
          ctx.arc(Math.cos(a) * s * 0.34, Math.sin(a) * s * 0.34, 5, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.strokeStyle = 'rgba(255, 196, 80, 0.35)';
        ctx.lineWidth = 2;
        ctx.strokeRect(-s * 0.16, -s * 0.16, s * 0.32, s * 0.32);
      });
    }
    return this.vfxBlastPadTex;
  }

  private getVfxPlinthTex(): THREE.CanvasTexture {
    if (!this.vfxPlinthTex) {
      this.vfxPlinthTex = this.makeCanvasTex(256, (ctx, s) => {
        ctx.clearRect(0, 0, s, s);
        ctx.translate(s / 2, s / 2);
        ctx.fillStyle = 'rgba(12, 14, 20, 0.94)';
        ctx.beginPath();
        for (let i = 0; i < 8; i++) {
          const a = (Math.PI / 4) * i - Math.PI / 8;
          const x = Math.cos(a) * s * 0.46;
          const y = Math.sin(a) * s * 0.46;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.fill();
        ctx.strokeStyle = 'rgba(212, 168, 64, 0.9)';
        ctx.lineWidth = 7;
        ctx.stroke();
        ctx.strokeStyle = 'rgba(70, 230, 255, 0.55)';
        ctx.lineWidth = 2;
        for (let i = -2; i <= 2; i++) {
          ctx.beginPath();
          ctx.moveTo(-s * 0.28, i * 18);
          ctx.lineTo(s * 0.28, i * 18);
          ctx.stroke();
          ctx.beginPath();
          ctx.moveTo(i * 18, -s * 0.28);
          ctx.lineTo(i * 18, s * 0.28);
          ctx.stroke();
        }
        ctx.strokeStyle = 'rgba(90, 240, 255, 0.8)';
        ctx.lineWidth = 4;
        ctx.beginPath();
        for (let i = 0; i < 6; i++) {
          const a = (Math.PI / 3) * i - Math.PI / 6;
          const x = Math.cos(a) * s * 0.18;
          const y = Math.sin(a) * s * 0.18;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.stroke();
      });
    }
    return this.vfxPlinthTex;
  }

  private getVfxMyceliumTex(): THREE.CanvasTexture {
    if (!this.vfxMyceliumTex) {
      this.vfxMyceliumTex = this.makeCanvasTex(256, (ctx, s) => {
        ctx.clearRect(0, 0, s, s);
        const cx = s / 2;
        const cy = s / 2;
        const glow = ctx.createRadialGradient(cx, cy, 8, cx, cy, s * 0.48);
        glow.addColorStop(0, 'rgba(80, 255, 220, 0.28)');
        glow.addColorStop(0.55, 'rgba(180, 60, 220, 0.16)');
        glow.addColorStop(1, 'rgba(0, 0, 0, 0)');
        ctx.fillStyle = glow;
        ctx.fillRect(0, 0, s, s);
        for (let i = 0; i < 22; i++) {
          const a = (i / 22) * Math.PI * 2;
          ctx.strokeStyle = i % 2 === 0 ? 'rgba(70, 245, 210, 0.72)' : 'rgba(210, 80, 255, 0.62)';
          ctx.lineWidth = 2 + (i % 3);
          ctx.beginPath();
          ctx.moveTo(cx, cy);
          let x = cx;
          let y = cy;
          for (let k = 1; k <= 5; k++) {
            x += Math.cos(a + Math.sin(i * 1.7 + k) * 0.45) * (s * 0.07);
            y += Math.sin(a + Math.cos(i * 1.3 + k) * 0.45) * (s * 0.07);
            ctx.lineTo(x, y);
          }
          ctx.stroke();
        }
      });
    }
    return this.vfxMyceliumTex;
  }

  private footprintTexForFaction(faction: number): THREE.CanvasTexture {
    if (faction === Faction.Axiom) return this.getVfxPlinthTex();
    if (faction === Faction.Xenovir) return this.getVfxMyceliumTex();
    return this.getVfxBlastPadTex();
  }

  private selectionTexForFaction(faction: number): THREE.CanvasTexture {
    if (faction === Faction.Axiom) return this.getVfxHexTex();
    if (faction === Faction.Xenovir) return this.getVfxMyceliumTex();
    return this.getVfxChevronTex();
  }

  private selectionColorForFaction(faction: number): number {
    if (faction === Faction.Axiom) return 0x5cf2ff;
    if (faction === Faction.Xenovir) return 0x7dffd4;
    return 0xffc14a;
  }

  ingestSimEvents(data: Float32Array, count: number, getTerrainZ: (x: number, y: number) => number): void {
    for (let i = 0; i < count; i++) {
      const off = i * EVENT_STRIDE;
      const kind = Math.round(data[off]);
      const team = Math.round(data[off + 1]);
      const x = data[off + 2];
      const y = data[off + 3];
      const tx = data[off + 4];
      const ty = data[off + 5];
      const rad = data[off + 6];
      const z0 = getTerrainZ(x, y);
      const z1 = getTerrainZ(tx, ty);

      if (kind === SimEventKind.ShotFired) {
        const uk = Math.round(rad);
        const faction = factionForUnitKind(uk);
        if (uk === UnitKind.Ranger) {
          this.spawnFlashSprite(x, z0 + 0.68, y, 0xfff1c8, 0.22, 0.95, 0.08);
          this.spawnTracer(x, z0 + 0.65, y, tx, z1 + 0.55, ty, 0xffc45a, 0.11, 1.0);
          this.triggerLight(x, z0 + 0.8, y, 0xffc45a, 2.2, 0.07);
        } else if (uk === UnitKind.Aegis) {
          this.spawnFlashSprite(x, z0 + 0.72, y, 0xffe2a0, 0.32, 1.35, 0.10);
          const dx = tx - x;
          const dz = ty - y;
          const len = Math.max(0.01, Math.hypot(dx, dz));
          const px = (-dz / len) * 0.42;
          const pz = (dx / len) * 0.42;
          for (const s of [-1, 0, 1]) {
            this.spawnTracer(x, z0 + 0.66, y, tx + px * s, z1 + 0.52, ty + pz * s, s === 0 ? 0xfff0c0 : 0xffb24a, 0.12, 1.25);
          }
          this.triggerLight(x, z0 + 0.85, y, 0xffcc66, 2.8, 0.09);
        } else if (uk === UnitKind.NyxLasher) {
          this.spawnSlashArc(x, z0 + 0.62, y, tx, z1 + 0.55, ty, 0xe84aff, 1.25, 0.19);
          this.spawnSparkBurst(tx, z1 + 0.5, ty, 0x2df5c8, 5, 3.6, 10, 0.9);
          this.spawnSmokePuff(tx, z1 + 0.42, ty, 0x7a2cff, 0.28, 0.72, 0.28, 0.35);
        } else if (uk === UnitKind.MawLeviathan) {
          this.spawnSlashArc(x, z0 + 0.82, y, tx, z1 + 0.6, ty, 0xff3ab8, 1.95, 0.24);
          this.spawnRing(tx, z1, ty, 1.65, 0xff42b8, 0.28);
          this.spawnSparkBurst(tx, z1 + 0.55, ty, 0xd45aff, 10, 5.2, 12, 1.2);
          this.spawnSmokePuff(tx, z1 + 0.5, ty, 0x8a2cff, 0.4, 1.15, 0.34, 0.28);
          this.triggerLight(tx, z1 + 0.9, ty, 0xff3ab8, 3.4, 0.16);
          this.screenShake = Math.min(0.24, this.screenShake + 0.045);
        } else if (uk === UnitKind.RazorMite) {
          this.spawnLightningArc(x, z0 + 0.35, y, tx, z1 + 0.45, ty, 0x4ef6ff, 0.10);
          this.spawnSparkBurst(tx, z1 + 0.42, ty, 0x72ffff, 3, 2.8, 12, 0.65);
        } else if (uk === UnitKind.VesperSlinger) {
          this.spawnFlashSprite(x, z0 + 0.78, y, 0xd45aff, 0.28, 1.15, 0.14);
          this.spawnSmokePuff(x, z0 + 0.7, y, 0x2df5c8, 0.22, 0.7, 0.22, 0.4);
          this.triggerLight(x, z0 + 0.85, y, 0xd45aff, 2.2, 0.12);
        } else if (faction === Faction.Axiom) {
          this.spawnFlashSprite(x, z0 + 0.72, y, 0x9af8ff, 0.24, 1.05, 0.11);
          this.spawnHexRipple(x, z0 + 0.45, y, 0.68, 0x52f4ff, 0.18);
          this.triggerLight(x, z0 + 0.85, y, 0x52f4ff, 2.0, 0.09);
        } else if (faction === Faction.Vanguard) {
          this.spawnFlashSprite(x, z0 + 0.62, y, 0xffe2a0, 0.2, 0.85, 0.08);
          this.spawnTracer(x, z0 + 0.58, y, tx, z1 + 0.5, ty, 0xffc45a, 0.10, 0.9);
        } else {
          this.spawnFlashSprite(x, z0 + 0.58, y, 0x2df5c8, 0.2, 0.8, 0.1);
          this.spawnTracer(x, z0 + 0.55, y, tx, z1 + 0.5, ty, 0x2df5c8, 0.10, 0.9);
        }
        this.triggerAttackFromEvent(team, x, y, uk, tx, ty);
      } else if (kind === SimEventKind.RailBeam) {
        this.spawnRailBeam(x, rad, y, tx, z1 + 0.6, ty, 0xffc45a);
        this.spawnSmokeTrail(x, rad, y, tx, z1 + 0.55, ty, 0x8a8478, 5);
        this.triggerLight(x, rad + 0.6, y, 0xffc45a, 5.2, 0.26);
        this.screenShake = Math.min(0.28, this.screenShake + 0.10);
        this.triggerAttackFromEvent(team, x, y, UnitKind.Valkyrie, tx, ty);
      } else if (kind === SimEventKind.HitImpact) {
        this.spawnFactionHitImpact(this.factionForTeam(team), x, z0, y);
      } else if (kind === SimEventKind.SplashExplosion) {
        const faction = this.factionForTeam(team);
        if (faction === Faction.Vanguard) {
          this.spawnFlashSprite(x, z0 + 0.45, y, 0xfff1c8, 0.45, rad * 1.45, 0.18);
          this.spawnFlashSprite(x, z0 + 0.55, y, 0xff9a32, 0.6, rad * 2.1, 0.30);
          this.spawnChevronPulse(x, z0, y, rad * 1.25, 0xffb24a, 0.38);
          this.spawnScorchDecal(x, z0, y, rad * 0.85, 0x3a2414);
          this.spawnSparkBurst(x, z0 + 0.42, y, 0xffc45a, 14, 5.8, 12, 1.25);
          this.spawnSmokePuff(x, z0 + 0.55, y, 0x3a342c, 0.5, 1.4, 0.55, 0.45);
          this.triggerLight(x, z0 + 1.0, y, 0xff9a32, 4.8, 0.28);
        } else if (faction === Faction.Axiom) {
          this.spawnFlashSprite(x, z0 + 0.45, y, 0xffffff, 0.4, rad * 1.3, 0.16);
          this.spawnFlashSprite(x, z0 + 0.55, y, 0x52f4ff, 0.55, rad * 1.9, 0.26);
          this.spawnHexRipple(x, z0, y, rad * 1.25, 0x52f4ff, 0.4);
          this.spawnHexRipple(x, z0 + 0.12, y, rad * 0.82, 0xffd15c, 0.3);
          this.spawnSparkBurst(x, z0 + 0.42, y, 0x7dffe8, 12, 5.2, 12, 1.1);
          this.triggerLight(x, z0 + 1.0, y, 0x52f4ff, 4.8, 0.28);
        } else {
          const col = 0x2df5c8;
          this.spawnFlashSprite(x, z0 + 0.45, y, 0xffffff, 0.45, rad * 1.45, 0.18);
          this.spawnFlashSprite(x, z0 + 0.55, y, col, 0.6, rad * 2.1, 0.30);
          this.spawnRing(x, z0, y, rad * 1.25, col, 0.38);
          this.spawnRing(x, z0 + 0.12, y, rad * 0.85, 0xd44aff, 0.28);
          this.spawnScorchDecal(x, z0, y, rad * 0.85, 0x243b2f);
          this.spawnSparkBurst(x, z0 + 0.42, y, col, 14, 5.8, 12, 1.25);
          this.spawnSmokePuff(x, z0 + 0.5, y, 0x7a2cff, 0.42, 1.25, 0.42, 0.32);
          this.triggerLight(x, z0 + 1.0, y, col, 4.8, 0.28);
        }
      } else if (kind === SimEventKind.EmpPulse) {
        this.spawnEnergyDome(x, z0 + 0.15, y, rad * 1.05, 0x4ce8ff, 0.42);
        this.spawnFlashSprite(x, z0 + 0.9, y, 0xdffaff, 0.6, rad * 2.0, 0.24);
        this.spawnHexRipple(x, z0, y, rad * 1.25, 0x4ce8ff, 0.46);
        this.spawnHexRipple(x, z0 + 0.28, y, rad * 0.78, 0xffd15c, 0.34);
        for (let k = 0; k < 6; k++) {
          const ang = (k / 6) * Math.PI * 2 + Math.random() * 0.4;
          this.spawnLightningArc(
            x,
            z0 + 0.85,
            y,
            x + Math.cos(ang) * rad * 0.92,
            z0 + 0.25 + Math.random() * 0.9,
            y + Math.sin(ang) * rad * 0.92,
            k % 2 === 0 ? 0x62f2ff : 0xffe072,
            0.22,
          );
        }
        this.triggerLight(x, z0 + 1.2, y, 0x4ce8ff, 6.2, 0.36);
        this.screenShake = Math.min(0.30, this.screenShake + 0.11);
      } else if (kind === SimEventKind.BioNova) {
        this.spawnEnergyDome(x, z0 + 0.15, y, rad * 1.02, 0xff3ab8, 0.44);
        this.spawnFlashSprite(x, z0 + 0.8, y, 0x2df5c8, 0.6, rad * 2.2, 0.28);
        this.spawnRing(x, z0, y, rad * 1.28, 0xff3ab8, 0.48);
        this.spawnRing(x, z0 + 0.2, y, rad * 0.82, 0x2df5c8, 0.36);
        this.spawnScorchDecal(x, z0, y, rad * 0.92, 0x35144a);
        this.spawnSparkBurst(x, z0 + 0.5, y, 0xff3ab8, 22, 6.8, 12, 1.35);
        this.spawnSparkBurst(x, z0 + 0.4, y, 0x2df5c8, 12, 5.0, 9, 1.1);
        this.spawnSmokePuff(x, z0 + 0.55, y, 0x8a2cff, 0.55, 1.6, 0.5, 0.3);
        this.triggerLight(x, z0 + 1.2, y, 0xff3ab8, 6.4, 0.38);
        this.screenShake = Math.min(0.32, this.screenShake + 0.13);
      } else if (kind === SimEventKind.UnitDied) {
        const diedKind = Math.round(data[off + 7] ?? -1);
        const faction =
          diedKind >= UnitKind.Ranger && diedKind <= UnitKind.SporeForager
            ? factionForUnitKind(diedKind)
            : this.factionForTeam(team);
        this.spawnFactionDeath(faction, x, tx, y, rad);
      } else if (kind === SimEventKind.DashOrBuff) {
        this.spawnRing(x, z0, y, rad * 1.15, 0x5be3ff, 0.32);
        this.spawnFlashSprite(x, z0 + 0.5, y, 0x5be3ff, 0.28, 1.25, 0.18);
        if (x !== tx || y !== ty) {
          this.spawnTracer(x, z0 + 0.5, y, tx, z1 + 0.5, ty, 0x5be3ff, 0.20, 1.9);
        }
      } else if (kind === SimEventKind.PounceOrShift) {
        this.spawnRing(x, z0, y, 1.15, 0xd45aff, 0.32);
        this.spawnRing(tx, z1, ty, 1.25, 0x2df5c8, 0.32);
        this.spawnFlashSprite(tx, z1 + 0.45, ty, 0xd45aff, 0.28, 1.4, 0.18);
      } else if (kind === SimEventKind.HarvestPulse) {
        const val = data[off + 7];
        const encoded = Math.round(rad);
        // Sim encodes faction*10 + resourceKind. Vanguard is faction 0, so Alloy/Flux/Resonance
        // arrive as 0/1/2 and must still decode as Vanguard rather than an unknown faction.
        const faction = Math.floor(encoded / 10);
        const resKind = encoded % 10;
        const isDropoff = val > 1.5;
        const col =
          resKind === ResourceKind.Alloy
            ? 0xffb845
            : resKind === ResourceKind.Flux
              ? 0x32e6ff
              : 0xd85eff;

        if (isDropoff) {
          this.spawnTracer(x, z0 + 0.55, y, tx, z1 + 0.65, ty, col, 0.22);
          this.spawnSparkBurst(tx, z1 + 0.55, ty, col, 3, 2.2, 10);
        } else if (faction === Faction.Vanguard) {
          // Vanguard Scavenger Rig: mechanical drill / siphon bell / Faraday pincer
          if (resKind === ResourceKind.Alloy) {
            this.spawnSparkBurst(tx, z1 + 0.48, ty, 0xffa834, 7, 3.8, 12);
            this.triggerLight(tx, z1 + 0.55, ty, 0x32e6ff, 2.2, 0.14);
          } else if (resKind === ResourceKind.Flux) {
            this.spawnRing(tx, z1 + 0.28, ty, 0.85, 0x4ceeff, 0.42);
            this.spawnSparkBurst(tx, z1 + 0.55, ty, 0x32e6ff, 4, 1.8, 9);
          } else {
            this.triggerLight(tx, z1 + 0.75, ty, 0x32e6ff, 2.0, 0.12);
            this.spawnSparkBurst(tx, z1 + 0.72, ty, 0xe04dff, 5, 2.6, 11);
          }
        } else if (faction === Faction.Axiom) {
          // Axiom Fabricator Drone: laser lattice / induction vortex / harmonic resonance
          if (resKind === ResourceKind.Alloy) {
            this.spawnSparkBurst(tx, z1 + 0.48, ty, 0xffc44d, 4, 1.5, 9);
            this.triggerLight(tx, z1 + 0.48, ty, 0x32e6ff, 1.4, 0.12);
          } else if (resKind === ResourceKind.Flux) {
            this.spawnRing(tx, z1 + 0.22, ty, 0.75, 0x32e6ff, 0.38);
            this.spawnRing(tx, z1 + 0.55, ty, 0.52, 0x72f2ff, 0.34);
            this.spawnTracer(tx, z1 + 0.22, ty, tx, z1 + 1.42, ty, 0x32e6ff, 0.32);
          } else {
            this.spawnSparkBurst(tx, z1 + 1.10, ty, 0xe04dff, 3, 1.4, 8);
            this.spawnSparkBurst(tx, z1 + 0.85, ty, 0x42ecff, 2, 1.2, 8);
          }
        } else if (faction === Faction.Xenovir) {
          // Xenovir Spore Forager: corrosive acid / gill-vent siphon / bio-harmonic tendrils
          if (resKind === ResourceKind.Alloy) {
            this.spawnRing(tx, z1 + 0.18, ty, 0.62, 0x28f0c8, 0.40);
            this.spawnSparkBurst(tx, z1 + 0.42, ty, 0xffaa2b, 5, 2.1, 11);
          } else if (resKind === ResourceKind.Flux) {
            this.spawnTracer(tx, z1 + 0.22, ty, tx, z1 + 0.92, ty, 0x30e8ff, 0.30);
            this.spawnSparkBurst(tx, z1 + 0.88, ty, 0xd85eff, 3, 1.8, 10);
            this.spawnSparkBurst(tx, z1 + 0.80, ty, 0x32e6ff, 3, 1.8, 9);
          } else {
            this.spawnTracer(x, z0 + 0.52, y + 0.12, tx, z1 + 0.85, ty, 0xe04dff, 0.32);
            this.spawnTracer(x, z0 + 0.52, y - 0.12, tx, z1 + 0.68, ty, 0xaa44ff, 0.28);
            this.spawnRing(x, z0 + 0.22, y, 0.85, 0xe04dff, 0.36);
          }
        }
      } else if (kind === SimEventKind.BuildingPlaced) {
        const faction = this.factionForTeam(team);
        const col = this.selectionColorForFaction(faction);
        if (faction === Faction.Axiom) this.spawnHexRipple(x, z0, y, rad * 1.4, col, 0.42);
        else if (faction === Faction.Vanguard) this.spawnChevronPulse(x, z0, y, rad * 1.4, col, 0.42);
        else this.spawnMappedPulse(x, z0, y, rad * 1.45, col, 0.42, this.getVfxMyceliumTex());
        this.triggerLight(x, z0 + 1.0, y, col, 4.0, 0.25);
      } else if (kind === SimEventKind.UnitTrained) {
        const faction = this.factionForTeam(team);
        const col = this.selectionColorForFaction(faction);
        if (faction === Faction.Axiom) this.spawnHexRipple(x, z0, y, rad * 1.6, col, 0.35);
        else if (faction === Faction.Vanguard) this.spawnChevronPulse(x, z0, y, rad * 1.6, col, 0.35);
        else this.spawnMappedPulse(x, z0, y, rad * 1.6, col, 0.35, this.getVfxMyceliumTex());
      }
    }
  }

  private spawnRailBeam(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    const dir = end.clone().sub(start);
    const len = Math.max(0.1, dir.length());
    dir.normalize();
    const quat = new THREE.Quaternion().setFromUnitVectors(this.upVec, dir);
    const mid = start.clone().lerp(end, 0.5);

    // Outer plasma glow sheath
    const outerMat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.68,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const outerMesh = new THREE.Mesh(this.cylGeo, outerMat);
    outerMesh.scale.set(2.8, len, 2.8);
    outerMesh.position.copy(mid);
    outerMesh.quaternion.copy(quat);
    this.scene.add(outerMesh);
    this.beams.push({ mesh: outerMesh, life: 0.34, maxLife: 0.34, baseScale: 2.8 });

    // Inner blinding white-hot rail core
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 1.0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const coreMesh = new THREE.Mesh(this.cylGeo, coreMat);
    coreMesh.scale.set(0.95, len, 0.95);
    coreMesh.position.copy(mid);
    coreMesh.quaternion.copy(quat);
    this.scene.add(coreMesh);
    this.beams.push({ mesh: coreMesh, life: 0.24, maxLife: 0.24, baseScale: 0.95 });

    // Muzzle blast flare + 4 sonic shockwave rings along the rail path
    this.spawnFlashSprite(x0, y0, z0, 0xffffff, 0.55, 2.4, 0.16);
    this.spawnFlashSprite(x0, y0, z0, color, 0.85, 3.2, 0.24);
    for (let k = 1; k <= 4; k++) {
      const t = k * 0.2;
      const p = start.clone().lerp(end, t);
      this.spawnRing(p.x, p.y - 0.5, p.z, 1.1 + k * 0.18, color, 0.22 + k * 0.03);
    }
    this.spawnSparkBurst(x0, y0, z0, color, 8, 5.5, 11, 1.15);
  }

  private spawnTracer(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    dur: number,
    widthScale = 1.0,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    const dir = end.clone().sub(start);
    const len = Math.max(0.05, dir.length());
    dir.normalize();

    const group = new THREE.Group();
    group.position.copy(start).lerp(end, 0.5);
    group.quaternion.setFromUnitVectors(this.upVec, dir);

    const outer = new THREE.Mesh(
      this.boltGeo,
      new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.72,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    outer.scale.set(1.65 * widthScale, len, 1.65 * widthScale);
    group.add(outer);

    const core = new THREE.Mesh(
      this.boltGeo,
      new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.96,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    core.scale.set(0.62 * widthScale, len * 0.96, 0.62 * widthScale);
    group.add(core);

    this.scene.add(group);
    this.tracers.push({ group, life: dur, maxLife: dur, baseScale: 1.0 });
  }

  private spawnLightningArc(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    dur: number,
  ): void {
    const segs = 6;
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const j = i === 0 || i === segs ? 0 : 0.28;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + (Math.random() - 0.5) * j,
          y0 + (y1 - y0) * t + (Math.random() - 0.5) * j,
          z0 + (z1 - z0) * t + (Math.random() - 0.5) * j,
        ),
      );
    }
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    const mat = new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity: 0.98,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const line = new THREE.Line(geo, mat);
    this.scene.add(line);
    this.lightnings.push({ line, life: dur, maxLife: dur });
  }

  private spawnRing(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxRingTex(),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.09, z);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: dur,
      maxLife: dur,
      startScale: 0.2,
      endScale: radius,
    });
  }

  private spawnFlashSprite(
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
  ): void {
    if (this.flashes.length > 140) return;
    const mat = new THREE.SpriteMaterial({
      color,
      map: this.getVfxGlowTex(),
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const sprite = new THREE.Sprite(mat);
    sprite.position.set(x, y, z);
    sprite.scale.setScalar(startScale);
    this.scene.add(sprite);
    this.flashes.push({ sprite, life: dur, maxLife: dur, startScale, endScale });
  }

  private spawnEnergyDome(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.36,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.domeGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.setScalar(0.2);
    this.scene.add(mesh);
    this.domes.push({ mesh, life: dur, maxLife: dur, startScale: 0.2, endScale: radius });
  }

  private spawnSlashArc(
    x: number,
    y: number,
    z: number,
    tx: number,
    ty: number,
    tz: number,
    color: number,
    radius: number,
    dur: number,
  ): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxSlashTex(),
      transparent: true,
      opacity: 0.95,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.position.set((x + tx) * 0.5, (y + ty) * 0.5, (z + tz) * 0.5);
    const yaw = Math.atan2(tz - z, tx - x);
    mesh.rotation.set(-Math.PI * 0.42, 0, -yaw);
    mesh.scale.setScalar(radius * 0.65);
    this.scene.add(mesh);
    this.slashes.push({
      mesh,
      life: dur,
      maxLife: dur,
      spin: Math.random() < 0.5 ? 2.6 : -2.6,
      startScale: radius * 0.65,
      endScale: radius * 1.15,
    });
  }

  private spawnScorchDecal(x: number, y: number, z: number, radius: number, color: number): void {
    if (this.decals.length > 48) {
      const old = this.decals.shift()!;
      this.scene.remove(old.mesh);
      (old.mesh.material as THREE.Material).dispose();
    }
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxScorchTex(),
      transparent: true,
      opacity: 0.58,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.rotation.z = Math.random() * Math.PI * 2;
    mesh.position.set(x, y + 0.04, z);
    mesh.scale.setScalar(radius);
    this.scene.add(mesh);
    this.decals.push({ mesh, life: 5.5, maxLife: 5.5, startScale: radius, endScale: radius });
  }

  private spawnSmokePuff(
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
    rise: number,
  ): void {
    if (this.smokes.length > 48) return;
    const mat = new THREE.SpriteMaterial({
      color,
      map: this.getVfxGlowTex(),
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
    });
    const sprite = new THREE.Sprite(mat);
    sprite.position.set(x, y, z);
    sprite.scale.setScalar(startScale);
    this.scene.add(sprite);
    this.smokes.push({ sprite, life: dur, maxLife: dur, startScale, endScale, rise });
  }

  private spawnSmokeTrail(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    count: number,
  ): void {
    for (let i = 1; i <= count; i++) {
      const t = i / (count + 1);
      this.spawnSmokePuff(
        x0 + (x1 - x0) * t,
        y0 + (y1 - y0) * t,
        z0 + (z1 - z0) * t,
        color,
        0.28,
        0.85,
        0.38 + i * 0.03,
        0.55,
      );
    }
  }

  private spawnMappedPulse(
    x: number,
    y: number,
    z: number,
    radius: number,
    color: number,
    dur: number,
    map: THREE.CanvasTexture,
  ): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.09, z);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: dur,
      maxLife: dur,
      startScale: 0.2,
      endScale: radius,
    });
  }

  private spawnHexRipple(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    this.spawnMappedPulse(x, y, z, radius, color, dur, this.getVfxHexTex());
  }

  private spawnChevronPulse(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    this.spawnMappedPulse(x, y, z, radius, color, dur, this.getVfxChevronTex());
  }

  private spawnFactionHitImpact(faction: number, x: number, z: number, y: number): void {
    if (faction === Faction.Vanguard) {
      this.spawnFlashSprite(x, z + 0.55, y, 0xfff1c8, 0.16, 0.72, 0.09);
      this.spawnFlashSprite(x, z + 0.55, y, 0xff9a32, 0.26, 1.05, 0.14);
      this.spawnSparkBurst(x, z + 0.52, y, 0xffc45a, 7, 4.8, 16, 0.95);
      this.spawnSparkBurst(x, z + 0.48, y, 0x8a8478, 3, 3.2, 18, 0.7);
    } else if (faction === Faction.Axiom) {
      this.spawnFlashSprite(x, z + 0.55, y, 0xffffff, 0.14, 0.62, 0.08);
      this.spawnFlashSprite(x, z + 0.55, y, 0x52f4ff, 0.24, 0.95, 0.13);
      this.spawnHexRipple(x, z + 0.08, y, 0.72, 0x62f4ff, 0.2);
      this.spawnSparkBurst(x, z + 0.52, y, 0xffd15c, 4, 3.6, 12, 0.75);
    } else {
      this.spawnFlashSprite(x, z + 0.55, y, 0x2df5c8, 0.18, 0.78, 0.1);
      this.spawnFlashSprite(x, z + 0.52, y, 0xd45aff, 0.22, 0.9, 0.13);
      this.spawnSparkBurst(x, z + 0.5, y, 0x2df5c8, 6, 4.0, 12, 0.9);
      this.spawnSmokePuff(x, z + 0.42, y, 0x7a2cff, 0.22, 0.7, 0.28, 0.25);
    }
  }

  private spawnFactionDeath(faction: number, x: number, z: number, y: number, radius: number): void {
    const deathR = Math.max(0.85, radius * 1.6);
    if (faction === Faction.Vanguard) {
      this.spawnFlashSprite(x, z + 0.5, y, 0xfff1c8, 0.45, 2.2, 0.20);
      this.spawnFlashSprite(x, z + 0.55, y, 0xff9a32, 0.35, 1.8, 0.26);
      this.spawnChevronPulse(x, z, y, deathR, 0xffb24a, 0.30);
      this.spawnScorchDecal(x, z, y, 0.85, 0x2a1c12);
      this.spawnSparkBurst(x, z + 0.45, y, 0xffb852, 10, 5.2, 14, 1.2);
      this.spawnSparkBurst(x, z + 0.45, y, 0x8a8478, 6, 4.0, 16, 0.9);
      this.spawnSmokePuff(x, z + 0.55, y, 0x2c2824, 0.45, 1.45, 0.7, 0.55);
      this.spawnSmokePuff(x, z + 0.7, y, 0xff8a32, 0.22, 0.7, 0.4, 0.35);
      this.triggerLight(x, z + 0.9, y, 0xffae4a, 3.6, 0.18);
    } else if (faction === Faction.Axiom) {
      this.spawnFlashSprite(x, z + 0.5, y, 0xdffaff, 0.4, 1.9, 0.18);
      this.spawnFlashSprite(x, z + 0.55, y, 0x52f4ff, 0.32, 1.6, 0.24);
      this.spawnHexRipple(x, z, y, deathR, 0x62f4ff, 0.32);
      this.spawnHexRipple(x, z + 0.08, y, deathR * 0.7, 0xffd15c, 0.24);
      this.spawnSparkBurst(x, z + 0.45, y, 0x7dffe8, 10, 4.8, 11, 1.05);
      this.spawnSparkBurst(x, z + 0.5, y, 0xffd15c, 6, 3.8, 10, 0.85);
      this.triggerLight(x, z + 0.9, y, 0x52f4ff, 3.4, 0.18);
    } else {
      this.spawnFlashSprite(x, z + 0.5, y, 0x2df5c8, 0.42, 2.0, 0.20);
      this.spawnFlashSprite(x, z + 0.55, y, 0xd45aff, 0.35, 1.8, 0.26);
      this.spawnRing(x, z, y, deathR, 0xd45aff, 0.30);
      this.spawnScorchDecal(x, z, y, 0.9, 0x2a1438);
      this.spawnSparkBurst(x, z + 0.45, y, 0xd45aff, 10, 5.0, 11, 1.15);
      this.spawnSparkBurst(x, z + 0.4, y, 0x2df5c8, 8, 4.2, 9, 1.0);
      this.spawnSmokePuff(x, z + 0.5, y, 0x6a28c8, 0.42, 1.35, 0.55, 0.32);
      this.triggerLight(x, z + 0.9, y, 0xd45aff, 3.6, 0.18);
    }
  }

  private spawnSparkBurst(
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    speed: number,
    gravity: number,
    scale = 1.0,
  ): void {
    if (this.bursts.length > 260) return;
    for (let i = 0; i < count; i++) {
      const mat = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 1,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const mesh = new THREE.Mesh(this.sparkGeo, mat);
      const ang = Math.random() * Math.PI * 2;
      const spd = (0.4 + Math.random() * 0.85) * speed;
      const vx = Math.cos(ang) * spd;
      const vy = 1.6 + Math.random() * speed * 0.7;
      const vz = Math.sin(ang) * spd;
      mesh.position.set(x, y, z);
      mesh.scale.set(scale, 0.25 * scale, scale);
      this.scene.add(mesh);
      this.bursts.push({
        mesh,
        vx,
        vy,
        vz,
        gravity,
        life: 0.22 + Math.random() * 0.18,
        maxLife: 0.4,
        baseScale: scale,
      });
    }
  }

  private createUnitVisual(team: number, kind: number, radius: number): UnitVisual {
    const root = new THREE.Group();
    const modelRoot = new THREE.Group();
    root.add(modelRoot);

    const prefab = this.modelPrefabs.get(kind);
    const model: THREE.Object3D = prefab
      ? SkeletonUtils.clone(prefab)
      : new THREE.Mesh(this.sphereGeo, this.matHitFlash);
    modelRoot.add(model);

    const targetW = UNIT_TARGET_WIDTH[kind] ?? Math.max(0.5, radius * 2);
    model.updateMatrixWorld(true);
    const bounds = new THREE.Box3().setFromObject(model);
    const size = bounds.getSize(new THREE.Vector3());
    const horiz = Math.max(size.x, size.z);
    let visualHeight = targetW;
    if (horiz > 0.01 && size.y > 0.01) {
      const fit = targetW / horiz;
      model.scale.setScalar(fit);
      const cx = (bounds.min.x + bounds.max.x) * 0.5;
      const cz = (bounds.min.z + bounds.max.z) * 0.5;
      model.position.set(-cx * fit, -bounds.min.y * fit, -cz * fit);
      visualHeight = Math.max(0.3, size.y * fit);
    } else {
      model.scale.setScalar(targetW);
      visualHeight = targetW;
    }
    const bodyFit = model.scale.x || 1;
    const bodyOffset = model.position.clone();

    // Subtle grounding shadow disc
    const shadowDisc = new THREE.Mesh(this.shadowDiscGeo, this.matShadowDisc);
    shadowDisc.rotation.x = -Math.PI / 2;
    shadowDisc.scale.setScalar(radius * 1.15);
    shadowDisc.position.y = 0.025;
    root.add(shadowDisc);

    const unitFaction = factionForUnitKind(kind);
    const selMat = new THREE.MeshBasicMaterial({
      color: this.selectionColorForFaction(unitFaction),
      map: this.selectionTexForFaction(unitFaction),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const selRing = new THREE.Mesh(this.quadGeo, selMat);
    selRing.rotation.x = -Math.PI / 2;
    selRing.scale.setScalar(radius * 1.42);
    selRing.position.y = 0.04;
    selRing.visible = false;
    root.add(selRing);

    const holdMat = new THREE.MeshBasicMaterial({
      color: 0xffd24c,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.82,
      depthWrite: false,
    });
    const holdRing = new THREE.Mesh(this.holdGeo, holdMat);
    holdRing.rotation.x = -Math.PI / 2;
    holdRing.scale.setScalar(radius * 1.24);
    holdRing.position.y = 0.038;
    holdRing.visible = false;
    root.add(holdRing);

    const buffMat = new THREE.MeshBasicMaterial({
      color: 0x4de8ff,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    const buffHalo = new THREE.Mesh(this.ringGeo, buffMat);
    buffHalo.rotation.x = -Math.PI / 2;
    buffHalo.scale.setScalar(radius * 1.52);
    buffHalo.position.y = 0.045;
    root.add(buffHalo);

    // Find named sub-nodes from the Blender GLB for crisp procedural animation
    const flashTargets: THREE.Mesh[] = [];
    const flashRestoreMats: (THREE.Material | THREE.Material[])[] = [];
    modelRoot.traverse((obj) => {
      if ((obj as THREE.SkinnedMesh).isSkinnedMesh) {
        obj.frustumCulled = false;
      }
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        if (!m.name.includes('ShieldPane')) {
          flashTargets.push(m);
          flashRestoreMats.push(m.material);
        }
      }
    });

    let mixer: THREE.AnimationMixer | undefined;
    let actions: UnitVisual['actions'] | undefined;
    let activeActionName: string | undefined;
    const clips = this.modelAnimations.get(kind);
    if (clips && clips.length > 0) {
      mixer = new THREE.AnimationMixer(model);
      const findClip = (needle: string) =>
        clips.find((c) => c.name.toLowerCase().includes(needle));
      const idleClip = findClip('idle') ?? clips[0];
      const walkClip = findClip('walk');
      const attackClip = findClip('attack');
      actions = {
        idle: idleClip ? mixer.clipAction(idleClip) : undefined,
        walk: walkClip ? mixer.clipAction(walkClip) : undefined,
        attack: attackClip ? mixer.clipAction(attackClip) : undefined,
      };
      if (actions.attack) {
        actions.attack.setLoop(THREE.LoopOnce, 1);
        actions.attack.clampWhenFinished = true;
      }
      if (actions.idle) {
        actions.idle.play();
        actions.idle.time = Math.random() * idleClip.duration;
        activeActionName = 'idle';
      }
    }

    const muzzleFlash = new THREE.Mesh(
      this.sphereGeo,
      new THREE.MeshBasicMaterial({
        color: muzzleColorForKind(kind),
        transparent: true,
        opacity: 0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    muzzleFlash.scale.setScalar(0.08);
    muzzleFlash.position.set(0.46, Math.max(0.28, visualHeight * 0.52), 0);
    muzzleFlash.visible = false;
    modelRoot.add(muzzleFlash);

    let cargoMesh: THREE.Mesh | undefined;
    let harvesterRig: UnitVisual['harvesterRig'];
    const mkLocalBeam = (color: number, radius = 0.03, opacity = 0.85) => {
      const m = new THREE.Mesh(
        new THREE.CylinderGeometry(radius, radius, 1, 6),
        new THREE.MeshBasicMaterial({
          color,
          transparent: true,
          opacity,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      m.visible = false;
      modelRoot.add(m);
      return m;
    };

    const ensureSoftHarvestTextures = () => {
      if (!this.plasmaSwirlTex) {
        const cv = document.createElement('canvas');
        cv.width = 128;
        cv.height = 128;
        const ctx = cv.getContext('2d')!;
        const img = ctx.createImageData(128, 128);
        for (let y = 0; y < 128; y++) {
          const v = y / 127;
          const vFade = Math.sin(v * Math.PI);
          for (let x = 0; x < 128; x++) {
            const u = x / 127;
            const strand1 = Math.pow(0.5 + 0.5 * Math.sin((u * 3 + v * 2.5) * Math.PI * 2), 3.0);
            const strand2 = Math.pow(0.5 + 0.5 * Math.sin((u * 2 - v * 3.0) * Math.PI * 2), 4.0);
            const a = Math.min(1, (strand1 * 0.75 + strand2 * 0.55) * vFade);
            const i = (y * 128 + x) * 4;
            img.data[i] = 100;
            img.data[i + 1] = 240;
            img.data[i + 2] = 255;
            img.data[i + 3] = Math.round(a * 210);
          }
        }
        ctx.putImageData(img, 0, 0);
        this.plasmaSwirlTex = new THREE.CanvasTexture(cv);
        this.plasmaSwirlTex.wrapS = THREE.RepeatWrapping;
        this.plasmaSwirlTex.wrapT = THREE.ClampToEdgeWrapping;
      }
      if (!this.acidPoolTex) {
        this.acidPoolTex = this.createRadialGlowTexture(
          'rgba(105, 255, 210, 0.90)',
          'rgba(32, 220, 175, 0.48)',
          'rgba(10, 120, 95, 0.0)',
        );
      }
    };
    ensureSoftHarvestTextures();

    if (kind === UnitKind.ScavengerRig) {
      // High-detail PBR Ferrite Alloy chunks extracted from resource_ferrite_alloy.glb
      const ferriteCargo = new THREE.Group();
      const ferriteChunks: THREE.Object3D[] = [];
      const fPrefab = this.harvestPrefabs.get('vanguard_ferrite');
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
      const pPrefab = this.harvestPrefabs.get('vanguard_plasma');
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
      const rPrefab = this.harvestPrefabs.get('vanguard_resonance');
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
    } else if (kind === UnitKind.FabricatorDrone) {
      const aPrefab = this.harvestPrefabs.get('axiom_harvest');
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
          map: this.plasmaSwirlTex,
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
    } else if (kind === UnitKind.SporeForager) {
      const xPrefab = this.harvestPrefabs.get('xenovir_harvest');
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
          map: this.acidPoolTex,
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
          map: this.plasmaSwirlTex,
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
    }

    this.scene.add(root);
    return {
      root,
      modelRoot,
      legL: modelRoot.getObjectByName('LegL'),
      legR: modelRoot.getObjectByName('LegR'),
      weapon: modelRoot.getObjectByName('Weapon'),
      turret: modelRoot.getObjectByName('Turret'),
      shieldNode: modelRoot.getObjectByName('Shield'),
      coreNode: modelRoot.getObjectByName('Core'),
      ringNode: modelRoot.getObjectByName('Ring'),
      platesNode: modelRoot.getObjectByName('Plates'),
      clawL: modelRoot.getObjectByName('ClawL'),
      clawR: modelRoot.getObjectByName('ClawR'),
      sacNode: modelRoot.getObjectByName('Sac'),
      ventsNode: modelRoot.getObjectByName('Vents'),
      cargoMesh,
      harvesterRig,
      harvestFill: 0,
      harvestPose: 0,
      selRing,
      holdRing,
      buffHalo,
      flashTargets,
      flashRestoreMats,
      flashTimer: 0,
      lastHealth: 2,
      team,
      kind,
      recoil: 0,
      mixer,
      actions,
      activeActionName,
      visualHeight,
      bodyFit,
      bodyOffset,
      visualFacing: 0,
      facingReady: false,
      prevAnimState: 0,
      brace: 0,
      shotAge: -1,
      attackHold: 0,
      aimYaw: 0,
      hasAim: false,
      muzzleFlash,
    };
  }

  private triggerAttackFromEvent(
    team: number,
    x: number,
    y: number,
    kind: number,
    tx: number,
    ty: number,
  ): void {
    let best: UnitVisual | undefined;
    let bestDist = 1.75;
    for (const vis of this.unitVisuals.values()) {
      if (vis.team !== team || vis.kind !== kind) continue;
      const dist = Math.hypot(vis.root.position.x - x, vis.root.position.z - y);
      if (dist < bestDist) {
        bestDist = dist;
        best = vis;
      }
    }
    if (best) this.beginUnitShot(best, tx, ty);
  }

  private beginUnitShot(vis: UnitVisual, tx: number, ty: number): void {
    vis.shotAge = 0;
    vis.attackHold = attackHoldDuration(vis.kind);
    vis.brace = 1;
    const dx = tx - vis.root.position.x;
    const dy = ty - vis.root.position.z;
    if (dx * dx + dy * dy > 0.0004) {
      vis.aimYaw = Math.atan2(dy, dx);
      vis.hasAim = true;
    }
    if (vis.actions?.attack) {
      vis.actions.attack.reset().setLoop(THREE.LoopOnce, 1).play();
      if (vis.activeActionName && vis.activeActionName !== 'attack') {
        const prev = vis.actions[vis.activeActionName as 'idle' | 'walk' | 'attack'];
        if (prev && prev !== vis.actions.attack) {
          prev.crossFadeTo(vis.actions.attack, 0.08, false);
        }
      }
      vis.activeActionName = 'attack';
    }
    if (vis.muzzleFlash) {
      vis.muzzleFlash.visible = true;
      (vis.muzzleFlash.material as THREE.MeshBasicMaterial).opacity = 0.95;
    }
  }

  private getOrCreateHpBar(id: number, team: number, hasShield: boolean): HpBarDom {
    let dom = this.hpBars.get(id);
    if (dom) return dom;

    const root = document.createElement('div');
    root.className = `hp-bar ${team === 0 ? 'team0' : 'team1'}`;

    const shieldFill = document.createElement('div');
    shieldFill.className = 'shield-fill';
    if (!hasShield) shieldFill.style.display = 'none';

    const hpFill = document.createElement('div');
    hpFill.className = 'hp-fill';

    root.appendChild(shieldFill);
    root.appendChild(hpFill);
    this.hpLayer.appendChild(root);

    dom = { root, shieldFill, hpFill };
    this.hpBars.set(id, dom);
    return dom;
  }

  renderFrame(
    unitData: Float32Array,
    unitCount: number,
    projData: Float32Array,
    projCount: number,
    zoneData: Float32Array,
    zoneCount: number,
    linkData: Float32Array,
    linkCount: number,
    resData: Float32Array,
    resCount: number,
    bldgData: Float32Array,
    bldgCount: number,
    selectedIds: ReadonlySet<number>,
    alpha: number,
    dt: number,
    elapsedSec: number,
    selectedBuildingId: number | null = null,
    queueData: Float32Array | null = null,
    queueCount = 0,
  ): void {
    const aliveIds = new Set<number>();
    this.lastRenderedUnits.clear();
    this.renderer.shadowMap.enabled = unitCount <= 120;

    this.syncResources(resData, resCount, elapsedSec, dt);
    this.syncBuildings(bldgData, bldgCount, elapsedSec, dt, selectedBuildingId);
    this.syncCommandOverlays(selectedIds, selectedBuildingId, queueData, queueCount);

    // Lowest unit id owns the siphon visual if two snapshots ever name the same node.
    const harvestOwner = new Map<number, number>();
    for (let i = 0; i < unitCount; i++) {
      const off = i * UNIT_STRIDE;
      const id = Math.round(unitData[off]);
      const kind = Math.round(unitData[off + 2]);
      const formMode = Math.round(unitData[off + 18]);
      const harvestNodeId = Math.round(unitData[off + 20] ?? 0);
      if (!isHarvesterKind(kind) || formMode < 11 || formMode > 13 || harvestNodeId <= 0) continue;
      const prev = harvestOwner.get(harvestNodeId);
      if (prev === undefined || id < prev) harvestOwner.set(harvestNodeId, id);
    }

    for (let i = 0; i < unitCount; i++) {
      const off = i * UNIT_STRIDE;
      const id = Math.round(unitData[off]);
      const team = Math.round(unitData[off + 1]);
      const kind = Math.round(unitData[off + 2]);
      const x = unitData[off + 3];
      const y = unitData[off + 4];
      const z = unitData[off + 5];
      const px = unitData[off + 6];
      const py = unitData[off + 7];
      const pz = unitData[off + 8];
      const facing = unitData[off + 9];
      const hpRatio = unitData[off + 10];
      const shieldRatio = unitData[off + 11];
      const radius = unitData[off + 12];
      const animState = Math.round(unitData[off + 13]);
      const animPhase = unitData[off + 14];
      const buffActive = unitData[off + 15] > 0.5;
      const abilityCdRatio = unitData[off + 16];
      const orderFlag = Math.round(unitData[off + 17]);
      const formMode = Math.round(unitData[off + 18]);
      const meshLinks = Math.round(unitData[off + 19]);
      const harvestNodeId = Math.round(unitData[off + 20] ?? 0);

      aliveIds.add(id);

      const ix = px + (x - px) * alpha;
      const iy = py + (y - py) * alpha;
      const iz = pz + (z - pz) * alpha;

      this.lastRenderedUnits.set(id, {
        id,
        team,
        kind,
        x: ix,
        y: iy,
        z: iz,
        radius,
        hpRatio,
        shieldRatio,
        buffActive,
        abilityCdRatio,
        formMode,
        meshLinks,
      });

      let vis = this.unitVisuals.get(id);
      if (vis && (vis.kind !== kind || vis.team !== team)) {
        vis.mixer?.stopAllAction();
        if (vis.muzzleFlash) {
          (vis.muzzleFlash.material as THREE.Material).dispose();
        }
        this.scene.remove(vis.root);
        this.unitVisuals.delete(id);
        const oldHp = this.hpBars.get(id);
        if (oldHp) {
          oldHp.root.remove();
          this.hpBars.delete(id);
        }
        vis = undefined;
      }
      if (!vis) {
        vis = this.createUnitVisual(team, kind, radius);
        this.unitVisuals.set(id, vis);
      }

      const totalHealth = hpRatio + shieldRatio;
      if (totalHealth < vis.lastHealth - 0.002) {
        vis.flashTimer = 0.075;
        for (const m of vis.flashTargets) {
          m.material = this.matHitFlash;
        }
      }
      vis.lastHealth = totalHealth;

      if (vis.flashTimer > 0) {
        vis.flashTimer -= dt;
        if (vis.flashTimer <= 0) {
          for (let k = 0; k < vis.flashTargets.length; k++) {
            vis.flashTargets[k].material = vis.flashRestoreMats[k];
          }
        }
      }

      vis.root.position.set(ix, iz + this.buildingExitRampLift(ix, iy, team), iy);

      const isMoving = animState === 1;
      const isWindup = animState === 2;
      const isBackswing = animState === 3;
      const isPouncing = animState === 4;

      if (isWindup) {
        vis.brace = Math.min(1, vis.brace + dt * 12);
      } else {
        vis.brace = Math.max(0, vis.brace - dt * 7);
      }

      const shotFromPhase =
        vis.shotAge < 0 &&
        (isBackswing || (vis.prevAnimState === 2 && !isWindup));
      if (shotFromPhase) {
        this.beginUnitShot(vis, ix + Math.cos(facing), iy + Math.sin(facing));
      }
      vis.prevAnimState = animState;

      if (vis.shotAge >= 0) vis.shotAge += dt;
      if (vis.attackHold > 0) vis.attackHold = Math.max(0, vis.attackHold - dt);
      if (isMoving && !isWindup && !isBackswing) {
        vis.attackHold = 0;
        vis.shotAge = -1;
        vis.brace = 0;
        vis.hasAim = false;
      }
      if (vis.shotAge > 0.85) vis.shotAge = -1;
      if (vis.attackHold <= 0 && !isWindup && !isBackswing) vis.hasAim = false;

      const isFiring = isWindup || isBackswing || vis.attackHold > 0;
      const aimFacing = vis.hasAim && isFiring ? vis.aimYaw : facing;
      if (!vis.facingReady) {
        vis.visualFacing = aimFacing;
        vis.facingReady = true;
      } else if (dt > 0) {
        const turnRate = isFiring ? 14 : 26;
        vis.visualFacing = lerpAngle(vis.visualFacing, aimFacing, 1 - Math.exp(-turnRate * dt));
      }
      vis.modelRoot.rotation.y = -vis.visualFacing;

      if (vis.legL && vis.legR) {
        const swing = isMoving ? Math.sin(animPhase * 2.1) * 0.42 : 0;
        vis.legL.rotation.z = swing;
        vis.legR.rotation.z = -swing;
      }
      if (vis.coreNode) {
        vis.coreNode.rotation.y += dt * 2.4;
      }
      if (vis.ringNode) {
        vis.ringNode.rotation.z += dt * 1.9;
      }
      if (vis.platesNode) {
        vis.platesNode.rotation.y += dt * (formMode === 1 ? 3.5 : 1.1);
        const s = formMode === 1 ? 1.35 : 1.0;
        vis.platesNode.scale.setScalar(s);
      }
      if (vis.clawL && vis.clawR) {
        const slash = isPouncing || isFiring ? 0.65 : isMoving ? Math.sin(animPhase * 2.4) * 0.25 : 0;
        vis.clawL.rotation.y = slash;
        vis.clawR.rotation.y = -slash;
      }
      if (vis.sacNode) {
        const pulse = 1.0 + Math.sin(elapsedSec * 7 + id) * 0.1;
        vis.sacNode.scale.setScalar(pulse);
      }
      if (vis.shieldNode) {
        vis.shieldNode.scale.setScalar(buffActive ? 1.25 : 1.0);
      }
      if (isFiring) {
        vis.recoil = 0.14;
      } else {
        vis.recoil = Math.max(0, vis.recoil - dt * 0.9);
      }
      if (vis.weapon) {
        vis.weapon.position.x = (kind === UnitKind.Valkyrie ? 0.35 : kind === UnitKind.ScavengerRig ? 0.48 : 0.24) - vis.recoil;
      }
      // Compute hoverBob before harvester targeting so 3D beam endpoints match rendered transforms
      const hoverBob =
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver ||
        kind === UnitKind.VesperSlinger ||
        kind === UnitKind.FabricatorDrone
          ? Math.sin(elapsedSec * 4.2 + id) * 0.04
          : !vis.mixer && isMoving
            ? Math.abs(Math.sin(animPhase * 1.5)) * 0.028
            : 0;

      // Reset procedural harvester body transforms every frame before applying active animation
      let harvOffsetX = 0;
      let harvOffsetY = 0;
      let harvPitchZ = 0;
      let harvYawExtra = 0;
      let harvWorldX = 0;
      let harvWorldZ = 0;
      const rampLift = this.buildingExitRampLift(ix, iy, team);

      if (vis.harvesterRig && isHarvesterKind(kind)) {
        const claimedActive = formMode >= 11 && formMode <= 13;
        const exclusive =
          claimedActive &&
          harvestNodeId > 0 &&
          harvestOwner.get(harvestNodeId) === id &&
          this.lastResources.has(harvestNodeId);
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
          const assigned = this.lastResources.get(harvestNodeId);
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

        if (vis.harvesterRig.vanguard) {
          const v = vis.harvesterRig.vanguard;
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
        } else if (vis.harvesterRig.axiom) {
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
        } else if (vis.harvesterRig.xenovir) {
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
        }
      }

      if (vis.mixer && vis.actions) {
        const nextName: 'attack' | 'walk' | 'idle' =
          isFiring && vis.actions.attack
            ? 'attack'
            : isMoving && vis.actions.walk
              ? 'walk'
              : 'idle';
        if (nextName !== vis.activeActionName) {
          const prevAction = vis.activeActionName
            ? vis.actions[vis.activeActionName as 'idle' | 'walk' | 'attack']
            : undefined;
          const nextAction = vis.actions[nextName];
          if (nextAction) {
            nextAction.reset().play();
            if (nextName === 'attack') {
              nextAction.setLoop(THREE.LoopOnce, 1);
              nextAction.clampWhenFinished = true;
            }
            if (prevAction && prevAction !== nextAction) {
              prevAction.crossFadeTo(nextAction, 0.12, false);
            }
            vis.activeActionName = nextName;
          }
        }
        if (vis.activeActionName === 'walk' && vis.actions.walk) {
          const simSpeed = Math.hypot(x - px, y - py) * 20;
          vis.actions.walk.timeScale =
            kind === UnitKind.Valkyrie
              ? THREE.MathUtils.clamp(simSpeed * 0.28, 1.0, 1.45)
              : THREE.MathUtils.clamp(simSpeed * 0.36, 1.2, 1.75);
        }
        vis.mixer.update(dt);
      }

      const attackPose = isHarvesterKind(kind)
        ? { x: 0, y: 0, pitch: 0, roll: 0 }
        : sampleAttackPose(kind, vis.brace, vis.shotAge);
      vis.root.position.set(ix + harvWorldX, iz + rampLift, iy + harvWorldZ);
      vis.modelRoot.position.set(harvOffsetX + attackPose.x, hoverBob + harvOffsetY + attackPose.y, 0);
      vis.modelRoot.rotation.x = attackPose.roll;
      vis.modelRoot.rotation.z = harvPitchZ + attackPose.pitch;
      vis.modelRoot.rotation.y = -vis.visualFacing + harvYawExtra;
      const rendered = this.lastRenderedUnits.get(id);
      if (rendered) {
        rendered.x = ix + harvWorldX;
        rendered.y = iy + harvWorldZ;
        rendered.z = iz + harvOffsetY;
      }

      if (vis.muzzleFlash) {
        const flashLife = attackStyleForKind(kind) === 'melee' ? 0.05 : 0.075;
        if (vis.shotAge >= 0 && vis.shotAge < flashLife) {
          const fade = 1 - vis.shotAge / flashLife;
          vis.muzzleFlash.visible = true;
          vis.muzzleFlash.scale.setScalar(0.05 + fade * 0.12);
          (vis.muzzleFlash.material as THREE.MeshBasicMaterial).opacity = 0.2 + fade * 0.8;
        } else {
          vis.muzzleFlash.visible = false;
          (vis.muzzleFlash.material as THREE.MeshBasicMaterial).opacity = 0;
        }
      }

      (vis.buffHalo.material as THREE.MeshBasicMaterial).opacity =
        buffActive || (!isHarvesterKind(kind) && formMode === 1) ? 0.55 + Math.sin(elapsedSec * 12) * 0.2 : 0;

      const isSelected = selectedIds.has(id);
      vis.selRing.visible = isSelected;
      vis.holdRing.visible = orderFlag === 1;

      const hasShield =
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver ||
        kind === UnitKind.RazorMite;
      const showHp = this.alwaysShowHp || isSelected || hpRatio < 0.99 || (hasShield && shieldRatio < 0.99);
      const hpDom = this.getOrCreateHpBar(id, team, hasShield);
      if (showHp) {
        const hOffset = vis.visualHeight + 0.14 + harvOffsetY;
        const scr = this.worldToScreen(ix + harvWorldX, iz + hOffset, iy + harvWorldZ);
        if (scr.visible) {
          hpDom.root.style.display = 'block';
          const barW = Math.round(THREE.MathUtils.clamp(16 + radius * 28, 16, 40));
          hpDom.root.style.width = `${barW}px`;
          hpDom.root.style.transform = `translate(${Math.round(scr.x - barW * 0.5)}px, ${Math.round(scr.y - 14)}px)`;
          hpDom.hpFill.style.width = `${Math.round(hpRatio * 100)}%`;
          if (hasShield) {
            hpDom.shieldFill.style.width = `${Math.round(shieldRatio * 100)}%`;
          }
        } else {
          hpDom.root.style.display = 'none';
        }
      } else {
        hpDom.root.style.display = 'none';
      }
    }

    for (const [id, vis] of this.unitVisuals.entries()) {
      if (!aliveIds.has(id)) {
        vis.mixer?.stopAllAction();
        if (vis.muzzleFlash) {
          (vis.muzzleFlash.material as THREE.Material).dispose();
        }
        this.scene.remove(vis.root);
        this.unitVisuals.delete(id);
      }
    }
    for (const [key, dom] of this.hpBars.entries()) {
      if (key > 0 && !aliveIds.has(key)) {
        dom.root.remove();
        this.hpBars.delete(key);
      } else if (key < 0 && !this.lastBuildings.has(-key)) {
        dom.root.remove();
        this.hpBars.delete(key);
      }
    }

    // Update projectiles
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
        const isAxiom = faction === Faction.Axiom;
        const glowCol = isVesper ? 0xd45aff : isAxiom ? 0x52f4ff : 0x2df5c8;
        const tailCol = isVesper ? 0xc84aff : isAxiom ? 0x3ec8ff : 0x2df5c8;
        const group = new THREE.Group();

        const core = new THREE.Mesh(
          isAxiom ? this.octaGeo : this.sphereGeo,
          new THREE.MeshBasicMaterial({ color: isVesper ? 0xffd6ff : 0xffffff }),
        );
        core.scale.setScalar(rad * (isVesper ? 0.95 : isAxiom ? 0.82 : 0.78));
        group.add(core);

        const halo = new THREE.Sprite(
          new THREE.SpriteMaterial({
            color: glowCol,
            map: this.getVfxGlowTex(),
            transparent: true,
            opacity: 0.92,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          }),
        );
        halo.scale.setScalar(rad * (isVesper ? 5.6 : isAxiom ? 4.6 : 4.8));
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
          rad * (isVesper ? 1.15 : isAxiom ? 0.85 : 1.35),
          rad * (isVesper ? 6.4 : isAxiom ? 6.8 : 4.6),
          rad * (isVesper ? 1.15 : isAxiom ? 0.85 : 1.35),
        );
        tail.position.y = -rad * (isVesper ? 3.1 : isAxiom ? 3.3 : 2.2);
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
      const haloMul = kind === UnitKind.VesperSlinger ? 5.6 : factionForUnitKind(kind) === Faction.Axiom ? 4.6 : 4.8;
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

    // Update GroundZones (BioBloom pools, Phalanx Auras, Relay Auras)
    this.updateGroundZones(zoneData, zoneCount, elapsedSec);

    // Update Axiom Mesh-Link Tethers
    this.updateMeshLinkLines(linkData, linkCount);

    // Gentle atmospheric dust drift & floating Relay Core crystal crown + lightning arcs
    if (this.dustPoints) {
      this.dustPoints.rotation.y = elapsedSec * 0.015;
    }
    const relayHover = 4.60 + Math.sin(elapsedSec * 2.1) * 0.14;
    if (this.relayFloatNode) {
      this.relayFloatNode.position.y = relayHover;
      this.relayFloatNode.rotation.y = elapsedSec * 0.32;
    }
    if (this.relayArcsNode) {
      this.relayArcsNode.position.y = relayHover;
      this.relayArcsNode.rotation.y = elapsedSec * 2.15;
      const arcPulse = 0.94 + Math.sin(elapsedSec * 31.0) * 0.06;
      this.relayArcsNode.scale.setScalar(arcPulse);
    }
    if (this.relayLight) {
      this.relayLight.intensity = 7.5 + Math.sin(elapsedSec * 5.8) * 1.2;
    }
    if (this.coreHaloSprite) {
      const hScale = 4.8 + Math.sin(elapsedSec * 4.2) * 0.36;
      this.coreHaloSprite.scale.set(hScale, hScale, 1);
      this.coreHaloSprite.position.y = relayHover + 0.05;
    }
    if (this.coreSpireMesh) {
      (this.coreSpireMesh.material as THREE.MeshBasicMaterial).opacity =
        0.28 + Math.sin(elapsedSec * 5.2) * 0.05;
    }
    for (let i = 0; i < this.basinMistMeshes.length; i++) {
      this.basinMistMeshes[i].rotation.z += dt * (i % 2 === 0 ? 1 : -1) * (0.010 + (i % 5) * 0.005);
    }

    this.stepVfx(dt);

    if (this.screenShake > 0) {
      this.screenShake = Math.max(0, this.screenShake - dt * 1.4);
      this.updateCameraTransform();
    }

    this.composer.render();
  }

  private ensureResourceFxTextures(): void {
    if (!this.plasmaVaporTex) {
      this.plasmaVaporTex = this.createRadialGlowTexture(
        'rgba(220, 255, 255, 0.95)',
        'rgba(48, 220, 255, 0.42)',
        'rgba(18, 140, 210, 0.0)',
      );
    }
    if (!this.resourceGlowTex.has(ResourceKind.Alloy)) {
      this.resourceGlowTex.set(
        ResourceKind.Alloy,
        this.createRadialGlowTexture(
          'rgba(255, 236, 186, 0.72)',
          'rgba(255, 164, 58, 0.28)',
          'rgba(180, 80, 12, 0.0)',
        ),
      );
    }
    if (!this.resourceGlowTex.has(ResourceKind.Flux)) {
      this.resourceGlowTex.set(
        ResourceKind.Flux,
        this.createRadialGlowTexture(
          'rgba(210, 252, 255, 0.78)',
          'rgba(40, 220, 255, 0.30)',
          'rgba(12, 120, 180, 0.0)',
        ),
      );
    }
    if (!this.resourceGlowTex.has(ResourceKind.Resonance)) {
      this.resourceGlowTex.set(
        ResourceKind.Resonance,
        this.createRadialGlowTexture(
          'rgba(255, 214, 255, 0.70)',
          'rgba(196, 78, 255, 0.28)',
          'rgba(110, 24, 180, 0.0)',
        ),
      );
    }
  }

  private createResourceAccentGlow(kind: number, radius: number): THREE.Sprite {
    this.ensureResourceFxTextures();
    const sprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: this.resourceGlowTex.get(kind),
        transparent: true,
        opacity: kind === ResourceKind.Flux ? 0.42 : 0.30,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    const y =
      kind === ResourceKind.Flux ? radius * 0.42 : kind === ResourceKind.Resonance ? radius * 1.35 : radius * 0.58;
    const scale = kind === ResourceKind.Resonance ? radius * 1.15 : radius * 0.92;
    sprite.position.set(0, y, 0);
    sprite.scale.set(scale, scale, 1);
    return sprite;
  }

  private createPlasmaVapor(radius: number): THREE.Points {
    this.ensureResourceFxTextures();
    const count = 16;
    const positions = new Float32Array(count * 3);
    const seeds = new Float32Array(count);
    for (let i = 0; i < count; i++) {
      const ang = (i / count) * Math.PI * 2 + i * 0.37;
      const dist = radius * (0.04 + (i % 5) * 0.018);
      positions[i * 3] = Math.cos(ang) * dist;
      positions[i * 3 + 1] = radius * (0.22 + (i % 7) * 0.07);
      positions[i * 3 + 2] = Math.sin(ang) * dist;
      seeds[i] = (i * 0.173) % 1;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const mat = new THREE.PointsMaterial({
      color: 0x6af4ff,
      size: Math.max(0.16, radius * 0.20),
      map: this.plasmaVaporTex,
      transparent: true,
      opacity: 0.48,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    const pts = new THREE.Points(geo, mat);
    pts.userData.seeds = seeds;
    pts.userData.count = count;
    pts.frustumCulled = false;
    return pts;
  }

  private stepPlasmaVapor(vapor: THREE.Points, radius: number, dt: number, elapsedSec: number, id: number): void {
    const pos = vapor.geometry.getAttribute('position') as THREE.BufferAttribute;
    const seeds = vapor.userData.seeds as Float32Array;
    const count = vapor.userData.count as number;
    const rise = radius * 1.25;
    for (let i = 0; i < count; i++) {
      let y = pos.getY(i) + dt * (0.28 + seeds[i] * 0.22);
      if (y > rise) y = radius * 0.20;
      const drift = Math.sin(elapsedSec * 1.6 + seeds[i] * 9.0 + id) * radius * 0.012;
      pos.setXYZ(i, pos.getX(i) + drift * dt * 8.0, y, pos.getZ(i) - drift * dt * 6.0);
    }
    pos.needsUpdate = true;
    const mat = vapor.material as THREE.PointsMaterial;
    mat.opacity = 0.38 + Math.sin(elapsedSec * 2.4 + id) * 0.08;
  }

  private createProceduralResourceCore(
    kind: number,
    radius: number,
    root: THREE.Group,
    core: THREE.Group,
  ): THREE.Object3D | undefined {
    let ring: THREE.Object3D | undefined;

    if (kind === ResourceKind.Alloy) {
      // Ferrite Alloy: Dark basalt/iron ore cluster with glowing amber metallic crystal veins
      const matRock = new THREE.MeshStandardMaterial({ color: 0x3b3532, roughness: 0.85, metalness: 0.35 });
      const matGold = new THREE.MeshStandardMaterial({
        color: 0xffb338,
        emissive: 0xd97412,
        emissiveIntensity: 0.95,
        roughness: 0.28,
        metalness: 0.65,
      });
      this.brightenResourceNodeMaterial(matRock);
      this.brightenResourceNodeMaterial(matGold);
      const plinth = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.92, radius * 1.05, 0.24, 7), matRock);
      plinth.position.y = 0.12;
      plinth.receiveShadow = true;
      core.add(plinth);
      for (let k = 0; k < 5; k++) {
        const ang = (k * Math.PI * 2) / 5 + 0.3;
        const dist = k === 0 ? 0 : radius * 0.42;
        const h = k === 0 ? 1.15 : 0.72 + (k % 2) * 0.24;
        const shard = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.26, h, 5), matGold);
        shard.position.set(Math.cos(ang) * dist, h * 0.45, Math.sin(ang) * dist);
        shard.rotation.set(Math.sin(ang) * 0.24, ang, -Math.cos(ang) * 0.24);
        shard.castShadow = true;
        core.add(shard);
      }
    } else if (kind === ResourceKind.Flux) {
      // Plasma Flux: Ionized geothermal vent crater with cyan glowing core column
      const matRim = new THREE.MeshStandardMaterial({ color: 0x263142, roughness: 0.6, metalness: 0.72 });
      const matGlow = new THREE.MeshStandardMaterial({
        color: 0x45f2ff,
        emissive: 0x18d8ff,
        emissiveIntensity: 1.8,
        roughness: 0.15,
        metalness: 0.1,
      });
      this.brightenResourceNodeMaterial(matRim);
      this.brightenResourceNodeMaterial(matGlow);
      const crater = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.78, radius * 1.02, 0.36, 8), matRim);
      crater.position.y = 0.18;
      crater.castShadow = true;
      crater.receiveShadow = true;
      core.add(crater);
      const spout = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.38, 1.05, 8), matGlow);
      spout.position.y = 0.62;
      core.add(spout);
      const torus = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.58, 0.06, 8, 18), matGlow);
      torus.rotation.x = Math.PI / 2;
      torus.position.y = 0.92;
      ring = torus;
      root.add(torus);
    } else {
      // Resonance Crystal: Tall violet-magenta crystal cluster with orbiting gold harmonic ring
      const matBase = new THREE.MeshStandardMaterial({ color: 0x1f192d, roughness: 0.75, metalness: 0.4 });
      const matCrys = new THREE.MeshStandardMaterial({
        color: 0xd85eff,
        emissive: 0x9b24ff,
        emissiveIntensity: 1.5,
        roughness: 0.18,
        metalness: 0.45,
      });
      const matHalo = new THREE.MeshBasicMaterial({ color: 0xffd269, transparent: true, opacity: 0.85 });
      this.brightenResourceNodeMaterial(matBase);
      this.brightenResourceNodeMaterial(matCrys);
      this.brightenResourceNodeMaterial(matHalo);
      const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.86, radius * 1.04, 0.28, 6), matBase);
      base.position.y = 0.14;
      base.receiveShadow = true;
      core.add(base);
      for (let k = 0; k < 5; k++) {
        const ang = (k * Math.PI * 2) / 5;
        const dist = k === 0 ? 0 : radius * 0.42;
        const h = k === 0 ? 1.55 : 0.92 + (k % 2) * 0.30;
        const spire = new THREE.Mesh(new THREE.ConeGeometry(k === 0 ? 0.28 : 0.20, h, 5), matCrys);
        spire.position.set(Math.cos(ang) * dist, h * 0.48 + 0.12, Math.sin(ang) * dist);
        spire.rotation.set(Math.sin(ang) * 0.26, ang, -Math.cos(ang) * 0.26);
        spire.castShadow = true;
        core.add(spire);
      }
      const halo = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.65, 0.045, 6, 20), matHalo);
      halo.rotation.x = Math.PI / 2.3;
      halo.position.y = 1.25;
      ring = halo;
      root.add(halo);
    }

    return ring;
  }

  private createResourceVisual(kind: number, radius: number): ResourceVisual {
    const root = new THREE.Group();
    const core = new THREE.Group();
    root.add(core);
    let ring: THREE.Object3D | undefined;
    let glow: THREE.Sprite | undefined;
    let vapor: THREE.Points | undefined;

    const prefab = this.resourcePrefabs.get(kind);
    if (prefab) {
      const model = prefab.clone(true);
      // Normalized GLBs have larger horizontal extent 2.0, so scale directly by node radius.
      model.scale.setScalar(radius);
      model.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = obj as THREE.Mesh;
          const mats = Array.isArray(m.material) ? m.material : [m.material];
          const isTransparent = mats.some((mat) => mat.transparent === true);
          m.castShadow = !isTransparent;
          m.receiveShadow = !isTransparent;
        }
      });
      core.add(model);
      glow = this.createResourceAccentGlow(kind, radius);
      core.add(glow);
      if (kind === ResourceKind.Flux) {
        vapor = this.createPlasmaVapor(radius);
        core.add(vapor);
      }
    } else {
      ring = this.createProceduralResourceCore(kind, radius, root, core);
    }

    this.resourceGroup.add(root);
    return { root, core, ring, glow, vapor, radius, kind };
  }

  private syncResources(resData: Float32Array, resCount: number, elapsedSec: number, dt: number): void {
    this.lastResources.clear();
    const alive = new Set<number>();

    for (let i = 0; i < resCount; i++) {
      const off = i * RESOURCE_STRIDE;
      const id = Math.round(resData[off]);
      const kind = Math.round(resData[off + 1]);
      const x = resData[off + 2];
      const y = resData[off + 3];
      const z = resData[off + 4];
      const radius = resData[off + 5];
      const amountRatio = resData[off + 6];
      const claimedBy = Math.round(resData[off + 7]);

      alive.add(id);
      this.lastResources.set(id, { id, kind, x, y, z, radius, amountRatio, claimedBy });

      let vis = this.resourceVisuals.get(id);
      if (!vis) {
        vis = this.createResourceVisual(kind, radius);
        this.resourceVisuals.set(id, vis);
      }
      vis.root.position.set(x, z, y);
      if (amountRatio <= 0.001) {
        vis.root.visible = false;
      } else {
        vis.root.visible = true;
        const sc = 0.45 + 0.55 * amountRatio;
        vis.core.scale.setScalar(sc);
        if (vis.ring) {
          vis.ring.rotation.z += dt * 1.4;
          if (kind === ResourceKind.Flux) {
            vis.ring.position.y = 0.85 + Math.sin(elapsedSec * 3.5 + id) * 0.14;
          }
        }
        if (vis.glow) {
          const pulse = 0.92 + Math.sin(elapsedSec * 2.8 + id) * 0.08;
          (vis.glow.material as THREE.SpriteMaterial).opacity =
            (kind === ResourceKind.Flux ? 0.42 : 0.30) * pulse;
        }
        if (vis.vapor) {
          this.stepPlasmaVapor(vis.vapor, radius, dt, elapsedSec, id);
        }
      }
    }

    for (const [id, vis] of this.resourceVisuals.entries()) {
      if (!alive.has(id)) {
        this.resourceGroup.remove(vis.root);
        this.resourceVisuals.delete(id);
      }
    }
  }

  private createBuildingVisual(team: number, faction: number, kind: number, radius: number): { root: THREE.Group; spin?: THREE.Object3D; orb?: THREE.Object3D; orbBaseY?: number; gimbalOuter?: THREE.Object3D; gimbalInner?: THREE.Object3D; baseRing: THREE.Mesh; footprint: THREE.Mesh; scaffold: THREE.Mesh; damageSmoke: THREE.Sprite; damageEmber: THREE.Sprite; team: number; kind: number; faction: number } {
    const root = new THREE.Group();
    const teamCol = team === 0 ? 0x3ba6ff : 0xff465a;
    const matTrim = new THREE.MeshStandardMaterial({ color: teamCol, emissive: teamCol, emissiveIntensity: 0.45, roughness: 0.35, metalness: 0.65 });
    let spin: THREE.Object3D | undefined;
    let orb: THREE.Object3D | undefined;
    let orbBaseY: number | undefined;
    let gimbalOuter: THREE.Object3D | undefined;
    let gimbalInner: THREE.Object3D | undefined;

    const modelKey = buildingModelKey(faction, kind);
    const buildingPrefab = modelKey ? this.buildingPrefabs.get(modelKey) : undefined;
    if (buildingPrefab) {
      const model = buildingPrefab.clone(true);
      model.scale.setScalar(radius);
      // Normalized GLBs face +X; west team looks toward the basin, east team is mirrored.
      model.rotation.y = team === 0 ? 0 : Math.PI;
      model.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = obj as THREE.Mesh;
          const forgeFx = modelKey === 'axiom_forge' && isAxiomForgeFxMesh(m);
          m.castShadow = !forgeFx;
          m.receiveShadow = !forgeFx;
        }
      });
      if (modelKey === 'axiom_hq') {
        model.updateMatrixWorld(true);
        const hqBox = new THREE.Box3().setFromObject(model);
        if (Number.isFinite(hqBox.min.y) && Math.abs(hqBox.min.y) > 1e-5) {
          model.position.y -= hqBox.min.y;
        }
        const crystalNode = model.getObjectByName('AxiomHQ_Crystal');
        if (crystalNode) {
          createAxiomHqCrystalLayers(crystalNode, this.getAxiomHqCrystalAuraTex());
          orb = crystalNode;
          orbBaseY = crystalNode.position.y;
        }
        gimbalOuter = model.getObjectByName('AxiomHQ_GimbalOuter') ?? undefined;
        gimbalInner = model.getObjectByName('AxiomHQ_GimbalInner') ?? undefined;
      } else if (modelKey === 'axiom_compiler') {
        model.updateMatrixWorld(true);
        const compilerBox = new THREE.Box3().setFromObject(model);
        if (Number.isFinite(compilerBox.min.y) && Math.abs(compilerBox.min.y) > 1e-5) {
          model.position.y -= compilerBox.min.y;
        }
        model.traverse((obj) => {
          if (!(obj as THREE.Mesh).isMesh) return;
          const mesh = obj as THREE.Mesh;
          const name = `${obj.name} ${obj.parent?.name ?? ''}`.toLowerCase();
          if (name.includes('crystal') || name.includes('holo') || name.includes('cyan')) {
            mesh.castShadow = false;
            mesh.receiveShadow = false;
          }
        });
        const crystalNode = model.getObjectByName('AxiomCompiler_Crystal');
        if (crystalNode) {
          createAxiomCompilerCrystalLayers(crystalNode, this.getAxiomCompilerCrystalAuraTex());
          orb = crystalNode;
          orbBaseY = crystalNode.position.y;
        }
        const holoRings = model.getObjectByName('AxiomCompiler_HoloRings');
        if (holoRings) {
          applyAxiomCompilerHoloRings(holoRings);
          spin = holoRings;
        }
      } else if (modelKey === 'axiom_pylon') {
        model.updateMatrixWorld(true);
        const pylonBox = new THREE.Box3().setFromObject(model);
        if (Number.isFinite(pylonBox.min.y) && Math.abs(pylonBox.min.y) > 1e-5) {
          model.position.y -= pylonBox.min.y;
        }
        model.traverse((obj) => {
          if (!(obj as THREE.Mesh).isMesh) return;
          const mesh = obj as THREE.Mesh;
          const name = `${obj.name} ${obj.parent?.name ?? ''}`.toLowerCase();
          if (name.includes('crystal') || name.includes('cyan') || name.includes('arc')) {
            mesh.castShadow = false;
            mesh.receiveShadow = false;
          }
        });
        const crystalNode = model.getObjectByName('AxiomPylon_Crystal');
        if (crystalNode) {
          createAxiomPylonCrystalLayers(crystalNode, this.getAxiomPylonCrystalAuraTex());
          orb = crystalNode;
          orbBaseY = crystalNode.position.y;
        }
      }
      root.add(model);
    } else if (kind === BuildingKind.CommandHQ) {
      if (faction === Faction.Vanguard) {
        const matHull = new THREE.MeshStandardMaterial({ color: 0x2c3645, roughness: 0.5, metalness: 0.68 });
        const matDark = new THREE.MeshStandardMaterial({ color: 0x161c24, roughness: 0.6, metalness: 0.72 });
        const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.92, radius * 1.04, 1.0, 8), matDark);
        base.position.y = 0.5;
        base.castShadow = true;
        base.receiveShadow = true;
        root.add(base);
        const upper = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.1, 1.35, radius * 1.1), matHull);
        upper.position.y = 1.45;
        upper.castShadow = true;
        root.add(upper);
        const pad = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.45, radius * 0.52, 0.25, 8), matTrim);
        pad.position.y = 2.22;
        root.add(pad);
        const radarSpin = new THREE.Group();
        radarSpin.position.set(0, 2.6, 0);
        const dish = new THREE.Mesh(new THREE.BoxGeometry(radius * 0.75, 0.22, 0.16), matTrim);
        radarSpin.add(dish);
        root.add(radarSpin);
        spin = radarSpin;
      } else if (faction === Faction.Axiom) {
        const matObs = new THREE.MeshStandardMaterial({ color: 0x10131c, roughness: 0.24, metalness: 0.85 });
        const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.28, metalness: 0.88 });
        const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.8, radius * 1.0, 0.5, 6), matObs);
        base.position.y = 0.25;
        root.add(base);
        for (let k = 0; k < 4; k++) {
          const ang = (k * Math.PI) / 2 + Math.PI / 4;
          const pylon = new THREE.Mesh(new THREE.ConeGeometry(0.45, 2.4, 4), matObs);
          pylon.position.set(Math.cos(ang) * radius * 0.65, 1.2, Math.sin(ang) * radius * 0.65);
          pylon.rotation.set(Math.sin(ang) * 0.25, ang, -Math.cos(ang) * 0.25);
          pylon.castShadow = true;
          root.add(pylon);
        }
        const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.82, 0), matTrim);
        core.position.y = 2.25;
        orb = core;
        root.add(core);
        const gyro = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.55, 0.10, 8, 24), matGold);
        gyro.position.y = 2.25;
        spin = gyro;
        root.add(gyro);
      } else {
        // Xenovir Brood Hive
        const matChitin = new THREE.MeshStandardMaterial({ color: 0x2a123a, roughness: 0.42, metalness: 0.22 });
        const matSac = new THREE.MeshStandardMaterial({ color: 0x24f0c2, emissive: 0x16c89e, emissiveIntensity: 1.4, roughness: 0.25 });
        const dome = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.86, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.55), matChitin);
        dome.scale.y = 0.9;
        dome.castShadow = true;
        root.add(dome);
        const crown = new THREE.Mesh(new THREE.SphereGeometry(0.75, 12, 8), matSac);
        crown.position.y = 2.05;
        orb = crown;
        root.add(crown);
        for (let k = 0; k < 6; k++) {
          const ang = (k * Math.PI * 2) / 6;
          const rib = new THREE.Mesh(new THREE.ConeGeometry(0.32, 1.85, 5), matChitin);
          rib.position.set(Math.cos(ang) * radius * 0.72, 0.85, Math.sin(ang) * radius * 0.72);
          rib.rotation.set(Math.sin(ang) * 0.45, ang, -Math.cos(ang) * 0.45);
          root.add(rib);
        }
      }
    } else if (kind === BuildingKind.DropArmory) {
      const matHull = new THREE.MeshStandardMaterial({ color: 0x2a3340, roughness: 0.48, metalness: 0.7 });
      const matDark = new THREE.MeshStandardMaterial({ color: 0x141a22, roughness: 0.58, metalness: 0.74 });
      const base = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.7, 0.55, radius * 1.35), matDark);
      base.position.y = 0.28;
      base.castShadow = true;
      base.receiveShadow = true;
      root.add(base);
      const bay = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.35, 1.15, radius * 1.15), matHull);
      bay.position.y = 1.05;
      bay.castShadow = true;
      root.add(bay);
      const ramp = new THREE.Mesh(new THREE.BoxGeometry(radius * 0.7, 0.12, radius * 0.55), matTrim);
      ramp.position.set(radius * 0.85, 0.12, 0);
      ramp.rotation.z = -0.18;
      root.add(ramp);
    } else if (kind === BuildingKind.StriderGantry) {
      const matHull = new THREE.MeshStandardMaterial({ color: 0x313b48, roughness: 0.46, metalness: 0.72 });
      const matDark = new THREE.MeshStandardMaterial({ color: 0x151b24, roughness: 0.55, metalness: 0.76 });
      const deck = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.85, 0.28, radius * 1.7), matDark);
      deck.position.y = 0.14;
      deck.receiveShadow = true;
      root.add(deck);
      for (const sx of [-1, 1]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(0.28, 2.4, 0.28), matHull);
        leg.position.set(sx * radius * 0.72, 1.2, 0);
        leg.castShadow = true;
        root.add(leg);
      }
      const beam = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.7, 0.22, 0.32), matTrim);
      beam.position.y = 2.45;
      root.add(beam);
    } else if (kind === BuildingKind.ChassisCompiler) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x121722, roughness: 0.28, metalness: 0.84 });
      const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.3, metalness: 0.86 });
      const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.92, radius * 1.05, 0.42, 6), matObs);
      base.position.y = 0.21;
      base.castShadow = true;
      root.add(base);
      const bay = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.25, 1.05, radius * 1.15), matObs);
      bay.position.y = 0.95;
      bay.castShadow = true;
      root.add(bay);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.48, 0.08, 8, 20), matGold);
      ring.position.y = 1.55;
      spin = ring;
      root.add(ring);
    } else if (kind === BuildingKind.SingularityForge) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x10141e, roughness: 0.26, metalness: 0.86 });
      const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.28, metalness: 0.88 });
      const deck = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.05, radius * 1.12, 0.28, 8), matObs);
      deck.position.y = 0.14;
      deck.receiveShadow = true;
      root.add(deck);
      for (let k = 0; k < 3; k++) {
        const ang = (k * Math.PI * 2) / 3;
        const pylon = new THREE.Mesh(new THREE.ConeGeometry(0.28, 2.2, 4), matObs);
        pylon.position.set(Math.cos(ang) * radius * 0.62, 1.2, Math.sin(ang) * radius * 0.62);
        pylon.castShadow = true;
        root.add(pylon);
      }
      const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.55, 0), matTrim);
      core.position.y = 1.85;
      orb = core;
      root.add(core);
      const gyro = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.5, 0.07, 8, 22), matGold);
      gyro.position.y = 1.85;
      spin = gyro;
      root.add(gyro);
    } else if (kind === BuildingKind.GestationPolyp) {
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x2a123a, roughness: 0.42, metalness: 0.22 });
      const matSac = new THREE.MeshStandardMaterial({ color: 0x24f0c2, emissive: 0x16c89e, emissiveIntensity: 1.3, roughness: 0.25 });
      const mound = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.78, 12, 8), matChitin);
      mound.scale.y = 0.72;
      mound.position.y = 0.35;
      mound.castShadow = true;
      root.add(mound);
      const sac = new THREE.Mesh(new THREE.SphereGeometry(0.42, 10, 8), matSac);
      sac.position.set(radius * 0.35, 0.85, 0);
      orb = sac;
      root.add(sac);
    } else if (kind === BuildingKind.ChrysalisPit) {
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x241033, roughness: 0.44, metalness: 0.2 });
      const matSac = new THREE.MeshStandardMaterial({ color: 0x2df5c8, emissive: 0x1dd8ae, emissiveIntensity: 1.35, roughness: 0.25 });
      const pit = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.95, radius * 1.08, 0.38, 10), matChitin);
      pit.position.y = 0.12;
      pit.receiveShadow = true;
      root.add(pit);
      const jaws = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.55, 0.12, 6, 16, Math.PI), matChitin);
      jaws.rotation.x = Math.PI / 2;
      jaws.position.set(radius * 0.15, 0.42, 0);
      root.add(jaws);
      const glow = new THREE.Mesh(new THREE.SphereGeometry(0.38, 10, 8), matSac);
      glow.position.y = 0.55;
      orb = glow;
      root.add(glow);
    } else if (kind === BuildingKind.SiphonPylon) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x141923, roughness: 0.26, metalness: 0.84 });
      const matCyan = new THREE.MeshStandardMaterial({ color: 0x3ef2ff, emissive: 0x20d6ff, emissiveIntensity: 1.9, roughness: 0.15 });
      const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.62, 0.5, 6), matObs);
      ped.position.y = 0.25;
      root.add(ped);
      const spire = new THREE.Mesh(new THREE.ConeGeometry(0.30, 1.45, 4), matObs);
      spire.position.y = 1.1;
      spire.castShadow = true;
      root.add(spire);
      const crystal = new THREE.Mesh(new THREE.OctahedronGeometry(0.26, 0), matCyan);
      crystal.position.y = 2.05;
      orb = crystal;
      root.add(crystal);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.04, 6, 16), matTrim);
      ring.rotation.x = Math.PI / 2;
      ring.position.y = 1.5;
      spin = ring;
      root.add(ring);
    } else {
      // Xenovir BloomTendril
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x2b123e, roughness: 0.42, metalness: 0.2 });
      const matBulb = new THREE.MeshStandardMaterial({ color: 0x2df5c8, emissive: 0x1dd8ae, emissiveIntensity: 1.5, roughness: 0.25 });
      const mound = new THREE.Mesh(new THREE.SphereGeometry(0.65, 10, 8), matChitin);
      mound.scale.set(1.1, 0.55, 1.1);
      mound.position.y = 0.15;
      root.add(mound);
      const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.30, 1.25, 7), matChitin);
      stalk.position.y = 0.8;
      stalk.castShadow = true;
      root.add(stalk);
      const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.34, 12, 10), matBulb);
      bulb.position.y = 1.52;
      orb = bulb;
      root.add(bulb);
    }

    if (!root.getObjectByName('heroBounceLight')) {
      const bounce = this.createHeroBounceLight(faction, kind, radius);
      if (bounce) root.add(bounce);
    }

    const footprint = new THREE.Mesh(
      this.quadGeo,
      new THREE.MeshBasicMaterial({
        map: this.footprintTexForFaction(faction),
        color: 0xffffff,
        transparent: true,
        opacity: faction === Faction.Xenovir ? 0.78 : 0.88,
        depthWrite: false,
        side: THREE.DoubleSide,
      }),
    );
    footprint.rotation.x = -Math.PI / 2;
    footprint.scale.setScalar(radius * (faction === Faction.Xenovir ? 1.28 : 1.12));
    footprint.position.y = 0.03;
    root.add(footprint);

    const baseRing = new THREE.Mesh(
      this.quadGeo,
      new THREE.MeshBasicMaterial({
        color: this.selectionColorForFaction(faction),
        map: this.selectionTexForFaction(faction),
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.9,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    baseRing.rotation.x = -Math.PI / 2;
    baseRing.scale.setScalar(radius * 1.22);
    baseRing.position.y = 0.055;
    baseRing.visible = false;
    root.add(baseRing);

    const scaffoldCol =
      faction === Faction.Axiom ? 0x46eeff : faction === Faction.Xenovir ? 0xd45aff : 0xffc14a;
    const scaffold = new THREE.Mesh(
      new THREE.CylinderGeometry(1, 1.08, 1, faction === Faction.Axiom ? 6 : 8, 1, true),
      new THREE.MeshBasicMaterial({
        color: scaffoldCol,
        transparent: true,
        opacity: 0.32,
        side: THREE.DoubleSide,
        depthWrite: false,
        wireframe: true,
      }),
    );
    scaffold.position.y = 0.7;
    scaffold.visible = false;
    root.add(scaffold);

    const damageSmoke = new THREE.Sprite(
      new THREE.SpriteMaterial({
        color: faction === Faction.Axiom ? 0x6ad8ff : faction === Faction.Xenovir ? 0x7a2cff : 0x2c2824,
        map: this.getVfxGlowTex(),
        transparent: true,
        opacity: 0,
        depthWrite: false,
      }),
    );
    damageSmoke.position.set(0.15, radius * 0.55, 0.1);
    damageSmoke.scale.setScalar(radius * 0.7);
    damageSmoke.visible = false;
    root.add(damageSmoke);

    const damageEmber = new THREE.Sprite(
      new THREE.SpriteMaterial({
        color: faction === Faction.Axiom ? 0xffd15c : faction === Faction.Xenovir ? 0x2df5c8 : 0xff9a32,
        map: this.getVfxGlowTex(),
        transparent: true,
        opacity: 0,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    damageEmber.position.set(-0.12, radius * 0.42, -0.08);
    damageEmber.scale.setScalar(radius * 0.38);
    damageEmber.visible = false;
    root.add(damageEmber);

    this.buildingGroup.add(root);
    return { root, spin, orb, orbBaseY, gimbalOuter, gimbalInner, baseRing, footprint, scaffold, damageSmoke, damageEmber, team, kind, faction };
  }

  private syncCommandOverlays(
    selectedIds: ReadonlySet<number>,
    selectedBuildingId: number | null,
    queueData: Float32Array | null,
    queueCount: number,
  ): void {
    for (const line of this.overlayLines) {
      this.overlayGroup.remove(line);
      line.geometry.dispose();
      (line.material as THREE.Material).dispose();
    }
    for (const marker of this.overlayMarkers) {
      this.overlayGroup.remove(marker);
      (marker.material as THREE.Material).dispose();
    }
    this.overlayLines = [];
    this.overlayMarkers = [];

    const addLine = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, color: number) => {
      const geo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(x0, z0 + 0.18, y0),
        new THREE.Vector3(x1, z1 + 0.18, y1),
      ]);
      const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.85 }));
      this.overlayGroup.add(line);
      this.overlayLines.push(line);
    };
    const addMarker = (x: number, y: number, z: number, color: number, scale = 0.28) => {
      const mesh = new THREE.Mesh(
        this.thinRingGeo,
        new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide, transparent: true, opacity: 0.9, depthWrite: false }),
      );
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.set(x, z + 0.1, y);
      mesh.scale.setScalar(scale);
      this.overlayGroup.add(mesh);
      this.overlayMarkers.push(mesh);
    };

    if (selectedBuildingId !== null) {
      const b = this.lastBuildings.get(selectedBuildingId);
      if (b && b.rallySet) {
        const rz = b.z;
        addLine(b.x, b.y, b.z, b.rallyX, b.rallyY, rz, 0x7ad7ff);
        addMarker(b.rallyX, b.rallyY, rz, b.rallyNodeId > 0 ? 0xffd24c : 0x7ad7ff, 0.42);
      }
    }

    if (!queueData || queueCount <= 0 || selectedIds.size === 0) return;
    const byUnit = new Map<number, { seq: number; x: number; y: number; kind: number }[]>();
    for (let i = 0; i < queueCount; i++) {
      const off = i * ORDER_QUEUE_STRIDE;
      const uid = Math.round(queueData[off]);
      if (!selectedIds.has(uid)) continue;
      const seq = Math.round(queueData[off + 1]);
      if (seq <= 0) continue;
      const list = byUnit.get(uid) ?? [];
      list.push({
        seq,
        kind: Math.round(queueData[off + 2]),
        x: queueData[off + 3],
        y: queueData[off + 4],
      });
      byUnit.set(uid, list);
    }
    for (const [uid, waypoints] of byUnit) {
      const unit = this.lastRenderedUnits.get(uid);
      if (!unit) continue;
      waypoints.sort((a, b) => a.seq - b.seq);
      let px = unit.x;
      let py = unit.y;
      let pz = unit.z;
      for (const wp of waypoints) {
        const wz = pz;
        const col = wp.kind === 2 || wp.kind === 3 || wp.kind === 5 ? 0xff6b78 : wp.kind === 4 ? 0xffd24c : 0x7dffb0;
        addLine(px, py, pz, wp.x, wp.y, wz, col);
        addMarker(wp.x, wp.y, wz, col, 0.26);
        px = wp.x;
        py = wp.y;
        pz = wz;
      }
    }
  }

  setPlacementGhost(x: number, y: number, z: number, radius: number, valid: boolean): void {
    if (!this.placementGhost) {
      const pf = this.teamFactions[0];
      this.placementGhost = new THREE.Mesh(
        this.quadGeo,
        new THREE.MeshBasicMaterial({
          color: this.selectionColorForFaction(pf),
          map: this.selectionTexForFaction(pf),
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.86,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      this.placementGhost.rotation.x = -Math.PI / 2;
      this.scene.add(this.placementGhost);
    }
    this.placementGhost.visible = true;
    this.placementGhost.position.set(x, z + 0.06, y);
    this.placementGhost.scale.setScalar(radius * 1.22);
    const ghostMat = this.placementGhost.material as THREE.MeshBasicMaterial;
    ghostMat.map = this.selectionTexForFaction(this.teamFactions[0]);
    ghostMat.color.setHex(valid ? this.selectionColorForFaction(this.teamFactions[0]) : 0xff4655);
    ghostMat.needsUpdate = true;
  }

  clearPlacementGhost(): void {
    if (this.placementGhost) this.placementGhost.visible = false;
  }

  /** Units emerging from a bay sit on the ramp/pad until they clear the footprint. */
  private buildingExitRampLift(x: number, y: number, team: number): number {
    let lift = 0;
    for (const b of this.lastBuildings.values()) {
      if (b.team !== team || b.constructProgress < 0.999) continue;
      const key = buildingModelKey(b.faction, b.kind);
      if (!key) continue;
      const bay = BUILDING_TRAIN_BAYS[key];
      if (!bay) continue;
      const d = Math.hypot(x - b.x, y - b.y);
      if (d >= b.radius) continue;
      const t = d / Math.max(0.001, b.radius);
      lift = Math.max(lift, bay.offset[1] * (1 - t));
    }
    return lift;
  }

  private syncBuildings(bldgData: Float32Array, bldgCount: number, elapsedSec: number, dt: number, selectedBuildingId: number | null): void {
    this.lastBuildings.clear();
    const alive = new Set<number>();

    for (let i = 0; i < bldgCount; i++) {
      const off = i * BUILDING_STRIDE;
      const id = Math.round(bldgData[off]);
      const team = Math.round(bldgData[off + 1]);
      const faction = Math.round(bldgData[off + 2]);
      const kind = Math.round(bldgData[off + 3]);
      const x = bldgData[off + 4];
      const y = bldgData[off + 5];
      const z = bldgData[off + 6];
      const radius = bldgData[off + 7];
      const hpRatio = bldgData[off + 8];
      const shieldRatio = bldgData[off + 9];
      const targetNodeId = Math.round(bldgData[off + 10]);
      const trainProgress = bldgData[off + 11];
      const queueLen = Math.round(bldgData[off + 12]);
      const activeTrainKind = Math.round(bldgData[off + 13]);
      const queue: number[] = [];
      for (let s = 0; s < TRAIN_QUEUE_CAP; s++) {
        const qk = Math.round(bldgData[off + 14 + s]);
        if (qk >= 0) queue.push(qk);
      }
      const constructProgress = bldgData[off + 20] ?? 1;
      const rallySet = (bldgData[off + 21] ?? 0) >= 0.5;
      const rallyX = bldgData[off + 22] ?? x;
      const rallyY = bldgData[off + 23] ?? y;
      const rallyNodeId = Math.round(bldgData[off + 24] ?? 0);
      const builderId = Math.round(bldgData[off + 25] ?? 0);

      alive.add(id);
      this.lastBuildings.set(id, {
        id,
        team,
        faction,
        kind,
        x,
        y,
        z,
        radius,
        hpRatio,
        shieldRatio,
        targetNodeId,
        trainProgress,
        queueLen,
        activeTrainKind,
        queue,
        constructProgress,
        rallySet,
        rallyX,
        rallyY,
        rallyNodeId,
        builderId,
      });

      let vis = this.buildingVisuals.get(id);
      if (vis && (vis.team !== team || vis.kind !== kind || vis.faction !== faction)) {
        this.disposeBuildingVisual(vis);
        this.buildingVisuals.delete(id);
        vis = undefined;
      }
      if (!vis) {
        vis = this.createBuildingVisual(team, faction, kind, radius);
        this.buildingVisuals.set(id, vis);
      }
      vis.root.position.set(x, z, y);
      vis.baseRing.visible = selectedBuildingId === id;
      const constructing = constructProgress < 0.999;
      vis.scaffold.visible = constructing;
      const rise = constructing ? 0.28 + 0.72 * constructProgress : 1;
      vis.root.scale.set(1, rise, 1);
      vis.scaffold.scale.set(radius * 1.15, Math.max(0.35, rise * 1.6), radius * 1.15);
      (vis.scaffold.material as THREE.MeshBasicMaterial).opacity = constructing ? 0.28 + 0.2 * (1 - constructProgress) : 0;
      (vis.footprint.material as THREE.MeshBasicMaterial).opacity = constructing
        ? 0.55 + 0.3 * constructProgress
        : faction === Faction.Xenovir
          ? 0.72 + Math.sin(elapsedSec * 2.4 + id) * 0.08
          : 0.88;
      const damaged = !constructing && hpRatio < 0.72;
      vis.damageSmoke.visible = damaged;
      vis.damageEmber.visible = damaged;
      if (damaged) {
        const severity = 1 - hpRatio / 0.72;
        const pulse = 0.55 + Math.sin(elapsedSec * 7.5 + id) * 0.18;
        vis.damageSmoke.material.opacity = 0.22 + severity * 0.38;
        vis.damageEmber.material.opacity = (0.28 + severity * 0.5) * pulse;
        vis.damageSmoke.position.y = radius * 0.5 + Math.sin(elapsedSec * 1.8 + id) * 0.08;
        vis.damageSmoke.scale.setScalar(radius * (0.62 + severity * 0.28));
      }
      this.syncBuildingTrainPreview(
        vis,
        faction,
        kind,
        team,
        x,
        y,
        z,
        radius,
        !constructing && queueLen > 0,
        activeTrainKind,
        trainProgress,
        elapsedSec,
        dt,
      );
      if (vis.gimbalOuter) {
        vis.gimbalOuter.rotation.y += dt * 0.55;
      }
      if (vis.gimbalInner) {
        vis.gimbalInner.rotation.y -= dt * 0.72;
      }
      if (vis.spin) {
        if (faction === Faction.Axiom && kind === BuildingKind.ChassisCompiler) {
          vis.spin.rotateY(dt * 1.15);
        } else {
          vis.spin.rotation.y += dt * 1.4;
          if (faction === Faction.Axiom && kind === BuildingKind.CommandHQ && !vis.gimbalOuter) {
            vis.spin.rotation.x += dt * 0.9;
          }
        }
      }
      if (vis.orb) {
        if (kind === BuildingKind.BloomTendril || faction === Faction.Xenovir) {
          const p = 1.0 + Math.sin(elapsedSec * 4.5 + id) * 0.10;
          vis.orb.scale.setScalar(p);
        } else if (faction === Faction.Axiom && kind === BuildingKind.CommandHQ && vis.orbBaseY !== undefined) {
          vis.orb.position.y = vis.orbBaseY + Math.sin(elapsedSec * 2.2 + id) * 0.035;
          vis.orb.rotation.y -= dt * 0.65;
        } else if (faction === Faction.Axiom && kind === BuildingKind.ChassisCompiler && vis.orbBaseY !== undefined) {
          vis.orb.position.y = vis.orbBaseY + Math.sin(elapsedSec * 2.4 + id) * 0.028;
          vis.orb.rotation.y -= dt * 0.85;
        } else {
          vis.orb.rotation.y -= dt * 2.0;
        }
      }

      const hasShield = faction === Faction.Axiom;
      const showHp =
        this.alwaysShowHp ||
        constructing ||
        hpRatio < 0.99 ||
        (hasShield && shieldRatio < 0.99) ||
        kind === BuildingKind.CommandHQ ||
        kind === BuildingKind.DropArmory ||
        kind === BuildingKind.StriderGantry ||
        kind === BuildingKind.ChassisCompiler ||
        kind === BuildingKind.SingularityForge ||
        kind === BuildingKind.GestationPolyp ||
        kind === BuildingKind.ChrysalisPit;
      const hpDom = this.getOrCreateHpBar(-id, team, hasShield);
      if (showHp) {
        const hOffset = buildingHpOffset(kind, faction, radius);
        const scr = this.worldToScreen(x, z + hOffset, y);
        if (scr.visible) {
          hpDom.root.style.display = 'block';
          const barW = buildingHpBarWidth(kind);
          hpDom.root.style.width = `${barW}px`;
          hpDom.root.style.transform = `translate(${Math.round(scr.x - barW * 0.5)}px, ${Math.round(scr.y - 14)}px)`;
          hpDom.hpFill.style.width = `${Math.round((constructing ? constructProgress : hpRatio) * 100)}%`;
          if (hasShield) {
            hpDom.shieldFill.style.width = `${Math.round(shieldRatio * 100)}%`;
          }
        } else {
          hpDom.root.style.display = 'none';
        }
      } else {
        hpDom.root.style.display = 'none';
      }
    }

    for (const [id, vis] of this.buildingVisuals.entries()) {
      if (!alive.has(id)) {
        this.disposeBuildingVisual(vis);
        this.buildingVisuals.delete(id);
      }
    }
  }

  private updateGroundZones(zoneData: Float32Array, zoneCount: number, elapsedSec: number): void {
    this.lastZones.length = 0;
    while (this.zoneMeshes.length < zoneCount) {
      const mat = new THREE.MeshBasicMaterial({
        color: 0x2df5c8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.28,
        depthWrite: false,
      });
      const mesh = new THREE.Mesh(this.quadGeo, mat);
      mesh.rotation.x = -Math.PI / 2;
      this.zoneGroup.add(mesh);
      this.zoneMeshes.push(mesh);
    }
    for (let i = 0; i < this.zoneMeshes.length; i++) {
      const m = this.zoneMeshes[i];
      if (i >= zoneCount) {
        m.visible = false;
        continue;
      }
      const off = i * ZONE_STRIDE;
      const zkind = Math.round(zoneData[off]);
      const team = Math.round(zoneData[off + 1]);
      const x = zoneData[off + 2];
      const y = zoneData[off + 3];
      const z = zoneData[off + 4];
      const rad = zoneData[off + 5];
      this.lastZones.push({ kind: zkind, team, x, y, radius: rad });

      m.visible = true;
      m.position.set(x, z + 0.045, y);
      const pulse = 1.0 + Math.sin(elapsedSec * 4 + i) * 0.04;
      m.scale.setScalar(rad * pulse);
      const mat = m.material as THREE.MeshBasicMaterial;
      if (zkind === ZoneKind.BioBloom) {
        mat.map = this.getVfxMyceliumTex();
        mat.color.setHex(0xffffff);
        mat.opacity = 0.62;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      } else if (zkind === ZoneKind.PhalanxAura) {
        mat.map = this.getVfxChevronTex();
        mat.color.setHex(0xffc14a);
        mat.opacity = 0.28;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      } else {
        mat.map = this.getVfxHexTex();
        mat.color.setHex(0x47f5ff);
        mat.opacity = 0.26;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      }
    }
  }

  private updateMeshLinkLines(linkData: Float32Array, linkCount: number): void {
    const posAttr = this.linkLines.geometry.getAttribute('position') as THREE.BufferAttribute;
    const colAttr = this.linkLines.geometry.getAttribute('color') as THREE.BufferAttribute;
    const maxSegs = Math.min(linkCount, 128);

    for (let i = 0; i < maxSegs; i++) {
      const off = i * LINK_STRIDE;
      const team = Math.round(linkData[off]);
      const x0 = linkData[off + 1];
      const y0 = linkData[off + 2];
      const z0 = linkData[off + 3];
      const x1 = linkData[off + 4];
      const y1 = linkData[off + 5];
      const z1 = linkData[off + 6];

      const v = i * 2;
      posAttr.setXYZ(v, x0, z0 + 0.35, y0);
      posAttr.setXYZ(v + 1, x1, z1 + 0.35, y1);
      if (team === 0) {
        colAttr.setXYZ(v, 0.25, 0.92, 1.0);
        colAttr.setXYZ(v + 1, 0.25, 0.92, 1.0);
      } else {
        colAttr.setXYZ(v, 1.0, 0.72, 0.25);
        colAttr.setXYZ(v + 1, 1.0, 0.72, 0.25);
      }
    }
    posAttr.needsUpdate = true;
    colAttr.needsUpdate = true;
    this.linkLines.geometry.setDrawRange(0, maxSegs * 2);
  }

  private stepVfx(dt: number): void {
    for (const pl of this.pooledLights) {
      if (pl.life > 0) {
        pl.life -= dt;
        pl.light.intensity = pl.life <= 0 ? 0 : pl.baseIntensity * (pl.life / pl.maxLife);
      }
    }

    for (let i = this.beams.length - 1; i >= 0; i--) {
      const b = this.beams[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.scene.remove(b.mesh);
        (b.mesh.material as THREE.Material).dispose();
        this.beams.splice(i, 1);
      } else {
        const p = b.life / b.maxLife;
        (b.mesh.material as THREE.MeshBasicMaterial).opacity = p;
        b.mesh.scale.x = b.baseScale * (0.25 + 0.75 * p);
        b.mesh.scale.z = b.baseScale * (0.25 + 0.75 * p);
      }
    }

    for (let i = this.tracers.length - 1; i >= 0; i--) {
      const tr = this.tracers[i];
      tr.life -= dt;
      if (tr.life <= 0) {
        this.scene.remove(tr.group);
        tr.group.traverse((o) => {
          const mat = (o as THREE.Mesh).material;
          if (mat && !Array.isArray(mat)) mat.dispose();
        });
        this.tracers.splice(i, 1);
      } else {
        const p = tr.life / tr.maxLife;
        tr.group.children.forEach((child, idx) => {
          const m = child as THREE.Mesh;
          (m.material as THREE.MeshBasicMaterial).opacity = p * (idx === 0 ? 0.72 : 0.98);
        });
        tr.group.scale.set(0.35 + 0.65 * p, 1, 0.35 + 0.65 * p);
      }
    }

    for (let i = this.lightnings.length - 1; i >= 0; i--) {
      const ln = this.lightnings[i];
      ln.life -= dt;
      if (ln.life <= 0) {
        this.scene.remove(ln.line);
        ln.line.geometry.dispose();
        (ln.line.material as THREE.Material).dispose();
        this.lightnings.splice(i, 1);
      } else {
        (ln.line.material as THREE.LineBasicMaterial).opacity = ln.life / ln.maxLife;
      }
    }

    for (let i = this.rings.length - 1; i >= 0; i--) {
      const r = this.rings[i];
      r.life -= dt;
      if (r.life <= 0) {
        this.scene.remove(r.mesh);
        (r.mesh.material as THREE.Material).dispose();
        this.rings.splice(i, 1);
      } else {
        const p = 1 - r.life / r.maxLife;
        const ease = 1 - (1 - p) * (1 - p);
        const s = r.startScale + (r.endScale - r.startScale) * ease;
        r.mesh.scale.setScalar(s);
        (r.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.92;
      }
    }

    for (let i = this.flashes.length - 1; i >= 0; i--) {
      const f = this.flashes[i];
      f.life -= dt;
      if (f.life <= 0) {
        this.scene.remove(f.sprite);
        f.sprite.material.dispose();
        this.flashes.splice(i, 1);
      } else {
        const p = 1 - f.life / f.maxLife;
        const s = f.startScale + (f.endScale - f.startScale) * (1 - (1 - p) * (1 - p));
        f.sprite.scale.setScalar(s);
        f.sprite.material.opacity = (1 - p) * 0.95;
      }
    }

    for (let i = this.domes.length - 1; i >= 0; i--) {
      const d = this.domes[i];
      d.life -= dt;
      if (d.life <= 0) {
        this.scene.remove(d.mesh);
        (d.mesh.material as THREE.Material).dispose();
        this.domes.splice(i, 1);
      } else {
        const p = 1 - d.life / d.maxLife;
        const ease = 1 - (1 - p) * (1 - p);
        d.mesh.scale.setScalar(d.startScale + (d.endScale - d.startScale) * ease);
        (d.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.36;
      }
    }

    for (let i = this.slashes.length - 1; i >= 0; i--) {
      const sl = this.slashes[i];
      sl.life -= dt;
      if (sl.life <= 0) {
        this.scene.remove(sl.mesh);
        (sl.mesh.material as THREE.Material).dispose();
        this.slashes.splice(i, 1);
      } else {
        const p = 1 - sl.life / sl.maxLife;
        sl.mesh.scale.setScalar(sl.startScale + (sl.endScale - sl.startScale) * p);
        sl.mesh.rotation.z += sl.spin * dt;
        (sl.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.95;
      }
    }

    for (let i = this.bursts.length - 1; i >= 0; i--) {
      const b = this.bursts[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.scene.remove(b.mesh);
        (b.mesh.material as THREE.Material).dispose();
        this.bursts.splice(i, 1);
      } else {
        b.vy -= b.gravity * dt;
        b.mesh.position.x += b.vx * dt;
        b.mesh.position.y = Math.max(0.05, b.mesh.position.y + b.vy * dt);
        b.mesh.position.z += b.vz * dt;
        this.tmpDir.set(b.vx, b.vy, b.vz);
        const spd = this.tmpDir.length();
        if (spd > 0.05) {
          this.tmpDir.divideScalar(spd);
          b.mesh.quaternion.setFromUnitVectors(this.upVec, this.tmpDir);
        }
        const fade = b.life / b.maxLife;
        b.mesh.scale.set(b.baseScale * (0.5 + 0.5 * fade), Math.max(0.14, spd * 0.095 * b.baseScale), b.baseScale * (0.5 + 0.5 * fade));
        (b.mesh.material as THREE.MeshBasicMaterial).opacity = fade;
      }
    }

    for (let i = this.decals.length - 1; i >= 0; i--) {
      const d = this.decals[i];
      d.life -= dt;
      if (d.life <= 0) {
        this.scene.remove(d.mesh);
        (d.mesh.material as THREE.Material).dispose();
        this.decals.splice(i, 1);
      } else if (d.life < 1.2) {
        (d.mesh.material as THREE.MeshBasicMaterial).opacity = (d.life / 1.2) * 0.58;
      }
    }

    for (let i = this.smokes.length - 1; i >= 0; i--) {
      const s = this.smokes[i];
      s.life -= dt;
      if (s.life <= 0) {
        this.scene.remove(s.sprite);
        s.sprite.material.dispose();
        this.smokes.splice(i, 1);
      } else {
        const p = 1 - s.life / s.maxLife;
        s.sprite.position.y += s.rise * dt;
        s.sprite.scale.setScalar(s.startScale + (s.endScale - s.startScale) * p);
        s.sprite.material.opacity = (1 - p) * 0.55;
      }
    }
  }

  clearTransientState(): void {
    for (const vis of this.unitVisuals.values()) {
      vis.mixer?.stopAllAction();
      if (vis.muzzleFlash) {
        (vis.muzzleFlash.material as THREE.Material).dispose();
      }
      this.scene.remove(vis.root);
    }
    this.unitVisuals.clear();
    for (const dom of this.hpBars.values()) {
      dom.root.remove();
    }
    this.hpBars.clear();
    for (const vis of this.resourceVisuals.values()) {
      this.resourceGroup.remove(vis.root);
    }
    this.resourceVisuals.clear();
    this.lastResources.clear();
    for (const vis of this.buildingVisuals.values()) {
      this.disposeBuildingVisual(vis);
    }
    this.buildingVisuals.clear();
    this.lastBuildings.clear();
    for (const pv of this.projVisuals.values()) {
      this.scene.remove(pv.group);
      pv.group.traverse((o) => {
        const mat = (o as THREE.Mesh).material;
        if (mat && !Array.isArray(mat)) mat.dispose();
      });
    }
    this.projVisuals.clear();
    for (const pl of this.pooledLights) {
      pl.life = 0;
      pl.light.intensity = 0;
    }
    for (const b of this.beams) {
      this.scene.remove(b.mesh);
      (b.mesh.material as THREE.Material).dispose();
    }
    this.beams = [];
    for (const tr of this.tracers) {
      this.scene.remove(tr.group);
      tr.group.traverse((o) => {
        const mat = (o as THREE.Mesh).material;
        if (mat && !Array.isArray(mat)) mat.dispose();
      });
    }
    this.tracers = [];
    for (const ln of this.lightnings) {
      this.scene.remove(ln.line);
      ln.line.geometry.dispose();
      (ln.line.material as THREE.Material).dispose();
    }
    this.lightnings = [];
    for (const r of this.rings) {
      this.scene.remove(r.mesh);
      (r.mesh.material as THREE.Material).dispose();
    }
    this.rings = [];
    for (const f of this.flashes) {
      this.scene.remove(f.sprite);
      f.sprite.material.dispose();
    }
    this.flashes = [];
    for (const d of this.domes) {
      this.scene.remove(d.mesh);
      (d.mesh.material as THREE.Material).dispose();
    }
    this.domes = [];
    for (const sl of this.slashes) {
      this.scene.remove(sl.mesh);
      (sl.mesh.material as THREE.Material).dispose();
    }
    this.slashes = [];
    for (const b of this.bursts) {
      this.scene.remove(b.mesh);
      (b.mesh.material as THREE.Material).dispose();
    }
    this.bursts = [];
    for (const d of this.decals) {
      this.scene.remove(d.mesh);
      (d.mesh.material as THREE.Material).dispose();
    }
    this.decals = [];
    for (const s of this.smokes) {
      this.scene.remove(s.sprite);
      s.sprite.material.dispose();
    }
    this.smokes = [];
  }

  private gridTerrainMesh: THREE.Mesh | null = null;
  private gridWireframe: THREE.LineSegments | null = null;
  private gridSplatData: Uint8Array | null = null;
  private gridSplatTex: THREE.DataTexture | null = null;
  private terrainPbr: {
    basin: THREE.Texture;
    plateau: THREE.Texture;
    ramp: THREE.Texture;
    cliff: THREE.Texture;
    plateauNormal: THREE.Texture;
    plateauRough: THREE.Texture;
  } | null = null;
  private brushCursorMesh: THREE.Mesh | null = null;
  private fogOverlayMesh: THREE.Mesh | null = null;
  private fogTexture: THREE.DataTexture | null = null;
  private fogTexData: Uint8Array | null = null;

  updateProceduralGrid(
    meta: { width: number; height: number; cellSize: number; originX: number; originY: number },
    cells: Float32Array,
  ): void {
    const stride = 5;
    const totalW = meta.width * meta.cellSize;
    const totalH = meta.height * meta.cellSize;
    const segW = Math.max(1, meta.width - 1);
    const segH = Math.max(1, meta.height - 1);
    const count = meta.width * meta.height;

    if (!this.gridSplatData || !this.gridSplatTex || this.gridSplatData.length !== count * 4) {
      this.gridSplatData = new Uint8Array(count * 4);
      this.gridSplatTex = new THREE.DataTexture(
        this.gridSplatData,
        meta.width,
        meta.height,
        THREE.RGBAFormat,
      );
      this.gridSplatTex.magFilter = THREE.LinearFilter;
      this.gridSplatTex.minFilter = THREE.LinearFilter;
      this.gridSplatTex.wrapS = THREE.ClampToEdgeWrapping;
      this.gridSplatTex.wrapT = THREE.ClampToEdgeWrapping;
      this.gridSplatTex.flipY = true;
    }

    if (!this.gridTerrainMesh) {
      const geo = new THREE.PlaneGeometry(totalW, totalH, segW, segH);
      geo.rotateX(-Math.PI / 2);

      const mat = new THREE.MeshStandardMaterial({
        color: 0xffffff,
        roughness: 0.88,
        metalness: 0.14,
      });
      if (this.terrainPbr) {
        const pbr = this.terrainPbr;
        mat.map = pbr.plateau;
        mat.normalMap = pbr.plateauNormal;
        mat.normalScale.set(0.85, 0.85);
        mat.roughnessMap = pbr.plateauRough;
        const splatTex = this.gridSplatTex;
        mat.customProgramCacheKey = () => 'starsim-editable-grid-pbr-v1';
        mat.onBeforeCompile = (shader) => {
          shader.uniforms.uGridSplat = { value: splatTex };
          shader.uniforms.uPlateauTex = { value: pbr.plateau };
          shader.uniforms.uBasinTex = { value: pbr.basin };
          shader.uniforms.uRampTex = { value: pbr.ramp };
          shader.uniforms.uCliffTex = { value: pbr.cliff };
          shader.fragmentShader = shader.fragmentShader
            .replace(
              '#include <common>',
              `#include <common>
              uniform sampler2D uGridSplat;
              uniform sampler2D uPlateauTex;
              uniform sampler2D uBasinTex;
              uniform sampler2D uRampTex;
              uniform sampler2D uCliffTex;`,
            )
            .replace(
              '#include <map_fragment>',
              `#include <map_fragment>
              #if defined(USE_MAP)
                vec4 gs = texture2D( uGridSplat, vMapUv );
                vec2 tuv = vMapUv * vec2(12.0, 8.4);
                vec3 cPlat  = texture2D( uPlateauTex, tuv ).rgb;
                vec3 cBasin = texture2D( uBasinTex, tuv * 1.05 ).rgb;
                vec3 cRamp  = texture2D( uRampTex, tuv * 1.6 ).rgb;
                vec3 cCliff = texture2D( uCliffTex, tuv * 0.9 ).rgb * 0.65;
                float sumW = max(0.001, gs.r + gs.g + gs.b + gs.a);
                vec3 gridCol = (cPlat * gs.r + cBasin * gs.g + cRamp * gs.b + cCliff * gs.a) / sumW;
                diffuseColor.rgb = gridCol;
              #endif`,
            );
        };
      }

      this.gridTerrainMesh = new THREE.Mesh(geo, mat);
      this.gridTerrainMesh.position.set(
        meta.originX + totalW * 0.5,
        0.04,
        meta.originY + totalH * 0.5,
      );
      this.gridTerrainMesh.receiveShadow = true;
      this.gridTerrainMesh.visible = false;

      const wireGeo = new THREE.WireframeGeometry(geo);
      const wireMat = new THREE.LineBasicMaterial({
        color: 0x5ab4ff,
        transparent: true,
        opacity: 0.24,
      });
      this.gridWireframe = new THREE.LineSegments(wireGeo, wireMat);
      this.gridWireframe.position.y = 0.04;
      this.gridWireframe.visible = false;
      this.gridTerrainMesh.add(this.gridWireframe);

      this.scene.add(this.gridTerrainMesh);
    }

    const pos = this.gridTerrainMesh.geometry.attributes.position as THREE.BufferAttribute;
    const sd = this.gridSplatData;
    for (let gy = 0; gy < meta.height; gy++) {
      for (let gx = 0; gx < meta.width; gx++) {
        const idx = gy * meta.width + gx;
        const ci = idx * stride;
        const h = cells[ci] ?? 0;
        const tt = Math.round(cells[ci + 4] ?? 0);
        if (idx < pos.count) {
          pos.setY(idx, h);
        }
        const so = idx * 4;
        // R = Plateau (3), G = Basin (0), B = Ramp (2), A = Chasm/Cliff (1)
        sd[so] = tt === 3 ? 255 : 0;
        sd[so + 1] = tt === 0 ? 255 : 0;
        sd[so + 2] = tt === 2 ? 255 : 0;
        sd[so + 3] = tt === 1 ? 255 : 0;
      }
    }
    pos.needsUpdate = true;
    this.gridSplatTex.needsUpdate = true;
    this.gridTerrainMesh.geometry.computeVertexNormals();
    if (this.gridWireframe) {
      this.gridWireframe.geometry.dispose();
      this.gridWireframe.geometry = new THREE.WireframeGeometry(this.gridTerrainMesh.geometry);
    }
  }

  setGridWireframeVisible(visible: boolean): void {
    if (this.gridWireframe) {
      this.gridWireframe.visible = visible;
    }
  }

  setProceduralGridVisible(visible: boolean): void {
    if (this.gridTerrainMesh) {
      this.gridTerrainMesh.visible = visible;
    }
    this.levelGroup.visible = !visible;
  }

  setBrushCursor(visible: boolean, wx: number, wy: number, radius: number, height: number): void {
    if (!visible) {
      if (this.brushCursorMesh) this.brushCursorMesh.visible = false;
      return;
    }
    if (!this.brushCursorMesh) {
      const geo = new THREE.RingGeometry(0.82, 1.0, 40);
      geo.rotateX(-Math.PI / 2);
      const mat = new THREE.MeshBasicMaterial({
        color: 0x4ae8ff,
        transparent: true,
        opacity: 0.85,
        side: THREE.DoubleSide,
        depthWrite: false,
      });
      this.brushCursorMesh = new THREE.Mesh(geo, mat);
      this.brushCursorMesh.renderOrder = 25;
      this.scene.add(this.brushCursorMesh);
    }
    this.brushCursorMesh.visible = true;
    this.brushCursorMesh.position.set(wx, height + 0.18, wy);
    this.brushCursorMesh.scale.set(radius, 1, radius);
  }

  updateFogOverlay(
    enabled: boolean,
    meta: { width: number; height: number; cellSize: number; originX: number; originY: number },
    fogGrid: Uint8Array,
  ): void {
    if (!enabled || fogGrid.length < meta.width * meta.height) {
      if (this.fogOverlayMesh) this.fogOverlayMesh.visible = false;
      return;
    }
    const len = meta.width * meta.height;
    if (!this.fogOverlayMesh || !this.fogTexture || !this.fogTexData || this.fogTexData.length !== len * 4) {
      this.fogTexData = new Uint8Array(len * 4);
      this.fogTexture = new THREE.DataTexture(
        this.fogTexData,
        meta.width,
        meta.height,
        THREE.RGBAFormat,
      );
      this.fogTexture.magFilter = THREE.LinearFilter;
      this.fogTexture.minFilter = THREE.LinearFilter;
      const totalW = meta.width * meta.cellSize;
      const totalH = meta.height * meta.cellSize;
      const geo = new THREE.PlaneGeometry(totalW, totalH);
      geo.rotateX(-Math.PI / 2);
      const mat = new THREE.MeshBasicMaterial({
        map: this.fogTexture,
        transparent: true,
        depthWrite: false,
      });
      if (this.fogOverlayMesh) {
        this.scene.remove(this.fogOverlayMesh);
      }
      this.fogOverlayMesh = new THREE.Mesh(geo, mat);
      this.fogOverlayMesh.position.set(
        meta.originX + totalW * 0.5,
        4.4,
        meta.originY + totalH * 0.5,
      );
      this.fogOverlayMesh.renderOrder = 20;
      this.scene.add(this.fogOverlayMesh);
    }
    this.fogOverlayMesh.visible = true;
    const data = this.fogTexData;
    for (let i = 0; i < len; i++) {
      const s = fogGrid[i];
      const o = i * 4;
      data[o] = 6;
      data[o + 1] = 10;
      data[o + 2] = 18;
      // 0 = Unexplored (dense), 1 = Explored shroud (dim), 2 = Visible (clear)
      data[o + 3] = s === 2 ? 0 : s === 1 ? 130 : 215;
    }
    this.fogTexture.needsUpdate = true;
  }
}
