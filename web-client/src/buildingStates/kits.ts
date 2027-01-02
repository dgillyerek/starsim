import * as THREE from 'three';
import { BuildingKind, Faction } from '../simBridge';
import {
  boxMesh,
  cylMesh,
  getCrackTex,
  getFlameTex,
  getGlowTex,
  getHazardTex,
  getSlimeTex,
  getSmokeTex,
  hash01,
  makeSprite,
  stdMat,
} from './shared';
import { createGrowthPulseShader } from './shaders';
import type { VanguardDropInRig } from './types';

export interface FactionKit {
  group: THREE.Group;
  weldArms: THREE.Group[];
  nanites: THREE.Object3D[];
  sparks: THREE.Sprite[];
  workLights: THREE.PointLight[];
  extras: THREE.Object3D[];
  dropIn?: VanguardDropInRig;
}

export function buildVanguardKit(_kind: number, radius: number): FactionKit {
  const group = new THREE.Group();
  group.name = 'vanguardDropInKit';

  // --- Grounded Landing Beacon ---
  const beaconGroup = new THREE.Group();
  beaconGroup.name = 'vanguardDropBeacon';
  const hazard = new THREE.MeshBasicMaterial({
    map: getHazardTex(),
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.85,
    depthWrite: false,
  });
  const hazardRing = new THREE.Mesh(new THREE.RingGeometry(radius * 0.92, radius * 1.14, 8), hazard);
  hazardRing.rotation.x = -Math.PI / 2;
  hazardRing.position.y = 0.06;
  beaconGroup.add(hazardRing);

  const beaconRingMat = new THREE.MeshBasicMaterial({
    color: 0x6ad8ff,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.85,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const beaconRing = new THREE.Mesh(new THREE.RingGeometry(radius * 0.62, radius * 0.72, 24), beaconRingMat);
  beaconRing.rotation.x = -Math.PI / 2;
  beaconRing.position.y = 0.09;
  beaconGroup.add(beaconRing);

  const beaconBeamMat = new THREE.MeshBasicMaterial({
    color: 0xffb44c,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.55,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const beaconBeam = new THREE.Mesh(
    new THREE.CylinderGeometry(radius * 0.08, radius * 0.22, 28, 12, 1, true),
    beaconBeamMat,
  );
  beaconBeam.position.y = 14;
  beaconGroup.add(beaconBeam);

  const beaconStrobes: THREE.Sprite[] = [];
  for (let i = 0; i < 4; i++) {
    const sx = i < 2 ? -1 : 1;
    const sz = i % 2 === 0 ? -1 : 1;
    const strobe = makeSprite(getGlowTex(), 0xffa838, radius * 0.34, true);
    strobe.position.set(sx * radius * 0.92, radius * 0.16, sz * radius * 0.92);
    strobe.visible = true;
    beaconGroup.add(strobe);
    beaconStrobes.push(strobe);
  }
  group.add(beaconGroup);

  // --- Descending Orbital Cradle / Heat Shield / Retro-Thrusters / Fairing Petals ---
  const descentGroup = new THREE.Group();
  descentGroup.name = 'vanguardDropDescent';

  const darkSteel = stdMat(0x2d333b, 0.52, 0.66);
  const ceramicWhite = stdMat(0xd6dae0, 0.44, 0.26);
  const cobalt = stdMat(0x3162a6, 0.48, 0.34);

  const shieldCollar = new THREE.Mesh(
    new THREE.CylinderGeometry(radius * 1.04, radius * 1.12, radius * 0.14, 8),
    darkSteel,
  );
  shieldCollar.position.y = radius * 0.07;
  shieldCollar.castShadow = true;
  shieldCollar.receiveShadow = true;
  descentGroup.add(shieldCollar);

  const thermalMat = new THREE.MeshBasicMaterial({
    color: 0xff6820,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.72,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const thermalRing = new THREE.Mesh(new THREE.RingGeometry(radius * 0.72, radius * 1.04, 8), thermalMat);
  thermalRing.rotation.x = Math.PI / 2;
  thermalRing.position.y = 0.01;
  descentGroup.add(thermalRing);

  const flames: THREE.Mesh[] = [];
  const flameOuterMat = new THREE.MeshBasicMaterial({
    color: 0xff7a22,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.85,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const flameCoreMat = new THREE.MeshBasicMaterial({
    color: 0xfff0b8,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.92,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });

  for (let i = 0; i < 4; i++) {
    const sx = i < 2 ? -1 : 1;
    const sz = i % 2 === 0 ? -1 : 1;
    const px = sx * radius * 0.86;
    const pz = sz * radius * 0.86;
    const bell = cylMesh(radius * 0.10, radius * 0.16, radius * 0.24, darkSteel, 10);
    bell.position.set(px, radius * 0.12, pz);
    descentGroup.add(bell);

    const outerCone = new THREE.Mesh(
      new THREE.ConeGeometry(radius * 0.20, radius * 1.35, 10, 1, true),
      flameOuterMat,
    );
    outerCone.rotation.x = Math.PI;
    outerCone.position.set(px, -radius * 0.68, pz);
    descentGroup.add(outerCone);
    flames.push(outerCone);

    const innerCone = new THREE.Mesh(
      new THREE.ConeGeometry(radius * 0.10, radius * 0.85, 8, 1, true),
      flameCoreMat,
    );
    innerCone.rotation.x = Math.PI;
    innerCone.position.set(px, -radius * 0.42, pz);
    descentGroup.add(innerCone);
    flames.push(innerCone);
  }

  // 4 hinged fairing petals wrapping the descending building
  const petals: THREE.Group[] = [];
  const petalConfigs: Array<{ x: number; z: number; rotY: number }> = [
    { x: 0, z: radius * 1.02, rotY: 0 },
    { x: 0, z: -radius * 1.02, rotY: Math.PI },
    { x: radius * 1.02, z: 0, rotY: Math.PI / 2 },
    { x: -radius * 1.02, z: 0, rotY: -Math.PI / 2 },
  ];
  for (const cfg of petalConfigs) {
    const yaw = new THREE.Group();
    yaw.position.set(cfg.x, radius * 0.12, cfg.z);
    yaw.rotation.y = cfg.rotY;

    const hinge = new THREE.Group();
    const panel = boxMesh(radius * 0.78, radius * 0.88, radius * 0.06, ceramicWhite, 0, radius * 0.44, 0);
    hinge.add(panel);
    const stripe = boxMesh(radius * 0.80, radius * 0.18, radius * 0.075, cobalt, 0, radius * 0.68, 0.005);
    hinge.add(stripe);
    const rim = boxMesh(radius * 0.80, radius * 0.08, radius * 0.08, darkSteel, 0, radius * 0.04, 0);
    hinge.add(rim);

    yaw.add(hinge);
    descentGroup.add(yaw);
    petals.push(hinge);
  }
  group.add(descentGroup);

  // --- Touchdown Shockwave Ring ---
  const shockMat = new THREE.MeshBasicMaterial({
    color: 0xff9b42,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const shockwaveRing = new THREE.Mesh(new THREE.RingGeometry(0.68, 1.0, 32), shockMat);
  shockwaveRing.rotation.x = -Math.PI / 2;
  shockwaveRing.position.y = 0.08;
  shockwaveRing.visible = false;
  group.add(shockwaveRing);

  // --- Touchdown Dust Puffs ---
  const dustPuffs: THREE.Sprite[] = [];
  for (let i = 0; i < 6; i++) {
    const puff = makeSprite(getSmokeTex(), 0xcfa47a, radius * 0.75, false);
    const a = (i / 6) * Math.PI * 2;
    puff.position.set(Math.cos(a) * radius * 0.6, radius * 0.25, Math.sin(a) * radius * 0.6);
    puff.visible = false;
    group.add(puff);
    dustPuffs.push(puff);
  }

  // --- Retro-Burn Point Light ---
  const burnLight = new THREE.PointLight(0xff8c32, 0, radius * 6);
  burnLight.position.set(0, radius * 0.8, 0);
  group.add(burnLight);

  const dropIn: VanguardDropInRig = {
    beaconGroup,
    beaconBeam,
    beaconRing,
    beaconStrobes,
    descentGroup,
    flames,
    petals,
    shockwaveRing,
    dustPuffs,
    burnLight,
  };

  return { group, weldArms: [], nanites: [], sparks: [], workLights: [burnLight], extras: [], dropIn };
}

export function buildAxiomKit(kind: number, radius: number): FactionKit {
  const group = new THREE.Group();
  group.name = 'axiomBuildKit';
  const nanites: THREE.Object3D[] = [];
  const sparks: THREE.Sprite[] = [];
  const workLights: THREE.PointLight[] = [];
  const extras: THREE.Object3D[] = [];

  const droneMat = stdMat(0x1c222a, 0.3, 0.72);
  const gold = stdMat(0xc9a154, 0.26, 0.88);
  const droneGlow = new THREE.MeshBasicMaterial({ color: 0x62f4ff });
  const count = kind === BuildingKind.SiphonPylon ? 3 : 6;
  for (let i = 0; i < count; i++) {
    const drone = new THREE.Group();
    drone.userData.stage = 'assembly';
    const body = new THREE.Mesh(new THREE.OctahedronGeometry(radius * 0.06, 0), droneMat);
    drone.add(body);
    const eye = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.02, 8, 6), droneGlow);
    eye.position.z = radius * 0.045;
    drone.add(eye);
    drone.add(boxMesh(radius * 0.1, radius * 0.014, radius * 0.014, gold, radius * 0.07, 0, 0));
    const trail = makeSprite(getGlowTex(), 0x7dffe8, radius * 0.12, true);
    trail.material.opacity = 0.55;
    trail.visible = true;
    drone.add(trail);
    group.add(drone);
    nanites.push(drone);
  }

  for (let i = 0; i < 5; i++) {
    const spark = makeSprite(getGlowTex(), 0x7dffe8, radius * 0.26, true);
    spark.userData.stage = 'assembly';
    group.add(spark);
    sparks.push(spark);
  }

  const boltMat = new THREE.LineBasicMaterial({ color: 0x8ef6ff, transparent: true, opacity: 0.9 });
  const pts = [];
  for (let i = 0; i < 7; i++) {
    pts.push(new THREE.Vector3((hash01(i) - 0.5) * radius * 0.7, radius * (0.25 + i * 0.16), (hash01(i + 4) - 0.5) * radius * 0.7));
  }
  const bolt = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), boltMat);
  bolt.userData.stage = 'assembly';
  group.add(bolt);
  extras.push(bolt);

  return { group, weldArms: [], nanites, sparks, workLights, extras };
}

export function buildXenovirKit(kind: number, radius: number): FactionKit {
  const group = new THREE.Group();
  group.name = 'xenovirBuildKit';
  const sparks: THREE.Sprite[] = [];
  const workLights: THREE.PointLight[] = [];
  const extras: THREE.Object3D[] = [];

  const flesh = stdMat(0x3a243c, 0.58, 0.08);
  const chitin = stdMat(0x2c1a32, 0.46, 0.16);
  const rootMat = stdMat(0x2a3438, 0.68, 0.05);
  const vein = new THREE.MeshBasicMaterial({ color: 0x2ad8c4 });
  const sacMat = new THREE.MeshStandardMaterial({
    color: 0x8ae8e0,
    roughness: 0.18,
    metalness: 0.04,
    transparent: true,
    opacity: 0.62,
    emissive: 0x1aa8a0,
    emissiveIntensity: 0.7,
  });

  const mound = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.42, 16, 10), flesh);
  mound.scale.set(1.15, 0.28, 1.08);
  mound.position.y = radius * 0.08;
  mound.castShadow = true;
  mound.receiveShadow = true;
  mound.userData.stage = 'foundation';
  mound.visible = false;
  group.add(mound);
  extras.push(mound);

  const coreMat = createGrowthPulseShader();
  const core = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.2, 16, 12), coreMat);
  core.position.y = radius * 0.26;
  core.userData.stage = 'foundation';
  group.add(core);
  extras.push(core);

  const coreGlow = makeSprite(getGlowTex(), 0x5cf0dc, radius * 0.55, true);
  coreGlow.position.y = radius * 0.28;
  coreGlow.material.opacity = 0.7;
  coreGlow.visible = true;
  coreGlow.userData.stage = 'foundation';
  group.add(coreGlow);

  const rootCount = kind === BuildingKind.BloomTendril ? 8 : 12;
  for (let i = 0; i < rootCount; i++) {
    const a = (i / rootCount) * Math.PI * 2 + hash01(i + kind) * 0.35;
    const len = radius * (0.62 + hash01(i * 3.1) * 0.5);
    const root = cylMesh(radius * 0.016, radius * 0.05, len, rootMat, 6);
    root.position.set(Math.cos(a) * radius * 0.42, radius * 0.03, Math.sin(a) * radius * 0.42);
    root.rotation.z = Math.cos(a) * 1.22;
    root.rotation.x = Math.sin(a) * 1.22;
    root.userData.stage = 'foundation';
    group.add(root);
    const glow = cylMesh(radius * 0.007, radius * 0.012, len * 0.72, vein, 5);
    glow.position.copy(root.position);
    glow.rotation.copy(root.rotation);
    glow.userData.stage = 'foundation';
    group.add(glow);
  }

  if (kind !== BuildingKind.BloomTendril) {
    for (let i = 0; i < 3; i++) {
      const sac = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.15, 14, 10), sacMat.clone());
      const a = -0.35 + i * 0.5;
      sac.position.set(Math.cos(a) * radius * 0.26, radius * 0.42, Math.sin(a) * radius * 0.2);
      sac.scale.set(1, 1.18, 0.92);
      sac.userData.stage = 'foundation';
      group.add(sac);
      extras.push(sac);
    }
    const arch = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.58, radius * 0.05, 8, 20, Math.PI * 1.08), chitin);
    arch.rotation.y = Math.PI / 2;
    arch.position.y = radius * 0.2;
    arch.userData.stage = 'growth';
    group.add(arch);
    extras.push(arch);
  }

  for (let i = 0; i < 6; i++) {
    const spore = makeSprite(getGlowTex(), i % 2 === 0 ? 0x3cf0d8 : 0xd45aff, radius * 0.13, true);
    group.add(spore);
    sparks.push(spore);
  }

  return { group, weldArms: [], nanites: [], sparks, workLights, extras };
}

