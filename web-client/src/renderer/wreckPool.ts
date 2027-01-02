import * as THREE from 'three';
import { Faction, UnitKind } from '../simBridge';
import {
  UNIT_TARGET_WIDTH,
  WRECK_MODEL_PATHS,
  factionForUnitKind,
  isHeavyWreckKind,
} from './config';
import type { AssetLoader } from './assetLoader';
import type { VfxSystem } from './vfxSystem';

export const MAX_ACTIVE_WRECKS = 48;
const MAX_PER_KIND = 8;
const MAX_WRECK_EMITTERS = 12;
const LIGHT_LIFE = 18;
const HEAVY_LIFE = 28;
const FADE_SEC = 4;
const FAST_FADE_SEC = 0.5;
const SINK_FRAC = 0.18;

interface SharedMatState {
  material: THREE.Material;
  opacity: number;
  transparent: boolean;
  depthWrite: boolean;
  emissiveIntensity: number;
}

export function isWreckPuddleMesh(mesh: THREE.Mesh): boolean {
  if (/ichor|puddle|pool/i.test(mesh.name)) return true;
  const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
  return mats.some((mat) => !!mat && /ichor|puddle|pool/i.test(mat.name));
}

export function isWreckTranslucentMaterial(mat: THREE.Material): boolean {
  return mat.transparent === true || mat.opacity < 0.999;
}

/** TRELLIS wreck albedos keep a near-opaque alpha channel. Fade must ignore it. */
export function configureWreckBodyFadeMaterial(mat: THREE.Material): void {
  mat.transparent = true;
  mat.depthWrite = false;
  mat.alphaTest = 0;
  mat.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <alphamap_fragment>',
      '#include <alphamap_fragment>\n\tdiffuseColor.a = opacity;',
    );
  };
  mat.customProgramCacheKey = () => 'wreck-body-fade-opacity';
  mat.needsUpdate = true;
}

export function configureWreckPuddleMaterial(mat: THREE.Material): void {
  mat.transparent = true;
  mat.depthWrite = false;
  mat.polygonOffset = true;
  mat.polygonOffsetFactor = -2;
  mat.polygonOffsetUnits = -2;
  mat.side = THREE.DoubleSide;
}

export function configureWreckPuddleMesh(mesh: THREE.Mesh): void {
  mesh.castShadow = false;
  mesh.receiveShadow = false;
  mesh.renderOrder = 2;
  const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
  for (const mat of mats) {
    if (mat) configureWreckPuddleMaterial(mat);
  }
}

interface WreckSlot {
  kind: number;
  root: THREE.Group;
  model: THREE.Object3D;
  ichor: THREE.Mesh | null;
  puddleMeshes: THREE.Mesh[];
  sharedMats: SharedMatState[];
  fadeMats: THREE.Material[] | null;
  height: number;
  x: number;
  y: number;
  z: number;
  age: number;
  life: number;
  fadeDur: number;
  fading: boolean;
  nextAccentAt: number;
  accentLife: number;
}

export class WreckPool {
  private readonly scene: THREE.Scene;
  private readonly assets: AssetLoader;
  private readonly vfx: VfxSystem;
  private readonly isVisible: (x: number, y: number, z: number, radius: number) => boolean;
  private readonly freeByKind = new Map<number, WreckSlot[]>();
  private readonly active: WreckSlot[] = [];
  private readonly ichorGeo = new THREE.CircleGeometry(1, 20);
  private emitterCount = 0;

  constructor(
    scene: THREE.Scene,
    assets: AssetLoader,
    vfx: VfxSystem,
    isVisible: (x: number, y: number, z: number, radius: number) => boolean,
  ) {
    this.scene = scene;
    this.assets = assets;
    this.vfx = vfx;
    this.isVisible = isVisible;
  }

  hasModel(kind: number): boolean {
    return this.assets.wreckPrefabs.has(kind);
  }

