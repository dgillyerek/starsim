import * as THREE from 'three';
import { Faction } from '../simBridge';
import { BUILDING_GLB_HEIGHT, buildingModelKey } from '../renderer/config';
import type { BuildingRuin, BuildingStateSnapshot } from './types';
import {
  boxMesh,
  cylMesh,
  getCrackTex,
  getFlameTex,
  getGlowTex,
  getSlimeTex,
  getSmokeTex,
  hash01,
  makeSprite,
  stdMat,
} from './shared';

const RUIN_LIFETIME = 52;
const RUIN_FADE = 8;
const RUIN_CAP = 22;

function charModel(model: THREE.Object3D, faction: number): THREE.Material[] {
  const owned: THREE.Material[] = [];
  const char = faction === Faction.Axiom ? 0x1a1c22 : faction === Faction.Xenovir ? 0x241820 : 0x2a241c;
  model.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    const src = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    const cloned = src.map((m) => {
      const cm = m.clone();
      owned.push(cm);
      const std = cm as THREE.MeshStandardMaterial;
      if (std.color) {
        std.color.lerp(new THREE.Color(char), 0.45);
        std.color.multiplyScalar(0.58);
      }
      if (std.emissive) std.emissive.multiplyScalar(faction === Faction.Axiom ? 0.42 : 0.22);
      if (typeof std.roughness === 'number') std.roughness = Math.min(1, std.roughness + 0.28);
      cm.needsUpdate = true;
      return cm;
    });
    mesh.material = Array.isArray(mesh.material) ? cloned : cloned[0];
  });
  return owned;
}

function addRubble(
  root: THREE.Group,
  faction: number,
  radius: number,
  ownedMats: THREE.Material[],
  ownedGeos: THREE.BufferGeometry[],
): void {
  const mat =
    faction === Faction.Axiom
      ? stdMat(0x1c2028, 0.55, 0.42)
      : faction === Faction.Xenovir
        ? stdMat(0x2c1c30, 0.62, 0.1)
        : stdMat(0x7a756e, 0.7, 0.22);
  ownedMats.push(mat);
  const count = faction === Faction.Xenovir ? 12 : 22;
  for (let i = 0; i < count; i++) {
    const w = radius * (0.10 + hash01(i + 1) * 0.18);
    const h = radius * (0.05 + hash01(i + 4) * 0.10);
    const d = radius * (0.08 + hash01(i + 7) * 0.16);
    const geo = new THREE.BoxGeometry(w, h, d);
    ownedGeos.push(geo);
    const chunk = new THREE.Mesh(geo, mat);
    const a = hash01(i + 11) * Math.PI * 2;
    const r = radius * (0.25 + hash01(i + 13) * 0.85);
    chunk.position.set(Math.cos(a) * r, h * 0.5, Math.sin(a) * r);
    chunk.rotation.set(hash01(i) * 0.6, hash01(i + 2) * Math.PI, hash01(i + 3) * 0.5);
    chunk.castShadow = true;
    chunk.receiveShadow = true;
    root.add(chunk);
  }
}

