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

export interface FactionKit {
  group: THREE.Group;
  weldArms: THREE.Group[];
  nanites: THREE.Object3D[];
  sparks: THREE.Sprite[];
  workLights: THREE.PointLight[];
  extras: THREE.Object3D[];
}

function iBeam(h: number, mat: THREE.Material, scale: number): THREE.Group {
  const g = new THREE.Group();
  const flange = 0.07 * scale;
  const web = 0.018 * scale;
  g.add(boxMesh(flange, h, web * 1.4, mat, 0, h * 0.5, 0));
  g.add(boxMesh(flange, web, flange, mat, 0, web * 0.5, 0));
  g.add(boxMesh(flange, web, flange, mat, 0, h - web * 0.5, 0));
  return g;
}

function makeWeldArm(scale: number): THREE.Group {
  const arm = new THREE.Group();
  const yellow = stdMat(0xe0b024, 0.38, 0.48);
  const dark = stdMat(0x3a4048, 0.46, 0.58);
  const base = cylMesh(0.13 * scale, 0.16 * scale, 0.12 * scale, dark, 12);
  base.position.y = 0.06 * scale;
  arm.add(base);
  const shoulder = new THREE.Group();
  shoulder.position.y = 0.14 * scale;
  arm.add(shoulder);
  shoulder.add(boxMesh(0.09 * scale, 0.42 * scale, 0.09 * scale, yellow, 0, 0.21 * scale, 0));
  const elbow = new THREE.Group();
  elbow.position.y = 0.42 * scale;
  shoulder.add(elbow);
  elbow.add(boxMesh(0.07 * scale, 0.34 * scale, 0.07 * scale, yellow, 0, 0.17 * scale, 0));
  const tip = cylMesh(0.02 * scale, 0.034 * scale, 0.1 * scale, dark, 8);
  tip.position.y = 0.38 * scale;
  elbow.add(tip);
  const flash = makeSprite(getGlowTex(), 0xffd27a, 0.28 * scale, true);
  flash.position.y = 0.44 * scale;
  elbow.add(flash);
  arm.userData.shoulder = shoulder;
  arm.userData.elbow = elbow;
  arm.userData.flash = flash;
  arm.userData.stage = 'assembly';
  return arm;
}

function makeCrane(scale: number): THREE.Group {
  const crane = new THREE.Group();
  crane.userData.stage = 'assembly';
  const yellow = stdMat(0xe0b024, 0.36, 0.5);
  const dark = stdMat(0x3a4048, 0.48, 0.55);
  crane.add(boxMesh(0.1 * scale, 1.15 * scale, 0.1 * scale, yellow, 0, 0.58 * scale, 0));
  crane.add(boxMesh(0.92 * scale, 0.07 * scale, 0.07 * scale, yellow, 0.38 * scale, 1.12 * scale, 0));
  crane.add(boxMesh(0.18 * scale, 0.14 * scale, 0.16 * scale, dark, -0.02 * scale, 0.2 * scale, 0));
  const cable = cylMesh(0.01 * scale, 0.01 * scale, 0.38 * scale, dark, 6);
  cable.position.set(0.74 * scale, 0.9 * scale, 0);
  crane.add(cable);
  const hook = boxMesh(0.06 * scale, 0.05 * scale, 0.04 * scale, yellow, 0.74 * scale, 0.7 * scale, 0);
  crane.add(hook);
  return crane;
}

