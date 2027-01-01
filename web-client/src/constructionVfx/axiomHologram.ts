import * as THREE from 'three';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import type {
  UnitConstructionRig,
  UnitConstructionUpdateParams,
} from './types';
import {
  createAxiomHexScanShader,
  createAxiomVoronoiShader,
  createProgressArcShader,
} from './shaders';
import type { BuildRigContext } from './vanguardGantry';

export function buildAxiomHologramRig(ctx: BuildRigContext): void {
  const { root, options, state, cache, targetW, modelHeight, baseModelY, solidModel, scale: s, localGeos, localMats } = ctx;
  const { prefab } = options;
  const embedded = Boolean(options.embedded);
  const upperClipPlane = state.upperClipPlane;
  let upperModel = ctx.upperModel;
    const plinthR = Math.max(0.84, targetW * 1.08);

    const voronoiMat = createAxiomVoronoiShader(upperClipPlane);
    localMats.push(voronoiMat);
    state.upperShaderMat = voronoiMat;

    upperModel = SkeletonUtils.clone(prefab);
    upperModel.scale.setScalar(s);
    upperModel.position.y = baseModelY;
    upperModel.rotation.y = solidModel.rotation.y;
    upperModel.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = false;
        mesh.receiveShadow = false;
        mesh.material = voronoiMat;
      }
    });
    root.add(upperModel);

    const obsidianMat = new THREE.MeshStandardMaterial({
      color: 0x181c22,
      roughness: 0.42,
      metalness: 0.46,
    });
    const goldMat = new THREE.MeshStandardMaterial({
      color: 0xc9a154,
      roughness: 0.28,
      metalness: 0.86,
    });
    const axiomDeckMat = new THREE.MeshStandardMaterial({
      map: cache.axiomDeckTex,
      roughness: 0.42,
      metalness: 0.46,
    });
    const cyanEmissiveMat = new THREE.MeshBasicMaterial({ color: 0x4aefff });
    localMats.push(obsidianMat, goldMat, axiomDeckMat, cyanEmissiveMat);

    if (!embedded) {
      // 3-Tier Stepped Monumental Obsidian & Gold Plinth
      const outerBaseGeo = new THREE.CylinderGeometry(plinthR * 1.06, plinthR * 1.10, 0.07, 44);
      const step1Geo = new THREE.CylinderGeometry(plinthR * 0.86, plinthR * 0.92, 0.11, 8);
      const step2Geo = new THREE.CylinderGeometry(plinthR * 0.72, plinthR * 0.78, 0.10, 8);
      const deckGeo = new THREE.CircleGeometry(plinthR * 0.71, 32);
      localGeos.push(outerBaseGeo, step1Geo, step2Geo, deckGeo);

      const outerBase = new THREE.Mesh(outerBaseGeo, obsidianMat);
      outerBase.position.y = -0.02;
      outerBase.receiveShadow = true;
      root.add(outerBase);

      const step1 = new THREE.Mesh(step1Geo, obsidianMat);
      step1.rotation.y = Math.PI / 8;
      step1.position.y = 0.055;
      step1.receiveShadow = true;
      root.add(step1);

      const step2 = new THREE.Mesh(step2Geo, obsidianMat);
      step2.rotation.y = Math.PI / 8;
      step2.position.y = 0.14;
      step2.receiveShadow = true;
      root.add(step2);

      const deck = new THREE.Mesh(deckGeo, axiomDeckMat);
      deck.rotation.x = -Math.PI / 2;
      deck.position.y = 0.193;
      deck.receiveShadow = true;
      root.add(deck);

      // 8 Brushed-Gold Stepped Buttress Ribs
      const inlayGeo = new THREE.BoxGeometry(0.068, 0.08, plinthR * 0.30);
      localGeos.push(inlayGeo);
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        const inlay = new THREE.Mesh(inlayGeo, goldMat);
        inlay.position.set(Math.sin(a) * plinthR * 0.75, 0.12, Math.cos(a) * plinthR * 0.75);
        inlay.rotation.y = a;
        root.add(inlay);
      }
    }

    // Razor-thin Recessed Outer Electric-Cyan Progress Arc
    const progInner = plinthR * 0.955;
    const progOuter = plinthR * 0.992;
    const progGeo = new THREE.RingGeometry(progInner, progOuter, 64);
    localGeos.push(progGeo);
    const progMat = createProgressArcShader(
      new THREE.Color(0x28dcff),
      new THREE.Color(0x9cf8ff),
      new THREE.Color(0x10141c),
      -Math.PI * 0.62,
      progInner,
      progOuter,
    );
    localMats.push(progMat);
    state.progressRingMat = progMat;
    const progMesh = new THREE.Mesh(progGeo, progMat);
    progMesh.rotation.x = -Math.PI / 2;
    progMesh.position.y = embedded ? 0.015 : 0.022;
    root.add(progMesh);

    if (!embedded) {
      // 4 Tall Sleek Hovering Faceted Obsidian & Gold Crystal Pylons
      const pylons: THREE.Group[] = [];
      for (let i = 0; i < 4; i++) {
        const a = Math.PI * 0.25 + i * Math.PI * 0.5;
        const pg = new THREE.Group();
        const body = new THREE.Mesh(cache.pylonGeo, obsidianMat);
        body.scale.set(0.072, 0.30, 0.072);
        pg.add(body);

        const collar = new THREE.Mesh(cache.pylonCollarGeo, goldMat);
        collar.rotation.x = Math.PI / 2;
        collar.scale.setScalar(0.095);
        pg.add(collar);

        pg.position.set(Math.cos(a) * plinthR * 0.88, 0.42, Math.sin(a) * plinthR * 0.88);
        root.add(pg);
        pylons.push(pg);
      }
      state.pylons = pylons;

      // 4 Small Floating Gold Crystal Shards above gyro ring
      const floatingShards: THREE.Mesh[] = [];
      for (let i = 0; i < 4; i++) {
        const sh = new THREE.Mesh(cache.pipDiamondGeo, goldMat);
        sh.scale.set(0.030, 0.11, 0.030);
        root.add(sh);
        floatingShards.push(sh);
      }
      state.floatingShards = floatingShards;
    }

    for (let i = 0; i < 5; i++) {
      const pip = new THREE.Mesh(cache.pipDiamondGeo, cyanEmissiveMat);
      pip.scale.set(0.032, 0.064, 0.032);
      pip.position.set((i - 2) * 0.095, embedded ? 0.04 : 0.14, plinthR * 1.04);
      pip.visible = false;
      root.add(pip);
      state.queuePips.push(pip);
    }

    // Sleek Outer/Lower Steady Brushed-Gold Gyroscopic Halo Ring (standalone only)
    const haloR = Math.max(0.60, targetW * 0.80);
    if (!embedded) {
      const outerHaloGroup = new THREE.Group();
      const outerTorusGeo = new THREE.TorusGeometry(haloR, 0.017, 8, 48);
      outerTorusGeo.rotateX(Math.PI / 2);
      const outerCyanGeo = new THREE.TorusGeometry(haloR * 0.94, 0.007, 6, 48);
      outerCyanGeo.rotateX(Math.PI / 2);
      localGeos.push(outerTorusGeo, outerCyanGeo);

      outerHaloGroup.add(new THREE.Mesh(outerTorusGeo, goldMat));
      outerHaloGroup.add(new THREE.Mesh(outerCyanGeo, cyanEmissiveMat));

      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI * 2) / 6;
        const node = new THREE.Mesh(cache.beaconGeo, cyanEmissiveMat);
        node.scale.setScalar(0.025);
        node.position.set(Math.cos(a) * haloR, 0, Math.sin(a) * haloR);
        outerHaloGroup.add(node);
      }
      outerHaloGroup.position.y = modelHeight * 0.44;
      root.add(outerHaloGroup);
      state.outerHaloGroup = outerHaloGroup;
    }

    // Inner/Upper Scan-Frame Ring + Sleek Golden-Cyan Hexagonal Scan Plane
    const scanR = haloR * 0.90;
    const innerScanGroup = new THREE.Group();
    const innerTorusGeo = new THREE.TorusGeometry(scanR, 0.015, 8, 48);
    innerTorusGeo.rotateX(Math.PI / 2);
    const scanDiscGeo = new THREE.CircleGeometry(scanR * 0.97, 40);
    scanDiscGeo.rotateX(-Math.PI / 2);
    localGeos.push(innerTorusGeo, scanDiscGeo);

    let scanRingMat: THREE.Material = goldMat;
    if (embedded) {
      scanRingMat = new THREE.MeshBasicMaterial({
        color: 0x4aefff,
        transparent: true,
        opacity: 0.65,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      localMats.push(scanRingMat);
    }
    innerScanGroup.add(new THREE.Mesh(innerTorusGeo, scanRingMat));
    const scanDiscMat = createAxiomHexScanShader();
    localMats.push(scanDiscMat);
    state.scanDiscMat = scanDiscMat;
    innerScanGroup.add(new THREE.Mesh(scanDiscGeo, scanDiscMat));

    for (let i = 0; i < 4; i++) {
      const a = (i * Math.PI) / 2;
      const node = new THREE.Mesh(cache.beaconGeo, cyanEmissiveMat);
      node.scale.setScalar(0.022);
      node.position.set(Math.cos(a) * scanR, 0, Math.sin(a) * scanR);
      innerScanGroup.add(node);
    }
    root.add(innerScanGroup);
    state.innerScanGroup = innerScanGroup;

    // Fine Shimmering Gold & Cyan Dust Motes Orbiting Halo
    const moteCount = 64;
    const motePos = new Float32Array(moteCount * 3);
    const moteCol = new Float32Array(moteCount * 3);
    const moteSeeds = new Float32Array(moteCount * 3);
    const goldCol = new THREE.Color(0xffd268);
    const cyanCol = new THREE.Color(0x42eeff);
    for (let i = 0; i < moteCount; i++) {
      moteSeeds[i * 3 + 0] = Math.random() * Math.PI * 2;
      moteSeeds[i * 3 + 1] = 0.85 + Math.random() * 0.30;
      moteSeeds[i * 3 + 2] = Math.random();
      const c = i % 4 === 0 ? cyanCol : goldCol;
      moteCol[i * 3 + 0] = c.r;
      moteCol[i * 3 + 1] = c.g;
      moteCol[i * 3 + 2] = c.b;
    }
    const moteGeo = new THREE.BufferGeometry();
    moteGeo.setAttribute('position', new THREE.BufferAttribute(motePos, 3));
    moteGeo.setAttribute('color', new THREE.BufferAttribute(moteCol, 3));
    localGeos.push(moteGeo);
    const moteMat = new THREE.PointsMaterial({
      map: cache.softGlowTex,
      size: 0.085,
      vertexColors: true,
      transparent: true,
      opacity: 0.90,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    localMats.push(moteMat);
    const motes = new THREE.Points(moteGeo, moteMat);
    motes.frustumCulled = false;
    root.add(motes);
    state.motes = motes;
    state.moteSeeds = moteSeeds;

    // Resonant Completion Aura Ring
    const swGeo = new THREE.RingGeometry(haloR * 0.93, haloR * 1.07, 48);
    swGeo.rotateX(-Math.PI / 2);
    localGeos.push(swGeo);
    const swMat = new THREE.MeshBasicMaterial({
      color: 0xffcc66,
      transparent: true,
      opacity: 0.0,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(swMat);
    const shockwaveRing = new THREE.Mesh(swGeo, swMat);
    shockwaveRing.position.y = modelHeight * 0.44;
    root.add(shockwaveRing);
    state.shockwaveRing = shockwaveRing;
    ctx.upperModel = upperModel;
}

export function updateAxiomHologramRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  const st = rig._state;
  const { progress, elapsedSec, worldBaseY } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
    const hoverOffset = 0.24 + Math.sin(elapsedSec * 2.6) * 0.03;
    rig.solidModel.position.y = rig.baseModelY + hoverOffset;
    if (rig.upperModel) rig.upperModel.position.y = rig.baseModelY + hoverOffset;

    const seamLocalY = hoverOffset + p * rig.modelHeight;
    const seamWorldY = worldBaseY + seamLocalY;

    st.clipPlane.normal.set(0, -1, 0);
    st.clipPlane.constant = seamWorldY;
    st.upperClipPlane.normal.set(0, 1, 0);
    st.upperClipPlane.constant = -seamWorldY;

    if (st.upperShaderMat) {
      const shaderMat = st.upperShaderMat as THREE.ShaderMaterial;
      if (shaderMat.uniforms?.uSeamY) {
        shaderMat.uniforms.uSeamY.value = seamWorldY;
        shaderMat.uniforms.uTime.value = elapsedSec;
      }
    }
    if (st.progressRingMat) {
      st.progressRingMat.uniforms.uProgress.value = p;
      st.progressRingMat.uniforms.uTime.value = elapsedSec;
    }

    if (st.pylons) {
      for (let i = 0; i < st.pylons.length; i++) {
        st.pylons[i].position.y = 0.42 + Math.sin(elapsedSec * 2.1 + i * 1.5) * 0.04;
        st.pylons[i].rotation.y = elapsedSec * 0.45 + i * 0.8;
      }
    }

    if (st.floatingShards) {
      const haloR = Math.max(0.60, rig.targetW * 0.80);
      for (let i = 0; i < st.floatingShards.length; i++) {
        const a = Math.PI * 0.25 + i * Math.PI * 0.5 + elapsedSec * 0.32;
        st.floatingShards[i].position.set(
          Math.cos(a) * haloR * 1.03,
          hoverOffset + rig.modelHeight * 0.48 + Math.sin(elapsedSec * 2.8 + i * 1.7) * 0.05,
          Math.sin(a) * haloR * 1.03,
        );
        st.floatingShards[i].rotation.y = -elapsedSec * 0.9 + i;
      }
    }

    if (st.outerHaloGroup) {
      st.outerHaloGroup.rotation.y = elapsedSec * 0.55;
      st.outerHaloGroup.position.y = hoverOffset + rig.modelHeight * 0.36;
      st.outerHaloGroup.scale.setScalar(1.0 + Math.sin(elapsedSec * 3.5) * 0.015);
    }

    if (st.innerScanGroup && st.scanDiscMat) {
      const scanActive = p > 0.26 && p < 0.94;
      const fadeIn = Math.min(1, Math.max(0, (p - 0.26) / 0.14));
      const fadeOut = Math.min(1, Math.max(0, (0.94 - p) / 0.08));
      const visAlpha = scanActive ? Math.min(fadeIn, fadeOut) : 0;

      st.innerScanGroup.visible = visAlpha > 0.02;
      st.innerScanGroup.position.y = seamLocalY;
      st.innerScanGroup.rotation.y = -elapsedSec * 0.85;
      const crownScale = 1.0 - Math.max(0, p - 0.78) * 0.45;
      st.innerScanGroup.scale.setScalar(crownScale);
      st.scanDiscMat.uniforms.uTime.value = elapsedSec;
      st.scanDiscMat.uniforms.uOpacity.value = visAlpha * 0.90;
    }

    if (st.motes && st.moteSeeds) {
      const posAttr = st.motes.geometry.getAttribute('position') as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const count = arr.length / 3;
      const haloR = Math.max(0.60, rig.targetW * 0.80);
      const baseH = hoverOffset + rig.modelHeight * 0.36;
      for (let i = 0; i < count; i++) {
        const ang0 = st.moteSeeds[i * 3 + 0];
        const rMul = st.moteSeeds[i * 3 + 1];
        const phase = (st.moteSeeds[i * 3 + 2] + elapsedSec * 0.38) % 1.0;
        const a = ang0 + elapsedSec * 0.75 + phase * 1.4;
        const r = haloR * (0.86 + 0.22 * rMul) * (1.0 - phase * 0.10);
        arr[i * 3 + 0] = Math.cos(a) * r;
        arr[i * 3 + 1] = baseH - 0.08 + phase * rig.modelHeight * 0.44;
        arr[i * 3 + 2] = Math.sin(a) * r;
      }
      posAttr.needsUpdate = true;
    }

    if (st.shockwaveRing) {
      const ready = p >= 0.93 ? Math.min(1, (p - 0.93) / 0.05) : 0;
      st.shockwaveRing.visible = ready > 0.01;
      st.shockwaveRing.scale.setScalar(1.0 + 0.05 * Math.sin(elapsedSec * 5.0));
      st.shockwaveRing.position.y = hoverOffset + rig.modelHeight * 0.36;
      (st.shockwaveRing.material as THREE.MeshBasicMaterial).opacity = ready * 0.16;
    }
}