export function createBuildingRuin(
  snap: BuildingStateSnapshot,
  prefab: THREE.Group | undefined,
): BuildingRuin {
  const root = new THREE.Group();
  root.position.set(snap.x, snap.z, snap.y);
  const ownedMats: THREE.Material[] = [];
  const ownedGeos: THREE.BufferGeometry[] = [];
  const flames: THREE.Sprite[] = [];
  const smokes: THREE.Sprite[] = [];
  const radius = snap.radius;
  const key = buildingModelKey(snap.faction, snap.kind);
  const height = ((key && BUILDING_GLB_HEIGHT[key]) || 1.1) * radius;

  const clipFrac = snap.faction === Faction.Xenovir ? 0.48 : snap.faction === Faction.Axiom ? 0.24 : 0.30;
  const clip = new THREE.Plane(new THREE.Vector3(0, -1, 0), snap.z + height * clipFrac);

  if (prefab) {
    const model = prefab.clone(true);
    model.scale.setScalar(radius);
    model.rotation.y = snap.team === 0 ? 0 : Math.PI;
    if (snap.faction === Faction.Vanguard) {
      model.rotation.z = 0.18;
      model.rotation.x = -0.12;
      model.scale.y *= 0.7;
    } else if (snap.faction === Faction.Axiom) {
      model.rotation.z = 0.2;
      model.scale.y *= 0.5;
    } else {
      model.rotation.x = 0.34;
      model.rotation.z = 0.16;
      model.scale.y *= 0.58;
    }
    const mats = charModel(model, snap.faction);
    ownedMats.push(...mats);
    for (const m of mats) {
      m.clippingPlanes = [clip];
      m.clipShadows = true;
    }
    if (snap.faction === Faction.Xenovir) {
      model.traverse((obj) => {
        const n = obj.name.toLowerCase();
        if (n.includes('sac') || n.includes('embryo') || n.includes('spore') || n.includes('floating')) {
          obj.visible = false;
        }
      });
    }
    if (snap.faction === Faction.Axiom) {
      model.traverse((obj) => {
        const n = obj.name.toLowerCase();
        if (n.includes('crystal') || n.includes('hologrin') || n.includes('lightning') || n.includes('gimbal')) {
          obj.visible = false;
        }
      });
    }
    root.add(model);
  }

  addRubble(root, snap.faction, radius, ownedMats, ownedGeos);

  const crack = new THREE.Mesh(
    new THREE.PlaneGeometry(radius * 2.4, radius * 2.4),
    new THREE.MeshBasicMaterial({ map: getCrackTex(), transparent: true, opacity: 0.7, depthWrite: false }),
  );
  crack.rotation.x = -Math.PI / 2;
  crack.position.y = 0.03;
  ownedMats.push(crack.material);
  ownedGeos.push(crack.geometry);
  root.add(crack);

  if (snap.faction === Faction.Vanguard) {
    const chute = cylMesh(radius * 0.16, radius * 0.18, radius * 0.72, stdMat(0x4a4e54, 0.5, 0.55), 10);
    chute.position.set(-radius * 0.55, radius * 0.28, 0);
    chute.rotation.z = 0.18;
    ownedMats.push(chute.material as THREE.Material);
    ownedGeos.push(chute.geometry);
    root.add(chute);
    const wall = boxMesh(radius * 0.55, radius * 0.28, radius * 0.08, stdMat(0x8a8680, 0.7, 0.2), radius * 0.35, radius * 0.12, radius * 0.42);
    wall.rotation.z = -0.35;
    ownedMats.push(wall.material as THREE.Material);
    ownedGeos.push(wall.geometry);
    root.add(wall);
  } else if (snap.faction === Faction.Axiom) {
    const pylon = boxMesh(radius * 0.10, radius * 0.55, radius * 0.08, stdMat(0x1a1e24, 0.4, 0.55), -radius * 0.42, radius * 0.22, radius * 0.18);
    pylon.rotation.z = 0.45;
    ownedMats.push(pylon.material as THREE.Material);
    ownedGeos.push(pylon.geometry);
    root.add(pylon);
    const shard = new THREE.Mesh(new THREE.OctahedronGeometry(radius * 0.08, 0), new THREE.MeshBasicMaterial({ color: 0x4aefff, transparent: true, opacity: 0.55 }));
    shard.position.set(radius * 0.12, radius * 0.08, -radius * 0.1);
    ownedMats.push(shard.material);
    ownedGeos.push(shard.geometry);
    root.add(shard);
  } else {
    const husk = new THREE.Mesh(
      new THREE.TorusGeometry(radius * 0.48, radius * 0.05, 7, 16, Math.PI * 1.1),
      stdMat(0x2a1830, 0.55, 0.12),
    );
    husk.rotation.y = Math.PI / 2;
    husk.rotation.z = 0.4;
    husk.position.y = radius * 0.12;
    ownedMats.push(husk.material as THREE.Material);
    ownedGeos.push(husk.geometry);
    root.add(husk);
    const slime = new THREE.Mesh(
      new THREE.CircleGeometry(radius * 0.95, 18),
      new THREE.MeshBasicMaterial({ map: getSlimeTex(), transparent: true, opacity: 0.78, depthWrite: false }),
    );
    slime.rotation.x = -Math.PI / 2;
    slime.position.y = 0.034;
    ownedMats.push(slime.material);
    ownedGeos.push(slime.geometry);
    root.add(slime);
  }

  const flameColor = snap.faction === Faction.Axiom ? 0xffd15c : snap.faction === Faction.Xenovir ? 0x2df5c8 : 0xff9a32;
  const smokeColor = snap.faction === Faction.Axiom ? 0x6a7a88 : snap.faction === Faction.Xenovir ? 0x4a2860 : 0x2c2824;
  const flameMap = snap.faction === Faction.Xenovir ? getGlowTex() : getFlameTex();
  for (let i = 0; i < 3; i++) {
    const fl = makeSprite(flameMap, flameColor, radius * 0.34, true);
    fl.position.set((hash01(i + 1) - 0.5) * radius * 0.5, radius * (0.18 + i * 0.08), (hash01(i + 5) - 0.5) * radius * 0.4);
    fl.visible = true;
    fl.material.opacity = 0.85;
    fl.scale.setScalar(radius * 0.48);
    ownedMats.push(fl.material);
    root.add(fl);
    flames.push(fl);
  }
  for (let i = 0; i < 5; i++) {
    const sm = makeSprite(getSmokeTex(), smokeColor, radius * (0.7 + i * 0.12), false);
    sm.position.set((hash01(i + 3) - 0.5) * radius * 0.35, radius * (0.5 + i * 0.18), (hash01(i + 8) - 0.5) * radius * 0.28);
    sm.visible = true;
    sm.material.opacity = 0.5;
    ownedMats.push(sm.material);
    root.add(sm);
    smokes.push(sm);
  }

  return {
    root,
    faction: snap.faction,
    kind: snap.kind,
    radius,
    age: 0,
    lifetime: RUIN_LIFETIME,
    fade: RUIN_FADE,
    flames,
    smokes,
    ownedMats,
    ownedGeos,
  };
}