function makeScaffold(radius: number, height: number): THREE.Group {
  const g = new THREE.Group();
  g.userData.stage = 'assembly';
  const steel = stdMat(0x9aa1aa, 0.4, 0.62);
  const plank = stdMat(0x8a7350, 0.72, 0.1);
  const posts = 8;
  for (let i = 0; i < posts; i++) {
    const a = (i / posts) * Math.PI * 2 + 0.15;
    const x = Math.cos(a) * radius * 1.12;
    const z = Math.sin(a) * radius * 1.12;
    const post = cylMesh(0.022 * radius, 0.024 * radius, height, steel, 6);
    post.position.set(x, height * 0.5, z);
    g.add(post);
  }
  for (const hy of [height * 0.42, height * 0.78]) {
    for (let i = 0; i < posts; i++) {
      const a0 = (i / posts) * Math.PI * 2 + 0.15;
      const a1 = ((i + 1) / posts) * Math.PI * 2 + 0.15;
      const x0 = Math.cos(a0) * radius * 1.12;
      const z0 = Math.sin(a0) * radius * 1.12;
      const x1 = Math.cos(a1) * radius * 1.12;
      const z1 = Math.sin(a1) * radius * 1.12;
      const len = Math.hypot(x1 - x0, z1 - z0);
      const rail = boxMesh(len, 0.02 * radius, 0.02 * radius, steel, (x0 + x1) * 0.5, hy, (z0 + z1) * 0.5);
      rail.rotation.y = Math.atan2(z0 - z1, x1 - x0);
      g.add(rail);
      const deck = boxMesh(len * 0.92, 0.018 * radius, 0.12 * radius, plank, (x0 + x1) * 0.5, hy - 0.03 * radius, (z0 + z1) * 0.5);
      deck.rotation.y = rail.rotation.y;
      g.add(deck);
    }
  }
  return g;
}

