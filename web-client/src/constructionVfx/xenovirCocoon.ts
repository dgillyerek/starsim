import * as THREE from 'three';
import type {
  UnitConstructionRig,
  UnitConstructionUpdateParams,
} from './types';
import {
  createXenovirChrysalisShader,
  createXenovirPetalShader,
  createXenovirSplashCrownShader,
  createXenovirSplashJetShader,
  createXenovirWebbingShader,
} from './shaders';
import type { BuildRigContext } from './vanguardGantry';

const _scratchColor = new THREE.Color();
const _scratchWorldPos = new THREE.Vector3();
const _scratchQuat = new THREE.Quaternion();
const _scratchMatrix = new THREE.Matrix4();
const _scratchPos = new THREE.Vector3();
const _scratchScale = new THREE.Vector3();
const _scratchDir = new THREE.Vector3();
const _upAxis = new THREE.Vector3(0, 1, 0);
const _dormantColor = new THREE.Color(0x1f122a);
const _sporeCyan = new THREE.Color(0x4cf2ff);
const _sporeMagenta = new THREE.Color(0xe84aff);

function smooth01(t: number): number {
  const x = THREE.MathUtils.clamp(t, 0, 1);
  return x * x * (3 - 2 * x);
}

/** Smooth tapered ovoid egg (unit height -1..+1, radius ~1). */
function buildTaperedEggGeo(): THREE.BufferGeometry {
  const geo = new THREE.SphereGeometry(1, 36, 28);
  const pos = geo.getAttribute('position') as THREE.BufferAttribute;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    // Fuller lower-mid belly, gently tapered rounded crown like concept art
    const belly = 1.0 + Math.sin(Math.max(0, -y) * Math.PI * 0.5) * 0.06;
    const taper = 1.0 - Math.max(0, y) * 0.14;
    pos.setXYZ(i, x * belly * taper, y, z * belly * taper);
  }
  geo.computeVertexNormals();
  return geo;
}