  spawn(diedKind: number, x: number, z0: number, y: number, yaw: number): boolean {
    if (!WRECK_MODEL_PATHS[diedKind] || !this.assets.wreckPrefabs.has(diedKind)) return false;

    if (this.active.length >= MAX_ACTIVE_WRECKS) {
      this.evictOldest();
    }

    const slot = this.acquire(diedKind);
    if (!slot) return false;

    slot.age = 0;
    slot.life = isHeavyWreckKind(diedKind) ? HEAVY_LIFE : LIGHT_LIFE;
    slot.fadeDur = FADE_SEC;
    slot.fading = false;
    slot.nextAccentAt = 0.55 + Math.random() * 0.7;
    slot.accentLife = 0;
    slot.x = x;
    slot.y = y;
    slot.z = z0;
    slot.root.position.set(x, z0, y);
    slot.root.rotation.set(0, -yaw, 0);
    slot.root.visible = true;
    this.restoreSharedMaterials(slot);
    this.applyOpacity(slot, 1);
    if (slot.ichor) {
      slot.ichor.visible = true;
      const mat = slot.ichor.material as THREE.MeshBasicMaterial;
      mat.opacity = 0.46;
    }
    this.applyPuddleOpacity(slot, 1);
    this.scene.add(slot.root);
    this.active.push(slot);
    return true;
  }

  update(dt: number, _elapsedSec: number): void {
    this.emitterCount = Math.max(0, this.emitterCount);
    for (let i = this.active.length - 1; i >= 0; i--) {
      const slot = this.active[i];
      slot.age += dt;
      if (slot.accentLife > 0) {
        slot.accentLife -= dt;
        if (slot.accentLife <= 0) this.emitterCount = Math.max(0, this.emitterCount - 1);
      }

      const fadeStart = Math.max(0, slot.life - slot.fadeDur);
      if (!slot.fading && slot.age >= fadeStart) {
        slot.fading = true;
        this.ensureFadeMaterials(slot);
      }

      if (slot.fading) {
        const u = THREE.MathUtils.clamp((slot.age - (slot.life - slot.fadeDur)) / Math.max(0.001, slot.fadeDur), 0, 1);
        const opacity = 1 - u;
        slot.root.position.y = slot.z - SINK_FRAC * slot.height * u;
        this.applyOpacity(slot, opacity);
        this.applyPuddleOpacity(slot, opacity);
        if (slot.ichor) {
          (slot.ichor.material as THREE.MeshBasicMaterial).opacity = 0.46 * opacity;
        }
      } else {
        slot.root.position.y = slot.z;
        this.tickAccent(slot);
        const pulse = 0.34 + Math.sin(slot.age * 3.4) * 0.12;
        this.applyPuddleOpacity(slot, pulse / 0.46);
        if (slot.ichor) {
          (slot.ichor.material as THREE.MeshBasicMaterial).opacity = pulse;
        }
      }

      if (slot.age >= slot.life) {
        this.releaseAt(i);
      }
    }
  }

  clear(): void {
    for (let i = this.active.length - 1; i >= 0; i--) this.releaseAt(i);
    this.emitterCount = 0;
  }

  private evictOldest(): void {
    let pick = 0;
    let foundOffscreen = false;
    for (let i = 0; i < this.active.length; i++) {
      const slot = this.active[i];
      const visible = this.isVisible(slot.x, slot.z + slot.height * 0.4, slot.y, Math.max(1.2, slot.height));
      if (!visible) {
        if (!foundOffscreen || slot.age > this.active[pick].age) {
          pick = i;
          foundOffscreen = true;
        }
      } else if (!foundOffscreen && slot.age > this.active[pick].age) {
        pick = i;
      }
    }
    const slot = this.active[pick];
    slot.fading = true;
    slot.fadeDur = FAST_FADE_SEC;
    slot.life = slot.age + FAST_FADE_SEC;
    this.ensureFadeMaterials(slot);
  }

  private acquire(kind: number): WreckSlot | null {
    const free = this.freeByKind.get(kind);
    if (free && free.length > 0) return free.pop()!;
    return this.createSlot(kind);
  }