export function buildFactionKit(faction: number, kind: number, radius: number): FactionKit {
  if (faction === Faction.Axiom) return buildAxiomKit(kind, radius);
  if (faction === Faction.Xenovir) return buildXenovirKit(kind, radius);
  return buildVanguardKit(kind, radius);
}

export function buildDamageFx(faction: number, radius: number): {
  group: THREE.Group;
  flames: THREE.Sprite[];
  smokes: THREE.Sprite[];
  drips: THREE.Mesh[];
} {
  const group = new THREE.Group();
  group.name = 'buildingDamageFx';
  const flames: THREE.Sprite[] = [];
  const smokes: THREE.Sprite[] = [];
  const drips: THREE.Mesh[] = [];

  const flameColor = faction === Faction.Axiom ? 0xffd15c : faction === Faction.Xenovir ? 0x2df5c8 : 0xff9a32;
  const smokeColor = faction === Faction.Axiom ? 0x8a93a0 : faction === Faction.Xenovir ? 0x5a3470 : 0x3a342e;
  const flameMap = faction === Faction.Xenovir ? getGlowTex() : getFlameTex();

  const flameSpots: Array<[number, number, number, number]> = [
    [0.42, 0.28, 0.08, 0.58],
    [0.28, 0.42, -0.16, 0.5],
    [-0.08, 0.62, -0.12, 0.44],
    [-0.22, 0.34, 0.22, 0.4],
    [0.18, 0.72, 0.06, 0.42],
  ];
  for (const [x, y, z, s] of flameSpots) {
    const fl = makeSprite(flameMap, flameColor, radius * s, true);
    fl.position.set(x * radius, y * radius, z * radius);
    group.add(fl);
    flames.push(fl);
  }
  for (let i = 0; i < 5; i++) {
    const sm = makeSprite(getSmokeTex(), smokeColor, radius * (0.7 + i * 0.1), false);
    sm.position.set((hash01(i + 2) - 0.5) * radius * 0.45, radius * (0.85 + i * 0.16), (hash01(i + 8) - 0.5) * radius * 0.35);
    group.add(sm);
    smokes.push(sm);
  }

  const scorch = new THREE.Mesh(
    new THREE.PlaneGeometry(radius * 2.2, radius * 2.2),
    new THREE.MeshBasicMaterial({
      map: getCrackTex(),
      transparent: true,
      opacity: 0,
      depthWrite: false,
    }),
  );
  scorch.rotation.x = -Math.PI / 2;
  scorch.position.y = 0.045;
  group.add(scorch);
  group.userData.scorch = scorch;
  const breakDebris: THREE.Object3D[] = [];
  const debrisMat = stdMat(
    faction === Faction.Axiom ? 0x1a1e24 : faction === Faction.Xenovir ? 0x2a1830 : 0x6a6560,
    0.62,
    faction === Faction.Axiom ? 0.45 : 0.28,
  );
  for (let i = 0; i < 4; i++) {
    const panel = boxMesh(radius * 0.22, radius * 0.04, radius * 0.16, debrisMat, (hash01(i + 2) - 0.5) * radius * 0.9, radius * 0.04, (hash01(i + 5) - 0.5) * radius * 0.9);
    panel.rotation.set(0.4, hash01(i) * 2.0, 0.3);
    panel.visible = false;
    group.add(panel);
    breakDebris.push(panel);
  }
  group.userData.breakDebris = breakDebris;
  const breaches: THREE.Object3D[] = [];
  const holeMat = stdMat(0x141210, 0.9, 0.05);
  const glowMat = new THREE.MeshBasicMaterial({ color: 0xff7a22 });
  const breachSpots: Array<[number, number, number]> = [
    [0.42, 0.38, 0.18],
    [-0.16, 0.58, -0.2],
    [0.1, 0.3, -0.34],
  ];
  for (let i = 0; i < breachSpots.length; i++) {
    const [x, y, z] = breachSpots[i];
    const hole = boxMesh(radius * 0.16, radius * 0.12, radius * 0.04, holeMat, x * radius, y * radius, z * radius);
    const glow = boxMesh(radius * 0.1, radius * 0.07, radius * 0.02, glowMat, x * radius, y * radius, z * radius + radius * 0.02);
    hole.visible = false;
    glow.visible = false;
    group.add(hole);
    group.add(glow);
    breaches.push(hole, glow);
  }
  group.userData.breaches = breaches;

  const scorchMarks: THREE.Sprite[] = [];
  for (let i = 0; i < 4; i++) {
    const mark = makeSprite(getCrackTex(), 0x1a1410, radius * 0.42, false);
    mark.position.set((hash01(i + 1) - 0.5) * radius * 0.7, radius * (0.28 + i * 0.12), (hash01(i + 6) - 0.5) * radius * 0.6);
    group.add(mark);
    scorchMarks.push(mark);
  }
  group.userData.scorchMarks = scorchMarks;

  if (faction === Faction.Xenovir) {
    const slimeMat = new THREE.MeshBasicMaterial({
      map: getSlimeTex(),
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    for (let i = 0; i < 5; i++) {
      const drip = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.055, 8, 6), slimeMat.clone());
      drip.scale.set(0.7, 1.7, 0.7);
      drip.position.set((hash01(i + 4) - 0.5) * radius * 0.85, radius * 0.22, (hash01(i + 9) - 0.5) * radius * 0.85);
      group.add(drip);
      drips.push(drip);
    }
    const pool = new THREE.Mesh(new THREE.CircleGeometry(radius * 0.95, 22), slimeMat);
    pool.rotation.x = -Math.PI / 2;
    pool.position.y = 0.036;
    group.add(pool);
    group.userData.slimePool = pool;
  }

  return { group, flames, smokes, drips };
}
