import * as THREE from 'three';
import type {
  UnitConstructionRig,
  UnitConstructionUpdateParams,
} from './types';
import {
  createXenovirChrysalisShader,
  createXenovirPetalShader,
} from './shaders';
import type { BuildRigContext } from './vanguardGantry';

const _scratchColor = new THREE.Color();
const _dormantColor = new THREE.Color(0x1f122a);
const _sporeCyan = new THREE.Color(0x4cf2ff);
const _sporeMagenta = new THREE.Color(0xe84aff);

function smooth01(t: number): number {
  const x = THREE.MathUtils.clamp(t, 0, 1);
  return x * x * (3 - 2 * x);
}

function buildPitTendrilGeometry(length: number): THREE.BufferGeometry {
  const geo = new THREE.CylinderGeometry(0.010, 0.026, length, 5, 1, false);
  geo.rotateZ(Math.PI / 2);
  geo.translate(length * 0.5, 0, 0);
  return geo;
}

function buildXenovirPitRig(ctx: BuildRigContext): void {
  const { root, options, state, cache, localGeos, localMats } = ctx;
  const bayR = Math.max(1.2, options.bayRadius ?? 1.68);
  const rimR = bayR * 0.50;
  state.pitMode = true;
  state.pitBayRadius = bayR;

  const chitinMat = new THREE.MeshStandardMaterial({
    map: cache.xenovirChitinTex,
    color: 0x2a1838,
    emissive: new THREE.Color(0x3a0c4c),
    emissiveIntensity: 0.22,
    roughness: 0.52,
    metalness: 0.04,
    transparent: true,
    opacity: 0,
  });
  localMats.push(chitinMat);
  state.cradleVeinsMat = chitinMat;
  state.pitSpikeMats = [chitinMat];

  const spikePivots: THREE.Group[] = [];
  const spikeCount = 10;
  for (let i = 0; i < spikeCount; i++) {
    const a = (i * Math.PI * 2) / spikeCount + 0.18;
    const pivot = new THREE.Group();
    pivot.position.set(Math.cos(a) * rimR, 0.10, Math.sin(a) * rimR);
    pivot.rotation.y = -a;
    const rib = new THREE.Mesh(cache.chitinRibGeo, chitinMat);
    const frontFactor = Math.sin(a);
    const hScale = bayR * (frontFactor > 0.25 ? 0.34 : frontFactor < -0.25 ? 0.52 : 0.44);
    const rScale = bayR * 0.42;
    rib.scale.set(rScale, hScale, rScale);
    rib.castShadow = true;
    rib.receiveShadow = true;
    pivot.add(rib);
    pivot.scale.setScalar(0.001);
    root.add(pivot);
    spikePivots.push(pivot);
  }
  state.pitSpikePivots = spikePivots;

  const tendrilGroup = new THREE.Group();
  const tendrilMats: THREE.MeshStandardMaterial[] = [];
  const tendrilMeshes: THREE.Mesh[] = [];
  const tendrilOrbs: THREE.Mesh[] = [];
  const tendrilOrbMats: THREE.MeshStandardMaterial[] = [];
  const tendrilCount = 12;
  const tendrilStartR = bayR * 0.62;
  for (let i = 0; i < tendrilCount; i++) {
    const a = (i * Math.PI * 2) / tendrilCount + 0.11;
    const len = bayR * (0.34 + (i % 3) * 0.05);
    const tendrilGeo = buildPitTendrilGeometry(len);
    localGeos.push(tendrilGeo);
    const tendrilMat = new THREE.MeshStandardMaterial({
      color: 0x1a1024,
      emissive: i % 2 === 0 ? 0x1a6a78 : 0x5a1848,
      emissiveIntensity: 0.18,
      roughness: 0.48,
      metalness: 0.06,
      transparent: true,
      opacity: 0,
    });
    localMats.push(tendrilMat);
    tendrilMats.push(tendrilMat);
    const tendril = new THREE.Mesh(tendrilGeo, tendrilMat);
    tendril.position.set(Math.cos(a) * tendrilStartR, 0.035, Math.sin(a) * tendrilStartR);
    tendril.rotation.y = -a;
    tendril.rotation.z = ((i % 2) * 2 - 1) * 0.04;
    tendril.scale.x = 0.001;
    tendril.castShadow = true;
    tendril.userData.fullLen = len;
    tendril.userData.angle = a;
    tendril.userData.startR = tendrilStartR;
    tendrilGroup.add(tendril);
    tendrilMeshes.push(tendril);

    const orbMat = new THREE.MeshStandardMaterial({
      color: i % 2 === 0 ? 0x7af6ff : 0x2a1830,
      emissive: i % 2 === 0 ? 0x4cf2ff : 0x6a2048,
      emissiveIntensity: i % 2 === 0 ? 0.85 : 0.22,
      roughness: 0.28,
      metalness: 0.08,
      transparent: true,
      opacity: 0,
    });
    localMats.push(orbMat);
    tendrilOrbMats.push(orbMat);
    const orb = new THREE.Mesh(cache.sporeGeo, orbMat);
    orb.scale.setScalar(bayR * 0.028);
    orb.position.set(
      Math.cos(a) * tendrilStartR,
      0.048,
      Math.sin(a) * tendrilStartR,
    );
    orb.userData.angle = a;
    orb.userData.startR = tendrilStartR;
    orb.userData.fullLen = len;
    tendrilGroup.add(orb);
    tendrilOrbs.push(orb);
  }
  root.add(tendrilGroup);
  state.pitTendrilGroup = tendrilGroup;
  state.pitTendrilMeshes = tendrilMeshes;
  state.pitTendrilMats = tendrilMats;
  state.pitTendrilOrbs = tendrilOrbs;
  state.pitTendrilOrbMats = tendrilOrbMats;

  const cocoonMat = createXenovirChrysalisShader();
  localMats.push(cocoonMat);
  state.cocoonMat = cocoonMat;
  const bubbleGeo = new THREE.SphereGeometry(1, 28, 20);
  localGeos.push(bubbleGeo);
  const cocoonMesh = new THREE.Mesh(bubbleGeo, cocoonMat);
  cocoonMesh.renderOrder = 4;
  cocoonMesh.scale.setScalar(0.001);
  root.add(cocoonMesh);
  state.cocoonMesh = cocoonMesh;

  const glowMat = new THREE.SpriteMaterial({
    map: cache.softGlowTex,
    color: 0x7af4ff,
    transparent: true,
    opacity: 0,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  localMats.push(glowMat);
  const bubbleGlow = new THREE.Sprite(glowMat);
  bubbleGlow.scale.setScalar(0.001);
  root.add(bubbleGlow);
  state.pitBubbleGlow = bubbleGlow;

  const petalGroup = new THREE.Group();
  const petalMat = createXenovirPetalShader();
  localMats.push(petalMat);
  state.petalMat = petalMat;
  const petalMeshes: THREE.Mesh[] = [];
  const petalAngles = [
    Math.PI * 0.52,
    Math.PI * 0.68,
    Math.PI * 0.84,
    Math.PI * 1.00,
    Math.PI * 1.16,
    Math.PI * 1.32,
    Math.PI * 1.48,
  ];
  for (let i = 0; i < petalAngles.length; i++) {
    const pm = new THREE.Mesh(cache.petalGeo, petalMat);
    pm.rotation.y = petalAngles[i];
    pm.position.y = 0.16;
    const hVar = 0.85 + (i % 2 === 0 ? 0.22 : 0.0);
    pm.scale.set(0.95, hVar, 0.95);
    pm.renderOrder = 2;
    petalGroup.add(pm);
    petalMeshes.push(pm);
  }
  petalGroup.visible = false;
  root.add(petalGroup);
  state.petalGroup = petalGroup;
  state.petalMeshes = petalMeshes;

  const mistSprites: THREE.Sprite[] = [];
  for (let i = 0; i < 6; i++) {
    const mm = new THREE.SpriteMaterial({
      map: cache.softGlowTex,
      color: i % 2 === 0 ? 0x4aeaff : 0xc850ff,
      transparent: true,
      opacity: 0.0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(mm);
    const ms = new THREE.Sprite(mm);
    ms.visible = false;
    root.add(ms);
    mistSprites.push(ms);
  }
  state.mistSprites = mistSprites;

  const jellyCount = 46;
  const jellyPos = new Float32Array(jellyCount * 3);
  const jellyCol = new Float32Array(jellyCount * 3);
  const jellySeeds = new Float32Array(jellyCount * 4);
  const cCyan = new THREE.Color(0x62f4ff);
  const cMag = new THREE.Color(0xdc72ff);
  for (let i = 0; i < jellyCount; i++) {
    jellySeeds[i * 4 + 0] = (i * Math.PI * 2) / jellyCount + Math.random() * 0.35;
    jellySeeds[i * 4 + 1] = 0.35 + Math.random() * 0.95;
    jellySeeds[i * 4 + 2] = Math.random();
    jellySeeds[i * 4 + 3] = 0.45 + Math.random() * 0.65;
    const c = i % 3 === 0 ? cMag : cCyan;
    jellyCol[i * 3 + 0] = c.r;
    jellyCol[i * 3 + 1] = c.g;
    jellyCol[i * 3 + 2] = c.b;
  }
  const jellyGeo = new THREE.BufferGeometry();
  jellyGeo.setAttribute('position', new THREE.BufferAttribute(jellyPos, 3));
  jellyGeo.setAttribute('color', new THREE.BufferAttribute(jellyCol, 3));
  localGeos.push(jellyGeo);
  const jellyMat = new THREE.PointsMaterial({
    map: cache.softGlowTex,
    size: 0.21,
    vertexColors: true,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    sizeAttenuation: true,
  });
  localMats.push(jellyMat);
  const jellyPoints = new THREE.Points(jellyGeo, jellyMat);
  jellyPoints.frustumCulled = false;
  root.add(jellyPoints);
  state.jellyPoints = jellyPoints;
  state.jellySeeds = jellySeeds;
}

function updateXenovirPitRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  const st = rig._state;
  const { progress, elapsedSec } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
  const appear = smooth01(params.appearT ?? 1);
  const bayR = Math.max(1.2, st.pitBayRadius ?? 1.68);
  const rimR = bayR * 0.50;
  const hatchingT = p >= 0.90 ? Math.min(1, (p - 0.90) / 0.08) : 0;
  const swell = p < 0.22
    ? 0.34 + (p / 0.22) * 0.16
    : 0.50 + Math.min(1, (p - 0.22) / 0.58) * 0.50;
  const bubbleR = bayR * 0.40 * swell * (0.18 + 0.82 * appear);
  const splayT = smooth01(p);

  if (st.cradleVeinsMat) {
    st.cradleVeinsMat.emissiveIntensity = (0.16 + p * 0.70) * appear;
    st.cradleVeinsMat.opacity = appear;
  }

  if (st.pitSpikePivots) {
    for (let i = 0; i < st.pitSpikePivots.length; i++) {
      const pivot = st.pitSpikePivots[i];
      const a = (i * Math.PI * 2) / st.pitSpikePivots.length + 0.18;
      const emerge = appear;
      const pulse = 1 + Math.sin(elapsedSec * 2.4 + i * 0.7) * 0.018 * appear;
      pivot.visible = emerge > 0.02;
      pivot.scale.setScalar(Math.max(0.001, emerge * pulse));
      pivot.position.set(
        Math.cos(a) * rimR,
        0.02 + emerge * 0.10,
        Math.sin(a) * rimR,
      );
      // Cup inward around the nascent bubble, then splay outward as it expands.
      const inward = 0.62;
      const outward = -0.34;
      pivot.rotation.z = THREE.MathUtils.lerp(inward, outward, splayT) * emerge;
      pivot.rotation.x = Math.sin(elapsedSec * 1.6 + i) * 0.035 * appear;
    }
  }

  if (st.pitTendrilGroup && st.pitTendrilMeshes && st.pitTendrilMats && st.pitTendrilOrbs && st.pitTendrilOrbMats) {
    const tendrilT = appear * (0.28 + 0.72 * splayT);
    st.pitTendrilGroup.visible = tendrilT > 0.02;
    for (let i = 0; i < st.pitTendrilMats.length; i++) {
      st.pitTendrilMats[i].opacity = tendrilT * 0.92;
      st.pitTendrilMats[i].emissiveIntensity = 0.12 + tendrilT * 0.28;
      st.pitTendrilMeshes[i].scale.x = Math.max(0.001, tendrilT);
    }
    for (let i = 0; i < st.pitTendrilOrbs.length; i++) {
      const pulse = 0.88 + 0.12 * Math.sin(elapsedSec * 3.6 + i * 0.55);
      const orb = st.pitTendrilOrbs[i];
      const a = orb.userData.angle as number;
      const startR = orb.userData.startR as number;
      const fullLen = orb.userData.fullLen as number;
      const reach = startR + fullLen * tendrilT;
      orb.position.set(Math.cos(a) * reach, 0.048, Math.sin(a) * reach);
      st.pitTendrilOrbMats[i].opacity = tendrilT * 0.95;
      orb.scale.setScalar(bayR * 0.028 * pulse * (0.55 + 0.45 * tendrilT));
    }
  }

  const fullS = (rig.solidModel.userData._fullScale as number) || rig.solidModel.scale.x;
  const unitScaleRatio = p < 0.30
    ? 0.24 + (p / 0.30) * 0.20
    : 0.68 + ((p - 0.30) / 0.70) * 0.32;
  const fit = Math.min(1, (bubbleR * 1.55) / Math.max(0.25, rig.targetW));
  rig.solidModel.scale.setScalar(fullS * unitScaleRatio * fit);
  rig.solidModel.position.y = rig.baseModelY * unitScaleRatio * fit + 0.10 + bubbleR * 0.55;
  rig.solidModel.visible = appear > 0.18 && p > 0.22 && hatchingT < 0.98;

  if (st.cocoonMesh && st.cocoonMat) {
    const intactAlpha = (1.0 - hatchingT) * appear;
    st.cocoonMesh.visible = intactAlpha > 0.02;
    st.cocoonMesh.scale.setScalar(Math.max(0.001, bubbleR));
    st.cocoonMesh.position.y = 0.08 + bubbleR * 0.92 * appear;
    st.cocoonMat.uniforms.uTime.value = elapsedSec;
    st.cocoonMat.uniforms.uProgress.value = p;
    st.cocoonMat.uniforms.uOpacity.value = intactAlpha * 0.90;
  }

  if (st.pitBubbleGlow) {
    const glowMat = st.pitBubbleGlow.material as THREE.SpriteMaterial;
    st.pitBubbleGlow.visible = appear > 0.02 && hatchingT < 0.98;
    st.pitBubbleGlow.position.y = 0.08 + bubbleR * 0.92 * appear;
    st.pitBubbleGlow.scale.setScalar(Math.max(0.001, bubbleR * 2.15));
    glowMat.opacity = appear * (0.22 + p * 0.18) * (1 - hatchingT);
  }

  if (st.petalGroup && st.petalMat && st.petalMeshes) {
    st.petalGroup.visible = hatchingT > 0.02 && appear > 0.05;
    if (st.petalGroup.visible) {
      const petalScale = Math.max(0.55, bayR * 0.42) * (0.72 + hatchingT * 0.24);
      st.petalGroup.scale.set(bayR * 0.46, petalScale, bayR * 0.46);
      st.petalMat.uniforms.uTime.value = elapsedSec;
      st.petalMat.uniforms.uOpacity.value = Math.min(1, hatchingT * 1.15) * 0.88 * appear;
      for (let i = 0; i < st.petalMeshes.length; i++) {
        st.petalMeshes[i].rotation.x = 0.10 + hatchingT * 0.16 + Math.sin(elapsedSec * 2.4 + i) * 0.03;
      }
    }
  }

  if (st.mistSprites) {
    for (let i = 0; i < st.mistSprites.length; i++) {
      const ms = st.mistSprites[i];
      ms.visible = hatchingT > 0.05 && appear > 0.05;
      if (ms.visible) {
        const a = Math.PI * 0.55 + (i / (st.mistSprites.length - 1)) * Math.PI * 0.9;
        const r = bayR * 0.28;
        ms.position.set(
          Math.cos(a) * r,
          0.28 + (i % 3) * 0.18,
          Math.sin(a) * r - 0.12,
        );
        ms.scale.setScalar(bayR * 0.42);
        (ms.material as THREE.SpriteMaterial).opacity = hatchingT * 0.20 * appear;
      }
    }
  }

  if (st.jellyPoints && st.jellySeeds) {
    st.jellyPoints.visible = hatchingT > 0.05 && appear > 0.05;
    (st.jellyPoints.material as THREE.PointsMaterial).opacity = hatchingT * 0.95 * appear;
    if (st.jellyPoints.visible) {
      const posAttr = st.jellyPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const count = arr.length / 3;
      for (let i = 0; i < count; i++) {
        const ang = st.jellySeeds[i * 4 + 0];
        const rad = st.jellySeeds[i * 4 + 1] * bayR * 0.42;
        const phase = (st.jellySeeds[i * 4 + 2] + elapsedSec * 0.20 * st.jellySeeds[i * 4 + 3]) % 1.0;
        arr[i * 3 + 0] = Math.cos(ang + elapsedSec * 0.15) * rad * (0.58 + phase * 0.68);
        arr[i * 3 + 1] = 0.22 + phase * Math.max(0.7, bayR * 0.55);
        arr[i * 3 + 2] = Math.sin(ang + elapsedSec * 0.15) * rad * (0.58 + phase * 0.68);
      }
      posAttr.needsUpdate = true;
    }
  }
}

export function buildXenovirCocoonRig(ctx: BuildRigContext): void {
  if (ctx.options.buildingKey === 'xenovir_pit') {
    buildXenovirPitRig(ctx);
    return;
  }

  const { root, state, cache, targetW, localGeos, localMats } = ctx;
    const cradleR = Math.max(0.76, targetW * 1.02);

    const rootDecalGeo = new THREE.CircleGeometry(cradleR * 1.42, 32);
    rootDecalGeo.rotateX(-Math.PI / 2);
    localGeos.push(rootDecalGeo);
    const rootDecalMat = new THREE.MeshBasicMaterial({
      map: cache.xenovirRootTex,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
    });
    localMats.push(rootDecalMat);
    const rootDecal = new THREE.Mesh(rootDecalGeo, rootDecalMat);
    rootDecal.position.y = 0.015;
    root.add(rootDecal);

    // Organic sculpted chitin nest bowl with fibrous sinewy texture (ZERO flat cylinder!)
    const chitinMat = new THREE.MeshStandardMaterial({
      map: cache.xenovirChitinTex,
      color: 0x2d1c3c,
      emissive: new THREE.Color(0x420e54),
      emissiveIntensity: 0.20,
      roughness: 0.58,
      metalness: 0.02,
    });
    localMats.push(chitinMat);
    state.cradleVeinsMat = chitinMat;

    const nest = new THREE.Mesh(cache.organicNestGeo, chitinMat);
    nest.scale.set(cradleR * 1.06, cradleR * 0.95, cradleR * 1.06);
    nest.receiveShadow = true;
    nest.castShadow = true;
    root.add(nest);

    // 10 Organic Curved Chitin Horn-Ribs framing the cradle (shorter in front so unit is unobstructed!)
    const ribCount = 10;
    for (let i = 0; i < ribCount; i++) {
      const a = (i * Math.PI * 2) / ribCount + 0.2;
      const rib = new THREE.Mesh(cache.chitinRibGeo, chitinMat);
      const frontFactor = Math.sin(a); // +1 front (+Z), -1 back (-Z)
      const hScale = cradleR * (frontFactor > 0.25 ? 0.56 : frontFactor < -0.25 ? 0.98 : 0.78);
      const rScale = cradleR * 0.88;
      rib.scale.set(rScale, hScale, rScale);
      rib.rotation.y = -a;
      rib.position.y = 0.04;
      rib.castShadow = true;
      rib.receiveShadow = true;
      root.add(rib);
    }

    // 16 Instanced Perimeter BioBloom Spore-Node Buds
    const sporeCount = 16;
    const sporeMat = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      roughness: 0.20,
      metalness: 0.02,
    });
    localMats.push(sporeMat);
    const sporeInstanced = new THREE.InstancedMesh(cache.sporeGeo, sporeMat, sporeCount);
    const dummy = new THREE.Object3D();
    const sporeGlowSprites: THREE.Sprite[] = [];
    const sporeRadius = cradleR * 1.08;

    for (let i = 0; i < sporeCount; i++) {
      const a = -Math.PI * 0.18 + (i * Math.PI * 2) / sporeCount;
      const sx = Math.cos(a) * sporeRadius;
      const sz = Math.sin(a) * sporeRadius;
      dummy.position.set(sx, 0.088, sz);
      dummy.scale.set(0.074, 0.068, 0.074);
      dummy.updateMatrix();
      sporeInstanced.setMatrixAt(i, dummy.matrix);
      sporeInstanced.setColorAt(i, new THREE.Color(0x1f122a));

      const gm = new THREE.SpriteMaterial({
        map: cache.softGlowTex,
        color: 0x4cf2ff,
        transparent: true,
        opacity: 0.0,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      localMats.push(gm);
      const gs = new THREE.Sprite(gm);
      gs.position.set(sx, 0.105, sz);
      gs.scale.setScalar(0.30);
      root.add(gs);
      sporeGlowSprites.push(gs);
    }
    sporeInstanced.instanceMatrix.needsUpdate = true;
    if (sporeInstanced.instanceColor) sporeInstanced.instanceColor.needsUpdate = true;
    root.add(sporeInstanced);
    state.sporeInstanced = sporeInstanced;
    state.sporeGlowSprites = sporeGlowSprites;

    // Swelling Elongated Pointed-Ovoid Chrysalis Cocoon
    const cocoonMat = createXenovirChrysalisShader();
    localMats.push(cocoonMat);
    state.cocoonMat = cocoonMat;
    const cocoonMesh = new THREE.Mesh(cache.cocoonGeo, cocoonMat);
    cocoonMesh.renderOrder = 4;
    root.add(cocoonMesh);
    state.cocoonMesh = cocoonMesh;

    // 7 Outward-Peeling Torn Opalescent Rupture Membrane Petals framing behind & sides of hatched Nyx
    const petalGroup = new THREE.Group();
    const petalMat = createXenovirPetalShader();
    localMats.push(petalMat);
    state.petalMat = petalMat;
    const petalMeshes: THREE.Mesh[] = [];
    const petalAngles = [
      Math.PI * 0.52,
      Math.PI * 0.68,
      Math.PI * 0.84,
      Math.PI * 1.00,
      Math.PI * 1.16,
      Math.PI * 1.32,
      Math.PI * 1.48,
    ];
    for (let i = 0; i < petalAngles.length; i++) {
      const pm = new THREE.Mesh(cache.petalGeo, petalMat);
      pm.rotation.y = petalAngles[i];
      pm.position.y = 0.16;
      const hVar = 0.85 + (i % 2 === 0 ? 0.22 : 0.0);
      pm.scale.set(0.95, hVar, 0.95);
      pm.renderOrder = 2;
      petalGroup.add(pm);
      petalMeshes.push(pm);
    }
    petalGroup.visible = false;
    root.add(petalGroup);
    state.petalGroup = petalGroup;
    state.petalMeshes = petalMeshes;

    // Subtle Bioluminescent Mist Sprites behind hatched unit
    const mistSprites: THREE.Sprite[] = [];
    for (let i = 0; i < 6; i++) {
      const mm = new THREE.SpriteMaterial({
        map: cache.softGlowTex,
        color: i % 2 === 0 ? 0x4aeaff : 0xc850ff,
        transparent: true,
        opacity: 0.0,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      localMats.push(mm);
      const ms = new THREE.Sprite(mm);
      ms.visible = false;
      root.add(ms);
      mistSprites.push(ms);
    }
    state.mistSprites = mistSprites;

    // 36 Rising Jellyfish Spore-Motes on hatching
    const jellyCount = 46;
    const jellyPos = new Float32Array(jellyCount * 3);
    const jellyCol = new Float32Array(jellyCount * 3);
    const jellySeeds = new Float32Array(jellyCount * 4);
    const cCyan = new THREE.Color(0x62f4ff);
    const cMag = new THREE.Color(0xdc72ff);
    for (let i = 0; i < jellyCount; i++) {
      jellySeeds[i * 4 + 0] = (i * Math.PI * 2) / jellyCount + Math.random() * 0.35;
      jellySeeds[i * 4 + 1] = 0.35 + Math.random() * 0.95;
      jellySeeds[i * 4 + 2] = Math.random();
      jellySeeds[i * 4 + 3] = 0.45 + Math.random() * 0.65;
      const c = i % 3 === 0 ? cMag : cCyan;
      jellyCol[i * 3 + 0] = c.r;
      jellyCol[i * 3 + 1] = c.g;
      jellyCol[i * 3 + 2] = c.b;
    }
    const jellyGeo = new THREE.BufferGeometry();
    jellyGeo.setAttribute('position', new THREE.BufferAttribute(jellyPos, 3));
    jellyGeo.setAttribute('color', new THREE.BufferAttribute(jellyCol, 3));
    localGeos.push(jellyGeo);
    const jellyMat = new THREE.PointsMaterial({
      map: cache.softGlowTex,
      size: 0.21,
      vertexColors: true,
      transparent: true,
      opacity: 0.0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    localMats.push(jellyMat);
    const jellyPoints = new THREE.Points(jellyGeo, jellyMat);
    jellyPoints.frustumCulled = false;
    root.add(jellyPoints);
    state.jellyPoints = jellyPoints;
    state.jellySeeds = jellySeeds;

}

export function updateXenovirCocoonRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  if (rig._state.pitMode) {
    updateXenovirPitRig(rig, params);
    return;
  }

  const st = rig._state;
  const { progress, elapsedSec } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
    const cradleR = Math.max(0.76, rig.targetW * 1.02);
    const hatchingT = p >= 0.90 ? Math.min(1, (p - 0.90) / 0.08) : 0;

    if (st.sporeInstanced && st.sporeGlowSprites) {
      const litCount = Math.min(16, Math.round(p * 16));
      const magMix = Math.max(0, Math.min(1, (p - 0.42) / 0.50));
      for (let i = 0; i < 16; i++) {
        const isLit = i < litCount;
        const glowSp = st.sporeGlowSprites[i];
        if (isLit) {
          const localMag = Math.min(1, magMix * (0.55 + 0.45 * (i / 16)));
          _scratchColor.copy(_sporeCyan).lerp(_sporeMagenta, localMag);
          st.sporeInstanced.setColorAt(i, _scratchColor);
          const pulse = 0.88 + 0.12 * Math.sin(elapsedSec * 4.5 + i * 0.6);
          glowSp.visible = true;
          (glowSp.material as THREE.SpriteMaterial).color.copy(_scratchColor);
          (glowSp.material as THREE.SpriteMaterial).opacity = (0.56 + hatchingT * 0.24) * pulse;
          glowSp.scale.setScalar((0.28 + hatchingT * 0.06) * pulse);
        } else {
          st.sporeInstanced.setColorAt(i, _dormantColor);
          glowSp.visible = false;
        }
      }
      if (st.sporeInstanced.instanceColor) st.sporeInstanced.instanceColor.needsUpdate = true;
    }

    if (st.cradleVeinsMat) {
      st.cradleVeinsMat.emissiveIntensity = 0.18 + p * 0.82;
    }

    const fullS = (rig.solidModel.userData._fullScale as number) || rig.solidModel.scale.x;
    const unitScaleRatio = p < 0.30
      ? 0.24 + (p / 0.30) * 0.20
      : 0.68 + ((p - 0.30) / 0.70) * 0.32;
    rig.solidModel.scale.setScalar(fullS * unitScaleRatio);
    rig.solidModel.position.y = rig.baseModelY * unitScaleRatio + 0.18;
    rig.solidModel.visible = p > 0.26;

    if (st.cocoonMesh && st.cocoonMat) {
      const intactAlpha = 1.0 - hatchingT;
      st.cocoonMesh.visible = intactAlpha > 0.02;
      const swell = p < 0.25
        ? 0.36 + (p / 0.25) * 0.10
        : 0.48 + Math.min(1, (p - 0.25) / 0.42) * 0.58;
      const sx = rig.targetW * 0.86 * swell;
      const sy = rig.modelHeight * 0.76 * swell;
      st.cocoonMesh.scale.set(sx, sy, sx);
      st.cocoonMesh.position.y = 0.14 + sy * 0.96;
      st.cocoonMat.uniforms.uTime.value = elapsedSec;
      st.cocoonMat.uniforms.uProgress.value = p;
      st.cocoonMat.uniforms.uOpacity.value = intactAlpha * 0.90;
    }

    if (st.petalGroup && st.petalMat && st.petalMeshes) {
      st.petalGroup.visible = hatchingT > 0.02;
      if (hatchingT > 0.02) {
        const petalScale = rig.modelHeight * (0.72 + hatchingT * 0.24);
        st.petalGroup.scale.set(rig.targetW * 0.96, petalScale, rig.targetW * 0.96);
        st.petalMat.uniforms.uTime.value = elapsedSec;
        st.petalMat.uniforms.uOpacity.value = Math.min(1, hatchingT * 1.15) * 0.88;
        for (let i = 0; i < st.petalMeshes.length; i++) {
          st.petalMeshes[i].rotation.x = 0.10 + hatchingT * 0.16 + Math.sin(elapsedSec * 2.4 + i) * 0.03;
        }
      }
    }

    if (st.mistSprites) {
      for (let i = 0; i < st.mistSprites.length; i++) {
        const ms = st.mistSprites[i];
        ms.visible = hatchingT > 0.05;
        if (ms.visible) {
          const a = Math.PI * 0.55 + (i / (st.mistSprites.length - 1)) * Math.PI * 0.9;
          const r = cradleR * 0.55;
          ms.position.set(
            Math.cos(a) * r,
            0.38 + (i % 3) * 0.28 * rig.modelHeight,
            Math.sin(a) * r - 0.18,
          );
          ms.scale.setScalar(rig.targetW * 0.78);
          (ms.material as THREE.SpriteMaterial).opacity = hatchingT * 0.20;
        }
      }
    }

    if (st.jellyPoints && st.jellySeeds) {
      st.jellyPoints.visible = hatchingT > 0.05;
      (st.jellyPoints.material as THREE.PointsMaterial).opacity = hatchingT * 0.95;
      if (st.jellyPoints.visible) {
        const posAttr = st.jellyPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
        const arr = posAttr.array as Float32Array;
        const count = arr.length / 3;
        for (let i = 0; i < count; i++) {
          const ang = st.jellySeeds[i * 4 + 0];
          const rad = st.jellySeeds[i * 4 + 1] * cradleR * 1.20;
          const phase = (st.jellySeeds[i * 4 + 2] + elapsedSec * 0.20 * st.jellySeeds[i * 4 + 3]) % 1.0;
          arr[i * 3 + 0] = Math.cos(ang + elapsedSec * 0.15) * rad * (0.58 + phase * 0.68);
          arr[i * 3 + 1] = 0.42 + phase * rig.modelHeight * 1.32;
          arr[i * 3 + 2] = Math.sin(ang + elapsedSec * 0.15) * rad * (0.58 + phase * 0.68);
        }
        posAttr.needsUpdate = true;
      }
    }

}