export class BuildingRuinManager {
  readonly group = new THREE.Group();
  private readonly ruins: BuildingRuin[] = [];

  constructor(scene: THREE.Scene) {
    this.group.name = 'buildingRuins';
    scene.add(this.group);
  }

  spawn(snap: BuildingStateSnapshot, prefab: THREE.Group | undefined): void {
    if (snap.constructProgress < 0.18) return;
    while (this.ruins.length >= RUIN_CAP) {
      const oldest = this.ruins.shift();
      if (oldest) this.disposeRuin(oldest);
    }
    const ruin = createBuildingRuin(snap, prefab);
    this.group.add(ruin.root);
    this.ruins.push(ruin);
  }

  update(dt: number, elapsedSec: number): void {
    for (let i = this.ruins.length - 1; i >= 0; i--) {
      const ruin = this.ruins[i];
      ruin.age += dt;
      const fadeStart = ruin.lifetime - ruin.fade;
      const fade = ruin.age > fadeStart ? 1 - (ruin.age - fadeStart) / ruin.fade : 1;
      ruin.root.visible = fade > 0.02;
      ruin.root.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (mesh.isMesh && mesh.material && !Array.isArray(mesh.material)) {
          const mat = mesh.material as THREE.Material & { opacity?: number; transparent?: boolean };
          if (mat.transparent && typeof mat.opacity === 'number') {
            mat.opacity = Math.min(mat.opacity, fade);
          }
        }
      });
      for (let f = 0; f < ruin.flames.length; f++) {
        const fl = ruin.flames[f];
        const pulse = 0.55 + Math.sin(elapsedSec * (7 + f) + f) * 0.25;
        fl.material.opacity = 0.62 * pulse * fade;
        fl.position.y = ruin.radius * (0.16 + f * 0.07) + Math.sin(elapsedSec * 4 + f) * 0.03;
      }
      for (let s = 0; s < ruin.smokes.length; s++) {
        const sm = ruin.smokes[s];
        sm.material.opacity = 0.34 * fade;
        sm.position.y = ruin.radius * (0.42 + s * 0.14) + ((elapsedSec * 0.16 + s * 0.18) % 0.5);
      }
      if (ruin.age >= ruin.lifetime) {
        this.disposeRuin(ruin);
        this.ruins.splice(i, 1);
      }
    }
  }

  clear(): void {
    for (const ruin of this.ruins) this.disposeRuin(ruin);
    this.ruins.length = 0;
  }

  private disposeRuin(ruin: BuildingRuin): void {
    this.group.remove(ruin.root);
    for (const m of ruin.ownedMats) m.dispose();
    for (const g of ruin.ownedGeos) g.dispose();
  }
}
