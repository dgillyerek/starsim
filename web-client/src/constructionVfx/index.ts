import * as THREE from 'three';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import type {
  RigInternalState,
  TrainBayStyle,
  UnitConstructionRig,
  UnitConstructionRigOptions,
  UnitConstructionUpdateParams,
} from './types';
import { getSharedCache } from './sharedAssets';
import { buildVanguardGantryRig, updateVanguardGantryRig } from './vanguardGantry';
import { buildAxiomHologramRig, updateAxiomHologramRig } from './axiomHologram';
import { buildXenovirCocoonRig, updateXenovirCocoonRig } from './xenovirCocoon';

export type {
  TrainBayStyle,
  UnitConstructionRigOptions,
  UnitConstructionUpdateParams,
  UnitConstructionRig,
};
export { createVanguardWeldFlashSprite } from './shaders';

export function createUnitConstructionRig(options: UnitConstructionRigOptions): UnitConstructionRig {
  const { unitKind, style, prefab, targetW, team } = options;
  const cache = getSharedCache();
  const root = new THREE.Group();

  const clipPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
  const upperClipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  const localGeos: THREE.BufferGeometry[] = [];
  const localMats: THREE.Material[] = [];

  const solidModel = SkeletonUtils.clone(prefab);
  solidModel.updateMatrixWorld(true);
  const rawBox = new THREE.Box3().setFromObject(solidModel);
  const rawSize = rawBox.getSize(new THREE.Vector3());
  const rawCenter = rawBox.getCenter(new THREE.Vector3());
  const maxHoriz = Math.max(0.01, rawSize.x, rawSize.z);
  const s = targetW / maxHoriz;
  const baseModelY = -rawBox.min.y * s;
  const modelHeight = Math.max(0.6, rawSize.y * s);
  const rotSign = team === 0 ? 1 : -1;
  const baseOffsetX = -rawCenter.x * s * rotSign;
  const baseOffsetZ = -rawCenter.z * s * rotSign;
  const fullHorizR = Math.max(
    Math.max(rawSize.x, rawSize.z) * 0.5 * s * 1.15,
    Math.hypot(rawSize.x * 0.5 * s, rawSize.z * 0.5 * s) * 0.90,
  );

  solidModel.scale.setScalar(s);
  solidModel.userData._fullScale = s;
  solidModel.userData._baseOffsetX = baseOffsetX;
  solidModel.userData._baseOffsetZ = baseOffsetZ;
  solidModel.userData._fullHorizR = fullHorizR;
  solidModel.position.set(baseOffsetX, baseModelY, baseOffsetZ);
  solidModel.rotation.y = team === 0 ? 0 : Math.PI;
  solidModel.traverse((obj) => {
    if ((obj as THREE.Mesh).isMesh) {
      const mesh = obj as THREE.Mesh;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      const srcMats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      const cloned = srcMats.map((m) => {
        const cm = m.clone();
        if (style === 'gantry' || style === 'hologram') {
          cm.clippingPlanes = [clipPlane];
          cm.clipShadows = true;
        }
        cm.needsUpdate = true;
        return cm;
      });
      mesh.material = Array.isArray(mesh.material) ? cloned : cloned[0];
    }
  });
  root.add(solidModel);

  const state: RigInternalState = {
    clipPlane,
    upperClipPlane,
    queuePips: [],
    sparkTimer: 0,
    localGeos,
    localMats,
  };

  let upperModel: THREE.Object3D | undefined;

  // ==========================================================================

  const ctx: import('./vanguardGantry').BuildRigContext = {
    root,
    options,
    state,
    cache,
    targetW,
    modelHeight,
    baseModelY,
    solidModel,
    upperModel,
    scale: s,
    localGeos,
    localMats,
  };
  if (style === 'gantry') {
    buildVanguardGantryRig(ctx);
  } else if (style === 'hologram') {
    buildAxiomHologramRig(ctx);
  } else {
    buildXenovirCocoonRig(ctx);
  }
  upperModel = ctx.upperModel;


  return {
    kind: unitKind,
    style,
    embeddedGantry: state.embeddedGantry,
    root,
    solidModel,
    upperModel,
    baseModelY,
    modelHeight,
    targetW,
    _state: state,
  };
}



export function updateUnitConstructionRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  const st = rig._state;
  const { queueLen } = params;
  for (let i = 0; i < st.queuePips.length; i++) {
    st.queuePips[i].visible = i < Math.max(0, queueLen);
  }
  if (rig.style === 'gantry') {
    updateVanguardGantryRig(rig, params);
  } else if (rig.style === 'hologram') {
    updateAxiomHologramRig(rig, params);
  } else {
    updateXenovirCocoonRig(rig, params);
  }
}

export function disposeUnitConstructionRig(rig: UnitConstructionRig): void {
  const st = rig._state;

  rig.solidModel.traverse((obj) => {
    const m = obj as THREE.Mesh;
    if (m.isMesh) {
      const mats = Array.isArray(m.material) ? m.material : [m.material];
      for (const mat of mats) {
        if (mat) mat.dispose();
      }
    }
  });

  for (const g of st.localGeos) g.dispose();
  for (const m of st.localMats) m.dispose();
  st.localGeos.length = 0;
  st.localMats.length = 0;

  if (rig.root.parent) {
    rig.root.parent.remove(rig.root);
  }
}
