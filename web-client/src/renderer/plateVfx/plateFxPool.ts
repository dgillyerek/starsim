import * as THREE from 'three';

export interface PooledPlateSprite {
  sprite: THREE.Sprite;
  mat: THREE.SpriteMaterial;
  active: boolean;
}

export interface PooledPlateDecal {
  mesh: THREE.Mesh;
  mat: THREE.MeshBasicMaterial;
  active: boolean;
}

/** Preallocated plate-cut sprites and decals so shot events do not allocate meshes. */
export class PlateFxPool {
  private readonly sprites: PooledPlateSprite[] = [];
  private readonly decals: PooledPlateDecal[] = [];
  private spriteCursor = 0;
  private decalCursor = 0;

  constructor(planeGeo: THREE.PlaneGeometry, spriteCount: number, decalCount: number) {
    for (let i = 0; i < spriteCount; i++) {
      const mat = new THREE.SpriteMaterial({
        transparent: true,
        opacity: 0.96,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      mat.userData.baseOpacity = 0.96;
      mat.userData.pooled = true;
      const sprite = new THREE.Sprite(mat);
      sprite.visible = false;
      sprite.userData.pooledPlate = true;
      this.sprites.push({ sprite, mat, active: false });
    }
    for (let i = 0; i < decalCount; i++) {
      const mat = new THREE.MeshBasicMaterial({
        transparent: true,
        opacity: 0.94,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
      });
      mat.userData.baseOpacity = 0.94;
      mat.userData.pooled = true;
      const mesh = new THREE.Mesh(planeGeo, mat);
      mesh.visible = false;
      mesh.userData.pooledPlate = true;
      this.decals.push({ mesh, mat, active: false });
    }
  }

  acquireSprite(map: THREE.Texture, additive: boolean): PooledPlateSprite | undefined {
    for (let n = 0; n < this.sprites.length; n++) {
      const i = (this.spriteCursor + n) % this.sprites.length;
      const slot = this.sprites[i];
      if (slot.active) continue;
      this.spriteCursor = (i + 1) % this.sprites.length;
      slot.active = true;
      slot.mat.map = map;
      slot.mat.blending = additive ? THREE.AdditiveBlending : THREE.NormalBlending;
      slot.mat.color.setRGB(1, 1, 1);
      slot.mat.opacity = 0.96;
      slot.mat.userData.baseOpacity = 0.96;
      slot.mat.needsUpdate = true;
      slot.sprite.visible = true;
      slot.sprite.layers.set(0);
      return slot;
    }
    return undefined;
  }

  acquireDecal(map: THREE.Texture): PooledPlateDecal | undefined {
    for (let n = 0; n < this.decals.length; n++) {
      const i = (this.decalCursor + n) % this.decals.length;
      const slot = this.decals[i];
      if (slot.active) continue;
      this.decalCursor = (i + 1) % this.decals.length;
      slot.active = true;
      slot.mat.map = map;
      slot.mat.color.setRGB(1, 1, 1);
      slot.mat.opacity = 0.94;
      slot.mat.userData.baseOpacity = 0.94;
      slot.mat.needsUpdate = true;
      slot.mesh.visible = true;
      slot.mesh.rotation.set(0, 0, 0);
      slot.mesh.scale.setScalar(1);
      return slot;
    }
    return undefined;
  }

  releaseObject(obj: THREE.Object3D): boolean {
    if (!obj.userData.pooledPlate) return false;
    obj.visible = false;
    for (const slot of this.sprites) {
      if (slot.sprite === obj) {
        slot.active = false;
        return true;
      }
    }
    for (const slot of this.decals) {
      if (slot.mesh === obj) {
        slot.active = false;
        return true;
      }
    }
    return true;
  }

  warmupMaterials(): THREE.Material[] {
    return [this.sprites[0].mat, this.sprites[1]?.mat ?? this.sprites[0].mat, this.decals[0].mat];
  }
}
