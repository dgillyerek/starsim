import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { PROJ_STRIDE, UNIT_STRIDE, UnitKind } from './simBridge';
import { PROJ_KIND_BASTION, PROJ_KIND_SPINE } from './renderer/t12Vfx';
import { MODEL_PATHS } from './renderer/config';
import { T12VfxSystem, STATUS_DOT, STATUS_PHALANX, STATUS_SLOW } from './renderer/t12Vfx';
import { T3VfxSystem } from './renderer/t3Vfx';
import { getPlateTextures } from './renderer/plateVfx/plateTextures';

const PLATE_W = 1344;
const PLATE_H = 756;

const BUILDING_PATHS: Record<string, string> = {
  sentinel: '/assets/models/axiom_turret_sentinel.glb',
  bastion: '/assets/models/vanguard_turret_bastion.glb',
  spine: '/assets/models/xenovir_turret_spine.glb',
};

const PREVIEW_WIDTH: Record<number, number> = {
  [UnitKind.Ranger]: 2.05,
  [UnitKind.Aegis]: 2.55,
  [UnitKind.Valkyrie]: 2.45,
  [UnitKind.VectorDrone]: 2.55,
  [UnitKind.Tessera]: 2.85,
  [UnitKind.RazorMite]: 1.05,
  [UnitKind.NyxLasher]: 2.2,
  [UnitKind.VesperSlinger]: 1.95,
  [UnitKind.MawLeviathan]: 3.15,
  [UnitKind.Vulcan]: 3.35,
  [UnitKind.Argus]: 2.85,
  [UnitKind.PrismObelisk]: 2.15,
  [UnitKind.SanctumWarden]: 2.55,
  [UnitKind.NaniteWeaver]: 2.25,
  [UnitKind.VeilCantor]: 2.85,
  [UnitKind.UmbraBombard]: 3.15,
};

type PlateId =
  | 'axiom'
  | 'vanguard'
  | 'xenovir'
  | 'turrets'
  | 'status'
  | 'axiom_t3'
  | 'vanguard_t3'
  | 'xenovir_t3';

interface PlateLook {
  fov: number;
  cam: [number, number, number];
  look: [number, number, number];
  exposure: number;
  bloom: [number, number, number];
  bg: number;
  sun: number;
  fill: number;
  sunIntensity: number;
  fillIntensity: number;
  hemi: number;
  grade: [number, number, number, number];
}

