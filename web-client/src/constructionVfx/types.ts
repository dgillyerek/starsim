import * as THREE from 'three';

export type TrainBayStyle = 'gantry' | 'hologram' | 'cocoon' | 'drop_pod';

export interface UnitConstructionRigOptions {
  unitKind: number;
  style: TrainBayStyle;
  prefab: THREE.Object3D;
  targetW: number;
  team: number;
  buildingKey?: string;
  /** When true, omit solid architectural base/plinth/pylon meshes so the rig integrates cleanly inside an existing building model. */
  embedded?: boolean;
  /** Building radius in world units; used to seat Chrysalis Pit gestation VFX inside the real crater. */
  bayRadius?: number;
  /** Optional animation clips so previews match the live unit's Idle t=0 skeletal pose. */
  animations?: THREE.AnimationClip[];
}

export interface UnitConstructionUpdateParams {
  progress: number;
  queueLen: number;
  elapsedSec: number;
  dt: number;
  worldBaseY: number;
  spawnSpark?: (x: number, y: number, z: number, color: number, count?: number) => void;
  spawnSparkBurst?: (
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    speed: number,
    gravity: number,
    scale?: number,
  ) => void;
  spawnFlash?: (
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
  ) => void;
  spawnSmoke?: (
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
    rise: number,
  ) => void;
  bayRadius?: number;
  facingDir?: number;
  /** 0 = fully retracted/idle, 1 = fully emerged. Used by Chrysalis Pit so construction VFX can ease in and out. */
  appearT?: number;
  /** Optional override for deterministic preview/debug screenshots (seconds since pop; -1 = unpopped). */
  forcePopAge?: number;
}

export interface UnitConstructionRig {
  kind: number;
  style: TrainBayStyle;
  embeddedGantry?: boolean;
  root: THREE.Group;
  solidModel: THREE.Object3D;
  upperModel?: THREE.Object3D;
  baseModelY: number;
  modelHeight: number;
  targetW: number;
  _state: RigInternalState;
}

export interface VanguardArmRig {
  side: -1 | 1;
  turret: THREE.Group;
  lowerPivot: THREE.Group;
  upperPivot: THREE.Group;
  torchTip: THREE.Object3D;
  flashSprite: THREE.Sprite;
  basePos: THREE.Vector3;
  l1: number;
  l2: number;
}

export interface RigInternalState {
  clipPlane: THREE.Plane;
  upperClipPlane: THREE.Plane;
  upperShaderMat?: THREE.Material;
  progressRingMat?: THREE.ShaderMaterial;
  queuePips: THREE.Mesh[];
  // Vanguard
  embeddedGantry?: boolean;
  underGrateMat?: THREE.ShaderMaterial;
  rectProgressMat?: THREE.ShaderMaterial;
  arms?: VanguardArmRig[];
  weldSeamRing?: THREE.Mesh;
  weldSeamMat?: THREE.ShaderMaterial;
  sparkPoints?: THREE.Points;
  sparkSeeds?: Float32Array;
  steamSprites?: THREE.Sprite[];
  steamSeeds?: Float32Array;
  beaconSprites?: THREE.Sprite[];
  sparkTimer: number;
  // Axiom
  outerHaloGroup?: THREE.Group;
  innerScanGroup?: THREE.Group;
  scanDiscMat?: THREE.ShaderMaterial;
  pylons?: THREE.Group[];
  floatingShards?: THREE.Mesh[];
  motes?: THREE.Points;
  moteSeeds?: Float32Array;
  shockwaveRing?: THREE.Mesh;
  // Xenovir
  cocoonMesh?: THREE.Mesh;
  cocoonMat?: THREE.ShaderMaterial;
  cocoonPopAge?: number;
  cocoonPopRing?: THREE.Mesh;
  sporeInstanced?: THREE.InstancedMesh;
  sporeGlowSprites?: THREE.Sprite[];
  petalGroup?: THREE.Group;
  petalMeshes?: THREE.Mesh[];
  petalMat?: THREE.ShaderMaterial;
  mistSprites?: THREE.Sprite[];
  jellyPoints?: THREE.Points;
  jellySeeds?: Float32Array;
  cradleVeinsMat?: THREE.MeshStandardMaterial;
  pitMode?: boolean;
  pitBayRadius?: number;
  polypMode?: boolean;
  polypBayRadius?: number;
  polypTeamSign?: number;
  pitSpikePivots?: THREE.Group[];
  pitSpikeMats?: THREE.MeshStandardMaterial[];
  pitTendrilGroup?: THREE.Group;
  pitTendrilMeshes?: THREE.Mesh[];
  pitTendrilMats?: THREE.MeshStandardMaterial[];
  pitTendrilOrbs?: THREE.Mesh[];
  pitTendrilOrbMats?: THREE.MeshStandardMaterial[];
  pitBubbleGlow?: THREE.Sprite;
  pitEggWebbing?: THREE.Group;
  pitSplashGroup?: THREE.Group;
  pitSplashMeshes?: THREE.Mesh[];
  pitSplashMat?: THREE.ShaderMaterial;
  pitSplashJetMat?: THREE.ShaderMaterial;
  pitDroplets?: THREE.InstancedMesh;
  pitDropletSeeds?: Float32Array;
  pitRibbonsGroup?: THREE.Group;
  pitRibbonMeshes?: THREE.Mesh[];
  pitWebbingMat?: THREE.ShaderMaterial;
  pitRibbonMat?: THREE.ShaderMaterial;
  // Vanguard Drop Armory orbital pod
  bayRadius?: number;
  facingDir?: number;
  dropPodCenterX?: number;
  dropPodCenterZ?: number;
  dropPodRoot?: THREE.Group;
  dropPodHeatMat?: THREE.MeshStandardMaterial;
  dropPodFlame?: THREE.Object3D;
  orbitalBeam?: THREE.Mesh;
  orbitalRings?: THREE.Mesh[];
  roofBeacons?: THREE.Sprite[];
  bayGlow?: THREE.Sprite;
  dropPodClamps?: THREE.Group;
  dropPodSteam?: THREE.Sprite[];
  dropPodSteamSeeds?: Float32Array;
  dropPodScorch?: THREE.Sprite[];
  dropPodScorchSeeds?: Float32Array;
  podImpactFired?: boolean;
  localGeos: THREE.BufferGeometry[];
  localMats: THREE.Material[];
}

