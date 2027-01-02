import * as THREE from 'three';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import type {
  RigInternalState,
  SharedCache,
  UnitConstructionRig,
  UnitConstructionRigOptions,
  UnitConstructionUpdateParams,
  VanguardArmRig,
} from './types';
import { poseModelAtIdleStart } from './sharedAssets';
import {
  createProgressArcShader,
  createRectProgressStripShader,
  createUnderGrateGlowShader,
  createVanguardPrimerFrameShader,
  createVanguardWeldSeamShader,
  setVanguardPrimerUniforms,
} from './shaders';

const _scratchTipWorld = new THREE.Vector3();


function solveVanguardArmIK(
  arm: VanguardArmRig,
  targetLocalX: number,
  targetLocalY: number,
  targetLocalZ: number,
): void {
  const bx = arm.basePos.x;
  const by = arm.basePos.y + 0.09;
  const bz = arm.basePos.z;

  const dx = targetLocalX - bx;
  const dy = targetLocalY - by;
  const dz = targetLocalZ - bz;

  const horiz = Math.hypot(dx, dz);
  arm.turret.rotation.y = Math.atan2(dx, dz);

  const l1 = arm.l1;
  const l2 = arm.l2 + 0.155;
  const maxReach = (l1 + l2) * 0.985;
  const minReach = Math.abs(l1 - l2) + 0.06;
  const dist = Math.max(minReach, Math.min(maxReach, Math.hypot(horiz, dy)));

  const baseAngle = Math.atan2(horiz, dy);
  const cosA = Math.max(-1, Math.min(1, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)));
  const cosB = Math.max(-1, Math.min(1, (l1 * l1 + l2 * l2 - dist * dist) / (2 * l1 * l2)));
  const a = Math.acos(cosA);
  const b = Math.acos(cosB);

  arm.lowerPivot.rotation.x = baseAngle - a;
  arm.upperPivot.rotation.x = Math.PI - b;
}

export interface BuildRigContext {
  root: THREE.Group;
  options: UnitConstructionRigOptions;
  state: RigInternalState;
  cache: SharedCache;
  targetW: number;
  modelHeight: number;
  baseModelY: number;
  solidModel: THREE.Object3D;
  upperModel?: THREE.Object3D;
  scale: number;
  localGeos: THREE.BufferGeometry[];
  localMats: THREE.Material[];
}