  private createSlot(kind: number): WreckSlot | null {
    const prefab = this.assets.wreckPrefabs.get(kind);
    if (!prefab) return null;
    const model = prefab.clone(true);
    const liveBounds = this.assets.modelBounds.get(kind);
    const wreckBounds = this.assets.wreckBounds.get(kind);
    const targetW = UNIT_TARGET_WIDTH[kind] ?? 1;
    const src = liveBounds ?? wreckBounds;
    let height = targetW;
    if (src && wreckBounds) {
      const horiz = Math.max(src.size.x, src.size.z);
      const fit = horiz > 0.01 ? targetW / horiz : targetW;
      model.scale.setScalar(fit);
      model.position.set(-wreckBounds.center.x * fit, -wreckBounds.min.y * fit, -wreckBounds.center.z * fit);
      height = Math.max(0.28, wreckBounds.size.y * fit);
    }

    const sharedMats: SharedMatState[] = [];
    const puddleMeshes: THREE.Mesh[] = [];
    model.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh || !mesh.material) return;
      const puddle = isWreckPuddleMesh(mesh);
      const matsForShadow = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      const translucent = matsForShadow.some((mat) => !!mat && isWreckTranslucentMaterial(mat));
      if (puddle) {
        configureWreckPuddleMesh(mesh);
        puddleMeshes.push(mesh);
      } else {
        mesh.castShadow = !translucent;
        mesh.receiveShadow = !translucent;
      }
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const mat of mats) {
        const std = mat as THREE.MeshStandardMaterial;
        sharedMats.push({
          material: mat,
          opacity: mat.opacity,
          transparent: mat.transparent,
          depthWrite: mat.depthWrite,
          emissiveIntensity: std.emissiveIntensity ?? 0,
        });
      }
    });

    const root = new THREE.Group();
    root.add(model);

    let ichor: THREE.Mesh | null = null;
    if (factionForUnitKind(kind) === Faction.Xenovir && puddleMeshes.length === 0) {
      const ichorMat = new THREE.MeshBasicMaterial({
        color: kind === UnitKind.VesperSlinger ? 0x3ad4c8 : 0x6a28c8,
        transparent: true,
        opacity: 0.42,
        depthWrite: false,
        side: THREE.DoubleSide,
      });
      ichor = new THREE.Mesh(this.ichorGeo, ichorMat);
      ichor.rotation.x = -Math.PI / 2;
      ichor.position.y = 0.03;
      ichor.scale.setScalar(Math.max(0.55, targetW * 0.72));
      root.add(ichor);
    }

    return {
      kind,
      root,
      model,
      ichor,
      puddleMeshes,
      sharedMats,
      fadeMats: null,
      height,
      x: 0,
      y: 0,
      z: 0,
      age: 0,
      life: LIGHT_LIFE,
      fadeDur: FADE_SEC,
      fading: false,
      nextAccentAt: 1.2,
      accentLife: 0,
    };
  }

  private tickAccent(slot: WreckSlot): void {
    if (slot.age < slot.nextAccentAt) return;
    slot.nextAccentAt = slot.age + 1.2 + Math.random() * 1.3;
    if (this.emitterCount >= MAX_WRECK_EMITTERS) return;
    this.emitterCount++;
    slot.accentLife = 0.7;

    const faction = factionForUnitKind(slot.kind);
    const hx = slot.x;
    const hy = slot.z + slot.height * 0.35;
    const hz = slot.y;
    if (faction === Faction.Vanguard) {
      this.vfx.spawnSmokePuff(hx, hy, hz, 0x3a342c, 0.18, 0.62, 0.85, 0.42);
      if (Math.random() < 0.55) {
        this.vfx.spawnSparkBurst(hx, hy * 0.7 + slot.z * 0.3, hz, 0xffb852, 3, 2.2, 10, 0.55);
      }
      if (Math.random() < 0.28) {
        this.vfx.spawnLightningArc(hx - 0.12, hy, hz, hx + 0.16, hy + 0.08, hz + 0.1, 0xffc45a, 0.12);
      }
    } else if (faction === Faction.Axiom) {
      this.vfx.spawnSmokePuff(hx, hy, hz, 0x1c2228, 0.16, 0.55, 0.9, 0.38);
      if (Math.random() < 0.5) {
        this.vfx.spawnLightningArc(hx - 0.14, hy, hz - 0.08, hx + 0.18, hy + 0.12, hz + 0.1, 0x52f4ff, 0.14);
      }
      if (Math.random() < 0.32) {
        this.vfx.spawnSparkBurst(hx, hy, hz, 0x7dffe8, 3, 2.0, 9, 0.5);
      }
    } else {
      this.vfx.spawnSmokePuff(hx, hy * 0.8 + slot.z * 0.2, hz, 0x3a1848, 0.14, 0.48, 0.8, 0.28);
      if (Math.random() < 0.4) {
        this.vfx.spawnSparkBurst(hx, hy, hz, 0xd45aff, 3, 1.8, 8, 0.48);
      }
      if (Math.random() < 0.3) {
        this.vfx.spawnLightningArc(hx - 0.1, hy, hz, hx + 0.12, hy + 0.06, hz + 0.08, 0x2df5c8, 0.12);
      }
    }
  }

  private ensureFadeMaterials(slot: WreckSlot): void {
    if (slot.fadeMats) return;
    const fadeMats: THREE.Material[] = [];
    slot.model.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh || !mesh.material) return;
      if (Array.isArray(mesh.material)) {
        mesh.material = mesh.material.map((mat) => {
          const cloned = mat.clone();
          if (isWreckPuddleMesh(mesh)) {
            cloned.transparent = true;
            cloned.depthWrite = false;
            configureWreckPuddleMaterial(cloned);
          } else if (isWreckTranslucentMaterial(mat)) {
            cloned.transparent = true;
            cloned.depthWrite = false;
          } else {
            configureWreckBodyFadeMaterial(cloned);
          }
          fadeMats.push(cloned);
          return cloned;
        });
      } else {
        const cloned = mesh.material.clone();
        if (isWreckPuddleMesh(mesh)) {
          cloned.transparent = true;
          cloned.depthWrite = false;
          configureWreckPuddleMaterial(cloned);
        } else if (isWreckTranslucentMaterial(mesh.material)) {
          cloned.transparent = true;
          cloned.depthWrite = false;
        } else {
          configureWreckBodyFadeMaterial(cloned);
        }
        fadeMats.push(cloned);
        mesh.material = cloned;
      }
    });
    slot.fadeMats = fadeMats;
  }

  private restoreSharedMaterials(slot: WreckSlot): void {
    if (!slot.fadeMats) {
      this.applySharedMaterialState(slot);
      for (const mesh of slot.puddleMeshes) configureWreckPuddleMesh(mesh);
      return;
    }
    let idx = 0;
    slot.model.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh || !mesh.material) return;
      if (Array.isArray(mesh.material)) {
        const current = mesh.material;
        mesh.material = current.map((mat) => slot.sharedMats[idx++]?.material ?? mat);
      } else {
        mesh.material = slot.sharedMats[idx++]?.material ?? mesh.material;
      }
    });
    for (const mat of slot.fadeMats) mat.dispose();
    slot.fadeMats = null;
    this.applySharedMaterialState(slot);
    for (const mesh of slot.puddleMeshes) configureWreckPuddleMesh(mesh);
  }

  private applySharedMaterialState(slot: WreckSlot): void {
    for (const state of slot.sharedMats) {
      state.material.opacity = state.opacity;
      state.material.transparent = state.transparent;
      state.material.depthWrite = state.depthWrite;
      const std = state.material as THREE.MeshStandardMaterial;
      if (std.emissiveIntensity !== undefined) std.emissiveIntensity = state.emissiveIntensity;
    }
  }

  private applyOpacity(slot: WreckSlot, opacity: number): void {
    const mats = slot.fadeMats ?? slot.sharedMats.map((s) => s.material);
    for (let i = 0; i < mats.length; i++) {
      const mat = mats[i];
      const base = slot.sharedMats[i]?.opacity ?? 1;
      mat.opacity = base * opacity;
      if (slot.sharedMats[i]?.transparent) {
        mat.transparent = true;
        mat.depthWrite = false;
      }
      const std = mat as THREE.MeshStandardMaterial;
      if (std.emissiveIntensity !== undefined) {
        std.emissiveIntensity = (slot.sharedMats[i]?.emissiveIntensity ?? 0) * opacity;
      }
    }
  }

  private applyPuddleOpacity(slot: WreckSlot, opacity: number): void {
    for (const mesh of slot.puddleMeshes) {
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const mat of mats) {
        if (!mat) continue;
        const shared = slot.sharedMats.find((state) => state.material === mat);
        const base = shared?.opacity ?? 1;
        mat.opacity = base * opacity;
        mat.transparent = true;
        mat.depthWrite = false;
      }
    }
  }

  private releaseAt(index: number): void {
    const slot = this.active[index];
    this.active.splice(index, 1);
    if (slot.accentLife > 0) this.emitterCount = Math.max(0, this.emitterCount - 1);
    slot.root.visible = false;
    this.scene.remove(slot.root);
    this.restoreSharedMaterials(slot);
    let free = this.freeByKind.get(slot.kind);
    if (!free) {
      free = [];
      this.freeByKind.set(slot.kind, free);
    }
    if (free.length < MAX_PER_KIND) free.push(slot);
  }
}
