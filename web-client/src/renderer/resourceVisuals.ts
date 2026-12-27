import * as THREE from 'three';
import { RESOURCE_STRIDE, ResourceKind } from '../simBridge';
import type { RenderedResourceInfo, ResourceVisual } from './types';
import type { AssetLoader } from './assetLoader';
import type { VfxTextureCache } from './vfxTextures';

export class ResourceManager {
  readonly resourceGroup = new THREE.Group();
  private readonly resourceVisuals = new Map<number, ResourceVisual>();
  readonly lastResources = new Map<number, RenderedResourceInfo>();
  private readonly textures: VfxTextureCache;
  private readonly assets: AssetLoader;

  constructor(scene: THREE.Scene, textures: VfxTextureCache, assets: AssetLoader) {
    this.textures = textures;
    this.assets = assets;
    scene.add(this.resourceGroup);
  }

  private get plasmaVaporTex(): THREE.CanvasTexture | undefined { return this.textures.plasmaVaporTex; }
  private get resourceGlowTex(): Map<number, THREE.CanvasTexture> { return this.textures.resourceGlowTex; }
  private get resourcePrefabs(): Map<number, THREE.Group> { return this.assets.resourcePrefabs; }
  private ensureResourceFxTextures(): void { this.textures.ensureResourceFxTextures(); }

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
    }

    this.resourceGroup.add(root);
    return { root, core, ring, glow, vapor, radius, kind };
  }

  syncResources(resData: Float32Array, resCount: number, elapsedSec: number, dt: number): void {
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


  clear(): void {
    for (const rv of this.resourceVisuals.values()) {
      this.resourceGroup.remove(rv.root);
    }
    this.resourceVisuals.clear();
    this.lastResources.clear();
  }
}
