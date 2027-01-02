import * as THREE from 'three';
import type {
  UnitConstructionRig,
  UnitConstructionUpdateParams,
} from './types';
import type { BuildRigContext } from './vanguardGantry';
import {
  DROP_ARMORY_DOOR_Z,
  DROP_ARMORY_EXIT_START_FRAC,
  DROP_ARMORY_SPAWN_FRAC,
  dropArmoryStairHeight,
} from './dropArmoryStairs';
import { applyVanguardDropPodHullPanels } from './shaders';

export {
  DROP_ARMORY_DOOR_Z,
  DROP_ARMORY_EXIT_START_FRAC,
  DROP_ARMORY_SPAWN_FRAC,
} from './dropArmoryStairs';

const _world = new THREE.Vector3();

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
  const { root, state, cache, solidModel, localMats } = ctx;

  solidModel.visible = false;

  const hullWhiteMat = new THREE.MeshStandardMaterial({
    color: 0xd8dce2,
    roughness: 0.42,
    metalness: 0.28,
  });
  const hullCobaltMat = new THREE.MeshStandardMaterial({
    color: 0x3868a8,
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
  applyVanguardDropPodHullPanels(hullWhiteMat);
  applyVanguardDropPodHullPanels(hullCobaltMat);
  localMats.push(hullWhiteMat, hullCobaltMat, hullDarkMat, dropPodHeatMat);

  const dropPodRoot = new THREE.Group();
  const podBody = new THREE.Mesh(cache.dropPodBodyGeo, hullWhiteMat);
  podBody.position.y = 0.04;
  podBody.castShadow = true;
  dropPodRoot.add(podBody);

  const podBand = new THREE.Mesh(cache.dropPodBandGeo, hullCobaltMat);
  podBand.position.y = 0.05;
  dropPodRoot.add(podBand);

  for (let i = 0; i < 4; i++) {
    const a = Math.PI * 0.25 + i * Math.PI * 0.5;
    const panel = new THREE.Mesh(cache.dropPodPanelGeo, hullWhiteMat);
    panel.position.set(Math.cos(a) * 0.195, 0.10, Math.sin(a) * 0.195);
    panel.rotation.y = -a;
    dropPodRoot.add(panel);
    const fin = new THREE.Mesh(cache.dropPodFinGeo, hullDarkMat);
    fin.position.set(Math.cos(a) * 0.23, -0.08, Math.sin(a) * 0.23);
    fin.rotation.y = -a;
    dropPodRoot.add(fin);
  }
  const hatch = new THREE.Mesh(cache.dropPodHatchGeo, hullCobaltMat);
  hatch.position.set(0, 0.12, 0.20);
  dropPodRoot.add(hatch);

  const podCap = new THREE.Mesh(cache.dropPodCapGeo, hullDarkMat);
  podCap.position.y = 0.34;
  dropPodRoot.add(podCap);

  const podNose = new THREE.Mesh(cache.dropPodNoseGeo, dropPodHeatMat);
  podNose.position.y = -0.26;
  podNose.castShadow = true;
  dropPodRoot.add(podNose);

  const flameMat = new THREE.MeshBasicMaterial({
    color: 0xff8c2b,
    transparent: true,
    opacity: 0.82,
    side: THREE.DoubleSide,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const flameCoreMat = new THREE.MeshBasicMaterial({
    color: 0xffe0a0,
    transparent: true,
    opacity: 0.9,
    side: THREE.DoubleSide,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  localMats.push(flameMat, flameCoreMat);
  const dropPodFlame = new THREE.Group();
  const mainFlame = new THREE.Mesh(cache.dropPodFlameGeo, flameMat);
  mainFlame.position.y = -0.78;
  mainFlame.rotation.x = Math.PI;
  dropPodFlame.add(mainFlame);
  for (let i = 0; i < 4; i++) {
    const a = Math.PI * 0.25 + i * Math.PI * 0.5;
    const nozzle = new THREE.Mesh(cache.dropPodNozzleGeo, hullDarkMat);
    nozzle.position.set(Math.cos(a) * 0.125, -0.34, Math.sin(a) * 0.125);
    dropPodRoot.add(nozzle);
    const jet = new THREE.Mesh(cache.dropPodFlameGeo, i % 2 === 0 ? flameCoreMat : flameMat);
    jet.scale.set(0.38, 0.88, 0.38);
    jet.position.set(Math.cos(a) * 0.125, -0.78, Math.sin(a) * 0.125);
    jet.rotation.x = Math.PI;
    dropPodFlame.add(jet);
  }
  dropPodFlame.visible = false;
  dropPodRoot.add(dropPodFlame);

  dropPodRoot.visible = false;
  root.add(dropPodRoot);

  const clampMat = new THREE.MeshStandardMaterial({
    color: 0x3a414c,
    roughness: 0.52,
    metalness: 0.58,
  });
  const clampJawMat = new THREE.MeshStandardMaterial({
    color: 0xd49b2a,
    roughness: 0.46,
    metalness: 0.42,
  });
  localMats.push(clampMat, clampJawMat);
  const dropPodClamps = new THREE.Group();
  const cradle = new THREE.Mesh(cache.vanguardPadGeo, clampMat);
  cradle.scale.set(0.34, 0.55, 0.34);
  cradle.rotation.y = Math.PI / 8;
  cradle.position.y = 0.04;
  dropPodClamps.add(cradle);
  for (let i = 0; i < 4; i++) {
    const a = Math.PI * 0.25 + i * Math.PI * 0.5;
    const jaw = new THREE.Mesh(cache.vanguardLugGeo, clampJawMat);
    jaw.scale.set(1.35, 2.6, 0.95);
    jaw.position.set(Math.cos(a) * 0.30, 0.18, Math.sin(a) * 0.30);
    jaw.rotation.y = -a;
    dropPodClamps.add(jaw);
  }
  dropPodClamps.visible = false;
  root.add(dropPodClamps);

  const beamGeo = new THREE.CylinderGeometry(0.028, 0.052, 1.0, 10, 1, true);
  const beamMat = new THREE.MeshBasicMaterial({
    color: 0xffb84d,
    transparent: true,
    opacity: 0.35,
    side: THREE.DoubleSide,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  ctx.localGeos.push(beamGeo);
  localMats.push(beamMat);
  const orbitalBeam = new THREE.Mesh(beamGeo, beamMat);
  orbitalBeam.visible = false;
  root.add(orbitalBeam);

  const ringGeo = new THREE.RingGeometry(0.11, 0.16, 8);
  ctx.localGeos.push(ringGeo);
  const orbitalRings: THREE.Mesh[] = [];
  for (let i = 0; i < 3; i++) {
    const ringMat = new THREE.MeshBasicMaterial({
      color: i % 2 === 0 ? 0xffc266 : 0xff9d2e,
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

  // Multi-cloud billowing steam: 36 puffs across 6 distinct directional silo vents
  // (upper-left rim, upper-right rim, mid-left clamp, mid-right clamp, rear exhaust, front-top rim)
  const steamCount = 36;
  const dropPodSteam: THREE.Sprite[] = [];
  const dropPodSteamSeeds = new Float32Array(steamCount * 3);
  for (let i = 0; i < steamCount; i++) {
    const sm = new THREE.SpriteMaterial({
      map: cache.steamTex,
      color: i % 3 === 0 ? 0xdde1e7 : 0xf4f2ec,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    localMats.push(sm);
    const sp = new THREE.Sprite(sm);
    sp.visible = false;
    root.add(sp);
    dropPodSteam.push(sp);
    // [0] = vent index (0..5), [1] = staggered phase, [2] = per-puff size/drift jitter
    dropPodSteamSeeds[i * 3 + 0] = i % 6;
    dropPodSteamSeeds[i * 3 + 1] = (Math.floor(i / 6) + (i % 6) * 0.17) / 6.0;
    dropPodSteamSeeds[i * 3 + 2] = 0.82 + (i % 4) * 0.14;
  }

  const scorchCount = 16;
  const dropPodScorch: THREE.Sprite[] = [];
  const dropPodScorchSeeds = new Float32Array(scorchCount * 3);
  for (let i = 0; i < scorchCount; i++) {
    const sm = new THREE.SpriteMaterial({
      map: cache.scorchTex,
      color: i < 4 ? 0xff9a3a : 0x4a3428,
      transparent: true,
      opacity: 0,
      depthWrite: false,
      blending: i < 4 ? THREE.AdditiveBlending : THREE.NormalBlending,
    });
    localMats.push(sm);
    const sp = new THREE.Sprite(sm);
    sp.visible = false;
    root.add(sp);
    dropPodScorch.push(sp);
    dropPodScorchSeeds[i * 3 + 0] = (i / scorchCount) * Math.PI * 2;
    dropPodScorchSeeds[i * 3 + 1] = i / scorchCount;
    dropPodScorchSeeds[i * 3 + 2] = 0.04 + (i % 4) * 0.02;
  }

  state.dropPodRoot = dropPodRoot;
  state.dropPodHeatMat = dropPodHeatMat;
  state.dropPodFlame = dropPodFlame;
  state.dropPodClamps = dropPodClamps;
  state.dropPodSteam = dropPodSteam;
  state.dropPodSteamSeeds = dropPodSteamSeeds;
  state.dropPodScorch = dropPodScorch;
  state.dropPodScorchSeeds = dropPodScorchSeeds;
  state.orbitalBeam = orbitalBeam;
  state.orbitalRings = orbitalRings;
  state.roofBeacons = roofBeacons;
  state.bayGlow = bayGlow;
  state.podImpactFired = false;
  state.sparkTimer = 0;
}

function updateDropPodScorch(
  st: UnitConstructionRig['_state'],
  chuteX: number,
  chuteZ: number,
  podY: number,
  bldgRadius: number,
  elapsedSec: number,
  scorchFactor: number,
): void {
  if (!st.dropPodScorch || !st.dropPodScorchSeeds) return;
  for (let i = 0; i < st.dropPodScorch.length; i++) {
    const sp = st.dropPodScorch[i];
    if (scorchFactor <= 0.02) {
      sp.visible = false;
      continue;
    }
    sp.visible = true;
    const ang = st.dropPodScorchSeeds[i * 3 + 0];
    const phase = (st.dropPodScorchSeeds[i * 3 + 1] + elapsedSec * 0.72) % 1.0;
    const rad = st.dropPodScorchSeeds[i * 3 + 2] * bldgRadius;
    sp.position.set(
      chuteX + Math.cos(ang) * (0.10 + rad * 0.8 + phase * 0.22) * bldgRadius,
      podY - 0.55 * bldgRadius - phase * 0.18 * bldgRadius,
      chuteZ + Math.sin(ang) * (0.10 + rad * 0.8 + phase * 0.22) * bldgRadius,
    );
    const sc = (0.34 + phase * 0.52) * bldgRadius;
    sp.scale.setScalar(sc);
    (sp.material as THREE.SpriteMaterial).opacity = Math.sin(phase * Math.PI) * 0.96 * scorchFactor;
  }
}

// 6 directional silo steam vents matching the multi-cloud billow on the concept plate:
// [ox, oy, oz, vx, vy, vz] in bldgRadius units relative to (chuteX, dockY, chuteZ)
const SILO_STEAM_VENTS: readonly (readonly [number, number, number, number, number, number])[] = [
  [-0.08, 0.24,  0.18, -0.34, 0.82,  0.52], // 0: upper-left rim billow
  [-0.06, 0.24, -0.18, -0.26, 0.86, -0.50], // 1: upper-right rim billow
  [ 0.04, 0.02,  0.22, -0.18, 0.42,  0.66], // 2: mid-left C-clamp lateral jet
  [ 0.06, 0.04, -0.22,  0.14, 0.46, -0.62], // 3: mid-right C-clamp lateral jet
  [-0.20, 0.22,  0.12, -0.46, 0.78,  0.24], // 4: rear exhaust louver plume
  [ 0.14, 0.20,  0.00,  0.30, 0.72,  0.10], // 5: front-upper chute rim wisp
];

function updateDropPodSteam(
  st: UnitConstructionRig['_state'],
  chuteX: number,
  chuteZ: number,
  dockY: number,
  bldgRadius: number,
  elapsedSec: number,
  steamFactor: number,
): void {
  if (!st.dropPodSteam || !st.dropPodSteamSeeds) return;
  for (let i = 0; i < st.dropPodSteam.length; i++) {
    const sp = st.dropPodSteam[i];
    if (steamFactor <= 0.02) {
      sp.visible = false;
      continue;
    }
    sp.visible = true;
    const ventIdx = Math.floor(st.dropPodSteamSeeds[i * 3 + 0]) % SILO_STEAM_VENTS.length;
    const v = SILO_STEAM_VENTS[ventIdx];
    const jitter = st.dropPodSteamSeeds[i * 3 + 2];
    const speed = 0.42 + (ventIdx % 3) * 0.08;
    const phase = (st.dropPodSteamSeeds[i * 3 + 1] + elapsedSec * speed) % 1.0;
    const curl = Math.sin(phase * Math.PI * 1.5 + i * 1.7) * 0.07 * phase;
    // Lateral jets curve upward as steam rises
    const liftCurve = phase + 0.35 * phase * phase;
    sp.position.set(
      chuteX + (v[0] + v[3] * phase * jitter + curl) * bldgRadius,
      dockY + (v[1] + v[4] * liftCurve * jitter) * bldgRadius,
      chuteZ + (v[2] + v[5] * phase * jitter - curl * 0.8) * bldgRadius,
    );
    const sc = (0.18 + phase * 0.48) * jitter * bldgRadius;
    sp.scale.setScalar(sc);
    const env = Math.sin(Math.pow(phase, 0.72) * Math.PI);
    (sp.material as THREE.SpriteMaterial).opacity = env * 0.74 * steamFactor;
  }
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

  // Measured tall cylindrical silo center & rim on vanguard_t12_drop_armory.glb (scale 1).
  const chuteX = -0.455 * bldgRadius * facingDir;
  const chuteZ = -0.105 * bldgRadius * facingDir;
  const chuteTopY = 0.945 * bldgRadius;
  const chuteDockY = 0.73 * bldgRadius;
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
  const clamps = st.dropPodClamps;

  const spawnWorld = (lx: number, ly: number, lz: number): THREE.Vector3 =>
    localToWorld(rig.root, lx, ly, lz);

  if (clamps) {
    clamps.position.set(chuteX, chuteDockY - 0.22 * bldgRadius, chuteZ);
    clamps.scale.setScalar(bldgRadius * 0.92);
    clamps.visible = p >= 0.72;
  }

  if (p < 0.58) {
    const tLock = p / 0.58;
    dropPodRoot.visible = false;
    dropPodFlame.visible = false;
    rig.solidModel.visible = false;
    updateDropPodSteam(st, chuteX, chuteZ, chuteDockY, bldgRadius, elapsedSec, 0);
    updateDropPodScorch(st, chuteX, chuteZ, chuteDockY, bldgRadius, elapsedSec, 0);

    const beamH = 9.5 * bldgRadius;
    orbitalBeam.visible = true;
    orbitalBeam.scale.set(bldgRadius * 0.55, beamH, bldgRadius * 0.55);
    orbitalBeam.position.set(chuteX, chuteTopY + beamH * 0.5, chuteZ);
    const beamMat = orbitalBeam.material as THREE.MeshBasicMaterial;
    beamMat.opacity = (0.10 + tLock * 0.16) * (0.88 + 0.12 * Math.sin(elapsedSec * 8.0));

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
    const podY = THREE.MathUtils.lerp(chuteTopY + 2.15 * bldgRadius, chuteDockY, ease);

    rig.solidModel.visible = false;
    dropPodRoot.visible = true;
    dropPodRoot.scale.setScalar(bldgRadius * 1.12);
    dropPodRoot.position.set(chuteX + jitter, podY, chuteZ + jitter * 0.7);
    dropPodHeatMat.emissiveIntensity = 2.6;
    updateDropPodSteam(st, chuteX, chuteZ, chuteDockY, bldgRadius, elapsedSec, tDrop > 0.82 ? (tDrop - 0.82) / 0.18 : 0);

    dropPodFlame.visible = true;
    const brakeFlare = tDrop > 0.55 ? 1.0 + ((tDrop - 0.55) / 0.45) * 0.9 : 0.75;
    dropPodFlame.scale.set(0.95 + 0.10 * Math.sin(elapsedSec * 35), 0.88 * brakeFlare, 0.95 + 0.10 * Math.cos(elapsedSec * 31));
    dropPodFlame.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      (mesh.material as THREE.MeshBasicMaterial).opacity = 0.78 + 0.16 * Math.sin(elapsedSec * 27.0);
    });
    updateDropPodScorch(st, chuteX, chuteZ, podY, bldgRadius, elapsedSec, 1);

    const beamFade = Math.max(0, 1 - tDrop / 0.35);
    orbitalBeam.visible = beamFade > 0.01;
    (orbitalBeam.material as THREE.MeshBasicMaterial).opacity = 0.45 * beamFade;
    for (const ring of orbitalRings) ring.visible = false;

    st.sparkTimer -= dt;
    if (st.sparkTimer <= 0) {
      st.sparkTimer = 0.032;
      const sparkAt = spawnWorld(chuteX, podY - 0.20 * bldgRadius, chuteZ);
      params.spawnSparkBurst?.(sparkAt.x, sparkAt.y, sparkAt.z, 0xffb444, 8, 3.2, 11, 0.42);
      if (tDrop > 0.45) {
        const rimAt = spawnWorld(chuteX, chuteTopY * 0.94, chuteZ);
        params.spawnSparkBurst?.(rimAt.x, rimAt.y, rimAt.z, 0xffe296, 5, 2.8, 12, 0.30);
      }
    }

    if (bayGlow) {
      bayGlow.scale.set(bldgRadius * 0.52, bldgRadius * 0.4, 1);
      bayGlow.material.opacity = 0.28 + tDrop * 0.12;
    }
  } else if (p < 0.9) {
    const tCool = THREE.MathUtils.clamp((p - 0.74) / 0.16, 0, 1);
    if (!st.podImpactFired) {
      st.podImpactFired = true;
      const impactRim = spawnWorld(chuteX, chuteTopY * 0.94, chuteZ);
      const impactMid = spawnWorld(chuteX, chuteDockY, chuteZ);
      params.spawnFlash?.(impactRim.x, impactRim.y, impactRim.z, 0xffdfa8, 0.38 * bldgRadius, 1.25 * bldgRadius, 0.22);
      // Dense primary amber spark shower + bright hot-core sparks from silo rim & clamps
      params.spawnSparkBurst?.(impactRim.x, impactRim.y, impactRim.z, 0xffa832, 32, 4.2, 13, 0.72);
      params.spawnSparkBurst?.(impactMid.x, impactMid.y, impactMid.z, 0xfff0b8, 16, 3.4, 14, 0.48);
      // 8 multi-cloud billowing steam puffs venting from upper rim & side clamp gaps
      for (let i = 0; i < 8; i++) {
        const v = SILO_STEAM_VENTS[i % SILO_STEAM_VENTS.length];
        const puff = spawnWorld(
          chuteX + (v[0] + v[3] * 0.28) * bldgRadius,
          chuteDockY + (v[1] + v[4] * 0.18) * bldgRadius,
          chuteZ + (v[2] + v[5] * 0.28) * bldgRadius,
        );
        params.spawnSmoke?.(
          puff.x,
          puff.y,
          puff.z,
          i % 2 === 0 ? 0xf2f0ea : 0xdce0e6,
          0.22 * bldgRadius,
          0.86 * bldgRadius,
          1.10,
          0.48,
        );
      }
    }

    rig.solidModel.visible = false;
    orbitalBeam.visible = false;
    for (const ring of orbitalRings) ring.visible = false;
    dropPodFlame.visible = false;
    dropPodRoot.visible = true;
    dropPodRoot.scale.setScalar(bldgRadius * 1.12);
    dropPodRoot.position.set(chuteX, chuteDockY, chuteZ);
    dropPodHeatMat.emissiveIntensity = THREE.MathUtils.lerp(2.2, 0.12, tCool);
    updateDropPodSteam(st, chuteX, chuteZ, chuteDockY, bldgRadius, elapsedSec, 1.0 - tCool * 0.25);
    updateDropPodScorch(st, chuteX, chuteZ, chuteDockY, bldgRadius, elapsedSec, Math.max(0, 0.55 - tCool));

    st.sparkTimer -= dt;
    if (st.sparkTimer <= 0) {
      st.sparkTimer = 0.11;
      const ventIdx = Math.floor(elapsedSec * 9.0) % SILO_STEAM_VENTS.length;
      const v = SILO_STEAM_VENTS[ventIdx];
      const smokeAt = spawnWorld(
        chuteX + (v[0] + v[3] * 0.22) * bldgRadius,
        chuteDockY + (v[1] + v[4] * 0.15) * bldgRadius,
        chuteZ + (v[2] + v[5] * 0.22) * bldgRadius,
      );
      params.spawnSmoke?.(
        smokeAt.x,
        smokeAt.y,
        smokeAt.z,
        ventIdx % 2 === 0 ? 0xf2f0ea : 0xdde1e7,
        0.18 * bldgRadius,
        0.64 * bldgRadius,
        0.85,
        0.34,
      );
      if (tCool < 0.55) {
        const side = ventIdx % 2 === 0 ? 1 : -1;
        const clampAt = spawnWorld(chuteX + 0.14 * bldgRadius * facingDir, chuteDockY + 0.06 * bldgRadius, chuteZ + side * 0.18 * bldgRadius);
        params.spawnSparkBurst?.(clampAt.x, clampAt.y, clampAt.z, 0xffb242, 7, 2.8, 12, 0.38);
      }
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
    dropPodRoot.scale.setScalar(bldgRadius * 1.12);
    dropPodRoot.position.set(chuteX, chuteDockY, chuteZ);
    dropPodHeatMat.emissiveIntensity = 0.12;
    updateDropPodSteam(st, chuteX, chuteZ, chuteDockY, bldgRadius, elapsedSec, Math.max(0, 0.55 - tExit));
    updateDropPodScorch(st, chuteX, chuteZ, chuteDockY, bldgRadius, elapsedSec, 0);

    rig.solidModel.visible = true;
    rig.solidModel.scale.setScalar(rig.solidModel.userData._fullScale ?? rig.solidModel.scale.x);
    const startX = DROP_ARMORY_EXIT_START_FRAC * bldgRadius * facingDir;
    const endX = DROP_ARMORY_SPAWN_FRAC * bldgRadius * facingDir;
    const along = THREE.MathUtils.lerp(DROP_ARMORY_EXIT_START_FRAC, DROP_ARMORY_SPAWN_FRAC, sExit);
    rig.solidModel.position.set(
      THREE.MathUtils.lerp(startX, endX, sExit) + (st.dropPodCenterX ?? 0),
      rig.baseModelY + dropArmoryStairHeight(along) * bldgRadius,
      doorZ + (st.dropPodCenterZ ?? 0),
    );

    if (bayGlow) {
      bayGlow.scale.set(bldgRadius * 0.78, bldgRadius * 0.58, 1);
      bayGlow.material.opacity = 0.85;
    }
  }
}
