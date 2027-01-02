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

export interface PooledPlateBeam {
  mesh: THREE.Mesh;
  mat: THREE.MeshBasicMaterial;
  active: boolean;
}

const beamDir = new THREE.Vector3();
const beamSide = new THREE.Vector3();
const beamNormal = new THREE.Vector3();
const beamMid = new THREE.Vector3();
const beamToCam = new THREE.Vector3();
const beamBasis = new THREE.Matrix4();
const WORLD_UP = new THREE.Vector3(0, 1, 0);
const plateFxView = new THREE.Vector3(0, 12, 16);

/** Camera world position used to face stretched beam quads toward the viewer. */
export function setPlateFxView(x: number, y: number, z: number): void {
  plateFxView.set(x, y, z);
}

/** Preallocated plate-cut sprites and decals so shot events do not allocate meshes. */
export class PlateFxPool {
  private readonly sprites: PooledPlateSprite[] = [];
  private readonly decals: PooledPlateDecal[] = [];
  private readonly beams: PooledPlateBeam[] = [];
  private spriteCursor = 0;
  private decalCursor = 0;
  private beamCursor = 0;

  constructor(planeGeo: THREE.PlaneGeometry, spriteCount: number, decalCount: number, beamCount = 16) {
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
    for (let i = 0; i < beamCount; i++) {
      const mat = new THREE.MeshBasicMaterial({
        transparent: true,
        opacity: 0.96,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
      });
      mat.userData.baseOpacity = 0.96;
      mat.userData.pooled = true;
      const mesh = new THREE.Mesh(planeGeo, mat);
      mesh.visible = false;
      mesh.userData.pooledPlate = true;
      mesh.frustumCulled = false;
      this.beams.push({ mesh, mat, active: false });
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
      slot.mat.toneMapped = true;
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

  acquireBeam(map: THREE.Texture): PooledPlateBeam | undefined {
    for (let n = 0; n < this.beams.length; n++) {
      const i = (this.beamCursor + n) % this.beams.length;
      const slot = this.beams[i];
      if (slot.active) continue;
      this.beamCursor = (i + 1) % this.beams.length;
      slot.active = true;
      slot.mat.map = map;
      slot.mat.color.setRGB(2.1, 2.1, 2.1);
      slot.mat.opacity = 1;
      slot.mat.toneMapped = false;
      slot.mat.userData.baseOpacity = 1;
      slot.mat.needsUpdate = true;
      slot.mesh.visible = true;
      slot.mesh.layers.set(0);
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
    for (const slot of this.beams) {
      if (slot.mesh === obj) {
        slot.active = false;
        return true;
      }
    }
    return true;
  }

  warmupMaterials(): THREE.Material[] {
    return [this.sprites[0].mat, this.sprites[1]?.mat ?? this.sprites[0].mat, this.decals[0].mat, this.beams[0].mat];
  }
}

/** Stretch a plate-cut beam between two world points. Local X follows the shot. */
export function placeBeamQuad(
  mesh: THREE.Mesh,
  x0: number,
  y0: number,
  z0: number,
  x1: number,
  y1: number,
  z1: number,
  width: number,
): void {
  beamDir.set(x1 - x0, y1 - y0, z1 - z0);
  const len = Math.max(0.05, beamDir.length());
  beamDir.multiplyScalar(1 / len);
  beamMid.set((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5);
  beamToCam.copy(plateFxView).sub(beamMid);
  // Local Y is the camera-facing width so the plate cut stays readable from the RTS view.
  beamSide.crossVectors(beamToCam, beamDir);
  if (beamSide.lengthSq() < 1e-5) beamSide.crossVectors(WORLD_UP, beamDir);
  if (beamSide.lengthSq() < 1e-5) beamSide.set(1, 0, 0);
  beamSide.normalize();
  beamNormal.crossVectors(beamDir, beamSide).normalize();
  beamBasis.makeBasis(beamDir, beamSide, beamNormal);
  mesh.quaternion.setFromRotationMatrix(beamBasis);
  mesh.position.copy(beamMid);
  // PlaneGeometry is 2x2, so scale is half-extent.
  mesh.scale.set(len * 0.5, width * 0.5, 1);
}
