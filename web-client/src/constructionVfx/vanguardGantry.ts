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
import {
  createProgressArcShader,
  createRectProgressStripShader,
  createUnderGrateGlowShader,
  createVanguardPrimerFrameShader,
  createVanguardWeldSeamShader,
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
  const l2 = arm.l2 + 0.135;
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
  const { root, options, state, cache, targetW, modelHeight, baseModelY, solidModel, scale: s, localGeos, localMats } = ctx;
  const { prefab } = options;
  const upperClipPlane = state.upperClipPlane;
  let upperModel = ctx.upperModel;
    const isEmbeddedGantry = options.buildingKey === 'vanguard_gantry';
    state.embeddedGantry = isEmbeddedGantry;
    const padR = Math.max(0.82, targetW * 1.04);

    const primerFrameMat = createVanguardPrimerFrameShader(upperClipPlane);
    localMats.push(primerFrameMat);
    state.upperShaderMat = primerFrameMat;

    upperModel = SkeletonUtils.clone(prefab);
    upperModel.scale.setScalar(s);
    upperModel.position.y = baseModelY;
    upperModel.rotation.y = solidModel.rotation.y;
    upperModel.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        mesh.material = primerFrameMat;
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
      color: 0x46484b,
      roughness: 0.66,
      metalness: 0.36,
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
      color: 0xb57f22,
      roughness: 0.54,
      metalness: 0.40,
    });
    const deckMat = new THREE.MeshStandardMaterial({
      map: cache.vanguardDeckTex,
      roughness: 0.64,
      metalness: 0.40,
    });
    localMats.push(gunmetalMat, rimPlateMat, darkSteelMat, yellowArmMat, deckMat);

    // Beveled octagonal armored base
    const padBaseGeo = new THREE.CylinderGeometry(padR, padR * 1.07, 0.14, 8);
    localGeos.push(padBaseGeo);
    const padBase = new THREE.Mesh(padBaseGeo, gunmetalMat);
    padBase.rotation.y = Math.PI / 8;
    padBase.position.y = -0.035;
    padBase.receiveShadow = true;
    root.add(padBase);

    const deckGeo = new THREE.CircleGeometry(padR * 0.85, 32);
    localGeos.push(deckGeo);
    const deck = new THREE.Mesh(deckGeo, deckMat);
    deck.rotation.x = -Math.PI / 2;
    deck.position.y = 0.036;
    deck.receiveShadow = true;
    root.add(deck);

    // Textured armored octagonal curb ring + 8 corner lug brackets
    const rimGeo = new THREE.RingGeometry(padR * 0.83, padR * 1.0, 8);
    localGeos.push(rimGeo);
    const rim = new THREE.Mesh(rimGeo, rimPlateMat);
    rim.rotation.x = -Math.PI / 2;
    rim.rotation.z = Math.PI / 8;
    rim.position.y = 0.042;
    root.add(rim);

    const lugGeo = new THREE.BoxGeometry(0.11, 0.045, 0.09);
    localGeos.push(lugGeo);
    for (let i = 0; i < 8; i++) {
      const a = Math.PI / 8 + (i * Math.PI) / 4;
      const lug = new THREE.Mesh(lugGeo, darkSteelMat);
      lug.position.set(Math.cos(a) * padR * 0.94, 0.045, Math.sin(a) * padR * 0.94);
      lug.rotation.y = -a;
      root.add(lug);
    }

    // Flush recessed circular amber floor progress arc (rich fiery amber-orange!)
    const progInner = padR * 0.60;
    const progOuter = padR * 0.655;
    const progGeo = new THREE.RingGeometry(progInner, progOuter, 64);
    localGeos.push(progGeo);
    const progMat = createProgressArcShader(
      new THREE.Color(0xff8414),
      new THREE.Color(0xffd878),
      new THREE.Color(0x16191e),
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
    const postGeo = new THREE.CylinderGeometry(0.030, 0.042, 0.07, 6);
    localGeos.push(postGeo);

    for (let i = 0; i < 4; i++) {
      const a = Math.PI * 0.25 + i * Math.PI * 0.5;
      const bx = Math.cos(a) * padR * 0.85;
      const bz = Math.sin(a) * padR * 0.85;
      const post = new THREE.Mesh(postGeo, darkSteelMat);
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
      pip.scale.set(0.06, 0.022, 0.026);
      pip.position.set((i - 2) * 0.095, 0.052, padR * 0.90);
      pip.visible = false;
      root.add(pip);
      state.queuePips.push(pip);
    }

    // 2 Compact Heavy-Industrial Robotic Welding Arms
    const armTurretGeo = new THREE.CylinderGeometry(0.115, 0.145, 0.13, 10);
    const l1 = Math.max(0.40, modelHeight * 0.34);
    const l2 = Math.max(0.38, modelHeight * 0.32);
    const lowerBoomGeo = new THREE.BoxGeometry(0.098, l1, 0.098);
    lowerBoomGeo.translate(0, l1 * 0.5, 0);
    const sleeveGeo = new THREE.BoxGeometry(0.106, l1 * 0.32, 0.106);
    sleeveGeo.translate(0, l1 * 0.45, 0);
    const pistonGeo = new THREE.CylinderGeometry(0.022, 0.022, l1 * 0.85, 6);
    pistonGeo.translate(0, l1 * 0.45, -0.065);
    const jointGeo = new THREE.CylinderGeometry(0.072, 0.072, 0.125, 10);
    jointGeo.rotateX(Math.PI / 2);
    const upperBoomGeo = new THREE.BoxGeometry(0.076, l2, 0.076);
    upperBoomGeo.translate(0, l2 * 0.5, 0);
    const torchGeo = new THREE.CylinderGeometry(0.018, 0.038, 0.14, 8);
    torchGeo.translate(0, l2 + 0.065, 0);
    localGeos.push(armTurretGeo, lowerBoomGeo, sleeveGeo, pistonGeo, jointGeo, upperBoomGeo, torchGeo);

    const flashMat = new THREE.SpriteMaterial({
      map: cache.starburstTex,
      color: 0xffc870,
      transparent: true,
      opacity: 0.96,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(flashMat);

    const arms: VanguardArmRig[] = [];
    for (const side of [-1, 1] as const) {
      const basePos = new THREE.Vector3(side * padR * 0.73, 0.065, 0.04);
      const turret = new THREE.Group();
      turret.position.copy(basePos);

      const baseMesh = new THREE.Mesh(armTurretGeo, darkSteelMat);
      baseMesh.position.y = 0.04;
      turret.add(baseMesh);

      const lowerPivot = new THREE.Group();
      lowerPivot.position.y = 0.09;
      const lowerMesh = new THREE.Mesh(lowerBoomGeo, yellowArmMat);
      lowerMesh.castShadow = true;
      lowerPivot.add(lowerMesh);
      lowerPivot.add(new THREE.Mesh(sleeveGeo, darkSteelMat));
      lowerPivot.add(new THREE.Mesh(pistonGeo, darkSteelMat));
      lowerPivot.add(new THREE.Mesh(jointGeo, darkSteelMat));

      const upperPivot = new THREE.Group();
      upperPivot.position.y = l1;
      const elbowJoint = new THREE.Mesh(jointGeo, darkSteelMat);
      elbowJoint.scale.setScalar(0.84);
      upperPivot.add(elbowJoint);

      const upperMesh = new THREE.Mesh(upperBoomGeo, yellowArmMat);
      upperMesh.castShadow = true;
      upperPivot.add(upperMesh);

      const torchMesh = new THREE.Mesh(torchGeo, darkSteelMat);
      upperPivot.add(torchMesh);

      const torchTip = new THREE.Object3D();
      torchTip.position.set(0, l2 + 0.135, 0);
      upperPivot.add(torchTip);

      const flashSprite = new THREE.Sprite(flashMat);
      flashSprite.scale.setScalar(0.38);
      torchTip.add(flashSprite);

      lowerPivot.add(upperPivot);
      turret.add(lowerPivot);
      root.add(turret);

      arms.push({ side, turret, lowerPivot, upperPivot, torchTip, flashSprite, basePos, l1, l2 });
    }
    state.arms = arms;

    }

    // Tight glowing orange-hot weld seam belt hugging torso during mid-assembly (p > 0.35)
    const seamGeo = new THREE.TorusGeometry(targetW * 0.135, 0.013, 8, 32);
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
    const sparkCount = 32;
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
      color: 0xffa832,
      size: 0.10,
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
    const ventGeo = new THREE.BoxGeometry(0.16, 0.04, 0.12);
    localGeos.push(ventGeo);
    for (const side of [-1, 1]) {
      const vent = new THREE.Mesh(ventGeo, ventDarkMat);
      vent.position.set(side * padR * 0.74, 0.055, 0.06);
      root.add(vent);
    }

    }

    const steamCount = 20;
    const steamSprites: THREE.Sprite[] = [];
    const steamSeeds = new Float32Array(steamCount * 3);
    for (let i = 0; i < steamCount; i++) {
      const sm = new THREE.SpriteMaterial({
        map: cache.steamTex,
        color: 0xe6eef6,
        transparent: true,
        opacity: 0.0,
        depthWrite: false,
      });
      localMats.push(sm);
      const sp = new THREE.Sprite(sm);
      sp.visible = false;
      root.add(sp);
      steamSprites.push(sp);
      steamSeeds[i * 3 + 0] = i % 2 === 0 ? -1 : 1;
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
    const padR = Math.max(0.82, rig.targetW * 1.04);
    const seamLocalY = p * rig.modelHeight;
    const seamWorldY = worldBaseY + seamLocalY;

    st.clipPlane.normal.set(0, -1, 0);
    st.clipPlane.constant = seamWorldY;
    st.upperClipPlane.normal.set(0, 1, 0);
    st.upperClipPlane.constant = -seamWorldY;

    if (st.upperShaderMat) {
      st.upperShaderMat.uniforms.uSeamY.value = seamWorldY;
      st.upperShaderMat.uniforms.uTime.value = elapsedSec;
    }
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
    const retractT = p >= 0.91 ? Math.min(1, (p - 0.91) / 0.05) : 0;

    // Hot weld seam belt visible cleanly around torso during mid-assembly (not floating between ankles at 20%)
    if (st.weldSeamRing && st.weldSeamMat) {
      const midFade = Math.min(1, Math.max(0, (p - 0.30) / 0.14)) * Math.min(1, Math.max(0, (0.93 - p) / 0.07));
      st.weldSeamRing.visible = weldingActive && midFade > 0.02;
      st.weldSeamRing.position.y = seamLocalY;
      const taper = 0.85 + 0.18 * Math.sin(p * Math.PI);
      st.weldSeamRing.scale.set(taper, 1.0, taper);
      st.weldSeamMat.uniforms.uTime.value = elapsedSec;
      st.weldSeamMat.uniforms.uIntensity.value = midFade;
    }

    if (st.arms) {
      const unitRad = rig.targetW * (0.24 + 0.08 * Math.sin(p * Math.PI));
      for (const arm of st.arms) {
        if (retractT >= 0.99) {
          arm.turret.visible = false;
          continue;
        }
        arm.turret.visible = true;
        arm.turret.position.y = arm.basePos.y - retractT * 0.35;
        const sweep = Math.sin(elapsedSec * 2.2 + (arm.side === -1 ? 0 : 1.9));
        const tx = arm.side * (unitRad + retractT * 0.42);
        const ty = Math.max(0.14, seamLocalY + sweep * 0.035 * (1 - retractT));
        const tz = 0.12 + sweep * 0.14 * (1 - retractT);
        solveVanguardArmIK(arm, tx, ty, tz);

        const flicker = 0.80 + 0.20 * Math.sin(elapsedSec * 31.0 + arm.side * 4.0);
        arm.flashSprite.visible = weldingActive;
        arm.flashSprite.scale.setScalar(0.36 * flicker);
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
          arr[i * 3 + 0] = side * unitRad + side * Math.cos(spread) * phase * 0.34 * spd;
          arr[i * 3 + 1] = seamLocalY + (0.24 * phase - 0.58 * phase * phase) * spd;
          arr[i * 3 + 2] = 0.12 + Math.sin(spread) * phase * 0.30 * spd;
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
        const ventX = st.embeddedGantry ? 0.84 : padR * 0.74;
        sp.position.set(
          side * ventX + drift * phase * 1.1 + side * phase * 0.05,
          0.08 + phase * rig.modelHeight * 0.62,
          0.06 + Math.sin(elapsedSec * 2.5 + i) * 0.03 * phase,
        );
        const sc = (0.14 + phase * 0.34) * rig.targetW * 0.86;
        sp.scale.setScalar(sc);
        const alpha = Math.sin(phase * Math.PI) * 0.68 * steamFactor;
        (sp.material as THREE.SpriteMaterial).opacity = alpha;
      }
    }

    if (weldingActive && params.spawnSpark) {
      st.sparkTimer += dt;
      if (st.sparkTimer >= 0.11) {
        st.sparkTimer = 0;
        if (st.arms && st.arms[0]) {
          st.arms[0].torchTip.getWorldPosition(_scratchTipWorld);
          params.spawnSpark(_scratchTipWorld.x, _scratchTipWorld.y, _scratchTipWorld.z, 0xffaa33, 3);
        }
      }
    }
}