/** Curved fleshy webbing sheet anchored from pit rim horn up onto the egg flank. */
function buildWebbingSheetGeo(
  rimR: number,
  eggAttachR: number,
  rimY: number,
  attachY: number,
  halfSpanAngle: number,
  seed: number,
): THREE.BufferGeometry {
  const segU = 8;
  const segV = 8;
  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  for (let iv = 0; iv <= segV; iv++) {
    const v = iv / segV; // 0 = pit rim anchor, 1 = egg flank attachment
    const w = THREE.MathUtils.lerp(halfSpanAngle * 1.45, halfSpanAngle * 0.72, Math.pow(v, 0.75));
    const rBase = THREE.MathUtils.lerp(rimR, eggAttachR, v);
    const yBase = THREE.MathUtils.lerp(rimY, attachY, v);
    // Slight inward catenary sag like stretched elastic membrane
    const sag = Math.sin(v * Math.PI) * 0.12;
    for (let iu = 0; iu <= segU; iu++) {
      const u = iu / segU;
      const s = (u - 0.5) * 2.0;
      const ang = s * w;
      // Pinched waist in the middle, wider at both anchors
      const waist = 1.0 - Math.sin(v * Math.PI) * 0.24 * (1.0 - s * s * 0.35);
      const r = rBase * waist + Math.sin(s * 3.0 + seed) * 0.03 * v;
      const y = yBase - sag * (1.0 - Math.abs(s) * 0.55);
      positions.push(Math.cos(ang) * r, y, Math.sin(ang) * r);
      uvs.push(u, v);
    }
  }

  const stride = segU + 1;
  for (let iv = 0; iv < segV; iv++) {
    for (let iu = 0; iu < segU; iu++) {
      const a = iv * stride + iu;
      const b = (iv + 1) * stride + iu;
      const c = (iv + 1) * stride + (iu + 1);
      const d = iv * stride + (iu + 1);
      indices.push(a, b, d, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/** Continuous seamless 360° curling liquid crown geometry rising out of the pit pool. */
function buildContinuousCrownGeo(
  baseR: number,
  maxH: number,
  flareOut: number,
  seed: number,
): THREE.BufferGeometry {
  const segU = 72;
  const segV = 18;
  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  for (let iv = 0; iv <= segV; iv++) {
    const v = iv / segV; // 0 = pool base, 1 = curling crest
    for (let iu = 0; iu <= segU; iu++) {
      const u = iu / segU;
      const ang = u * Math.PI * 2;
      // Front (+Z, ang ~ PI/2) is slightly lower so Maw torso stays crisp and heroic
      const frontBias = Math.sin(ang);
      const hMul = frontBias > 0.25 ? 0.62 : frontBias < -0.25 ? 1.06 : 0.88;
      // Organic wavy crown folds & ripples
      const wave =
        0.16 * Math.sin(ang * 7.0 + seed) +
        0.11 * Math.cos(ang * 13.0 - seed * 1.4) +
        0.07 * Math.sin(ang * 19.0 + seed * 0.7);
      const radialFold =
        (0.14 * Math.sin(ang * 7.0 + v * 2.2 + seed) +
          0.08 * Math.cos(ang * 13.0 - v * 1.8)) * Math.pow(v, 1.15);
      // Graceful outward bowl flare that curls slightly over at the crest
      const flare = Math.pow(v, 1.38) * flareOut + Math.pow(v, 3.0) * flareOut * 0.28;
      const r = baseR + flare + radialFold;
      const y = v * maxH * hMul * (1.0 + wave * Math.pow(v, 1.1));
      positions.push(Math.cos(ang) * r, y, Math.sin(ang) * r);
      uvs.push(u, v);
    }
  }

  const stride = segU + 1;
  for (let iv = 0; iv < segV; iv++) {
    for (let iu = 0; iu < segU; iu++) {
      const a = iv * stride + iu;
      const b = (iv + 1) * stride + iu;
      const c = (iv + 1) * stride + (iu + 1);
      const d = iv * stride + (iu + 1);
      indices.push(a, b, d, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/** Deflated wet membrane ribbon draped over the pit rim horns after the pop. */
function buildSlumpedRibbonGeo(
  innerR: number,
  outerR: number,
  rimH: number,
  halfWidth: number,
  seed: number,
): THREE.BufferGeometry {
  const segU = 7;
  const segV = 12;
  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  for (let iv = 0; iv <= segV; iv++) {
    const v = iv / segV; // 0 = slumped in pool, 0.52 = draped over rim, 1 = hanging outside
    const r = THREE.MathUtils.lerp(innerR, outerR, v);
    // Arch softly over the rim and drape downward on both sides
    const arch = Math.sin(Math.pow(v, 0.9) * Math.PI);
    const yBase = v < 0.52
      ? THREE.MathUtils.lerp(0.05, rimH, arch)
      : THREE.MathUtils.lerp(rimH, 0.08, (v - 0.52) / 0.48);
    const w = halfWidth * (0.70 + 0.55 * Math.sin(v * Math.PI * 0.9 + 0.25));
    for (let iu = 0; iu <= segU; iu++) {
      const u = iu / segU;
      const s = (u - 0.5) * 2.0;
      const fold = Math.sin(u * Math.PI * 3.0 + v * 5.0 + seed) * 0.045;
      const z = s * w;
      const y = yBase + fold - Math.abs(s) * 0.06 * (v > 0.3 ? 1 : 0.4);
      positions.push(r, Math.max(0.02, y), z);
      uvs.push(u, v);
    }
  }

  const stride = segU + 1;
  for (let iv = 0; iv < segV; iv++) {
    for (let iu = 0; iu < segU; iu++) {
      const a = iv * stride + iu;
      const b = (iv + 1) * stride + iu;
      const c = (iv + 1) * stride + (iu + 1);
      const d = iv * stride + (iu + 1);
      indices.push(a, b, d, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/** Slender arcing liquid splash jet shooting outward from the crown rim. */
function buildSplashTendrilGeo(
  startR: number,
  reachR: number,
  startY: number,
  peakY: number,
  tipY: number,
  baseThick: number,
  twist: number,
): THREE.BufferGeometry {
  const segV = 10;
  const segR = 5;
  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  for (let iv = 0; iv <= segV; iv++) {
    const t = iv / segV;
    const inv = 1 - t;
    const cx = inv * inv * startR + 2 * inv * t * ((startR + reachR) * 0.56) + t * t * reachR;
    const cy = inv * inv * startY + 2 * inv * t * peakY + t * t * tipY;
    const cz = Math.sin(t * Math.PI) * twist;
    const rad = baseThick * (1.0 - t * 0.86) * (0.85 + 0.25 * Math.sin(t * Math.PI));
    for (let ir = 0; ir <= segR; ir++) {
      const a = (ir / segR) * Math.PI * 2;
      positions.push(cx + Math.cos(a) * rad * 0.45, cy + Math.sin(a) * rad, cz + Math.cos(a) * rad);
      uvs.push(ir / segR, t);
    }
  }

  const stride = segR + 1;
  for (let iv = 0; iv < segV; iv++) {
    for (let ir = 0; ir < segR; ir++) {
      const a = iv * stride + ir;
      const b = (iv + 1) * stride + ir;
      const c = (iv + 1) * stride + (ir + 1);
      const d = iv * stride + (ir + 1);
      indices.push(a, b, d, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/** Stretched glossy liquid teardrop mesh for ballistic pop droplets. */
function buildDropletGeo(): THREE.BufferGeometry {
  const geo = new THREE.SphereGeometry(0.022, 8, 8);
  const pos = geo.getAttribute('position') as THREE.BufferAttribute;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const tail = y < 0 ? 1.0 + y * 13.0 : 1.0 - y * 4.5;
    const widthMul = Math.max(0.24, tail);
    pos.setXYZ(i, x * widthMul, y * (y < 0 ? 3.2 : 1.5), z * widthMul);
  }
  geo.computeVertexNormals();
  return geo;
}

function buildSplashAndDroplets(
  root: THREE.Group,
  state: BuildRigContext['state'],
  localGeos: THREE.BufferGeometry[],
  localMats: THREE.Material[],
  poolR: number,
  maxH: number,
  dropletCount: number,
): void {
  const splashMat = createXenovirSplashCrownShader();
  localMats.push(splashMat);
  state.pitSplashMat = splashMat;
  const jetMat = createXenovirSplashJetShader();
  localMats.push(jetMat);
  state.pitSplashJetMat = jetMat;

  const splashGroup = new THREE.Group();
  const splashMeshes: THREE.Mesh[] = [];

  // Compact heroic liquid crown flaring gracefully outward around waist / lower chest
  const outerGeo = buildContinuousCrownGeo(poolR * 0.62, maxH * 0.80, poolR * 1.32, 0.35);
  localGeos.push(outerGeo);
  const outerMesh = new THREE.Mesh(outerGeo, splashMat);
  outerMesh.position.y = 0.08;
  outerMesh.renderOrder = 4;
  splashGroup.add(outerMesh);
  splashMeshes.push(outerMesh);

  // Secondary tighter inner splash ring for rich translucent depth
  const innerGeo = buildContinuousCrownGeo(poolR * 0.44, maxH * 0.64, poolR * 0.80, 2.45);
  localGeos.push(innerGeo);
  const innerMesh = new THREE.Mesh(innerGeo, splashMat);
  innerMesh.position.y = 0.09;
  innerMesh.rotation.y = 0.38;
  innerMesh.renderOrder = 4;
  splashGroup.add(innerMesh);
  splashMeshes.push(innerMesh);

  // 12 softer curved arcing liquid splash jets fanning outward with downward gravity curl
  const tendrilCount = 12;
  let tRng = 42427;
  const tRand = () => {
    tRng = (tRng * 1664525 + 1013904223) >>> 0;
    return tRng / 4294967296;
  };
  for (let i = 0; i < tendrilCount; i++) {
    const ang = (i * Math.PI * 2) / tendrilCount + (tRand() - 0.5) * 0.24;
    const frontBias = Math.sin(ang);
    const hBias = frontBias > 0.35 ? 0.66 : 1.00;
    const peakY = maxH * hBias * (0.90 + tRand() * 0.34);
    const jetGeo = buildSplashTendrilGeo(
      poolR * (0.76 + tRand() * 0.12),
      poolR * (1.35 + tRand() * 0.40),
      0.18 + tRand() * 0.12,
      peakY,
      peakY * (0.28 + tRand() * 0.22),
      0.017 + tRand() * 0.012,
      (tRand() - 0.5) * 0.20,
    );
    localGeos.push(jetGeo);
    const jetMesh = new THREE.Mesh(jetGeo, jetMat);
    jetMesh.rotation.y = -ang;
    jetMesh.renderOrder = 4;
    splashGroup.add(jetMesh);
    splashMeshes.push(jetMesh);
  }

  splashGroup.visible = false;
  root.add(splashGroup);
  state.pitSplashGroup = splashGroup;
  state.pitSplashMeshes = splashMeshes;

  // Instanced ballistic 3D liquid beads & spray
  const dropGeo = buildDropletGeo();
  localGeos.push(dropGeo);
  const dropMat = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 0.90,
    depthWrite: false,
  });
  localMats.push(dropMat);
  const droplets = new THREE.InstancedMesh(dropGeo, dropMat, dropletCount);
  droplets.frustumCulled = false;
  droplets.renderOrder = 5;
  const seeds = new Float32Array(dropletCount * 6);
  const cCyan = new THREE.Color(0x5cf6ff);
  const cAqua = new THREE.Color(0xcffcff);
  const cMag = new THREE.Color(0xf258ff);
  let rng = 13379;
  const rand = () => {
    rng = (rng * 1664525 + 1013904223) >>> 0;
    return rng / 4294967296;
  };
  for (let i = 0; i < dropletCount; i++) {
    const ang = rand() * Math.PI * 2;
    const radialSpeed = poolR * (3.1 + rand() * 4.2);
    const upSpeed = maxH * (2.6 + rand() * 2.8);
    const size = 0.38 + rand() * 0.52;
    const startR = poolR * (1.05 + rand() * 0.65);
    const delay = 0.03 + rand() * 0.17;
    seeds[i * 6 + 0] = ang;
    seeds[i * 6 + 1] = radialSpeed;
    seeds[i * 6 + 2] = upSpeed;
    seeds[i * 6 + 3] = size;
    seeds[i * 6 + 4] = startR;
    seeds[i * 6 + 5] = delay;
    const pick = i % 5;
    droplets.setColorAt(i, pick === 0 ? cMag : pick === 1 ? cAqua : cCyan);
  }
  if (droplets.instanceColor) droplets.instanceColor.needsUpdate = true;
  droplets.visible = false;
  root.add(droplets);
  state.pitDroplets = droplets;
  state.pitDropletSeeds = seeds;
}

function updateSplashAndDroplets(
  st: BuildRigContext['state'],
  poped: boolean,
  popAge: number,
  elapsedSec: number,
  appear: number,
  poolR: number,
  originY: number,
  splashScaleMul = 1.0,
): void {
  if (st.pitSplashGroup && st.pitSplashMat) {
    const active = poped && popAge >= 0.03 && popAge < 0.78 && appear > 0.04;
    st.pitSplashGroup.visible = active;
    if (active) {
      // Smooth continuous emergence out of the peeling egg rim (no frame jump!)
      const riseT = smooth01((popAge - 0.05) / 0.26);
      const fallT = popAge > 0.38 ? smooth01((popAge - 0.38) / 0.40) : 0;
      const fadeIn = smooth01((popAge - 0.04) / 0.16);
      const alpha = fadeIn * (1.0 - fallT) * appear;
      st.pitSplashMat.uniforms.uTime.value = elapsedSec;
      st.pitSplashMat.uniforms.uOpacity.value = alpha * 0.92;
      st.pitSplashMat.uniforms.uPhase.value = popAge / 0.78;
      if (st.pitSplashJetMat) {
        st.pitSplashJetMat.uniforms.uOpacity.value = alpha * 0.76;
      }
      const scaleXZ = (THREE.MathUtils.lerp(0.62, 1.04, riseT) + fallT * 0.18) * splashScaleMul;
      const scaleY = (THREE.MathUtils.lerp(0.14, 1.00, riseT) * (1.0 - fallT * 0.56)) * splashScaleMul;
      st.pitSplashGroup.scale.set(scaleXZ, Math.max(0.04, scaleY), scaleXZ);
    }
  }

  // Ballistic 3D fluid teardrops
  if (st.pitDroplets && st.pitDropletSeeds) {
    const active = poped && popAge < 0.90 && appear > 0.04;
    st.pitDroplets.visible = active;
    if (active) {
      const mat = st.pitDroplets.material as THREE.MeshBasicMaterial;
      const count = st.pitDroplets.count;
      const gravity = 8.4;
      const fade = 1.0 - smooth01((popAge - 0.48) / 0.42);
      mat.opacity = fade * 0.90 * appear;
      for (let i = 0; i < count; i++) {
        const ang = st.pitDropletSeeds[i * 6 + 0];
        const vRad = st.pitDropletSeeds[i * 6 + 1];
        const vUp = st.pitDropletSeeds[i * 6 + 2];
        const size = st.pitDropletSeeds[i * 6 + 3];
        const startR = st.pitDropletSeeds[i * 6 + 4];
        const delay = st.pitDropletSeeds[i * 6 + 5];
        const t = Math.max(0, popAge - delay);
        const r = startR + vRad * t;
        const y = originY + vUp * t - 0.5 * gravity * t * t;
        if (y < 0.02 || t <= 0) {
          _scratchScale.setScalar(0.0001);
          _scratchPos.set(0, -10, 0);
          _scratchQuat.identity();
        } else {
          const cx = Math.cos(ang);
          const cz = Math.sin(ang);
          _scratchPos.set(cx * r, y, cz * r);
          const vy = vUp - gravity * t;
          _scratchDir.set(cx * vRad, vy, cz * vRad).normalize();
          _scratchQuat.setFromUnitVectors(_upAxis, _scratchDir);
          const s = size * (0.7 + 0.3 * Math.min(1, poolR));
          _scratchScale.set(s, s * 1.15, s);
        }
        _scratchMatrix.compose(_scratchPos, _scratchQuat, _scratchScale);
        st.pitDroplets.setMatrixAt(i, _scratchMatrix);
      }
      st.pitDroplets.instanceMatrix.needsUpdate = true;
    }
  }
}

function buildXenovirPitRig(ctx: BuildRigContext): void {
  const { root, options, state, cache, localGeos, localMats } = ctx;
  const bayR = Math.max(1.2, options.bayRadius ?? 2.10);
  const rimR = bayR * 0.58;
  state.pitMode = true;
  state.pitBayRadius = bayR;

  // Main ovoid translucent amniotic egg
  const cocoonMat = createXenovirChrysalisShader();
  localMats.push(cocoonMat);
  state.cocoonMat = cocoonMat;
  const eggGeo = buildTaperedEggGeo();
  localGeos.push(eggGeo);
  const cocoonMesh = new THREE.Mesh(eggGeo, cocoonMat);
  cocoonMesh.renderOrder = 4;
  cocoonMesh.scale.setScalar(0.001);
  root.add(cocoonMesh);
  state.cocoonMesh = cocoonMesh;
  state.cocoonPopAge = -1;

  // Soft inner pool glow sprite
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

  // Stage 1 rim-anchored stretched webbing sheets bridging pit rim horns -> egg flank
  const webbingMat = createXenovirWebbingShader();
  localMats.push(webbingMat);
  state.pitWebbingMat = webbingMat;
  const webbingGroup = new THREE.Group();
  const webCount = 10;
  for (let i = 0; i < webCount; i++) {
    const a = (i * Math.PI * 2) / webCount + 0.22;
    const frontFactor = Math.sin(a);
    const attachH = frontFactor > 0.35 ? 0.34 : 0.48 + (i % 3) * 0.07;
    const wGeo = buildWebbingSheetGeo(
      rimR * (0.94 + (i % 2) * 0.06),
      rimR * 0.60,
      0.14 + (i % 2) * 0.05,
      attachH * bayR * 0.56,
      0.24 + (i % 2) * 0.07,
      i * 2.1,
    );
    localGeos.push(wGeo);
    const wMesh = new THREE.Mesh(wGeo, webbingMat);
    wMesh.rotation.y = a;
    wMesh.renderOrder = 3;
    webbingGroup.add(wMesh);
  }
  root.add(webbingGroup);
  state.pitEggWebbing = webbingGroup;

  // Stage 2 compact heroic wet organic crown splash + 96 fine ballistic droplets
  buildSplashAndDroplets(root, state, localGeos, localMats, rimR * 0.96, bayR * 0.56, 96);

  // Stage 3 deflated wet membrane ribbons draped over pit rim horns
  const ribbonMat = createXenovirWebbingShader();
  ribbonMat.uniforms.uTintMix.value = 0.72;
  localMats.push(ribbonMat);
  state.pitRibbonMat = ribbonMat;
  const ribbonsGroup = new THREE.Group();
  const ribbonMeshes: THREE.Mesh[] = [];
  const ribbonCount = 10;
  for (let i = 0; i < ribbonCount; i++) {
    const a = (i * Math.PI * 2) / ribbonCount + 0.28;
    // Leave front entrance ramp mostly open so Maw walks out cleanly
    if (Math.sin(a) > 0.78 && Math.abs(Math.cos(a)) < 0.45) continue;
    const rGeo = buildSlumpedRibbonGeo(
      rimR * 0.50,
      rimR * (1.22 + (i % 3) * 0.10),
      0.34 + (i % 2) * 0.12,
      bayR * (0.14 + (i % 2) * 0.05),
      i * 1.9,
    );
    localGeos.push(rGeo);
    const rMesh = new THREE.Mesh(rGeo, ribbonMat);
    rMesh.rotation.y = a;
    rMesh.renderOrder = 3;
    ribbonsGroup.add(rMesh);
    ribbonMeshes.push(rMesh);
  }
  ribbonsGroup.visible = false;
  root.add(ribbonsGroup);
  state.pitRibbonsGroup = ribbonsGroup;
  state.pitRibbonMeshes = ribbonMeshes;

  // Soft billowing bioluminescent mist sprites
  const mistSprites: THREE.Sprite[] = [];
  for (let i = 0; i < 8; i++) {
    const mm = new THREE.SpriteMaterial({
      map: cache.softGlowTex,
      color: i % 3 === 0 ? 0xc068ff : 0x52dcff,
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

  // Floating glowing spore motes
  const jellyCount = 46;
  const jellyPos = new Float32Array(jellyCount * 3);
  const jellyCol = new Float32Array(jellyCount * 3);
  const jellySeeds = new Float32Array(jellyCount * 4);
  const cCyan = new THREE.Color(0x62f4ff);
  const cMag = new THREE.Color(0xe672ff);
  for (let i = 0; i < jellyCount; i++) {
    jellySeeds[i * 4 + 0] = (i * Math.PI * 2) / jellyCount + Math.random() * 0.35;
    jellySeeds[i * 4 + 1] = 0.38 + Math.random() * 0.92;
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
    size: 6.0,
    vertexColors: true,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    sizeAttenuation: false,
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
  const { progress, elapsedSec, dt } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
  const appear = smooth01(params.appearT ?? 1);
  const bayR = Math.max(1.2, st.pitBayRadius ?? 2.10);
  const poolR = bayR * 0.56;

  const fullS = (rig.solidModel.userData._fullScale as number) || rig.solidModel.scale.x;
  const baseOffsetX = (rig.solidModel.userData._baseOffsetX as number) ?? 0;
  const baseOffsetZ = (rig.solidModel.userData._baseOffsetZ as number) ?? 0;
  const fullHorizR = (rig.solidModel.userData._fullHorizR as number) ?? rig.targetW * 0.55;

  // Unit growth from tiny embryo at p = 0 to exact 1:1 scale at p = 0.89
  const growT = THREE.MathUtils.clamp(p / 0.89, 0, 1);
  const appearScale = 0.18 + 0.82 * appear;
  const unitScaleRatio = (0.14 + Math.pow(growT, 0.92) * 0.86) * appearScale;
  rig.solidModel.scale.setScalar(Math.max(0.0001, fullS * unitScaleRatio));

  if (p < 0.50 && params.forcePopAge === undefined) {
    st.cocoonPopAge = -1;
  }

  const tension = p >= 0.82 && (params.forcePopAge ?? st.cocoonPopAge ?? -1) < 0
    ? smooth01((p - 0.82) / 0.07)
    : 0;
  const tensionMul = 1 + tension * 0.04 + Math.sin(elapsedSec * 38) * 0.014 * tension;

  if (params.forcePopAge !== undefined) {
    st.cocoonPopAge = params.forcePopAge;
  } else if (p >= 0.89) {
    if ((st.cocoonPopAge ?? -1) < 0) {
      st.cocoonPopAge = 0;
      if (params.spawnSpark) {
        rig.root.getWorldPosition(_scratchWorldPos);
        const sparkY = 0.08 + rig.modelHeight * 0.5 * unitScaleRatio;
        params.spawnSpark(_scratchWorldPos.x, _scratchWorldPos.y + sparkY, _scratchWorldPos.z, 0x5cf6ff, 10);
        params.spawnSpark(_scratchWorldPos.x, _scratchWorldPos.y + sparkY, _scratchWorldPos.z, 0xe852ff, 8);
      }
    } else {
      st.cocoonPopAge = (st.cocoonPopAge ?? 0) + Math.max(0, dt);
    }
  }

  const popAge = st.cocoonPopAge ?? -1;
  const popped = popAge >= 0;
  // Smooth continuous 360ms top-down peel instead of an instant 110ms jump
  const tearT = popped ? smooth01(popAge / 0.36) : 0;
  const crackT = popped ? 1.0 : tension;

  // Center unit in X/Z so asymmetric/tall units (e.g. Veil Cantor) stay 100% inside the bubble
  const curR = fullHorizR * unitScaleRatio;
  const curHalfH = rig.modelHeight * 0.5 * unitScaleRatio;
  const unitBottomY = popped
    ? 0.10
    : THREE.MathUtils.lerp(0.08, 0.05, smooth01(growT));
  rig.solidModel.position.set(
    baseOffsetX * unitScaleRatio,
    rig.baseModelY * unitScaleRatio + unitBottomY,
    baseOffsetZ * unitScaleRatio,
  );
  rig.solidModel.visible = appear > 0.04 && !(p >= 0.90 && (params.appearT ?? 1) < 0.99);

  // Dynamically size bubble from the unit's actual current 3D bounding radius & height
  const fullBubbleRX = Math.max(0.28, fullHorizR * 1.14);
  const fullBubbleRY = Math.max(fullBubbleRX * 0.96, rig.modelHeight * 0.5 * 1.24);
  const bubbleRX = Math.max(0.18 * appearScale, curR * 1.14) * tensionMul;
  const bubbleRY = Math.max(0.22 * appearScale, curHalfH * 1.24, bubbleRX * 0.96) * tensionMul;
  const bubbleCenterY = unitBottomY + curHalfH * 1.04;

  // Stage 1 egg with smooth physical top-down peel & lower-fade
  if (st.cocoonMesh && st.cocoonMat) {
    const lowerFade = popped ? 1 - smooth01((popAge - 0.24) / 0.14) : 1;
    const intactAlpha = lowerFade * appear;
    st.cocoonMesh.visible = intactAlpha > 0.01 && (!popped || popAge < 0.38);
    st.cocoonMesh.scale.set(
      Math.max(0.001, bubbleRX),
      Math.max(0.001, bubbleRY),
      Math.max(0.001, bubbleRX),
    );
    st.cocoonMesh.position.y = bubbleCenterY;
    st.cocoonMat.uniforms.uTime.value = elapsedSec;
    st.cocoonMat.uniforms.uProgress.value = p;
    st.cocoonMat.uniforms.uTear.value = tearT;
    st.cocoonMat.uniforms.uCrack.value = crackT;
    st.cocoonMat.uniforms.uOpacity.value = intactAlpha * 0.96;
  }

  // Stage 1 rim-anchored webbing scaled dynamically to the unit's bubble height
  if (st.pitEggWebbing && st.pitWebbingMat) {
    const webFade = popped ? 1 - smooth01(popAge / 0.28) : 1;
    const webAlpha = appear * smooth01(p * 1.6) * webFade;
    st.pitEggWebbing.visible = webAlpha > 0.02;
    const webScaleH = THREE.MathUtils.clamp(bubbleRY / Math.max(0.6, bayR * 0.56), 0.32, 1.35);
    st.pitEggWebbing.scale.set(1, webScaleH, 1);
    st.pitWebbingMat.uniforms.uTime.value = elapsedSec;
    st.pitWebbingMat.uniforms.uOpacity.value = webAlpha * 0.88;
  }

  // Gentle glow sprite (avoid harsh neon circle on top-down camera)
  if (st.pitBubbleGlow) {
    const glowMat = st.pitBubbleGlow.material as THREE.SpriteMaterial;
    if (popped) {
      const flashT = 1 - Math.min(1, popAge / 0.24);
      st.pitBubbleGlow.visible = flashT > 0.01 && appear > 0.02;
      st.pitBubbleGlow.position.y = bubbleCenterY * 0.82;
      st.pitBubbleGlow.scale.setScalar(Math.max(0.001, fullBubbleRX * (2.2 + (1 - flashT) * 0.55)));
      glowMat.opacity = flashT * 0.32 * appear;
    } else {
      st.pitBubbleGlow.visible = appear > 0.02;
      st.pitBubbleGlow.position.y = bubbleCenterY * 0.72;
      st.pitBubbleGlow.scale.setScalar(Math.max(0.001, bubbleRX * 2.1));
      glowMat.opacity = appear * (0.10 + p * 0.08 + tension * 0.06);
    }
  }

  // Stage 2 smooth organic wet crown splash + curved jets + staggered droplets
  const splashScaleMul = THREE.MathUtils.clamp(fullBubbleRX / Math.max(0.6, poolR * 0.92), 0.72, 1.28);
  updateSplashAndDroplets(st, popped, popAge, elapsedSec, appear, poolR * 0.92, 0.22, splashScaleMul);

  // Stage 3 slumped/draped membrane ribbons ease in cleanly as splash subsides
  if (st.pitRibbonsGroup && st.pitRibbonMat) {
    const ribIn = popped ? smooth01((popAge - 0.32) / 0.36) : 0;
    st.pitRibbonsGroup.visible = ribIn > 0.02 && appear > 0.04;
    if (st.pitRibbonsGroup.visible) {
      st.pitRibbonMat.uniforms.uTime.value = elapsedSec;
      st.pitRibbonMat.uniforms.uOpacity.value = ribIn * 0.88 * appear;
      st.pitRibbonsGroup.scale.set(1, 0.75 + 0.25 * ribIn, 1);
    }
  }

  // Mist hugging closely around Maw shoulders/torso in Stage 2 & settling softly in Stage 3
  if (st.mistSprites) {
    for (let i = 0; i < st.mistSprites.length; i++) {
      const ms = st.mistSprites[i];
      ms.visible = popped && appear > 0.05;
      if (ms.visible) {
        const a = Math.PI * 0.15 + (i / st.mistSprites.length) * Math.PI * 1.7;
        const r = fullBubbleRX * (0.62 + (i % 2) * 0.24);
        ms.position.set(
          Math.cos(a) * r,
          0.32 + (i % 3) * 0.36 + Math.sin(elapsedSec * 1.4 + i) * 0.06,
          Math.sin(a) * r * 0.68 - 0.35,
        );
        ms.scale.setScalar(fullBubbleRX * (0.85 + (i % 2) * 0.35));
        const mistAlpha = popAge < 0.35 ? 0.28 : THREE.MathUtils.lerp(0.28, 0.12, Math.min(1, (popAge - 0.35) / 0.5));
        (ms.material as THREE.SpriteMaterial).opacity = mistAlpha * appear;
      }
    }
  }

  // Glowing spore motes drifting outward and upward in Stage 2 & Stage 3
  if (st.jellyPoints && st.jellySeeds) {
    st.jellyPoints.visible = popped && appear > 0.05;
    if (st.jellyPoints.visible) {
      const fade = popAge < 0.45 ? 0.95 : THREE.MathUtils.lerp(0.95, 0.55, Math.min(1, (popAge - 0.45) / 0.8));
      (st.jellyPoints.material as THREE.PointsMaterial).opacity = fade * appear;
      const posAttr = st.jellyPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const count = arr.length / 3;
      for (let i = 0; i < count; i++) {
        const ang = st.jellySeeds[i * 4 + 0];
        const radBase = st.jellySeeds[i * 4 + 1] * fullBubbleRX * 1.35;
        const speed = st.jellySeeds[i * 4 + 3];
        const phase = (st.jellySeeds[i * 4 + 2] + popAge * 0.32 * speed + elapsedSec * 0.08 * speed) % 1.0;
        arr[i * 3 + 0] = Math.cos(ang + elapsedSec * 0.12) * radBase * (0.55 + phase * 0.72);
        arr[i * 3 + 1] = 0.28 + phase * Math.max(1.4, fullBubbleRY * 1.38);
        arr[i * 3 + 2] = Math.sin(ang + elapsedSec * 0.12) * radBase * (0.55 + phase * 0.72);
      }
      posAttr.needsUpdate = true;
    }
  }
}

const _zeroVec = new THREE.Vector3();

function buildXenovirPolypRig(ctx: BuildRigContext): void {
  const { root, options, state, cache, localGeos, localMats, solidModel } = ctx;
  const bayR = Math.max(1.0, options.bayRadius ?? 1.52);
  const sign = options.team === 0 ? 1 : -1;
  state.polypMode = true;
  state.polypBayRadius = bayR;
  state.polypTeamSign = sign;

  const mawAngle = Math.atan2(0.92, 0.36) + (options.team === 0 ? 0 : Math.PI);
  solidModel.rotation.y = -mawAngle;
  solidModel.position.set(0, 0, 0);
  solidModel.updateMatrixWorld(true);
  const centerBox = new THREE.Box3().setFromObject(solidModel);
  solidModel.userData._polypCenterOffset = centerBox.getCenter(new THREE.Vector3());
  solidModel.visible = false;

  const cocoonMat = createXenovirChrysalisShader();
  localMats.push(cocoonMat);
  state.cocoonMat = cocoonMat;
  const bubbleGeo = new THREE.SphereGeometry(1, 20, 14);
  localGeos.push(bubbleGeo);
  const cocoonMesh = new THREE.Mesh(bubbleGeo, cocoonMat);
  cocoonMesh.renderOrder = 4;
  cocoonMesh.scale.setScalar(0.001);
  root.add(cocoonMesh);
  state.cocoonMesh = cocoonMesh;
  state.cocoonPopAge = -1;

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

  const ringGeo = new THREE.RingGeometry(0.76, 1.0, 28);
  localGeos.push(ringGeo);
  const ringMat = new THREE.MeshBasicMaterial({
    color: 0x7af6ff,
    transparent: true,
    opacity: 0,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
  });
  localMats.push(ringMat);
  const popRing = new THREE.Mesh(ringGeo, ringMat);
  popRing.lookAt(0.364 * sign, 0, 0.931 * sign);
  popRing.visible = false;
  popRing.renderOrder = 5;
  root.add(popRing);
  state.cocoonPopRing = popRing;

  const mistSprites: THREE.Sprite[] = [];
  for (let i = 0; i < 5; i++) {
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

  const jellyCount = 28;
  const jellyPos = new Float32Array(jellyCount * 3);
  const jellyCol = new Float32Array(jellyCount * 3);
  const jellySeeds = new Float32Array(jellyCount * 4);
  const cCyan = new THREE.Color(0x62f4ff);
  const cMag = new THREE.Color(0xdc72ff);
  for (let i = 0; i < jellyCount; i++) {
    jellySeeds[i * 4 + 0] = (Math.random() - 0.5) * 1.4; // lateral spread
    jellySeeds[i * 4 + 1] = (Math.random() - 0.35) * 1.2; // vertical spread
    jellySeeds[i * 4 + 2] = Math.random();
    jellySeeds[i * 4 + 3] = 0.45 + Math.random() * 0.75; // speed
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
    size: 0.16,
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

function updateXenovirPolypRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  const st = rig._state;
  const { progress, elapsedSec, dt } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
  const sign = st.polypTeamSign ?? 1;
  const dirX = 0.364 * sign;
  const dirZ = 0.931 * sign;
  const perpX = -dirZ;
  const perpZ = dirX;
  const bayR = Math.max(1.0, st.polypBayRadius ?? 1.52);

  if (p < 0.45) {
    st.cocoonPopAge = -1;
  }

  const membraneBaseR = bayR * 0.165;
  const bulgeT = smooth01(Math.min(1, p / 0.96));
  const tension = p >= 0.88 && (st.cocoonPopAge ?? -1) < 0 ? smooth01((p - 0.88) / 0.08) : 0;
  const tensionMul = 1 + tension * 0.09 + Math.sin(elapsedSec * 44) * 0.028 * tension;
  const membraneSlide = THREE.MathUtils.lerp(-0.02 * bayR, 0.04 * bayR, bulgeT);
  const membraneY = bayR * 0.17;

  if (p >= 0.96) {
    if ((st.cocoonPopAge ?? -1) < 0) {
      st.cocoonPopAge = 0;
      if (params.spawnSpark) {
        rig.root.getWorldPosition(_scratchWorldPos);
        params.spawnSpark(
          _scratchWorldPos.x + dirX * membraneSlide,
          _scratchWorldPos.y + membraneY,
          _scratchWorldPos.z + dirZ * membraneSlide,
          0x5cf6ff,
          10,
        );
        params.spawnSpark(
          _scratchWorldPos.x + dirX * membraneSlide,
          _scratchWorldPos.y + membraneY,
          _scratchWorldPos.z + dirZ * membraneSlide,
          0xe852ff,
          8,
        );
      }
    } else {
      st.cocoonPopAge = (st.cocoonPopAge ?? 0) + Math.max(0, dt);
    }
  }

  const popAge = st.cocoonPopAge ?? -1;
  const popped = popAge >= 0;
  const tearT = popped ? Math.min(1, popAge / 0.10) : 0;

  if (st.cocoonMesh && st.cocoonMat) {
    const intactAlpha = popped ? (1 - tearT) : 1.0;
    st.cocoonMesh.visible = intactAlpha > 0.01 && (!popped || tearT < 1);
    const rad = membraneBaseR * (0.45 + 0.65 * bulgeT) * tensionMul;
    st.cocoonMesh.scale.set(
      Math.max(0.001, rad * 0.95),
      Math.max(0.001, rad * 1.05),
      Math.max(0.001, rad * 1.12),
    );
    st.cocoonMesh.position.set(dirX * membraneSlide, membraneY, dirZ * membraneSlide);
    st.cocoonMat.uniforms.uTime.value = elapsedSec;
    st.cocoonMat.uniforms.uProgress.value = p;
    st.cocoonMat.uniforms.uTear.value = tearT;
    st.cocoonMat.uniforms.uOpacity.value = intactAlpha * 0.72;
  }

  if (st.pitBubbleGlow) {
    const glowMat = st.pitBubbleGlow.material as THREE.SpriteMaterial;
    const pulse = 0.88 + 0.12 * Math.sin(elapsedSec * 5.2);
    st.pitBubbleGlow.visible = true;
    st.pitBubbleGlow.position.set(
      dirX * (membraneSlide - 0.04 * bayR),
      membraneY,
      dirZ * (membraneSlide - 0.04 * bayR),
    );
    if (popped) {
      const flashT = 1 - Math.min(1, popAge / 0.18);
      st.pitBubbleGlow.scale.setScalar(Math.max(0.001, bayR * (0.55 + (1 - flashT) * 0.25)));
      glowMat.opacity = Math.max(0.18, flashT * 0.85);
    } else {
      st.pitBubbleGlow.scale.setScalar(Math.max(0.001, bayR * (0.42 + 0.18 * bulgeT) * pulse));
      glowMat.opacity = (0.28 + 0.22 * bulgeT + tension * 0.28) * pulse;
    }
  }

  if (st.cocoonPopRing) {
    const ringT = popped ? popAge / 0.34 : 1;
    st.cocoonPopRing.visible = popped && ringT < 1;
    if (st.cocoonPopRing.visible) {
      const easeOut = 1 - (1 - ringT) * (1 - ringT);
      const fwd = 0.03 * bayR + easeOut * 0.24 * bayR;
      st.cocoonPopRing.position.set(dirX * fwd, membraneY, dirZ * fwd);
      st.cocoonPopRing.scale.setScalar(THREE.MathUtils.lerp(bayR * 0.12, bayR * 0.38, easeOut));
      (st.cocoonPopRing.material as THREE.MeshBasicMaterial).opacity = Math.pow(1 - ringT, 1.4) * 0.90;
    }
  }

  if (st.mistSprites) {
    const mistT = popped ? Math.min(1, popAge / 0.48) : 1;
    for (let i = 0; i < st.mistSprites.length; i++) {
      const ms = st.mistSprites[i];
      ms.visible = popped && mistT < 1;
      if (ms.visible) {
        const spread = (i - (st.mistSprites.length - 1) * 0.5) * 0.09 * bayR * (0.5 + mistT);
        const fwd = 0.04 * bayR + mistT * (0.28 + (i % 2) * 0.12) * bayR;
        ms.position.set(
          dirX * fwd + perpX * spread,
          membraneY + ((i % 3) - 1) * 0.06 * bayR + mistT * 0.08 * bayR,
          dirZ * fwd + perpZ * spread,
        );
        ms.scale.setScalar(bayR * (0.18 + mistT * 0.18));
        (ms.material as THREE.SpriteMaterial).opacity = (1 - mistT) * 0.32;
      }
    }
  }

  if (st.jellyPoints && st.jellySeeds) {
    const burstT = popped ? Math.min(1, popAge / 0.55) : 1;
    st.jellyPoints.visible = popped && burstT < 1;
    (st.jellyPoints.material as THREE.PointsMaterial).opacity = (1 - burstT) * 0.95;
    if (st.jellyPoints.visible) {
      const posAttr = st.jellyPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const count = arr.length / 3;
      for (let i = 0; i < count; i++) {
        const lat = st.jellySeeds[i * 4 + 0];
        const vert = st.jellySeeds[i * 4 + 1];
        const speed = st.jellySeeds[i * 4 + 3];
        const fwd = 0.03 * bayR + burstT * bayR * 0.58 * speed;
        const spread = lat * burstT * bayR * 0.28 * speed;
        arr[i * 3 + 0] = dirX * fwd + perpX * spread;
        arr[i * 3 + 1] = membraneY + vert * burstT * bayR * 0.22 - burstT * burstT * 0.08 * bayR;
        arr[i * 3 + 2] = dirZ * fwd + perpZ * spread;
      }
      posAttr.needsUpdate = true;
    }
  }

  const fullS = (rig.solidModel.userData._fullScale as number) || rig.solidModel.scale.x;
  const centerOffset = (rig.solidModel.userData._polypCenterOffset as THREE.Vector3 | undefined) ?? _zeroVec;
  const fitInBubble = Math.min(
    0.34,
    (membraneBaseR * 1.45) / Math.max(0.4, rig.targetW, rig.modelHeight),
  );
  if (p <= 0.18) {
    rig.solidModel.visible = false;
  } else if (p < 0.96) {
    const growT = smooth01((p - 0.18) / 0.78);
    const s = fitInBubble * (0.48 + 0.52 * growT) * (1 + Math.sin(elapsedSec * 7.5) * 0.04);
    rig.solidModel.visible = true;
    rig.solidModel.scale.setScalar(fullS * s);
    rig.solidModel.position.set(
      dirX * membraneSlide - centerOffset.x * s,
      membraneY - centerOffset.y * s,
      dirZ * membraneSlide - centerOffset.z * s,
    );
  } else {
    const popT = smooth01((p - 0.96) / 0.04);
    const launchT = 1 - (1 - popT) * (1 - popT);
    const slide = THREE.MathUtils.lerp(0.04 * bayR, 0.24 * bayR, launchT);
    const sx = THREE.MathUtils.lerp(fitInBubble, 0.62, popT);
    const sy = THREE.MathUtils.lerp(fitInBubble, 0.58, popT);
    const sz = THREE.MathUtils.lerp(fitInBubble, 0.58, popT);
    const targetY = THREE.MathUtils.lerp(membraneY, rig.modelHeight * 0.5 * sy, popT);
    rig.solidModel.visible = true;
    rig.solidModel.scale.set(fullS * sx, fullS * sy, fullS * sz);
    rig.solidModel.position.set(
      dirX * slide - centerOffset.x * sx,
      targetY - centerOffset.y * sy,
      dirZ * slide - centerOffset.z * sz,
    );
  }
}

export function buildXenovirCocoonRig(ctx: BuildRigContext): void {
  if (ctx.options.buildingKey === 'xenovir_pit') {
    buildXenovirPitRig(ctx);
    return;
  }
  if (ctx.options.buildingKey === 'xenovir_polyp') {
    buildXenovirPolypRig(ctx);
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

  const ribCount = 10;
  for (let i = 0; i < ribCount; i++) {
    const a = (i * Math.PI * 2) / ribCount + 0.2;
    const rib = new THREE.Mesh(cache.chitinRibGeo, chitinMat);
    const frontFactor = Math.sin(a);
    const hScale = cradleR * (frontFactor > 0.25 ? 0.56 : frontFactor < -0.25 ? 0.98 : 0.78);
    const rScale = cradleR * 0.88;
    rib.scale.set(rScale, hScale, rScale);
    rib.rotation.y = -a;
    rib.position.y = 0.04;
    rib.castShadow = true;
    rib.receiveShadow = true;
    root.add(rib);
  }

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

  const cocoonMat = createXenovirChrysalisShader();
  localMats.push(cocoonMat);
  state.cocoonMat = cocoonMat;
  const cocoonMesh = new THREE.Mesh(cache.cocoonGeo, cocoonMat);
  cocoonMesh.renderOrder = 4;
  root.add(cocoonMesh);
  state.cocoonMesh = cocoonMesh;
  state.cocoonPopAge = -1;

  buildSplashAndDroplets(root, state, localGeos, localMats, cradleR * 0.72, cradleR * 1.15, 42);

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

export function updateXenovirCocoonRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  if (rig._state.pitMode) {
    updateXenovirPitRig(rig, params);
    return;
  }
  if (rig._state.polypMode) {
    updateXenovirPolypRig(rig, params);
    return;
  }

  const st = rig._state;
  const { progress, elapsedSec, dt } = params;
  const p = THREE.MathUtils.clamp(progress, 0, 1);
  const cradleR = Math.max(0.76, rig.targetW * 1.02);
  const fullS = (rig.solidModel.userData._fullScale as number) || rig.solidModel.scale.x;
  const baseOffsetX = (rig.solidModel.userData._baseOffsetX as number) ?? 0;
  const baseOffsetZ = (rig.solidModel.userData._baseOffsetZ as number) ?? 0;
  const fullHorizR = (rig.solidModel.userData._fullHorizR as number) ?? rig.targetW * 0.55;
  const growT = THREE.MathUtils.clamp(p / 0.89, 0, 1);
  const unitScaleRatio = 0.14 + Math.pow(growT, 0.92) * 0.86;
  rig.solidModel.scale.setScalar(fullS * unitScaleRatio);
  rig.solidModel.position.set(
    baseOffsetX * unitScaleRatio,
    rig.baseModelY * unitScaleRatio + 0.18,
    baseOffsetZ * unitScaleRatio,
  );
  rig.solidModel.visible = true;

  if (p < 0.50 && params.forcePopAge === undefined) {
    st.cocoonPopAge = -1;
  }
  const tension = p >= 0.82 && (params.forcePopAge ?? st.cocoonPopAge ?? -1) < 0
    ? smooth01((p - 0.82) / 0.07)
    : 0;
  const tensionMul = 1 + tension * 0.04 + Math.sin(elapsedSec * 38) * 0.014 * tension;

  const curR = fullHorizR * unitScaleRatio;
  const curHalfH = rig.modelHeight * 0.5 * unitScaleRatio;
  const sx = Math.max(0.20, curR * 1.14) * tensionMul;
  const sy = Math.max(0.24, curHalfH * 1.24, sx * 0.96) * tensionMul;
  const centerY = 0.18 + curHalfH * 1.04;

  if (params.forcePopAge !== undefined) {
    st.cocoonPopAge = params.forcePopAge;
  } else if (p >= 0.89) {
    if ((st.cocoonPopAge ?? -1) < 0) {
      st.cocoonPopAge = 0;
      if (params.spawnSpark) {
        rig.root.getWorldPosition(_scratchWorldPos);
        params.spawnSpark(_scratchWorldPos.x, _scratchWorldPos.y + centerY, _scratchWorldPos.z, 0x5cf6ff, 10);
        params.spawnSpark(_scratchWorldPos.x, _scratchWorldPos.y + centerY, _scratchWorldPos.z, 0xe852ff, 8);
      }
    } else {
      st.cocoonPopAge = (st.cocoonPopAge ?? 0) + Math.max(0, dt);
    }
  }
  const popAge = st.cocoonPopAge ?? -1;
  const popped = popAge >= 0;
  const tearT = popped ? smooth01(popAge / 0.36) : 0;
  const crackT = popped ? 1.0 : tension;
  const popOpen = popped ? smooth01((popAge - 0.08) / 0.28) : 0;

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
        (glowSp.material as THREE.SpriteMaterial).opacity = (0.56 + popOpen * 0.24) * pulse;
        glowSp.scale.setScalar((0.28 + popOpen * 0.06) * pulse);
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

  if (st.cocoonMesh && st.cocoonMat) {
    const lowerFade = popped ? 1 - smooth01((popAge - 0.24) / 0.14) : 1.0;
    st.cocoonMesh.visible = lowerFade > 0.01 && (!popped || popAge < 0.38);
    st.cocoonMesh.scale.set(sx, sy, sx);
    st.cocoonMesh.position.y = centerY;
    st.cocoonMat.uniforms.uTime.value = elapsedSec;
    st.cocoonMat.uniforms.uProgress.value = p;
    st.cocoonMat.uniforms.uTear.value = tearT;
    st.cocoonMat.uniforms.uCrack.value = crackT;
    st.cocoonMat.uniforms.uOpacity.value = lowerFade * 0.94;
  }

  updateSplashAndDroplets(st, popped, popAge, elapsedSec, 1, cradleR * 0.72, 0.18);

  if (st.petalGroup && st.petalMat && st.petalMeshes) {
    st.petalGroup.visible = popped && popOpen > 0.02;
    if (st.petalGroup.visible) {
      const petalScale = rig.modelHeight * (0.72 + popOpen * 0.24);
      st.petalGroup.scale.set(rig.targetW * 0.96, petalScale, rig.targetW * 0.96);
      st.petalMat.uniforms.uTime.value = elapsedSec;
      st.petalMat.uniforms.uOpacity.value = Math.min(1, popOpen * 1.15) * 0.88;
      for (let i = 0; i < st.petalMeshes.length; i++) {
        st.petalMeshes[i].rotation.x = 0.10 + popOpen * 0.46 + Math.sin(elapsedSec * 2.4 + i) * 0.035;
      }
    }
  }

  if (st.mistSprites) {
    const mistT = popped ? Math.min(1, popAge / 0.55) : 1;
    for (let i = 0; i < st.mistSprites.length; i++) {
      const ms = st.mistSprites[i];
      ms.visible = popped && mistT < 1;
      if (ms.visible) {
        const a = Math.PI * 0.55 + (i / (st.mistSprites.length - 1)) * Math.PI * 0.9;
        const r = THREE.MathUtils.lerp(cradleR * 0.35, cradleR * 1.05, mistT);
        ms.position.set(
          Math.cos(a) * r,
          0.38 + (i % 3) * 0.28 * rig.modelHeight + mistT * 0.22,
          Math.sin(a) * r - 0.18,
        );
        ms.scale.setScalar(rig.targetW * (0.65 + mistT * 0.45));
        (ms.material as THREE.SpriteMaterial).opacity = (1 - mistT) * 0.28;
      }
    }
  }

  if (st.jellyPoints && st.jellySeeds) {
    st.jellyPoints.visible = popped;
    if (st.jellyPoints.visible) {
      const fade = popAge < 0.45 ? 0.95 : THREE.MathUtils.lerp(0.95, 0.55, Math.min(1, (popAge - 0.45) / 0.8));
      (st.jellyPoints.material as THREE.PointsMaterial).opacity = fade;
      const posAttr = st.jellyPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const count = arr.length / 3;
      for (let i = 0; i < count; i++) {
        const ang = st.jellySeeds[i * 4 + 0];
        const speed = st.jellySeeds[i * 4 + 3];
        const phase = (st.jellySeeds[i * 4 + 2] + popAge * 0.30 * speed) % 1.0;
        const rad = cradleR * (0.45 + phase * st.jellySeeds[i * 4 + 1] * 0.95);
        arr[i * 3 + 0] = Math.cos(ang + elapsedSec * 0.15) * rad;
        arr[i * 3 + 1] = 0.28 + phase * rig.modelHeight * 1.32;
        arr[i * 3 + 2] = Math.sin(ang + elapsedSec * 0.15) * rad;
      }
      posAttr.needsUpdate = true;
    }
  }
}