export function buildVanguardGantryRig(ctx: BuildRigContext): void {
  const { root, options, state, cache, targetW, modelHeight, solidModel, scale: s, localGeos, localMats } = ctx;
  const { prefab } = options;
  const upperClipPlane = state.upperClipPlane;
  let upperModel = ctx.upperModel;
    const isEmbeddedGantry = options.buildingKey === 'vanguard_gantry';
    state.embeddedGantry = isEmbeddedGantry;
    const padR = Math.max(0.88, targetW * 1.15);

    const primerFrameMat = createVanguardPrimerFrameShader(upperClipPlane);
    localMats.push(primerFrameMat);
    state.upperShaderMat = primerFrameMat;
    const primerDepthMat = new THREE.MeshDepthMaterial({
      depthPacking: THREE.RGBADepthPacking,
      clippingPlanes: [upperClipPlane],
    });
    localMats.push(primerDepthMat);

    upperModel = SkeletonUtils.clone(prefab);
    upperModel.scale.setScalar(s);
    upperModel.position.copy(solidModel.position);
    upperModel.rotation.y = solidModel.rotation.y;
    poseModelAtIdleStart(upperModel, options.animations);
    upperModel.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        mesh.material = primerFrameMat;
        mesh.customDepthMaterial = primerDepthMat;
      }
    });
    root.add(upperModel);

    if (isEmbeddedGantry) {
      const bayScale = (options.bayRadius ?? 1.68) / 1.68;
      // Integrated Strider Gantry bay: keep the real rectangular steel grate floor visible!
      // Light up the recessed sub-deck pit underneath the 3D steel grating slats.
      const underGrateGeo = new THREE.PlaneGeometry(1.86 * bayScale, 2.02 * bayScale);
      localGeos.push(underGrateGeo);
      const underGrateMat = createUnderGrateGlowShader();
      localMats.push(underGrateMat);
      state.underGrateMat = underGrateMat;
      const underGrateMesh = new THREE.Mesh(underGrateGeo, underGrateMat);
      underGrateMesh.rotation.x = -Math.PI / 2;
      underGrateMesh.position.y = -0.024 * bayScale;
      root.add(underGrateMesh);

      // Sleek rectangular bay perimeter progress strip hugging the real steel grate curb
      const rectHalfX = 0.935 * bayScale;
      const rectHalfZ = 1.025 * bayScale;
      const rectProgGeo = new THREE.PlaneGeometry(rectHalfX * 2.0 + 0.14 * bayScale, rectHalfZ * 2.0 + 0.14 * bayScale);
      localGeos.push(rectProgGeo);
      const rectProgMat = createRectProgressStripShader(rectHalfX, rectHalfZ);
      localMats.push(rectProgMat);
      state.rectProgressMat = rectProgMat;
      const rectProgMesh = new THREE.Mesh(rectProgGeo, rectProgMat);
      rectProgMesh.rotation.x = -Math.PI / 2;
      rectProgMesh.position.y = 0.009;
      root.add(rectProgMesh);

      // Subtle amber glow boosts aligned directly over the Strider Gantry's 4 real corner bollards
      const beaconGlowMat = new THREE.SpriteMaterial({
        map: cache.softGlowTex,
        color: 0xff9a28,
        transparent: true,
        opacity: 0.65,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      localMats.push(beaconGlowMat);
      const beaconSprites: THREE.Sprite[] = [];
      const cornerCoords: [number, number][] = [
        [-0.983 * bayScale, -0.864 * bayScale],
        [ 0.983 * bayScale, -0.864 * bayScale],
        [-0.983 * bayScale,  0.864 * bayScale],
        [ 0.983 * bayScale,  0.864 * bayScale],
      ];
      for (const [bx, bz] of cornerCoords) {
        const glow = new THREE.Sprite(beaconGlowMat);
        glow.position.set(bx, 0.048 * bayScale, bz);
        glow.scale.setScalar(0.26 * bayScale);
        root.add(glow);
        beaconSprites.push(glow);
      }
      state.beaconSprites = beaconSprites;

      // 5 sleek queue LED pips tucked along the front steel grate curb
      const pipMat = new THREE.MeshBasicMaterial({ color: 0xff9d2e });
      localMats.push(pipMat);
      for (let i = 0; i < 5; i++) {
        const pip = new THREE.Mesh(cache.pipBoxGeo, pipMat);
        pip.scale.set(0.065, 0.020, 0.028);
        pip.position.set((i - 2) * 0.11 * bayScale, 0.016, rectHalfZ + 0.045 * bayScale);
        pip.visible = false;
        root.add(pip);
        state.queuePips.push(pip);
      }
    } else {
    const gunmetalMat = new THREE.MeshStandardMaterial({
      color: 0x3a4048,
      roughness: 0.62,
      metalness: 0.42,
    });
    const rimPlateMat = new THREE.MeshStandardMaterial({
      map: cache.vanguardRimTex,
      roughness: 0.60,
      metalness: 0.45,
    });
    const darkSteelMat = new THREE.MeshStandardMaterial({
      color: 0x22262b,
      roughness: 0.64,
      metalness: 0.48,
    });
    const yellowArmMat = new THREE.MeshStandardMaterial({
      color: 0xd49b2a,
      roughness: 0.48,
      metalness: 0.38,
    });
    const hazardMat = new THREE.MeshStandardMaterial({
      map: cache.vanguardHazardTex,
      roughness: 0.56,
      metalness: 0.22,
    });
    const chromeMat = new THREE.MeshStandardMaterial({
      color: 0xb8bec6,
      roughness: 0.28,
      metalness: 0.78,
    });
    const cableMat = new THREE.MeshStandardMaterial({
      color: 0x1a1d22,
      roughness: 0.72,
      metalness: 0.18,
    });
    const deckMat = new THREE.MeshStandardMaterial({
      map: cache.vanguardDeckTex,
      roughness: 0.64,
      metalness: 0.40,
    });
    localMats.push(gunmetalMat, rimPlateMat, darkSteelMat, yellowArmMat, hazardMat, chromeMat, cableMat, deckMat);

    // Beveled octagonal armored base
    const padBase = new THREE.Mesh(cache.vanguardPadGeo, gunmetalMat);
    padBase.scale.set(padR, 1, padR);
    padBase.rotation.y = Math.PI / 8;
    padBase.position.y = -0.035;
    padBase.receiveShadow = true;
    padBase.castShadow = true;
    root.add(padBase);

    const deck = new THREE.Mesh(cache.vanguardDeckGeo, deckMat);
    deck.scale.setScalar(padR * 0.85);
    deck.rotation.x = -Math.PI / 2;
    deck.position.y = 0.036;
    deck.receiveShadow = true;
    root.add(deck);

    // Textured armored octagonal curb ring + 8 corner lug brackets
    const rim = new THREE.Mesh(cache.vanguardRimGeo, rimPlateMat);
    rim.scale.setScalar(padR);
    rim.rotation.x = -Math.PI / 2;
    rim.rotation.z = Math.PI / 8;
    rim.position.y = 0.042;
    root.add(rim);

    for (let i = 0; i < 4; i++) {
      const a = Math.PI * 0.25 + i * Math.PI * 0.5;
      const chevron = new THREE.Mesh(cache.vanguardLugGeo, hazardMat);
      chevron.scale.set(1.35, 0.55, 0.7);
      chevron.position.set(Math.cos(a) * padR * 0.90, 0.050, Math.sin(a) * padR * 0.90);
      chevron.rotation.y = -a;
      root.add(chevron);
    }

    for (let i = 0; i < 8; i++) {
      const a = Math.PI / 8 + (i * Math.PI) / 4;
      const lug = new THREE.Mesh(cache.vanguardLugGeo, darkSteelMat);
      lug.position.set(Math.cos(a) * padR * 0.94, 0.045, Math.sin(a) * padR * 0.94);
      lug.rotation.y = -a;
      lug.castShadow = true;
      root.add(lug);
    }

    const boltCount = 24;
    const bolts = new THREE.InstancedMesh(cache.vanguardBoltGeo, chromeMat, boltCount);
    const boltDummy = new THREE.Object3D();
    for (let i = 0; i < boltCount; i++) {
      const a = (i / boltCount) * Math.PI * 2 + Math.PI / 8;
      boltDummy.position.set(Math.cos(a) * padR * 0.90, 0.052, Math.sin(a) * padR * 0.90);
      boltDummy.rotation.set(0, -a, 0);
      boltDummy.updateMatrix();
      bolts.setMatrixAt(i, boltDummy.matrix);
    }
    bolts.instanceMatrix.needsUpdate = true;
    bolts.castShadow = true;
    root.add(bolts);

    // Flush recessed circular amber floor progress arc (rich fiery amber-orange!)
    const progInner = padR * 0.585;
    const progOuter = padR * 0.655;
    const progGeo = new THREE.RingGeometry(progInner, progOuter, 64);
    localGeos.push(progGeo);
    const progMat = createProgressArcShader(
      new THREE.Color(0xff8414),
      new THREE.Color(0xffd878),
      new THREE.Color(0x2a2118),
      -Math.PI * 0.62,
      progInner,
      progOuter,
    );
    localMats.push(progMat);
    state.progressRingMat = progMat;
    const progMesh = new THREE.Mesh(progGeo, progMat);
    progMesh.rotation.x = -Math.PI / 2;
    progMesh.position.y = 0.044;
    root.add(progMesh);

    // 4 Corner Amber Beacons
    const beaconMat = new THREE.MeshBasicMaterial({ color: 0xffb43c });
    const beaconGlowMat = new THREE.SpriteMaterial({
      map: cache.softGlowTex,
      color: 0xff8c1c,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(beaconMat, beaconGlowMat);
    const beaconSprites: THREE.Sprite[] = [];
    for (let i = 0; i < 4; i++) {
      const a = Math.PI * 0.25 + i * Math.PI * 0.5;
      const bx = Math.cos(a) * padR * 0.85;
      const bz = Math.sin(a) * padR * 0.85;
      const post = new THREE.Mesh(cache.vanguardBeaconPostGeo, darkSteelMat);
      post.position.set(bx, 0.062, bz);
      root.add(post);

      const led = new THREE.Mesh(cache.beaconGeo, beaconMat);
      led.scale.setScalar(0.024);
      led.position.set(bx, 0.10, bz);
      root.add(led);

      const glow = new THREE.Sprite(beaconGlowMat);
      glow.position.set(bx, 0.103, bz);
      glow.scale.setScalar(0.20);
      root.add(glow);
      beaconSprites.push(glow);
    }
    state.beaconSprites = beaconSprites;

    // 5 Queue LED Pips
    const pipMat = new THREE.MeshBasicMaterial({ color: 0xff9d2e });
    localMats.push(pipMat);
    for (let i = 0; i < 5; i++) {
      const pip = new THREE.Mesh(cache.pipBoxGeo, pipMat);
      pip.scale.set(0.07, 0.028, 0.03);
      pip.position.set((i - 2) * 0.10, 0.058, padR * 0.88);
      pip.visible = false;
      root.add(pip);
      state.queuePips.push(pip);
    }

    // 2 Compact Heavy-Industrial Robotic Welding Arms
    const l1 = Math.max(0.40, modelHeight * 0.34);
    const l2 = Math.max(0.38, modelHeight * 0.32);

    const flashMat = new THREE.SpriteMaterial({
      map: cache.starburstTex,
      color: 0xffd27a,
      transparent: true,
      opacity: 0.98,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(flashMat);

    const arms: VanguardArmRig[] = [];
    for (const side of [-1, 1] as const) {
      const basePos = new THREE.Vector3(side * padR * 0.73, 0.065, 0.04);
      const turret = new THREE.Group();
      turret.position.copy(basePos);

      const baseMesh = new THREE.Mesh(cache.vanguardArmTurretGeo, darkSteelMat);
      baseMesh.position.y = 0.04;
      baseMesh.castShadow = true;
      turret.add(baseMesh);
      const baseBand = new THREE.Mesh(cache.vanguardHazardBandGeo, hazardMat);
      baseBand.position.y = 0.09;
      baseBand.scale.set(1.15, 0.7, 1.15);
      turret.add(baseBand);

      const lowerPivot = new THREE.Group();
      lowerPivot.position.y = 0.09;
      const lowerMesh = new THREE.Mesh(cache.vanguardBoomGeo, yellowArmMat);
      lowerMesh.scale.set(1, l1, 1);
      lowerMesh.castShadow = true;
      lowerPivot.add(lowerMesh);
      const lowerBand = new THREE.Mesh(cache.vanguardHazardBandGeo, hazardMat);
      lowerBand.position.y = l1 * 0.28;
      lowerPivot.add(lowerBand);
      const piston = new THREE.Mesh(cache.vanguardPistonGeo, darkSteelMat);
      piston.scale.set(1.15, l1 * 0.70, 1.15);
      piston.position.set(side * 0.118, l1 * 0.10, 0.0);
      lowerPivot.add(piston);
      const rod = new THREE.Mesh(cache.vanguardPistonRodGeo, chromeMat);
      rod.scale.set(1.1, l1 * 0.46, 1.1);
      rod.position.set(side * 0.118, l1 * 0.46, 0.0);
      lowerPivot.add(rod);
      const frontPiston = new THREE.Mesh(cache.vanguardPistonGeo, chromeMat);
      frontPiston.scale.set(0.85, l1 * 0.58, 0.85);
      frontPiston.position.set(0.0, l1 * 0.16, 0.078);
      lowerPivot.add(frontPiston);
      for (const cableZ of [-0.022, 0.0, 0.022]) {
        const cable = new THREE.Mesh(cache.vanguardCableGeo, cableMat);
        cable.scale.set(1.15, l1 * 0.90, 1.15);
        cable.position.set(-side * 0.108, l1 * 0.05, cableZ);
        lowerPivot.add(cable);
      }
      lowerPivot.add(new THREE.Mesh(cache.vanguardArmJointGeo, darkSteelMat));

      const upperPivot = new THREE.Group();
      upperPivot.position.y = l1;
      const elbowJoint = new THREE.Mesh(cache.vanguardArmJointGeo, darkSteelMat);
      elbowJoint.scale.setScalar(0.92);
      upperPivot.add(elbowJoint);
      const elbowBand = new THREE.Mesh(cache.vanguardHazardBandGeo, hazardMat);
      elbowBand.scale.set(0.82, 0.7, 0.82);
      upperPivot.add(elbowBand);

      const upperMesh = new THREE.Mesh(cache.vanguardUpperBoomGeo, yellowArmMat);
      upperMesh.scale.set(1, l2, 1);
      upperMesh.castShadow = true;
      upperPivot.add(upperMesh);
      const upperBand = new THREE.Mesh(cache.vanguardHazardBandGeo, hazardMat);
      upperBand.scale.set(0.78, 0.85, 0.78);
      upperBand.position.y = l2 * 0.42;
      upperPivot.add(upperBand);
      const upperPiston = new THREE.Mesh(cache.vanguardPistonGeo, darkSteelMat);
      upperPiston.scale.set(0.95, l2 * 0.52, 0.95);
      upperPiston.position.set(side * 0.096, l2 * 0.16, 0.0);
      upperPivot.add(upperPiston);
      const upperRod = new THREE.Mesh(cache.vanguardPistonRodGeo, chromeMat);
      upperRod.scale.set(0.95, l2 * 0.34, 0.95);
      upperRod.position.set(side * 0.096, l2 * 0.48, 0.0);
      upperPivot.add(upperRod);
      for (const cableZ of [-0.018, 0.0, 0.018]) {
        const cable = new THREE.Mesh(cache.vanguardCableGeo, cableMat);
        cable.scale.set(1.0, l2 * 0.78, 1.0);
        cable.position.set(-side * 0.090, l2 * 0.10, cableZ);
        upperPivot.add(cable);
      }

      const torchBody = new THREE.Mesh(cache.vanguardTorchBodyGeo, darkSteelMat);
      torchBody.position.y = l2 + 0.046;
      upperPivot.add(torchBody);
      const torchNozzle = new THREE.Mesh(cache.vanguardTorchNozzleGeo, chromeMat);
      torchNozzle.position.y = l2 + 0.088;
      upperPivot.add(torchNozzle);

      const torchTip = new THREE.Object3D();
      torchTip.position.set(0, l2 + 0.155, 0);
      upperPivot.add(torchTip);

      const flashSprite = new THREE.Sprite(flashMat);
      flashSprite.scale.setScalar(0.52);
      torchTip.add(flashSprite);

      lowerPivot.add(upperPivot);
      turret.add(lowerPivot);
      root.add(turret);

      arms.push({ side, turret, lowerPivot, upperPivot, torchTip, flashSprite, basePos, l1, l2 });
    }
    state.arms = arms;

    }

    // Tight glowing orange-hot weld seam belt hugging torso during mid-assembly (p > 0.35)
    const seamGeo = new THREE.TorusGeometry(targetW * 0.145, 0.0065, 8, 48);
    seamGeo.rotateX(Math.PI / 2);
    localGeos.push(seamGeo);
    const seamMat = createVanguardWeldSeamShader();
    localMats.push(seamMat);
    state.weldSeamMat = seamMat;
    const weldSeamRing = new THREE.Mesh(seamGeo, seamMat);
    weldSeamRing.position.y = 0.2;
    root.add(weldSeamRing);
    state.weldSeamRing = weldSeamRing;

    // Directional amber sparks
    const sparkCount = 144;
    const sparkPos = new Float32Array(sparkCount * 3);
    const sparkSeeds = new Float32Array(sparkCount * 4);
    for (let i = 0; i < sparkCount; i++) {
      sparkSeeds[i * 4 + 0] = Math.random();
      sparkSeeds[i * 4 + 1] = i % 2 === 0 ? -1 : 1;
      sparkSeeds[i * 4 + 2] = (Math.random() - 0.5) * Math.PI * 1.4;
      sparkSeeds[i * 4 + 3] = 0.4 + Math.random() * 0.9;
    }
    const sparkGeo = new THREE.BufferGeometry();
    sparkGeo.setAttribute('position', new THREE.BufferAttribute(sparkPos, 3));
    localGeos.push(sparkGeo);
    const sparkMat = new THREE.PointsMaterial({
      map: cache.softGlowTex,
      color: 0xffb43a,
      size: 0.20,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    localMats.push(sparkMat);
    const sparkPoints = new THREE.Points(sparkGeo, sparkMat);
    sparkPoints.frustumCulled = false;
    root.add(sparkPoints);
    state.sparkPoints = sparkPoints;
    state.sparkSeeds = sparkSeeds;

    // Hydraulic Floor Exhaust Grates + Wispy White Steam Plumes (p >= 0.94)
    if (!isEmbeddedGantry) {
      const ventDarkMat = new THREE.MeshStandardMaterial({ color: 0x22262b, roughness: 0.64, metalness: 0.48 });
      localMats.push(ventDarkMat);
    for (let i = 0; i < 4; i++) {
      const a = Math.PI * 0.25 + i * Math.PI * 0.5;
      const vent = new THREE.Mesh(cache.vanguardVentGeo, ventDarkMat);
      vent.position.set(Math.cos(a) * padR * 0.62, 0.055, Math.sin(a) * padR * 0.62);
      vent.rotation.y = -a;
      root.add(vent);
      for (let s = -1; s <= 1; s++) {
        const slat = new THREE.Mesh(cache.vanguardVentSlatGeo, ventDarkMat);
        slat.position.set(Math.cos(a) * padR * 0.62, 0.072, Math.sin(a) * padR * 0.62);
        slat.rotation.y = -a;
        slat.translateZ(s * 0.028);
        root.add(slat);
      }
    }

    }

    const steamCount = 32;
    const steamSprites: THREE.Sprite[] = [];
    const steamSeeds = new Float32Array(steamCount * 3);
    for (let i = 0; i < steamCount; i++) {
      const sm = new THREE.SpriteMaterial({
        map: cache.steamTex,
        color: 0xf4f1ea,
        transparent: true,
        opacity: 0.0,
        depthWrite: false,
      });
      localMats.push(sm);
      const sp = new THREE.Sprite(sm);
      sp.visible = false;
      root.add(sp);
      steamSprites.push(sp);
      steamSeeds[i * 3 + 0] = i % 4;
      steamSeeds[i * 3 + 1] = i / steamCount;
      steamSeeds[i * 3 + 2] = (Math.random() - 0.5) * 0.07;
    }
    state.steamSprites = steamSprites;
    state.steamSeeds = steamSeeds;
    ctx.upperModel = upperModel;
}

export function updateVanguardGantryRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  const st = rig._state;
  const { progress, elapsedSec, dt, worldBaseY } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
    const padR = Math.max(0.88, rig.targetW * 1.15);
    const seamLocalY = p * (rig.modelHeight + 0.08);
    const seamWorldY = worldBaseY + seamLocalY;

    st.clipPlane.normal.set(0, -1, 0);
    st.clipPlane.constant = seamWorldY;
    st.upperClipPlane.normal.set(0, 1, 0);
    st.upperClipPlane.constant = -seamWorldY;

    setVanguardPrimerUniforms(st.upperShaderMat, seamWorldY, elapsedSec);
    if (st.progressRingMat) {
      st.progressRingMat.uniforms.uProgress.value = p;
      st.progressRingMat.uniforms.uTime.value = elapsedSec;
    }
    if (st.rectProgressMat) {
      st.rectProgressMat.uniforms.uProgress.value = p;
      st.rectProgressMat.uniforms.uTime.value = elapsedSec;
    }
    if (st.underGrateMat) {
      const fadeIn = Math.min(1, p / 0.08);
      const fadeOut = p > 0.94 ? Math.max(0, (1.0 - p) / 0.06) : 1.0;
      st.underGrateMat.uniforms.uTime.value = elapsedSec;
      st.underGrateMat.uniforms.uIntensity.value = fadeIn * (0.65 + 0.35 * fadeOut);
    }

    const weldingActive = p > 0.04 && p < 0.94;
    const retractT = p >= 0.94 ? Math.min(1, (p - 0.94) / 0.035) : 0;

    if (st.weldSeamRing && st.weldSeamMat) {
      const seamFade = Math.min(1, Math.max(0, (p - 0.04) / 0.06)) * Math.min(1, Math.max(0, (0.94 - p) / 0.06));
      st.weldSeamRing.visible = weldingActive && seamFade > 0.02;
      st.weldSeamRing.position.y = Math.max(0.04, seamLocalY);
      const taper = 0.78 + 0.28 * Math.sin(Math.max(0.08, p) * Math.PI);
      st.weldSeamRing.scale.set(taper, 1.0, taper);
      st.weldSeamMat.uniforms.uTime.value = elapsedSec;
      st.weldSeamMat.uniforms.uIntensity.value = seamFade;
    }

    if (st.arms) {
      const unitRad = rig.targetW * (0.20 + 0.06 * Math.sin(p * Math.PI));
      for (const arm of st.arms) {
        if (retractT >= 0.99) {
          arm.turret.visible = false;
          continue;
        }
        arm.turret.visible = true;
        arm.turret.position.y = arm.basePos.y - retractT * 0.35;
        const sweep = Math.sin(elapsedSec * 2.2 + (arm.side === -1 ? 0 : 1.9));
        const tx = arm.side * (unitRad + retractT * 0.42);
        const ty = Math.max(0.16, seamLocalY + sweep * 0.03 * (1 - retractT));
        const tz = 0.06 + sweep * 0.10 * (1 - retractT);
        solveVanguardArmIK(arm, tx, ty, tz);

        const flicker = 0.80 + 0.20 * Math.sin(elapsedSec * 31.0 + arm.side * 4.0);
        arm.flashSprite.visible = weldingActive;
        arm.flashSprite.scale.setScalar(0.68 * flicker);
      }
    }

    if (st.sparkPoints && st.sparkSeeds) {
      st.sparkPoints.visible = weldingActive;
      if (weldingActive) {
        const posAttr = st.sparkPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
        const arr = posAttr.array as Float32Array;
        const count = arr.length / 3;
        const unitRad = rig.targetW * (0.25 + 0.08 * Math.sin(p * Math.PI));
        for (let i = 0; i < count; i++) {
          const phase = (st.sparkSeeds[i * 4 + 0] + elapsedSec * (1.8 + st.sparkSeeds[i * 4 + 3])) % 1.0;
          const side = st.sparkSeeds[i * 4 + 1];
          const spread = st.sparkSeeds[i * 4 + 2];
          const spd = st.sparkSeeds[i * 4 + 3];
          arr[i * 3 + 0] = side * unitRad + side * Math.cos(spread) * phase * 0.62 * spd;
          arr[i * 3 + 1] = seamLocalY + (0.38 * phase - 0.78 * phase * phase) * spd;
          arr[i * 3 + 2] = 0.10 + Math.sin(spread) * phase * 0.54 * spd;
        }
        posAttr.needsUpdate = true;
      }
    }

    if (st.beaconSprites) {
      const bPulse = 0.88 + 0.12 * Math.sin(elapsedSec * 4.5);
      for (const sp of st.beaconSprites) sp.scale.setScalar(0.20 * bPulse);
    }

    if (st.steamSprites && st.steamSeeds) {
      const steamFactor = p >= 0.93 ? Math.min(1, (p - 0.93) / 0.04) : 0;
      for (let i = 0; i < st.steamSprites.length; i++) {
        const sp = st.steamSprites[i];
        if (steamFactor <= 0.01) {
          sp.visible = false;
          continue;
        }
        sp.visible = true;
        const side = st.steamSeeds[i * 3 + 0];
        const phase = (st.steamSeeds[i * 3 + 1] + elapsedSec * 0.58) % 1.0;
        const drift = st.steamSeeds[i * 3 + 2];
        const ventR = st.embeddedGantry ? 0.78 : padR * 0.62;
        const ventAng = Math.PI * 0.25 + side * Math.PI * 0.5;
        const ventX = Math.cos(ventAng) * ventR;
        const ventZ = Math.sin(ventAng) * ventR;
        sp.position.set(
          ventX + drift * phase * 0.55,
          0.08 + phase * rig.modelHeight * 0.72,
          ventZ + Math.sin(elapsedSec * 2.5 + i) * 0.04 * phase,
        );
        const sc = (0.12 + phase * 0.28) * rig.targetW * 0.78;
        sp.scale.setScalar(sc);
        const alpha = Math.sin(phase * Math.PI) * 0.78 * steamFactor;
        (sp.material as THREE.SpriteMaterial).opacity = alpha;
      }
    }

    if (weldingActive && params.spawnSpark) {
      st.sparkTimer += dt;
      if (st.sparkTimer >= 0.05) {
        st.sparkTimer = 0;
        if (st.arms) {
          for (const arm of st.arms) {
            arm.torchTip.getWorldPosition(_scratchTipWorld);
            params.spawnSpark(_scratchTipWorld.x, _scratchTipWorld.y, _scratchTipWorld.z, 0xffaa33, 18);
          }
        }
      }
    }
}
