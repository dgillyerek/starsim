import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { PROP_CATALOG, PROP_STRIDE } from '../simBridge';

export class PropVisuals {
  readonly group = new THREE.Group();
  private readonly prefabs = new Map<number, THREE.Group>();
  private readonly instances = new Map<string, THREE.Object3D>();
  private readonly loading = new Map<number, Promise<void>>();
  private ghost: THREE.Object3D | null = null;
  private ghostDefId: number | null = null;
  private ghostPose: { x: number; y: number; z: number; yaw: number } | null = null;
  private lastSync: {
    data: Float32Array;
    count: number;
    heightAt: (x: number, y: number) => number;
  } | null = null;
  private readonly loader = new GLTFLoader();

  constructor(scene: THREE.Scene) {
    scene.add(this.group);
  }

  load(): Promise<void> {
    return Promise.all(PROP_CATALOG.map((def) => this.ensurePrefab(def.id))).then(() => undefined);
  }

  private ensurePrefab(defId: number): Promise<void> {
    if (this.prefabs.has(defId)) return Promise.resolve();
    const pending = this.loading.get(defId);
    if (pending) return pending;
    const def = PROP_CATALOG.find((p) => p.id === defId);
    if (!def) return Promise.resolve();
    const job = this.loader.loadAsync(def.model).then((gltf) => {
      const root = gltf.scene;
      root.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (!mesh.isMesh) return;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
      });
      this.prefabs.set(def.id, root);
      this.loading.delete(defId);
      if (this.lastSync) {
        this.sync(this.lastSync.data, this.lastSync.count, this.lastSync.heightAt);
      }
      if (this.ghostDefId === defId && this.ghostPose) {
        this.setGhost(defId, this.ghostPose.x, this.ghostPose.y, this.ghostPose.z, this.ghostPose.yaw);
      }
    }).catch((err) => {
      this.loading.delete(defId);
      console.error(`Failed to load prop model ${def.slug}`, err);
    });
    this.loading.set(defId, job);
    return job;
  }

  sync(data: Float32Array, count: number, heightAt: (x: number, y: number) => number): void {
    this.lastSync = { data: new Float32Array(data), count, heightAt };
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
        if (!prefab) {
          void this.ensurePrefab(defId);
          continue;
        }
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
    this.ghostPose = { x, y, z, yaw };
    if (this.ghostDefId !== defId) {
      this.clearGhost();
      this.ghostPose = { x, y, z, yaw };
      const prefab = this.prefabs.get(defId);
      if (!prefab) {
        this.ghostDefId = defId;
        void this.ensurePrefab(defId);
        return;
      }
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
    }
    this.ghostDefId = null;
    this.ghostPose = null;
  }
}
