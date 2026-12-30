import type * as THREE from 'three';

export type BuildingStatePhase = 'constructing' | 'complete' | 'damaged' | 'ruin';

export interface BuildingStateSnapshot {
  id: number;
  team: number;
  faction: number;
  kind: number;
  x: number;
  y: number;
  z: number;
  radius: number;
  constructProgress: number;
  hpRatio: number;
}

export interface ClonedMatRecord {
  mat: THREE.Material;
  color?: THREE.Color;
  emissive?: THREE.Color;
  emissiveIntensity?: number;
  opacity?: number;
  roughness?: number;
  metalness?: number;
  burn?: { uBurn: { value: number }; uBurnTime: { value: number } };
}

export interface BuildingStateRig {
  root: THREE.Group;
  faction: number;
  kind: number;
  radius: number;
  model: THREE.Object3D | null;
  holo: THREE.Object3D | null;
  kit: THREE.Group;
  damageFx: THREE.Group;
  clipPlane: THREE.Plane;
  holoClipPlane: THREE.Plane;
  ownedMats: THREE.Material[];
  cloned: ClonedMatRecord[];
  holoMats: THREE.ShaderMaterial[];
  weldArms: THREE.Group[];
  nanites: THREE.Object3D[];
  sparks: THREE.Sprite[];
  flames: THREE.Sprite[];
  smokes: THREE.Sprite[];
  drips: THREE.Mesh[];
  workLights: THREE.PointLight[];
  lastPhase: BuildingStatePhase;
}

export interface BuildingRuin {
  root: THREE.Group;
  faction: number;
  kind: number;
  radius: number;
  age: number;
  lifetime: number;
  fade: number;
  flames: THREE.Sprite[];
  smokes: THREE.Sprite[];
  ownedMats: THREE.Material[];
  ownedGeos: THREE.BufferGeometry[];
}
