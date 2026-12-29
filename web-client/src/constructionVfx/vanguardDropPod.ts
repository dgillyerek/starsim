import * as THREE from 'three';
import type {
  UnitConstructionRig,
  UnitConstructionUpdateParams,
} from './types';
import type { BuildRigContext } from './vanguardGantry';

const _world = new THREE.Vector3();

/** Door centerline in GLB units; the opening sits slightly toward -Z. */
export const DROP_ARMORY_DOOR_Z = -0.1;
/** Spawn / handoff along the door axis, as a fraction of building radius. */
export const DROP_ARMORY_SPAWN_FRAC = 0.8;
/** Interior start of the walk-out, as a fraction of building radius. */
export const DROP_ARMORY_EXIT_START_FRAC = 0.28;
/** Ramp deck height in GLB units. */
export const DROP_ARMORY_RAMP_Y = 0.055;

function localToWorld(
  root: THREE.Object3D,
  x: number,
  y: number,
  z: number,
): THREE.Vector3 {
  root.updateWorldMatrix(true, false);
  return root.localToWorld(_world.set(x, y, z));
}

export function buildVanguardDropPodRig(ctx: BuildRigContext): void {
  const { root, state, cache, solidModel, localGeos, localMats } = ctx;

  solidModel.visible = false;

  const hullWhiteMat = new THREE.MeshStandardMaterial({
    color: 0xd8dce2,
    roughness: 0.42,
    metalness: 0.28,
  });
  const hullCobaltMat = new THREE.MeshStandardMaterial({
    color: 0x2f5f9e,
    roughness: 0.48,
    metalness: 0.32,
  });
  const hullDarkMat = new THREE.MeshStandardMaterial({
    color: 0x262c34,
    roughness: 0.62,
    metalness: 0.68,
  });
  const dropPodHeatMat = new THREE.MeshStandardMaterial({
    color: 0x241d1c,
    emissive: 0xff5a18,
    emissiveIntensity: 0.12,
    roughness: 0.55,
    metalness: 0.5,
  });
  localMats.push(hullWhiteMat, hullCobaltMat, hullDarkMat, dropPodHeatMat);

  const dropPodRoot = new THREE.Group();
  const podBodyGeo = new THREE.CylinderGeometry(0.085, 0.12, 0.3, 8);
  const podBandGeo = new THREE.CylinderGeometry(0.104, 0.111, 0.055, 8);
  const podCapGeo = new THREE.CylinderGeometry(0.06, 0.085, 0.06, 8);
  const podNoseGeo = new THREE.CylinderGeometry(0.125, 0.08, 0.07, 8);
  const flameGeo = new THREE.ConeGeometry(0.115, 0.58, 10, 1, true);
  localGeos.push(podBodyGeo, podBandGeo, podCapGeo, podNoseGeo, flameGeo);

  const podBody = new THREE.Mesh(podBodyGeo, hullWhiteMat);
  podBody.position.y = 0.03;
  podBody.castShadow = true;
  dropPodRoot.add(podBody);

  const podBand = new THREE.Mesh(podBandGeo, hullCobaltMat);
  podBand.position.y = 0.03;
  dropPodRoot.add(podBand);

  const podCap = new THREE.Mesh(podCapGeo, hullDarkMat);
  podCap.position.y = 0.21;
  dropPodRoot.add(podCap);

  const podNose = new THREE.Mesh(podNoseGeo, dropPodHeatMat);
  podNose.position.y = -0.15;
  podNose.castShadow = true;
  dropPodRoot.add(podNose);

  const flameMat = new THREE.MeshBasicMaterial({
    color: 0xff8c2b,
    transparent: true,
    opacity: 0.78,
    side: THREE.DoubleSide,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  localMats.push(flameMat);
  const dropPodFlame = new THREE.Mesh(flameGeo, flameMat);
  dropPodFlame.position.y = -0.42;
  dropPodFlame.rotation.x = Math.PI;
  dropPodFlame.visible = false;
  dropPodRoot.add(dropPodFlame);

  dropPodRoot.visible = false;
  root.add(dropPodRoot);

  const beamGeo = new THREE.CylinderGeometry(0.024, 0.046, 1.0, 10, 1, true);
  const beamMat = new THREE.MeshBasicMaterial({
    color: 0xffb84d,
    transparent: true,
    opacity: 0.35,
    side: THREE.DoubleSide,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  localGeos.push(beamGeo);
  localMats.push(beamMat);
  const orbitalBeam = new THREE.Mesh(beamGeo, beamMat);
  orbitalBeam.visible = false;
  root.add(orbitalBeam);

  const ringGeo = new THREE.RingGeometry(0.09, 0.135, 24);
  localGeos.push(ringGeo);
  const orbitalRings: THREE.Mesh[] = [];
  for (let i = 0; i < 3; i++) {
    const ringMat = new THREE.MeshBasicMaterial({
      color: i % 2 === 0 ? 0xffc266 : 0x52f4ff,
      transparent: true,
      opacity: 0.6,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(ringMat);
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = -Math.PI / 2;
    ring.visible = false;
    root.add(ring);
    orbitalRings.push(ring);
  }

  const roofBeacons: THREE.Sprite[] = [];
  for (let i = 0; i < 2; i++) {
    const beaconMat = new THREE.SpriteMaterial({
      map: cache.softGlowTex,
      color: 0xffa838,
      transparent: true,
      opacity: 0.8,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(beaconMat);
    const beacon = new THREE.Sprite(beaconMat);
    root.add(beacon);
    roofBeacons.push(beacon);
  }

  const bayGlowMat = new THREE.SpriteMaterial({
    map: cache.softGlowTex,
    color: 0xffb44a,
    transparent: true,
    opacity: 0.25,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  localMats.push(bayGlowMat);
  const bayGlow = new THREE.Sprite(bayGlowMat);
  root.add(bayGlow);

  state.dropPodRoot = dropPodRoot;
  state.dropPodHeatMat = dropPodHeatMat;
  state.dropPodFlame = dropPodFlame;
  state.orbitalBeam = orbitalBeam;
  state.orbitalRings = orbitalRings;
  state.roofBeacons = roofBeacons;
  state.bayGlow = bayGlow;
  state.podImpactFired = false;
  state.sparkTimer = 0;
}

export function updateVanguardDropPodRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  const st = rig._state;
  const { progress, elapsedSec, dt } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
  const bldgRadius = Math.max(0.2, st.bayRadius ?? params.bayRadius ?? 2.10);
  const facingDir = st.facingDir ?? params.facingDir ?? 1;

  // Measured receiving-chute center on vanguard_t12_drop_armory.glb (scale 1).
  const chuteX = -0.525 * bldgRadius * facingDir;
  const chuteZ = 0.065 * bldgRadius * facingDir;
  const chuteTopY = 0.95 * bldgRadius;
  const chuteDockY = 0.78 * bldgRadius;
  const bayX = 0.36 * bldgRadius * facingDir;
  const bayY = 0.40 * bldgRadius;
  const doorZ = DROP_ARMORY_DOOR_Z * bldgRadius * facingDir;

  if (st.roofBeacons && st.roofBeacons.length >= 2) {
    const b0 = st.roofBeacons[0];
    const b1 = st.roofBeacons[1];
    b0.position.set(-0.14 * bldgRadius * facingDir, 0.66 * bldgRadius, 0.34 * bldgRadius * facingDir);
    b1.position.set(0.24 * bldgRadius * facingDir, 0.66 * bldgRadius, -0.5 * bldgRadius * facingDir);
    const s0 = 0.55 + 0.45 * Math.max(0, Math.sin(elapsedSec * 9.0));
    const s1 = 0.55 + 0.45 * Math.max(0, Math.sin(elapsedSec * 9.0 + Math.PI));
    const bScale0 = bldgRadius * (0.2 + s0 * 0.16);
    const bScale1 = bldgRadius * (0.2 + s1 * 0.16);
    b0.scale.set(bScale0, bScale0, 1);
    b1.scale.set(bScale1, bScale1, 1);
    b0.material.opacity = 0.35 + s0 * 0.6;
    b1.material.opacity = 0.35 + s1 * 0.6;
  }

  if (st.bayGlow) {
    st.bayGlow.position.set(bayX, bayY, doorZ);
  }

  if (p < 0.55) {
    st.podImpactFired = false;
  }

  const dropPodRoot = st.dropPodRoot!;
  const dropPodHeatMat = st.dropPodHeatMat!;
  const dropPodFlame = st.dropPodFlame!;
  const orbitalBeam = st.orbitalBeam!;
  const orbitalRings = st.orbitalRings ?? [];
  const bayGlow = st.bayGlow;

  const spawnWorld = (lx: number, ly: number, lz: number): THREE.Vector3 =>
    localToWorld(rig.root, lx, ly, lz);

  if (p < 0.58) {
    const tLock = p / 0.58;
    dropPodRoot.visible = false;
    dropPodFlame.visible = false;
    rig.solidModel.visible = false;

    const beamH = 9.5 * bldgRadius;
    orbitalBeam.visible = true;
    orbitalBeam.scale.set(bldgRadius, beamH, bldgRadius);
    orbitalBeam.position.set(chuteX, chuteTopY + beamH * 0.5, chuteZ);
    const beamMat = orbitalBeam.material as THREE.MeshBasicMaterial;
    beamMat.opacity = (0.18 + tLock * 0.37) * (0.88 + 0.12 * Math.sin(elapsedSec * 8.0));

    for (let i = 0; i < orbitalRings.length; i++) {
      const ring = orbitalRings[i];
      ring.visible = true;
      const phase = (elapsedSec * 0.85 + i / orbitalRings.length) % 1;
      ring.position.set(chuteX, chuteTopY + (1 - phase) * 3.2 * bldgRadius, chuteZ);
      const tighten = THREE.MathUtils.lerp(1.55, 0.82, tLock) * (0.9 + 0.25 * (1 - phase));
      ring.scale.setScalar(bldgRadius * tighten);
      (ring.material as THREE.MeshBasicMaterial).opacity = (0.25 + tLock * 0.45) * Math.sin(phase * Math.PI);
    }

    if (bayGlow) {
      bayGlow.scale.set(bldgRadius * 0.46, bldgRadius * 0.36, 1);
      bayGlow.material.opacity = 0.2 + 0.06 * Math.sin(elapsedSec * 3.2);
    }
  } else if (p < 0.74) {
    const tDrop = THREE.MathUtils.clamp((p - 0.58) / 0.16, 0, 1);
    const ease = 1 - Math.pow(1 - tDrop, 2.3);
    const jitter = tDrop > 0.6 ? (Math.random() - 0.5) * 0.025 * bldgRadius : 0;
    const podY = THREE.MathUtils.lerp(chuteTopY + 11.0 * bldgRadius, chuteDockY, ease);

    rig.solidModel.visible = false;
    dropPodRoot.visible = true;
    dropPodRoot.scale.setScalar(bldgRadius);
    dropPodRoot.position.set(chuteX + jitter, podY, chuteZ + jitter * 0.7);
    dropPodHeatMat.emissiveIntensity = 2.6;

    dropPodFlame.visible = true;
    const brakeFlare = tDrop > 0.55 ? 1.0 + ((tDrop - 0.55) / 0.45) * 0.9 : 0.75;
    dropPodFlame.scale.set(1.0 + 0.12 * Math.sin(elapsedSec * 35), brakeFlare, 1.0 + 0.12 * Math.cos(elapsedSec * 31));
    (dropPodFlame.material as THREE.MeshBasicMaterial).opacity = 0.68 + 0.24 * Math.random();

    const beamFade = Math.max(0, 1 - tDrop / 0.35);
    orbitalBeam.visible = beamFade > 0.01;
    (orbitalBeam.material as THREE.MeshBasicMaterial).opacity = 0.45 * beamFade;
    for (const ring of orbitalRings) ring.visible = false;

    st.sparkTimer -= dt;
    if (st.sparkTimer <= 0) {
      st.sparkTimer = 0.05;
      const sparkAt = spawnWorld(chuteX, podY - 0.15 * bldgRadius, chuteZ);
      params.spawnSparkBurst?.(sparkAt.x, sparkAt.y, sparkAt.z, 0xffb24c, 3, 2.6, 10, 0.35);
    }

    if (bayGlow) {
      bayGlow.scale.set(bldgRadius * 0.52, bldgRadius * 0.4, 1);
      bayGlow.material.opacity = 0.28 + tDrop * 0.12;
    }
  } else if (p < 0.9) {
    const tCool = THREE.MathUtils.clamp((p - 0.74) / 0.16, 0, 1);
    if (!st.podImpactFired) {
      st.podImpactFired = true;
      const impact = spawnWorld(chuteX, 0.14 * bldgRadius, chuteZ);
      params.spawnFlash?.(impact.x, impact.y, impact.z, 0xffdfa8, 0.35 * bldgRadius, 1.15 * bldgRadius, 0.18);
      params.spawnSparkBurst?.(impact.x, impact.y, impact.z, 0xffaa38, 12, 3.4, 14, 0.65);
      for (let i = 0; i < 4; i++) {
        const ang = (i / 4) * Math.PI * 2 + 0.4;
        const puff = spawnWorld(
          chuteX + Math.cos(ang) * 0.16 * bldgRadius,
          0.19 * bldgRadius,
          chuteZ + Math.sin(ang) * 0.16 * bldgRadius,
        );
        params.spawnSmoke?.(
          puff.x,
          puff.y,
          puff.z,
          0xc9ccd2,
          0.24 * bldgRadius,
          0.78 * bldgRadius,
          0.95,
          0.42,
        );
      }
    }

    rig.solidModel.visible = false;
    orbitalBeam.visible = false;
    for (const ring of orbitalRings) ring.visible = false;
    dropPodFlame.visible = false;
    dropPodRoot.visible = true;
    dropPodRoot.scale.setScalar(bldgRadius);
    dropPodRoot.position.set(chuteX, chuteDockY, chuteZ);
    dropPodHeatMat.emissiveIntensity = THREE.MathUtils.lerp(2.2, 0.12, tCool);

    st.sparkTimer -= dt;
    if (st.sparkTimer <= 0) {
      st.sparkTimer = 0.22;
      const smokeAt = spawnWorld(chuteX, chuteTopY * 0.92, chuteZ);
      params.spawnSmoke?.(
        smokeAt.x,
        smokeAt.y,
        smokeAt.z,
        0xd4d8de,
        0.16 * bldgRadius,
        0.52 * bldgRadius,
        0.75,
        0.28,
      );
    }

    if (bayGlow) {
      bayGlow.scale.set(bldgRadius * (0.55 + tCool * 0.22), bldgRadius * (0.44 + tCool * 0.14), 1);
      bayGlow.material.opacity = THREE.MathUtils.lerp(0.35, 0.88, tCool);
    }
  } else {
    const tExit = THREE.MathUtils.clamp((p - 0.9) / 0.1, 0, 1);
    const sExit = tExit * tExit * (3 - 2 * tExit);
    st.podImpactFired = true;

    orbitalBeam.visible = false;
    for (const ring of orbitalRings) ring.visible = false;
    dropPodFlame.visible = false;
    dropPodRoot.visible = true;
    dropPodRoot.scale.setScalar(bldgRadius);
    dropPodRoot.position.set(chuteX, chuteDockY, chuteZ);
    dropPodHeatMat.emissiveIntensity = 0.12;

    rig.solidModel.visible = true;
    rig.solidModel.scale.setScalar(rig.solidModel.userData._fullScale ?? rig.solidModel.scale.x);
    const startX = DROP_ARMORY_EXIT_START_FRAC * bldgRadius * facingDir;
    const endX = DROP_ARMORY_SPAWN_FRAC * bldgRadius * facingDir;
    rig.solidModel.position.set(
      THREE.MathUtils.lerp(startX, endX, sExit) + (st.dropPodCenterX ?? 0),
      rig.baseModelY + DROP_ARMORY_RAMP_Y * bldgRadius,
      doorZ + (st.dropPodCenterZ ?? 0),
    );

    if (bayGlow) {
      bayGlow.scale.set(bldgRadius * 0.78, bldgRadius * 0.58, 1);
      bayGlow.material.opacity = 0.85;
    }
  }
}
