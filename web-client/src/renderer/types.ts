import * as THREE from 'three';
import type { TrainBayStyle, UnitConstructionRig } from '../constructionVfx';
import type { BuildingStateRig, BuildingStateSnapshot } from '../buildingStates';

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
  turretTargetId: number;
  attackFlashTicks: number;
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
  onHold: boolean;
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

export interface UnitVisual {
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

export interface ProjVisual {
  group: THREE.Group;
  halo: THREE.Sprite;
  tail: THREE.Mesh;
  core: THREE.Mesh;
}

export interface FxBeam {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  baseScale: number;
}

export interface FxTracer {
  group: THREE.Group;
  life: number;
  maxLife: number;
  baseScale: number;
}

export interface FxLightning {
  line: THREE.Line;
  life: number;
  maxLife: number;
}

export interface FxRing {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
}

export interface FxBurst {
  mesh: THREE.Mesh;
  vx: number;
  vy: number;
  vz: number;
  gravity: number;
  life: number;
  maxLife: number;
  baseScale: number;
}

export interface FxFlash {
  sprite: THREE.Sprite;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
}

export interface FxDome {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
}

export interface FxSlash {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  spin: number;
  startScale: number;
  endScale: number;
}

export interface FxSmoke {
  sprite: THREE.Sprite;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
  rise: number;
}

export interface PooledLight {
  light: THREE.PointLight;
  life: number;
  maxLife: number;
  baseIntensity: number;
}

export interface HpBarDom {
  root: HTMLDivElement;
  shieldFill: HTMLDivElement;
  hpFill: HTMLDivElement;
}


export type AttackStyle = 'ranged' | 'heavy' | 'melee' | 'hover';

export interface AttackPose {
  x: number;
  y: number;
  pitch: number;
  roll: number;
}


export interface TrainBayConfig {
  /** Normalized offset relative to building radius: [forwardX, upY, sideZ]. */
  offset: [number, number, number];
  scaleMul: number;
  style: TrainBayStyle;
  /** When true, omit solid architectural base/plinth/pylon meshes inside the existing building. */
  embedded?: boolean;
}


export type BuildingTrainPreview = UnitConstructionRig;

export interface VanguardGantryArmNode {
  shoulder: THREE.Object3D;
  elbow: THREE.Object3D;
  tip: THREE.Object3D;
  side: -1 | 1;
  index: number;
  flash: THREE.Sprite;
}

export interface VanguardGantryBuildingRig {
  bridgeLift: THREE.Object3D;
  bridgeBaseY: number;
  idlePayload: THREE.Object3D[];
  arms: VanguardGantryArmNode[];
  liftY: number;
  workBlend: number;
  readyUnitKind: number;
  constructionStartProgress: number;
  lastTrainProgress: number;
}


export interface AxiomForgeRingPivot {
  pivot: THREE.Group;
  restNormal: THREE.Vector3;
  openTiltRad: number;
  spinSpeed: number;
  spinAngle: number;
  orbitSpeed: number;
  orbitAngle: number;
  baseY: number;
  flatQuat: THREE.Quaternion;
  obeliskY: number;
  obeliskVelY: number;
  obeliskInitVelY: number;
  raiseStackOffsetY: number;
  wardenSpinAngle: number;
}

export interface AxiomForgeRig {
  rings: AxiomForgeRingPivot[];
  lightning?: THREE.Object3D;
  lightningMaterials: Array<{
    mat: THREE.MeshStandardMaterial;
    baseOpacity: number;
    baseEmissiveIntensity: number;
  }>;
  openBlend: number;
  lightningBlend: number;
  exitDirLocal: THREE.Vector3;
  holdTimer: number;
  obeliskBlend: number;
  obeliskSimInit: boolean;
  obeliskRaiseBlend: number;
  obeliskExitHold: number;
  obeliskHeightLocal: number;
  wardenBlend: number;
  wardenRaiseBlend: number;
  wardenExitHold: number;
  wardenOrbitYaw: number;
  wardenPulsePhase: number;
  wardenReadyUnitKind: number;
  wardenConstructionStartProgress: number;
  wardenLastTrainProgress: number;
}


export interface AssetLoadTick {
  phase: 'map' | 'models';
  filesLoaded: number;
  filesTotal: number;
  bytesLoaded: number;
  bytesTotal: number;
  modelFilesLoaded: number;
  modelFilesTotal: number;
}

export interface FileProgress {
  loaded: number;
  total: number;
  done: boolean;
}


export type ResourceVisual = {
  root: THREE.Group;
  core: THREE.Object3D;
  ring?: THREE.Object3D;
  glow?: THREE.Sprite;
  vapor?: THREE.Points;
  radius: number;
  kind: number;
};


export interface GestationPolypRig {
  mawPivot: THREE.Group;
  dilateBlend: number;
}

export interface BuildingVisual {
  root: THREE.Group;
  spin?: THREE.Object3D;
  orb?: THREE.Object3D;
  orbBaseY?: number;
  gimbalOuter?: THREE.Object3D;
  gimbalInner?: THREE.Object3D;
  gantryRig?: VanguardGantryBuildingRig;
  forgeRig?: AxiomForgeRig;
  polypRig?: GestationPolypRig;
  baseRing: THREE.Mesh;
  footprint: THREE.Mesh;
  scaffold: THREE.Mesh;
  damageSmoke: THREE.Sprite;
  damageEmber: THREE.Sprite;
  team: number;
  kind: number;
  faction: number;
  trainPreview?: BuildingTrainPreview;
  trainPreviewPool?: Map<number, BuildingTrainPreview>;
  /** Smooth 0..1 blend for Chrysalis Pit gestation VFX so idle and building stay coherent. */
  pitBlend?: number;
  pitHoldKind?: number;
  pitHoldProgress?: number;
  stateRig?: BuildingStateRig;
  lastSnapshot?: BuildingStateSnapshot;
  turretYaw?: THREE.Object3D;
  turretPitch?: THREE.Object3D;
  mixer?: THREE.AnimationMixer;
  idleAction?: THREE.AnimationAction;
  attackAction?: THREE.AnimationAction;
  attackPlaying?: boolean;
  beacon?: THREE.Object3D;
  cyanSlits: THREE.Mesh[];
  glowMats: THREE.MeshStandardMaterial[];
}