export function buildVanguardKit(kind: number, radius: number): FactionKit {
  const group = new THREE.Group();
  group.name = 'vanguardBuildKit';
  const weldArms: THREE.Group[] = [];
  const sparks: THREE.Sprite[] = [];
  const workLights: THREE.PointLight[] = [];
  const extras: THREE.Object3D[] = [];

  const concrete = stdMat(0xb7b3aa, 0.82, 0.08);
  const steel = stdMat(0x9aa3ad, 0.34, 0.7);
  const darkSteel = stdMat(0x5a616a, 0.42, 0.64);
  const panel = stdMat(0x9a968c, 0.62, 0.22);
  const hazard = new THREE.MeshStandardMaterial({
    map: getHazardTex(),
    roughness: 0.58,
    metalness: 0.16,
  });

  const pad = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.14, radius * 1.18, radius * 0.08, 8), concrete);
  pad.position.y = radius * 0.04;
  pad.receiveShadow = true;
  pad.castShadow = true;
  group.add(pad);

  const deck = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.0, radius * 1.0, radius * 0.018, 8), panel);
  deck.position.y = radius * 0.085;
  deck.receiveShadow = true;
  group.add(deck);

  const stripe = new THREE.Mesh(new THREE.RingGeometry(radius * 0.98, radius * 1.12, 8), hazard);
  stripe.rotation.x = -Math.PI / 2;
  stripe.position.y = radius * 0.096;
  group.add(stripe);

  const ramp = boxMesh(radius * 0.48, radius * 0.03, radius * 0.58, panel, radius * 0.98, radius * 0.028, 0);
  ramp.rotation.z = -0.06;
  group.add(ramp);

  const frameH = radius * (kind === BuildingKind.DropArmory ? 0.88 : kind === BuildingKind.StriderGantry ? 1.12 : 0.74);
  const frameR = radius * 0.82;
  for (let i = 0; i < 4; i++) {
    const sx = i < 2 ? -1 : 1;
    const sz = i % 2 === 0 ? -1 : 1;
    const post = iBeam(frameH, steel, radius);
    post.position.set(sx * frameR, radius * 0.09, sz * frameR);
    group.add(post);
    const lamp = makeSprite(getGlowTex(), 0xffb24a, radius * 0.2, true);
    lamp.position.set(sx * radius * 1.04, radius * 0.18, sz * radius * 1.04);
    lamp.visible = true;
    lamp.material.opacity = 0.95;
    group.add(lamp);
    const pl = new THREE.PointLight(0xffb24a, 0.85, radius * 2.6, 2);
    pl.position.copy(lamp.position);
    group.add(pl);
    workLights.push(pl);
  }

  const beamY = radius * 0.09 + frameH;
  group.add(boxMesh(frameR * 2.08, radius * 0.04, radius * 0.04, steel, 0, beamY, frameR));
  group.add(boxMesh(frameR * 2.08, radius * 0.04, radius * 0.04, steel, 0, beamY, -frameR));
  group.add(boxMesh(radius * 0.04, radius * 0.04, frameR * 2.08, steel, frameR, beamY, 0));
  group.add(boxMesh(radius * 0.04, radius * 0.04, frameR * 2.08, steel, -frameR, beamY, 0));

  for (const sz of [-1, 1]) {
    const brace = boxMesh(radius * 0.028, frameH * 0.95, radius * 0.028, darkSteel, 0, radius * 0.09 + frameH * 0.5, sz * frameR);
    brace.rotation.z = 0.7;
    group.add(brace);
    const brace2 = brace.clone();
    brace2.rotation.z = -0.7;
    group.add(brace2);
  }
  for (const sx of [-1, 1]) {
    const brace = boxMesh(radius * 0.028, frameH * 0.95, radius * 0.028, darkSteel, sx * frameR, radius * 0.09 + frameH * 0.5, 0);
    brace.rotation.x = 0.7;
    group.add(brace);
    const brace2 = brace.clone();
    brace2.rotation.x = -0.7;
    group.add(brace2);
  }

  if (kind === BuildingKind.DropArmory) {
    const chuteH = radius * 1.22;
    const chute = new THREE.Group();
    chute.position.set(-radius * 0.58, radius * 0.09, 0);
    for (const sx of [-1, 1]) {
      for (const sz of [-1, 1]) {
        const post = iBeam(chuteH, steel, radius * 0.85);
        post.position.set(sx * radius * 0.15, 0, sz * radius * 0.15);
        chute.add(post);
      }
    }
    chute.add(boxMesh(radius * 0.38, radius * 0.04, radius * 0.38, steel, 0, chuteH, 0));
    const xbrace = boxMesh(radius * 0.026, chuteH * 0.88, radius * 0.026, darkSteel, 0, chuteH * 0.48, radius * 0.15);
    xbrace.rotation.x = 0.52;
    chute.add(xbrace);
    const xbrace2 = xbrace.clone();
    xbrace2.rotation.x = -0.52;
    chute.add(xbrace2);
    group.add(chute);
    extras.push(chute);
  }

  const scaffold = makeScaffold(radius, radius * 0.7);
  group.add(scaffold);
  extras.push(scaffold);

  const armSpots: Array<[number, number]> = [
    [radius * 0.98, radius * 0.58],
    [radius * 0.98, -radius * 0.58],
    [-radius * 0.12, radius * 1.05],
  ];
  for (const [x, z] of armSpots) {
    const arm = makeWeldArm(radius * 1.05);
    arm.position.set(x, 0, z);
    arm.lookAt(0, radius * 0.45, 0);
    group.add(arm);
    weldArms.push(arm);
    const spark = makeSprite(getGlowTex(), 0xffe08a, radius * 0.22, true);
    spark.position.set(x * 0.42, radius * 0.48, z * 0.42);
    spark.userData.stage = 'assembly';
    group.add(spark);
    sparks.push(spark);
  }

  const crane = makeCrane(radius * 1.15);
  crane.position.set(-radius * 0.08, 0, -radius * 1.18);
  group.add(crane);
  extras.push(crane);

  return { group, weldArms, nanites: [], sparks, workLights, extras };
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

  const well = new THREE.PointLight(0x4ce8ff, 1.05, radius * 3.4, 2);
  well.position.set(0, radius * 0.5, 0);
  group.add(well);
  workLights.push(well);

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

  const bio = new THREE.PointLight(0x3cf0d8, 0.95, radius * 3.0, 2);
  bio.position.set(0, radius * 0.42, 0);
  group.add(bio);
  workLights.push(bio);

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