export interface SharedCache {
  softGlowTex: THREE.CanvasTexture;
  starburstTex: THREE.CanvasTexture;
  steamTex: THREE.CanvasTexture;
  scorchTex: THREE.CanvasTexture;
  vanguardDeckTex: THREE.CanvasTexture;
  vanguardRimTex: THREE.CanvasTexture;
  axiomDeckTex: THREE.CanvasTexture;
  xenovirRootTex: THREE.CanvasTexture;
  xenovirChitinTex: THREE.CanvasTexture;
  vanguardPadGeo: THREE.BufferGeometry;
  vanguardDeckGeo: THREE.BufferGeometry;
  vanguardRimGeo: THREE.BufferGeometry;
  vanguardLugGeo: THREE.BufferGeometry;
  vanguardBeaconPostGeo: THREE.BufferGeometry;
  vanguardArmTurretGeo: THREE.BufferGeometry;
  vanguardArmJointGeo: THREE.BufferGeometry;
  vanguardVentGeo: THREE.BufferGeometry;
  vanguardHazardTex: THREE.CanvasTexture;
  vanguardBoomGeo: THREE.BufferGeometry;
  vanguardUpperBoomGeo: THREE.BufferGeometry;
  vanguardHazardBandGeo: THREE.BufferGeometry;
  vanguardPistonGeo: THREE.BufferGeometry;
  vanguardPistonRodGeo: THREE.BufferGeometry;
  vanguardCableGeo: THREE.BufferGeometry;
  vanguardTorchBodyGeo: THREE.BufferGeometry;
  vanguardTorchNozzleGeo: THREE.BufferGeometry;
  vanguardBoltGeo: THREE.BufferGeometry;
  vanguardHazardRingGeo: THREE.BufferGeometry;
  vanguardVentSlatGeo: THREE.BufferGeometry;
  dropPodBodyGeo: THREE.BufferGeometry;
  dropPodBandGeo: THREE.BufferGeometry;
  dropPodCapGeo: THREE.BufferGeometry;
  dropPodNoseGeo: THREE.BufferGeometry;
  dropPodFlameGeo: THREE.BufferGeometry;
  dropPodNozzleGeo: THREE.BufferGeometry;
  dropPodPanelGeo: THREE.BufferGeometry;
  dropPodFinGeo: THREE.BufferGeometry;
  dropPodHatchGeo: THREE.BufferGeometry;
  sporeGeo: THREE.BufferGeometry;
  beaconGeo: THREE.BufferGeometry;
  pipBoxGeo: THREE.BufferGeometry;
  pipDiamondGeo: THREE.BufferGeometry;
  pylonGeo: THREE.BufferGeometry;
  pylonCollarGeo: THREE.BufferGeometry;
  cocoonGeo: THREE.BufferGeometry;
  petalGeo: THREE.BufferGeometry;
  chitinRibGeo: THREE.BufferGeometry;
  organicNestGeo: THREE.BufferGeometry;
}