function makeTileFloor(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = c.height = 512;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#2a313a';
  ctx.fillRect(0, 0, 512, 512);
  ctx.strokeStyle = '#171c22';
  ctx.lineWidth = 5;
  for (let i = 0; i <= 8; i++) {
    const p = i * 64;
    ctx.beginPath();
    ctx.moveTo(p, 0);
    ctx.lineTo(p, 512);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(0, p);
    ctx.lineTo(512, p);
    ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(20, 16);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

const canvas = document.getElementById('viewport') as HTMLCanvasElement;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(PLATE_W, PLATE_H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.08;
renderer.shadowMap.enabled = true;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x10161e);
scene.fog = new THREE.FogExp2(0x10161e, 0.006);

const camera = new THREE.PerspectiveCamera(32, PLATE_W / PLATE_H, 0.1, 80);
camera.position.set(0.1, 5.6, 8.4);
camera.lookAt(0, 0.7, 0);

scene.add(new THREE.HemisphereLight(0xc9d8ea, 0x2a241c, 0.82));
const sun = new THREE.DirectionalLight(0xfff1dc, 2.35);
sun.position.set(4.5, 12, 8);
sun.castShadow = true;
scene.add(sun);
const fill = new THREE.DirectionalLight(0x8ec4ff, 0.58);
fill.position.set(-7, 6, 2);
scene.add(fill);
const rim = new THREE.DirectionalLight(0xb7e4ff, 0.38);
rim.position.set(0, 4, -8);
scene.add(rim);

const floor = new THREE.Mesh(
  new THREE.PlaneGeometry(90, 70),
  new THREE.MeshStandardMaterial({ map: makeTileFloor(), color: 0xb7c0c6, roughness: 0.55, metalness: 0.1 }),
);
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(PLATE_W, PLATE_H), 0.32, 0.3, 0.72);
composer.addPass(bloom);
const gradePass = new ShaderPass({
  uniforms: {
    tDiffuse: { value: null },
    uLift: { value: 0.0 },
    uGain: { value: 1.0 },
    uSat: { value: 1.0 },
    uTemp: { value: 0.0 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uLift;
    uniform float uGain;
    uniform float uSat;
    uniform float uTemp;
    varying vec2 vUv;
    void main() {
      vec4 c = texture2D(tDiffuse, vUv);
      vec3 col = c.rgb * uGain + uLift;
      col.r += uTemp * 0.06;
      col.b -= uTemp * 0.06;
      float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
      col = mix(vec3(l), col, uSat);
      gl_FragColor = vec4(col, c.a);
    }
  `,
});
composer.addPass(gradePass);
composer.addPass(new OutputPass());

const vfx = new T12VfxSystem(scene);
const t3 = new T3VfxSystem(scene);
const plateTextures = getPlateTextures();
const loader = new GLTFLoader();
const cache = new Map<string, { scene: THREE.Object3D; animations: THREE.AnimationClip[] }>();
const mixers: THREE.AnimationMixer[] = [];

async function loadModel(path: string): Promise<{ root: THREE.Object3D; animations: THREE.AnimationClip[] }> {
  const hit = cache.get(path);
  if (hit) return { root: SkeletonUtils.clone(hit.scene), animations: hit.animations };
  const gltf = await loader.loadAsync(path);
  cache.set(path, { scene: gltf.scene, animations: gltf.animations });
  return { root: SkeletonUtils.clone(gltf.scene), animations: gltf.animations };
}

function poseUnit(root: THREE.Object3D, animations: THREE.AnimationClip[], clipName: string, time: number): void {
  const clip = animations.find((a) => a.name === clipName) ?? animations.find((a) => a.name === 'Idle');
  if (!clip) return;
  const mixer = new THREE.AnimationMixer(root);
  const action = mixer.clipAction(clip);
  action.play();
  mixer.setTime(Math.min(time, Math.max(0.01, clip.duration * 0.92)));
  mixers.push(mixer);
}

function fitWidth(root: THREE.Object3D, width: number): void {
  const box = new THREE.Box3().setFromObject(root);
  const size = new THREE.Vector3();
  box.getSize(size);
  const current = Math.max(size.x, size.z, 0.001);
  root.scale.multiplyScalar(width / current);
  const fitted = new THREE.Box3().setFromObject(root);
  root.position.y -= fitted.min.y;
}

async function placeUnit(kind: number, x: number, z: number, yaw: number, pose: 'Idle' | 'Attack' = 'Attack', poseTime = 0.28, lift = 0): Promise<void> {
  const loaded = await loadModel(MODEL_PATHS[kind]);
  const root = loaded.root;
  fitWidth(root, PREVIEW_WIDTH[kind] ?? 1.6);
  poseUnit(root, loaded.animations, pose, poseTime);
  const wrap = new THREE.Group();
  wrap.add(root);
  wrap.position.set(x, lift, z);
  wrap.rotation.y = yaw;
  wrap.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh) {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
    }
  });
  scene.add(wrap);
}

async function placeBuilding(key: string, x: number, z: number, yaw: number, width: number): Promise<void> {
  const root = (await loadModel(BUILDING_PATHS[key])).root;
  fitWidth(root, width);
  root.position.x = x;
  root.position.z = z;
  root.rotation.y = yaw;
  scene.add(root);
}

function writeStatusUnit(
  buf: Float32Array,
  i: number,
  id: number,
  kind: number,
  x: number,
  z: number,
  radius: number,
  flags: number,
  buff: boolean,
  shield: number,
): void {
  const off = i * UNIT_STRIDE;
  buf[off] = id;
  buf[off + 1] = 0;
  buf[off + 2] = kind;
  buf[off + 3] = x;
  buf[off + 4] = z;
  buf[off + 5] = 0;
  buf[off + 6] = x;
  buf[off + 7] = z;
  buf[off + 8] = 0;
  buf[off + 11] = shield;
  buf[off + 12] = radius;
  buf[off + 15] = buff ? 1 : 0;
  buf[off + 19] = kind === UnitKind.VectorDrone ? 3 : 0;
  buf[off + 21] = flags;
}

const statusBuf = new Float32Array(UNIT_STRIDE * 4);
const projBuf = new Float32Array(PROJ_STRIDE * 6);

function writeProj(i: number, id: number, kind: number, x: number, y: number, z: number, px: number, py: number, pz: number): void {
  const off = i * PROJ_STRIDE;
  projBuf[off] = id;
  projBuf[off + 1] = 0;
  projBuf[off + 2] = kind;
  projBuf[off + 3] = x;
  projBuf[off + 4] = y;
  projBuf[off + 5] = z;
  projBuf[off + 6] = px;
  projBuf[off + 7] = py;
  projBuf[off + 8] = pz;
  projBuf[off + 9] = 0.2;
}

const PLATE_LOOK: Record<PlateId, PlateLook> = {
  vanguard: {
    fov: 33, cam: [0.0, 6.5, 14.2], look: [0.0, 1.05, 0.0], exposure: 1.1,
    bloom: [0.34, 0.28, 0.7], bg: 0x1a1e24, sun: 0xfff1dc, fill: 0x8ec4ff,
    sunIntensity: 2.15, fillIntensity: 0.48, hemi: 0.7, grade: [0.01, 1.02, 1.06, 0.12],
  },
  axiom: {
    fov: 36, cam: [0.0, 9.1, 11.2], look: [0.0, 0.22, 0.0], exposure: 1.06,
    bloom: [0.32, 0.26, 0.72], bg: 0x12161c, sun: 0xe8f2ff, fill: 0x7eb8ff,
    sunIntensity: 2.05, fillIntensity: 0.52, hemi: 0.72, grade: [0.0, 1.0, 1.08, -0.1],
  },
  xenovir: {
    fov: 36, cam: [0.0, 8.9, 11.0], look: [0.0, 0.28, 0.0], exposure: 1.06,
    bloom: [0.28, 0.24, 0.76], bg: 0x10141a, sun: 0xe4e8f4, fill: 0x9a7cff,
    sunIntensity: 2.0, fillIntensity: 0.5, hemi: 0.68, grade: [0.0, 1.01, 1.1, -0.06],
  },
  turrets: {
    fov: 33, cam: [0.0, 6.8, 13.8], look: [0.0, 0.9, 0.0], exposure: 1.08,
    bloom: [0.34, 0.28, 0.7], bg: 0x14181e, sun: 0xfff1dc, fill: 0x8ec4ff,
    sunIntensity: 2.1, fillIntensity: 0.48, hemi: 0.7, grade: [0.01, 1.01, 1.06, 0.08],
  },
  status: {
    fov: 35, cam: [0.0, 8.7, 10.8], look: [0.0, 0.32, 0.0], exposure: 1.06,
    bloom: [0.28, 0.24, 0.76], bg: 0x14181e, sun: 0xf2f6ff, fill: 0x8ec4ff,
    sunIntensity: 2.0, fillIntensity: 0.48, hemi: 0.72, grade: [0.0, 1.0, 1.06, -0.04],
  },
  axiom_t3: {
    fov: 33, cam: [0.0, 6.6, 14.8], look: [0.0, 0.95, 0.0], exposure: 1.06,
    bloom: [0.36, 0.3, 0.66], bg: 0x12161c, sun: 0xe8f2ff, fill: 0x7eb8ff,
    sunIntensity: 2.05, fillIntensity: 0.52, hemi: 0.72, grade: [0.0, 1.0, 1.08, -0.12],
  },
  vanguard_t3: {
    fov: 33, cam: [0.0, 6.5, 14.6], look: [0.0, 1.0, 0.0], exposure: 1.1,
    bloom: [0.36, 0.3, 0.66], bg: 0x1a1814, sun: 0xffe2c0, fill: 0xffc48a,
    sunIntensity: 2.2, fillIntensity: 0.45, hemi: 0.68, grade: [0.012, 1.03, 1.08, 0.22],
  },
  xenovir_t3: {
    fov: 36, cam: [0.0, 8.9, 11.2], look: [0.0, 0.26, 0.0], exposure: 1.06,
    bloom: [0.34, 0.28, 0.68], bg: 0x10141a, sun: 0xe4e8f4, fill: 0xb07cff,
    sunIntensity: 1.95, fillIntensity: 0.52, hemi: 0.68, grade: [0.0, 1.01, 1.12, -0.02],
  },
};

const screenRay = new THREE.Raycaster();
const screenNdc = new THREE.Vector2();
const screenHit = new THREE.Vector3();
const groundPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);

function screenToPlane(sx: number, sy: number, planeY: number): THREE.Vector3 {
  camera.updateMatrixWorld(true);
  screenNdc.set((sx / PLATE_W) * 2 - 1, 1 - (sy / PLATE_H) * 2);
  screenRay.setFromCamera(screenNdc, camera);
  groundPlane.constant = -planeY;
  const hit = screenRay.ray.intersectPlane(groundPlane, screenHit);
  if (!hit) return new THREE.Vector3(0, planeY, 0);
  return hit.clone();
}

function groundAt(sx: number, sy: number): { x: number; y: number } {
  const p = screenToPlane(sx, sy, 0);
  return { x: p.x, y: p.z };
}

function airAt(sx: number, sy: number, height: number): { x: number; y: number; h: number } {
  const p = screenToPlane(sx, sy, height);
  return { x: p.x, y: p.z, h: height };
}

function yawToward(ax: number, ay: number, bx: number, by: number): number {
  return Math.atan2(bx - ax, by - ay);
}

function applyLook(plate: PlateId): void {
  const look = PLATE_LOOK[plate];
  camera.fov = look.fov;
  camera.updateProjectionMatrix();
  camera.position.set(...look.cam);
  camera.lookAt(...look.look);
  camera.updateMatrixWorld(true);
  renderer.toneMappingExposure = look.exposure;
  bloom.strength = look.bloom[0];
  bloom.radius = look.bloom[1];
  bloom.threshold = look.bloom[2];
  scene.background = new THREE.Color(look.bg);
  scene.fog = new THREE.FogExp2(look.bg, 0.005);
  sun.color.setHex(look.sun);
  fill.color.setHex(look.fill);
  sun.intensity = look.sunIntensity;
  fill.intensity = look.fillIntensity;
  gradePass.uniforms.uLift.value = look.grade[0];
  gradePass.uniforms.uGain.value = look.grade[1];
  gradePass.uniforms.uSat.value = look.grade[2];
  gradePass.uniforms.uTemp.value = look.grade[3];
}

function firePlate(plate: PlateId): void {
  if (plate === 'axiom') {
    const d0 = airAt(210, 268, 1.15);
    const d1 = airAt(530, 214, 1.2);
    const t0 = groundAt(990, 392);
    const i0 = groundAt(368, 528);
    const i1 = groundAt(618, 392);
    const i2 = groundAt(812, 478);
    vfx.spawnVectorShot(d0.x, d0.y, d0.h, i0.x, i0.y, 0.0);
    vfx.spawnGoldOrbitsPublic(d0.x, d0.h + 0.42, d0.y, 1.48, 1.1);
    vfx.spawnVectorShot(d1.x, d1.y, d1.h, i1.x, i1.y, 0.0);
    vfx.spawnGoldOrbitsPublic(d1.x, d1.h + 0.42, d1.y, 1.48, 1.1);
    vfx.spawnTesseraShot(t0.x, t0.y, 0.0, i2.x, i2.y, 0.0);
    vfx.spawnTesseraAura(t0.x, 0, t0.y);
  } else if (plate === 'vanguard') {
    const ranger = groundAt(188, 548);
    const aegis = groundAt(668, 575);
    const valk = groundAt(1125, 545);
    const rT = groundAt(408, 422);
    const aT = groundAt(860, 433);
    const vT = groundAt(1288, 318);
    vfx.spawnRangerShot(ranger.x, ranger.y, 0.0, rT.x, rT.y, 0.0);
    vfx.spawnDashTrail(ranger.x - 0.35, ranger.y + 0.15, 0.0, ranger.x, ranger.y, 0.0);
    vfx.spawnAegisShot(aegis.x, aegis.y, 0.0, aT.x, aT.y, 0.0);
    vfx.spawnPhalanxPulse(aegis.x, 0.0, aegis.y, 2.15);
    vfx.spawnValkyrieShot(valk.x, valk.y, 0.0, vT.x, vT.y, 0.0);
  } else if (plate === 'xenovir') {
    const nyx = groundAt(228, 538);
    const vesper = airAt(668, 248, 1.42);
    const maw = groundAt(1055, 538);
    const claw = groundAt(92, 638);
    const i0 = groundAt(528, 618);
    const i1 = groundAt(428, 558);
    const i2 = groundAt(778, 638);
    const mawT = groundAt(910, 448);
    const o0 = airAt(468, 348, 0.85);
    const o1 = airAt(548, 392, 0.72);
    const o2 = airAt(808, 418, 0.82);
    const o3 = airAt(842, 308, 1.02);
    vfx.spawnNyxSlash(nyx.x, nyx.y, 0.0, claw.x, claw.y, 0.0);
    vfx.spawnVesperShot(vesper.x, vesper.y, vesper.h);
    vfx.spawnVesperImpact(i0.x, 0, i0.y, 1.05);
    vfx.spawnVesperImpact(i1.x, 0, i1.y, 0.95);
    vfx.spawnVesperImpact(i2.x, 0, i2.y, 1.05);
    vfx.spawnMawShot(maw.x, maw.y, 0.0, mawT.x, mawT.y, 0.0);
    writeProj(0, 11, UnitKind.VesperSlinger, o0.x, o0.h, o0.y, o0.x - 0.2, o0.h - 0.2, o0.y + 0.15);
    writeProj(1, 12, UnitKind.VesperSlinger, o1.x, o1.h, o1.y, o1.x - 0.15, o1.h - 0.2, o1.y + 0.15);
    writeProj(2, 13, UnitKind.VesperSlinger, o2.x, o2.h, o2.y, o2.x - 0.15, o2.h - 0.2, o2.y + 0.15);
    writeProj(3, 14, UnitKind.VesperSlinger, o3.x, o3.h, o3.y, o3.x - 0.15, o3.h - 0.2, o3.y + 0.15);
    vfx.syncProjectiles(projBuf, 4, 1);
    vfx.spawnPlatePlasmaPublic(o0.x, o0.h, o0.y);
    vfx.spawnPlatePlasmaPublic(o1.x, o1.h, o1.y);
    vfx.spawnPlatePlasmaPublic(o2.x, o2.h, o2.y);
    vfx.spawnPlatePlasmaPublic(o3.x, o3.h, o3.y);
  } else if (plate === 'turrets') {
    const bastion = groundAt(248, 455);
    const sentinel = groundAt(672, 355);
    const spine = groundAt(1128, 455);
    const bT = groundAt(492, 578);
    const sT = groundAt(812, 640);
    const p0 = groundAt(924, 498);
    const p1 = groundAt(1032, 556);
    const shell0 = airAt(430, 345, 0.85);
    const shell1 = airAt(500, 390, 0.75);
    const blob0 = airAt(1096, 218, 1.05);
    const blob1 = airAt(1042, 278, 0.95);
    vfx.spawnBastionShot(bastion.x, bastion.y, 0.0, bT.x, bT.y);
    vfx.spawnBastionImpact(bT.x, 0, bT.y, 1.25);
    vfx.spawnSentinelShot(sentinel.x, sentinel.y, 0.0, sT.x, sT.y, 0.0);
    vfx.spawnSpineShot(spine.x, spine.y, 0.0);
    vfx.spawnSpineImpact(p0.x, 0, p0.y, 0.75);
    vfx.spawnSpineImpact(p1.x, 0, p1.y, 0.75);
    writeProj(0, 21, PROJ_KIND_BASTION, shell0.x, shell0.h, shell0.y, shell0.x - 0.3, shell0.h - 0.2, shell0.y + 0.1);
    writeProj(1, 22, PROJ_KIND_BASTION, shell1.x, shell1.h, shell1.y, shell1.x - 0.3, shell1.h - 0.2, shell1.y + 0.1);
    writeProj(2, 23, PROJ_KIND_SPINE, blob0.x, blob0.h, blob0.y, blob0.x + 0.2, blob0.h - 0.2, blob0.y + 0.15);
    writeProj(3, 24, PROJ_KIND_SPINE, blob1.x, blob1.h, blob1.y, blob1.x + 0.2, blob1.h - 0.2, blob1.y + 0.15);
    vfx.syncProjectiles(projBuf, 4, 1);
  } else if (plate === 'status') {
    const ranger = groundAt(172, 558);
    const valk = groundAt(432, 618);
    const aegis = groundAt(792, 598);
    const drone = airAt(1168, 332, 0.82);
    writeStatusUnit(statusBuf, 0, 1, UnitKind.Ranger, ranger.x, ranger.y, 0.38, 0, true, 0);
    writeStatusUnit(statusBuf, 1, 2, UnitKind.Valkyrie, valk.x, valk.y, 0.55, STATUS_SLOW | STATUS_DOT, false, 0);
    writeStatusUnit(statusBuf, 2, 3, UnitKind.Aegis, aegis.x, aegis.y, 0.52, STATUS_PHALANX, true, 0);
    writeStatusUnit(statusBuf, 3, 4, UnitKind.VectorDrone, drone.x, drone.y, 0.4, 0, true, 0);
    vfx.syncStatus(statusBuf, 4, 1, performance.now() / 1000);
    vfx.spawnGoldOrbitsPublic(drone.x, drone.h, drone.y, 1.18, 1.0);
  } else if (plate === 'axiom_t3') {
    const obelisk = groundAt(248, 455);
    const warden = groundAt(672, 455);
    const weaver = groundAt(1108, 500);
    const oT = groundAt(328, 625);
    const wT = groundAt(1248, 430);
    t3.spawnObeliskShot(obelisk.x, obelisk.y, 0.0, oT.x, oT.y, 0.0);
    t3.spawnWardenSanctuary(warden.x, 0, warden.y, 1.85);
    t3.spawnWeaverShot(weaver.x, weaver.y, 0.0, wT.x, wT.y, 0.0);
    t3.spawnWeaverEmp(weaver.x, 0, weaver.y, 1.55);
  } else if (plate === 'vanguard_t3') {
    const vulcan = groundAt(268, 545);
    const argus = groundAt(1068, 545);
    const vT = groundAt(652, 500);
    const aT = groundAt(860, 455);
    t3.spawnVulcanShot(vulcan.x, vulcan.y, 0.0, vT.x, vT.y);
    t3.spawnVulcanImpact(vT.x, 0, vT.y, 1.2);
    t3.spawnArgusShot(argus.x, argus.y, 0.0, aT.x, aT.y, 0.0);
    t3.spawnArgusFaraday(argus.x, 0, argus.y, 1.65);
  } else if (plate === 'xenovir_t3') {
    const bombard = groundAt(255, 538);
    const cantor = groundAt(1060, 448);
    const i0 = groundAt(508, 292);
    const i1 = groundAt(428, 528);
    const cT = groundAt(910, 462);
    t3.spawnBombardShot(bombard.x, bombard.y, 0.0, i0.x, i0.y);
    t3.spawnBombardShot(bombard.x + 0.15, bombard.y + 0.08, 0.0, i1.x, i1.y);
    t3.spawnBombardImpact(i0.x, 0, i0.y, 1.05);
    t3.spawnBombardImpact(i1.x, 0, i1.y, 1.15);
    t3.spawnCantorShot(cantor.x, cantor.y, 0.0, cT.x, cT.y, 0.0);
    t3.spawnChoirResonance(cantor.x, 0, cantor.y, 2.55);
  }
}

async function stage(plate: PlateId): Promise<void> {
  await plateTextures.load();
  applyLook(plate);
  if (plate === 'axiom') {
    const d0 = airAt(210, 268, 1.15);
    const d1 = airAt(530, 214, 1.2);
    const t0 = groundAt(990, 392);
    const i0 = groundAt(368, 528);
    const i1 = groundAt(618, 392);
    await placeUnit(UnitKind.VectorDrone, d0.x, d0.y, yawToward(d0.x, d0.y, i0.x, i0.y), 'Attack', 0.42, 1.15);
    await placeUnit(UnitKind.VectorDrone, d1.x, d1.y, yawToward(d1.x, d1.y, i1.x, i1.y), 'Attack', 0.42, 1.2);
    await placeUnit(UnitKind.Tessera, t0.x, t0.y, -0.35, 'Attack', 0.34);
    const m0 = groundAt(848, 455);
    const m1 = groundAt(1148, 430);
    const m2 = groundAt(1210, 530);
    const m3 = groundAt(900, 575);
    await placeUnit(UnitKind.RazorMite, m0.x, m0.y, 0.4, 'Idle', 0.1);
    await placeUnit(UnitKind.RazorMite, m1.x, m1.y, -0.4, 'Idle', 0.1);
    await placeUnit(UnitKind.RazorMite, m2.x, m2.y, 2.2, 'Idle', 0.1);
    await placeUnit(UnitKind.RazorMite, m3.x, m3.y, 1.6, 'Idle', 0.1);
  } else if (plate === 'vanguard') {
    const ranger = groundAt(188, 548);
    const aegis = groundAt(668, 575);
    const valk = groundAt(1125, 545);
    await placeUnit(UnitKind.Ranger, ranger.x, ranger.y, 0.95, 'Attack', 0.42);
    await placeUnit(UnitKind.Aegis, aegis.x, aegis.y, 0.85, 'Attack', 0.36);
    await placeUnit(UnitKind.Valkyrie, valk.x, valk.y, 0.7, 'Attack', 0.38);
  } else if (plate === 'xenovir') {
    const nyx = groundAt(228, 538);
    const vesper = airAt(668, 248, 1.42);
    const maw = groundAt(1055, 538);
    await placeUnit(UnitKind.NyxLasher, nyx.x, nyx.y, 0.55, 'Attack', 0.42);
    await placeUnit(UnitKind.VesperSlinger, vesper.x, vesper.y, 0.1, 'Attack', 0.34, 1.42);
    await placeUnit(UnitKind.MawLeviathan, maw.x, maw.y, -0.35, 'Attack', 0.36);
  } else if (plate === 'turrets') {
    const bastion = groundAt(248, 455);
    const sentinel = groundAt(672, 355);
    const spine = groundAt(1128, 455);
    await placeBuilding('bastion', bastion.x, bastion.y, 0.7, 2.55);
    await placeBuilding('sentinel', sentinel.x, sentinel.y, 0.2, 2.35);
    await placeBuilding('spine', spine.x, spine.y, -0.25, 2.45);
  } else if (plate === 'status') {
    const ranger = groundAt(172, 558);
    const valk = groundAt(432, 618);
    const aegis = groundAt(792, 598);
    const drone = airAt(1168, 332, 0.82);
    await placeUnit(UnitKind.Ranger, ranger.x, ranger.y, 0.15, 'Idle', 0.18);
    await placeUnit(UnitKind.Valkyrie, valk.x, valk.y, 0.05, 'Idle', 0.18);
    await placeUnit(UnitKind.Aegis, aegis.x, aegis.y, 0.02, 'Idle', 0.18);
    await placeUnit(UnitKind.VectorDrone, drone.x, drone.y, -0.1, 'Idle', 0.18, 0.82);
  } else if (plate === 'axiom_t3') {
    const obelisk = groundAt(248, 455);
    const warden = groundAt(672, 455);
    const weaver = groundAt(1108, 500);
    await placeUnit(UnitKind.PrismObelisk, obelisk.x, obelisk.y, 0.45, 'Attack', 0.34);
    await placeUnit(UnitKind.SanctumWarden, warden.x, warden.y, 0.05, 'Idle', 0.2);
    await placeUnit(UnitKind.NaniteWeaver, weaver.x, weaver.y, 0.35, 'Attack', 0.3);
  } else if (plate === 'vanguard_t3') {
    const vulcan = groundAt(268, 545);
    const argus = groundAt(1068, 545);
    await placeUnit(UnitKind.Vulcan, vulcan.x, vulcan.y, 0.85, 'Attack', 0.34);
    await placeUnit(UnitKind.Argus, argus.x, argus.y, -0.55, 'Attack', 0.3);
  } else {
    const bombard = groundAt(255, 538);
    const cantor = groundAt(1060, 448);
    await placeUnit(UnitKind.UmbraBombard, bombard.x, bombard.y, 0.7, 'Attack', 0.32);
    await placeUnit(UnitKind.VeilCantor, cantor.x, cantor.y, -0.2, 'Attack', 0.3);
  }
  if (maskOnly) {
    vfx.clear();
    t3.clear();
    applySilhouetteMask();
  } else {
    firePlate(plate);
  }
}

function applySilhouetteMask(): void {
  floor.visible = false;
  scene.background = new THREE.Color(0x000000);
  scene.fog = null;
  const white = new THREE.MeshBasicMaterial({ color: 0xffffff });
  scene.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || mesh === floor) return;
    mesh.material = white;
    mesh.castShadow = false;
    mesh.receiveShadow = false;
  });
}

const params = new URLSearchParams(window.location.search);
const plate = (params.get('plate') || 'axiom') as PlateId;
const maskOnly = params.get('mask') === '1';
camera.layers.enable(0);
camera.layers.enable(1);

let last = performance.now();
let retrigger = 0;
function frame(now: number): void {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  retrigger += dt;
  if (retrigger > 1.2) {
    retrigger = 0;
    vfx.clearTransient();
    t3.clear();
    if (!maskOnly) firePlate(plate);
  }
  vfx.step(dt);
  t3.step(dt);
  if (maskOnly) {
    renderer.render(scene, camera);
  } else {
    // Plasma stays on layer 1 with toneMapped=false so ACES does not wash cyan
    // to white, while claw trails, Maw rings, and impacts keep scene bloom.
    camera.layers.enable(0);
    camera.layers.enable(1);
    composer.render();
  }
  requestAnimationFrame(frame);
}

stage(plate).then(() => {
  (window as unknown as { __vfxReady: boolean }).__vfxReady = true;
  requestAnimationFrame(frame);
}).catch((err) => {
  console.error(err);
  (window as unknown as { __vfxError: string }).__vfxError = String(err);
});
