import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { PROP_CATALOG, PROP_STRIDE } from '../simBridge';

export class PropVisuals {
  readonly group = new THREE.Group();
  private readonly prefabs = new Map<number, THREE.Group>();
  private readonly instances = new Map<string, THREE.Object3D>();
  private ghost: THREE.Object3D | null = null;
  private ghostDefId: number | null = null;
  private loadPromise: Promise<void> | null = null;
  private readonly loader = new GLTFLoader();

  constructor(scene: THREE.Scene) {
    scene.add(this.group);
  }

  load(): Promise<void> {
    if (this.loadPromise) return this.loadPromise;
    this.loadPromise = Promise.all(
      PROP_CATALOG.map(async (def) => {
        const gltf = await this.loader.loadAsync(def.model);
        const root = gltf.scene;
        root.traverse((obj) => {
          const mesh = obj as THREE.Mesh;
          if (!mesh.isMesh) return;
          mesh.castShadow = true;
          mesh.receiveShadow = true;
        });
        this.prefabs.set(def.id, root);
      }),
    ).then(() => undefined);
    return this.loadPromise;
  }

  sync(data: Float32Array, count: number, heightAt: (x: number, y: number) => number): void {
    if (count > 0 && !this.loadPromise) {
      void this.load();
    }
    if (count === 0 && this.instances.size === 0) return;
    const seen = new Set<string>();
    for (let i = 0; i < count; i++) {
      const off = i * PROP_STRIDE;
      const defId = Math.round(data[off]);
      const x = data[off + 1];
      const y = data[off + 2];
      const yaw = data[off + 3];
      const key = `${defId}:${x.toFixed(3)}:${y.toFixed(3)}:${yaw.toFixed(4)}:${i}`;
      seen.add(key);
      let node = this.instances.get(key);
      if (!node) {
        const prefab = this.prefabs.get(defId);
        if (!prefab) continue;
        node = prefab.clone(true);
        this.group.add(node);
        this.instances.set(key, node);
      }
      node.position.set(x, heightAt(x, y), y);
      node.rotation.y = -yaw;
    }
    for (const [key, node] of this.instances) {
      if (!seen.has(key)) {
        this.group.remove(node);
        this.instances.delete(key);
      }
    }
  }

  setGhost(defId: number | null, x: number, y: number, z: number, yaw: number): void {
    if (defId === null) {
      this.clearGhost();
      return;
    }
    if (!this.loadPromise) {
      void this.load();
    }
    if (this.ghostDefId !== defId) {
      this.clearGhost();
      const prefab = this.prefabs.get(defId);
      if (!prefab) return;
      this.ghost = prefab.clone(true);
      this.ghost.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (!mesh.isMesh) return;
        const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        mesh.material = mats.map((mat) => {
          const cloned = mat.clone();
          cloned.transparent = true;
          cloned.opacity = 0.55;
          cloned.depthWrite = false;
          return cloned;
        });
      });
      this.group.add(this.ghost);
      this.ghostDefId = defId;
    }
    if (this.ghost) {
      this.ghost.position.set(x, z, y);
      this.ghost.rotation.y = -yaw;
    }
  }

  clearGhost(): void {
    if (this.ghost) {
      this.group.remove(this.ghost);
      this.ghost = null;
      this.ghostDefId = null;
    }
  }
}
