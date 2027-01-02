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
import { setPlateFxView } from './renderer/plateVfx/plateFxPool';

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
  ctx.fillStyle = '#3a4450';
  ctx.fillRect(0, 0, 512, 512);
  ctx.strokeStyle = '#222a33';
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

const hemiLight = new THREE.HemisphereLight(0xc9d8ea, 0x3a342c, 0.82);
scene.add(hemiLight);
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
  new THREE.MeshStandardMaterial({ map: makeTileFloor(), color: 0xe4e8ee, roughness: 0.62, metalness: 0.06 }),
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

function posedBox(root: THREE.Object3D): THREE.Box3 {
  root.updateMatrixWorld(true);
  root.traverse((obj) => {
    const mesh = obj as THREE.SkinnedMesh;
    if (mesh.isSkinnedMesh) mesh.skeleton.update();
  });
  return new THREE.Box3().setFromObject(root, true);
}

function fitWidth(root: THREE.Object3D, width: number): void {
  const box = posedBox(root);
  const size = new THREE.Vector3();
  box.getSize(size);
  const current = Math.max(size.x, size.z, 0.001);
  root.scale.multiplyScalar(width / current);
  const fitted = posedBox(root);
  root.position.y -= fitted.min.y;
}

function unitWidth(kind: number): number {
  const kindMul = KIND_SCALE[plate]?.[kind] ?? 1;
  return (PREVIEW_WIDTH[kind] ?? 1.6) * PLATE_SCALE[plate] * kindMul;
}

const projectPoint = new THREE.Vector3();

function projectScreen(x: number, y: number, z: number): { sx: number; sy: number } {
  camera.updateMatrixWorld(true);
  projectPoint.set(x, y, z).project(camera);
  return {
    sx: (projectPoint.x + 1) * 0.5 * PLATE_W,
    sy: (1 - projectPoint.y) * 0.5 * PLATE_H,
  };
}

function clampStep(v: number, limit: number): number {
  return Math.max(-limit, Math.min(limit, v));
}

function boxAnchor(wrap: THREE.Object3D, feet: boolean): { sx: number; sy: number; y: number } {
  wrap.updateMatrixWorld(true);
  const box = posedBox(wrap);
  const cx = (box.min.x + box.max.x) * 0.5;
  const cy = feet ? box.min.y : (box.min.y + box.max.y) * 0.5;
  const cz = (box.min.z + box.max.z) * 0.5;
  const center = projectScreen(cx, cy, cz);
  let lowest = center.sy;
  if (feet) {
    for (const x of [box.min.x, box.max.x]) {
      for (const z of [box.min.z, box.max.z]) {
        lowest = Math.max(lowest, projectScreen(x, box.min.y, z).sy);
      }
    }
  }
  return { sx: center.sx, sy: lowest, y: cy };
}

function screenSlope(wrap: THREE.Object3D, feet: boolean): { sxPerX: number; syPerZ: number; syPerY: number } {
  const base = boxAnchor(wrap, feet);
  wrap.position.x += 0.2;
  const px = boxAnchor(wrap, feet);
  wrap.position.x -= 0.2;
  wrap.position.z += 0.2;
  const pz = boxAnchor(wrap, feet);
  wrap.position.z -= 0.2;
  wrap.position.y += 0.2;
  const py = boxAnchor(wrap, feet);
  wrap.position.y -= 0.2;
  return {
    sxPerX: (px.sx - base.sx) / 0.2 || 40,
    syPerZ: (pz.sy - base.sy) / 0.2 || 18,
    syPerY: (py.sy - base.sy) / 0.2 || -18,
  };
}

function alignGround(wrap: THREE.Object3D, sx: number, sy: number): void {
  for (let i = 0; i < 10; i++) {
    const cur = boxAnchor(wrap, true);
    const dx = sx - cur.sx;
    const dy = sy - cur.sy;
    if (Math.abs(dx) < 1.2 && Math.abs(dy) < 1.2) break;
    const slope = screenSlope(wrap, true);
    wrap.position.x += clampStep(dx / slope.sxPerX, 2.2);
    wrap.position.z += clampStep(dy / slope.syPerZ, 2.2);
  }
}

function airAnchor(wrap: THREE.Object3D): { sx: number; sy: number } {
  wrap.updateMatrixWorld(true);
  const box = posedBox(wrap);
  const cx = (box.min.x + box.max.x) * 0.5;
  const cy = (box.min.y + box.max.y) * 0.5;
  const cz = (box.min.z + box.max.z) * 0.5;
  return projectScreen(cx, cy, cz);
}

function airSlope(wrap: THREE.Object3D): { sxPerX: number; syPerY: number; syPerZ: number } {
  const base = airAnchor(wrap);
  wrap.position.x += 0.2;
  const px = airAnchor(wrap);
  wrap.position.x -= 0.2;
  wrap.position.y += 0.2;
  const py = airAnchor(wrap);
  wrap.position.y -= 0.2;
  wrap.position.z += 0.2;
  const pz = airAnchor(wrap);
  wrap.position.z -= 0.2;
  return {
    sxPerX: (px.sx - base.sx) / 0.2 || 40,
    syPerY: (py.sy - base.sy) / 0.2 || -18,
    syPerZ: (pz.sy - base.sy) / 0.2 || 12,
  };
}

function alignAir(wrap: THREE.Object3D, sx: number, sy: number): void {
  for (let i = 0; i < 10; i++) {
    const cur = airAnchor(wrap);
    const dx = sx - cur.sx;
    const dy = sy - cur.sy;
    if (Math.abs(dx) < 1.2 && Math.abs(dy) < 1.2) break;
    const slope = airSlope(wrap);
    wrap.position.x += clampStep(dx / slope.sxPerX, 1.6);
    wrap.position.y += clampStep(dy / slope.syPerY, 0.7);
    wrap.position.z += clampStep(dy / slope.syPerZ, 0.45);
  }
}

async function placeUnit(kind: number, x: number, z: number, yaw: number, pose: 'Idle' | 'Attack' = 'Attack', poseTime = 0.28, lift = 0): Promise<THREE.Group> {
  const loaded = await loadModel(MODEL_PATHS[kind]);
  const root = loaded.root;
  poseUnit(root, loaded.animations, pose, poseTime);
  fitWidth(root, unitWidth(kind));
  const wrap = new THREE.Group();
  wrap.add(root);
  wrap.position.set(x, lift, z);
  wrap.rotation.y = yaw;
  wrap.userData.stageKey = '';
  wrap.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh) {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
    }
  });
  scene.add(wrap);
  return wrap;
}

async function placeGroundUnit(key: string, kind: number, sx: number, sy: number, yaw: number, pose: 'Idle' | 'Attack' = 'Attack', poseTime = 0.28): Promise<void> {
  const p = groundAt(sx, sy);
  const wrap = await placeUnit(kind, p.x, p.y, yaw, pose, poseTime, 0);
  wrap.userData.stageKey = key;
  alignGround(wrap, sx, sy);
  remember(key, wrap, false);
}

async function placeAirUnit(key: string, kind: number, sx: number, sy: number, yaw: number, pose: 'Idle' | 'Attack' = 'Attack', poseTime = 0.28, lift = 0.8): Promise<void> {
  const p = airAt(sx, sy, lift);
  const wrap = await placeUnit(kind, p.x, p.y, yaw, pose, poseTime, lift);
  wrap.userData.stageKey = key;
  alignAir(wrap, sx, sy);
  remember(key, wrap, true);
}

interface Placed {
  x: number;
  z: number;
  h: number;
  sx: number;
  sy: number;
}

const placed = new Map<string, Placed>();

function remember(key: string, wrap: THREE.Object3D, air: boolean): void {
  const anchor = air ? airAnchor(wrap) : boxAnchor(wrap, true);
  placed.set(key, {
    x: wrap.position.x,
    z: wrap.position.z,
    h: air ? wrap.position.y + 0.55 : 0,
    sx: anchor.sx,
    sy: anchor.sy,
  });
}

function screenBounds(wrap: THREE.Object3D): { x0: number; y0: number; x1: number; y1: number; sx: number; sy: number } {
  const box = posedBox(wrap);
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (const x of [box.min.x, box.max.x]) {
    for (const y of [box.min.y, box.max.y]) {
      for (const z of [box.min.z, box.max.z]) {
        const p = projectScreen(x, y, z);
        x0 = Math.min(x0, p.sx);
        y0 = Math.min(y0, p.sy);
        x1 = Math.max(x1, p.sx);
        y1 = Math.max(y1, p.sy);
      }
    }
  }
  return { x0, y0, x1, y1, sx: (x0 + x1) * 0.5, sy: y1 };
}

function at(key: string): Placed {
  const hit = placed.get(key);
  if (!hit) throw new Error(`missing staged unit ${key}`);
  return hit;
}

async function placeBuildingAt(key: string, sx: number, sy: number, yaw: number, width: number): Promise<void> {
  const root = (await loadModel(BUILDING_PATHS[key])).root;
  fitWidth(root, width * PLATE_SCALE[plate]);
  const p = groundAt(sx, sy);
  const wrap = new THREE.Group();
  wrap.add(root);
  wrap.position.set(p.x, 0, p.y);
  wrap.rotation.y = yaw;
  wrap.userData.stageKey = key;
  scene.add(wrap);
  alignGround(wrap, sx, sy);
  remember(key, wrap, false);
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
    fov: 33, cam: [0.04, 11.4, 15.8], look: [0.0, 0.18, 0.15], exposure: 1.1,
    bloom: [0.34, 0.28, 0.7], bg: 0x1a1e24, sun: 0xfff1dc, fill: 0x8ec4ff,
    sunIntensity: 2.25, fillIntensity: 0.52, hemi: 0.8, grade: [0.01, 1.03, 1.05, 0.1],
  },
  axiom: {
    fov: 34, cam: [0.0, 12.4, 15.4], look: [0.0, 0.08, 0.0], exposure: 1.08,
    bloom: [0.32, 0.26, 0.72], bg: 0x12161c, sun: 0xe8f2ff, fill: 0x7eb8ff,
    sunIntensity: 2.2, fillIntensity: 0.55, hemi: 0.82, grade: [0.01, 1.02, 1.05, -0.04],
  },
  xenovir: {
    fov: 34, cam: [0.0, 11.8, 15.8], look: [0.0, 0.12, 0.08], exposure: 1.08,
    bloom: [0.3, 0.24, 0.74], bg: 0x10141a, sun: 0xe4e8f4, fill: 0x9a7cff,
    sunIntensity: 2.15, fillIntensity: 0.54, hemi: 0.78, grade: [0.01, 1.02, 1.07, -0.02],
  },
  turrets: {
    fov: 33, cam: [0.0, 11.6, 15.6], look: [0.0, 0.14, 0.1], exposure: 1.08,
    bloom: [0.34, 0.28, 0.7], bg: 0x14181e, sun: 0xfff1dc, fill: 0x8ec4ff,
    sunIntensity: 2.2, fillIntensity: 0.52, hemi: 0.8, grade: [0.01, 1.03, 1.05, 0.08],
  },
  status: {
    fov: 32, cam: [0.0, 11.2, 16.2], look: [0.0, 0.16, 0.1], exposure: 1.03,
    bloom: [0.3, 0.24, 0.74], bg: 0x14181e, sun: 0xf2f6ff, fill: 0x8ec4ff,
    sunIntensity: 2.15, fillIntensity: 0.52, hemi: 0.82, grade: [0.01, 1.02, 1.05, -0.02],
  },
  axiom_t3: {
    fov: 33, cam: [0.0, 11.8, 15.8], look: [0.0, 0.12, 0.0], exposure: 1.02,
    bloom: [0.34, 0.28, 0.68], bg: 0x12161c, sun: 0xe8f2ff, fill: 0x7eb8ff,
    sunIntensity: 2.2, fillIntensity: 0.55, hemi: 0.82, grade: [0.01, 1.02, 1.05, -0.06],
  },
  vanguard_t3: {
    fov: 33, cam: [0.04, 11.4, 16.0], look: [0.0, 0.16, 0.08], exposure: 1.1,
    bloom: [0.36, 0.3, 0.66], bg: 0x1a1814, sun: 0xffe2c0, fill: 0xffc48a,
    sunIntensity: 2.3, fillIntensity: 0.5, hemi: 0.76, grade: [0.012, 1.04, 1.07, 0.16],
  },
  xenovir_t3: {
    fov: 34, cam: [0.0, 11.6, 15.8], look: [0.0, 0.12, 0.0], exposure: 1.04,
    bloom: [0.34, 0.28, 0.68], bg: 0x10141a, sun: 0xe4e8f4, fill: 0xb07cff,
    sunIntensity: 2.1, fillIntensity: 0.54, hemi: 0.78, grade: [0.01, 1.02, 1.08, 0.0],
  },
};

const PLATE_SCALE: Record<PlateId, number> = {
  vanguard: 1.12,
  axiom: 1.18,
  xenovir: 1.22,
  turrets: 1.16,
  status: 1.06,
  axiom_t3: 1.14,
  vanguard_t3: 1.10,
  xenovir_t3: 1.16,
};

const KIND_SCALE: Partial<Record<PlateId, Partial<Record<number, number>>>> = {
  axiom: {
    [UnitKind.VectorDrone]: 1.28,
    [UnitKind.Tessera]: 0.78,
    [UnitKind.RazorMite]: 1.08,
  },
  xenovir: {
    [UnitKind.NyxLasher]: 1.52,
    [UnitKind.VesperSlinger]: 1.28,
    [UnitKind.MawLeviathan]: 1.48,
  },
  vanguard: {
    [UnitKind.Ranger]: 1.14,
    [UnitKind.Aegis]: 1.18,
    [UnitKind.Valkyrie]: 1.14,
  },
  status: {
    [UnitKind.Ranger]: 1.08,
    [UnitKind.Valkyrie]: 1.22,
    [UnitKind.Aegis]: 1.18,
    [UnitKind.VectorDrone]: 1.62,
  },
  axiom_t3: {
    [UnitKind.PrismObelisk]: 1.06,
    [UnitKind.SanctumWarden]: 1.18,
    [UnitKind.NaniteWeaver]: 1.12,
  },
  xenovir_t3: {
    [UnitKind.UmbraBombard]: 1.48,
    [UnitKind.VeilCantor]: 1.22,
  },
  vanguard_t3: {
    [UnitKind.Vulcan]: 1.12,
    [UnitKind.Argus]: 1.14,
  },
};

interface PlateStage {
  actors: Array<{
    key: string;
    kind?: number;
    building?: string;
    width?: number;
    sx: number;
    sy: number;
    yaw: number;
    pose?: 'Idle' | 'Attack';
    poseTime?: number;
    air?: boolean;
    lift?: number;
  }>;
  targets: Record<string, [number, number]>;
}

const PLATE_STAGE: Record<PlateId, PlateStage> = {
  axiom: {
    actors: [
      { key: 'd0', kind: UnitKind.VectorDrone, sx: 248, sy: 318, yaw: 0.58, pose: 'Attack', poseTime: 0.42, air: true, lift: 0.92 },
      { key: 'd1', kind: UnitKind.VectorDrone, sx: 502, sy: 222, yaw: 0.68, pose: 'Attack', poseTime: 0.42, air: true, lift: 0.98 },
      { key: 'tessera', kind: UnitKind.Tessera, sx: 1022, sy: 428, yaw: -0.12, pose: 'Attack', poseTime: 0.34 },
      { key: 'mite0', kind: UnitKind.RazorMite, sx: 792, sy: 292, yaw: 0.42, pose: 'Idle', poseTime: 0.1 },
      { key: 'mite1', kind: UnitKind.RazorMite, sx: 1236, sy: 342, yaw: -0.38, pose: 'Idle', poseTime: 0.1 },
      { key: 'mite2', kind: UnitKind.RazorMite, sx: 1082, sy: 502, yaw: 2.05, pose: 'Idle', poseTime: 0.1 },
      { key: 'mite3', kind: UnitKind.RazorMite, sx: 882, sy: 282, yaw: 1.48, pose: 'Idle', poseTime: 0.1 },
    ],
    targets: { i0: [413, 576], i1: [604, 425], i2: [798, 418] },
  },
  vanguard: {
    actors: [
      { key: 'ranger', kind: UnitKind.Ranger, sx: 248, sy: 548, yaw: 1.12, pose: 'Attack', poseTime: 0.42 },
      { key: 'aegis', kind: UnitKind.Aegis, sx: 648, sy: 612, yaw: 1.02, pose: 'Attack', poseTime: 0.36 },
      { key: 'valk', kind: UnitKind.Valkyrie, sx: 1092, sy: 548, yaw: 0.92, pose: 'Attack', poseTime: 0.38 },
    ],
    targets: { rT: [408, 421], aT: [859, 433], vT: [1222, 322] },
  },
  xenovir: {
    actors: [
      { key: 'nyx', kind: UnitKind.NyxLasher, sx: 278, sy: 532, yaw: 0.78, pose: 'Attack', poseTime: 0.42 },
      { key: 'vesper', kind: UnitKind.VesperSlinger, sx: 672, sy: 248, yaw: 0.04, pose: 'Attack', poseTime: 0.34, air: true, lift: 1.55 },
      { key: 'maw', kind: UnitKind.MawLeviathan, sx: 1048, sy: 542, yaw: -0.48, pose: 'Attack', poseTime: 0.36 },
    ],
    targets: {
      claw: [248, 638],
      i0: [518, 498],
      i1: [538, 638],
      i2: [778, 638],
      mawT: [858, 498],
      o0: [437, 207],
      o1: [553, 263],
      o2: [813, 436],
      o3: [839, 310],
    },
  },
  turrets: {
    actors: [
      { key: 'bastion', building: 'bastion', width: 3.35, sx: 278, sy: 548, yaw: 0.82 },
      { key: 'sentinel', building: 'sentinel', width: 3.15, sx: 678, sy: 528, yaw: 0.08 },
      { key: 'spine', building: 'spine', width: 3.25, sx: 1102, sy: 518, yaw: -0.28 },
    ],
    targets: {
      bT: [494, 577],
      sT: [868, 642],
      p0: [923, 496],
      p1: [1031, 554],
      shell0: [425, 346],
      shell1: [468, 328],
      blob0: [1095, 217],
      blob1: [1008, 298],
    },
  },
  status: {
    actors: [
      { key: 'ranger', kind: UnitKind.Ranger, sx: 180, sy: 580, yaw: 0.18, pose: 'Idle', poseTime: 0.18 },
      { key: 'valk', kind: UnitKind.Valkyrie, sx: 490, sy: 620, yaw: 0.08, pose: 'Idle', poseTime: 0.18 },
      { key: 'aegis', kind: UnitKind.Aegis, sx: 828, sy: 580, yaw: 0.04, pose: 'Idle', poseTime: 0.18 },
      { key: 'drone', kind: UnitKind.VectorDrone, sx: 1140, sy: 358, yaw: 0.92, pose: 'Idle', poseTime: 0.18, air: true, lift: 1.12 },
    ],
    targets: {},
  },
  axiom_t3: {
    actors: [
      { key: 'obelisk', kind: UnitKind.PrismObelisk, sx: 198, sy: 492, yaw: 0.38, pose: 'Attack', poseTime: 0.34 },
      { key: 'warden', kind: UnitKind.SanctumWarden, sx: 672, sy: 512, yaw: 0.02, pose: 'Idle', poseTime: 0.2 },
      { key: 'weaver', kind: UnitKind.NaniteWeaver, sx: 1104, sy: 548, yaw: 0.22, pose: 'Attack', poseTime: 0.3 },
    ],
    targets: { oT: [348, 655], wT: [969, 442] },
  },
  vanguard_t3: {
    actors: [
      { key: 'vulcan', kind: UnitKind.Vulcan, sx: 278, sy: 568, yaw: 0.98, pose: 'Attack', poseTime: 0.34 },
      { key: 'argus', kind: UnitKind.Argus, sx: 1082, sy: 568, yaw: -0.55, pose: 'Attack', poseTime: 0.3 },
    ],
    targets: { vT: [640, 530], aT: [1031, 383] },
  },
  xenovir_t3: {
    actors: [
      { key: 'bombard', kind: UnitKind.UmbraBombard, sx: 278, sy: 542, yaw: 0.88, pose: 'Attack', poseTime: 0.32 },
      { key: 'cantor', kind: UnitKind.VeilCantor, sx: 1068, sy: 560, yaw: -0.18, pose: 'Attack', poseTime: 0.3 },
    ],
    targets: { i0: [590, 430], i1: [520, 575], cT: [810, 420] },
  },
};

function tgt(name: string): { x: number; y: number } {
  const hit = PLATE_STAGE[plate].targets[name];
  if (!hit) throw new Error(`missing target ${name}`);
  return groundAt(hit[0], hit[1]);
}

function tgtAir(name: string, height: number): { x: number; y: number; h: number } {
  const hit = PLATE_STAGE[plate].targets[name];
  if (!hit) throw new Error(`missing target ${name}`);
  return airAt(hit[0], hit[1], height);
}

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
  scene.fog = new THREE.FogExp2(look.bg, 0.018);
  sun.color.setHex(look.sun);
  fill.color.setHex(look.fill);
  sun.intensity = look.sunIntensity;
  fill.intensity = look.fillIntensity;
  hemiLight.intensity = look.hemi;
  gradePass.uniforms.uLift.value = look.grade[0];
  gradePass.uniforms.uGain.value = look.grade[1];
  gradePass.uniforms.uSat.value = look.grade[2];
  gradePass.uniforms.uTemp.value = look.grade[3];
}

function firePlate(plate: PlateId): void {
  if (plate === 'axiom') {
    const d0 = at('d0');
    const d1 = at('d1');
    const t0 = at('tessera');
    const i0 = tgt('i0');
    const i1 = tgt('i1');
    const i2 = tgt('i2');
    vfx.spawnVectorShot(d0.x, d0.z, d0.h, i0.x, i0.y, 0.0);
    vfx.spawnGoldOrbitsPublic(d0.x, d0.h + 0.18, d0.z, 1.55, 1.1);
    vfx.spawnVectorShot(d1.x, d1.z, d1.h, i1.x, i1.y, 0.0);
    vfx.spawnGoldOrbitsPublic(d1.x, d1.h + 0.18, d1.z, 1.55, 1.1);
    vfx.spawnTesseraShot(t0.x, t0.z, 0.0, i2.x, i2.y, 0.0);
    vfx.spawnTesseraAura(t0.x, 0, t0.z);
  } else if (plate === 'vanguard') {
    const ranger = at('ranger');
    const aegis = at('aegis');
    const valk = at('valk');
    const rT = tgt('rT');
    const aT = tgt('aT');
    const vT = tgt('vT');
    vfx.spawnRangerShot(ranger.x, ranger.z, 0.0, rT.x, rT.y, 0.0);
    vfx.spawnDashTrail(ranger.x - 0.35, ranger.z + 0.15, 0.0, ranger.x, ranger.z, 0.0);
    vfx.spawnAegisShot(aegis.x, aegis.z, 0.0, aT.x, aT.y, 0.0);
    vfx.spawnPhalanxPulse(aegis.x, 0.0, aegis.z, 2.15);
    vfx.spawnValkyrieShot(valk.x, valk.z, 0.0, vT.x, vT.y, 0.0);
  } else if (plate === 'xenovir') {
    const nyx = at('nyx');
    const vesper = at('vesper');
    const maw = at('maw');
    const claw = tgt('claw');
    const i0 = tgt('i0');
    const i1 = tgt('i1');
    const i2 = tgt('i2');
    const mawT = tgt('mawT');
    const o0 = tgtAir('o0', 0.92);
    const o1 = tgtAir('o1', 0.78);
    const o2 = tgtAir('o2', 1.05);
    const o3 = tgtAir('o3', 0.88);
    vfx.spawnNyxSlash(nyx.x, nyx.z, 0.0, claw.x, claw.y, 0.0);
    vfx.spawnPlateBillboardPublic('clawTrail', (nyx.x + claw.x) * 0.5 - 0.2, 1.05, (nyx.z + claw.y) * 0.5, 4.4, 0.7);
    vfx.spawnVesperShot(vesper.x, vesper.z, vesper.h);
    vfx.spawnVesperImpact(i0.x, 0, i0.y, 1.35);
    vfx.spawnVesperImpact(i1.x, 0, i1.y, 1.25);
    vfx.spawnVesperImpact(i2.x, 0, i2.y, 1.35);
    vfx.spawnMawShot(maw.x, maw.z, 0.0, mawT.x, mawT.y, 0.0);
    vfx.spawnPlateDecalPublic('mawRing', maw.x - 0.72, maw.z, 0, 3.15, 1.0);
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
    const bastion = at('bastion');
    const sentinel = at('sentinel');
    const spine = at('spine');
    const bT = tgt('bT');
    const sT = tgt('sT');
    const p0 = tgt('p0');
    const p1 = tgt('p1');
    const shell0 = tgtAir('shell0', 0.85);
    const shell1 = tgtAir('shell1', 0.75);
    const blob0 = tgtAir('blob0', 1.05);
    const blob1 = tgtAir('blob1', 0.95);
    vfx.spawnBastionShot(bastion.x, bastion.z, 0.0, bT.x, bT.y);
    vfx.spawnBastionImpact(bT.x, 0, bT.y, 1.25);
    vfx.spawnSentinelShot(sentinel.x, sentinel.z, 0.0, sT.x, sT.y, 0.0);
    vfx.spawnSpineShot(spine.x, spine.z, 0.0);
    vfx.spawnSpineImpact(p0.x, 0, p0.y, 0.75);
    vfx.spawnSpineImpact(p1.x, 0, p1.y, 0.75);
    writeProj(0, 21, PROJ_KIND_BASTION, shell0.x, shell0.h, shell0.y, shell0.x - 0.3, shell0.h - 0.2, shell0.y + 0.1);
    writeProj(1, 22, PROJ_KIND_BASTION, shell1.x, shell1.h, shell1.y, shell1.x - 0.3, shell1.h - 0.2, shell1.y + 0.1);
    writeProj(2, 23, PROJ_KIND_SPINE, blob0.x, blob0.h, blob0.y, blob0.x + 0.2, blob0.h - 0.2, blob0.y + 0.15);
    writeProj(3, 24, PROJ_KIND_SPINE, blob1.x, blob1.h, blob1.y, blob1.x + 0.2, blob1.h - 0.2, blob1.y + 0.15);
    vfx.syncProjectiles(projBuf, 4, 1);
  } else if (plate === 'status') {
    const ranger = at('ranger');
    const valk = at('valk');
    const aegis = at('aegis');
    const drone = at('drone');
    writeStatusUnit(statusBuf, 0, 1, UnitKind.Ranger, ranger.x, ranger.z, 0.62, 0, true, 0);
    writeStatusUnit(statusBuf, 1, 2, UnitKind.Valkyrie, valk.x, valk.z, 0.82, STATUS_SLOW | STATUS_DOT, false, 0);
    writeStatusUnit(statusBuf, 2, 3, UnitKind.Aegis, aegis.x, aegis.z, 0.92, STATUS_PHALANX, true, 0);
    writeStatusUnit(statusBuf, 3, 4, UnitKind.VectorDrone, drone.x, drone.z, 0.62, 0, true, 0);
    vfx.syncStatus(statusBuf, 4, 1, performance.now() / 1000);
    vfx.spawnGoldOrbitsPublic(drone.x, drone.h, drone.z, 1.22, 1.0);
  } else if (plate === 'axiom_t3') {
    const obelisk = at('obelisk');
    const warden = at('warden');
    const weaver = at('weaver');
    const oT = tgt('oT');
    const wT = tgt('wT');
    t3.spawnObeliskShot(obelisk.x, obelisk.z, 0.0, oT.x, oT.y, 0.0);
    t3.spawnWardenSanctuary(warden.x, 0, warden.z, 2.7);
    t3.spawnWeaverShot(weaver.x, weaver.z, 0.0, wT.x, wT.y, 0.0);
    t3.spawnWeaverEmp(weaver.x, 0, weaver.z, 2.45);
  } else if (plate === 'vanguard_t3') {
    const vulcan = at('vulcan');
    const argus = at('argus');
    const vT = tgt('vT');
    const aT = tgt('aT');
    t3.spawnVulcanShot(vulcan.x, vulcan.z, 0.0, vT.x, vT.y);
    t3.spawnVulcanImpact(vT.x, 0, vT.y, 1.2);
    t3.spawnArgusShot(argus.x, argus.z, 0.0, aT.x, aT.y, 0.0);
    t3.spawnArgusFaraday(argus.x, 0, argus.z, 2.15);
  } else if (plate === 'xenovir_t3') {
    const bombard = at('bombard');
    const cantor = at('cantor');
    const i0 = tgt('i0');
    const i1 = tgt('i1');
    const cT = tgt('cT');
    t3.spawnBombardShot(bombard.x, bombard.z, 0.0, i0.x, i0.y);
    t3.spawnBombardShot(bombard.x + 0.15, bombard.z + 0.08, 0.0, i1.x, i1.y);
    t3.spawnBombardImpact(i0.x, 0, i0.y, 1.15);
    t3.spawnBombardImpact(i1.x, 0, i1.y, 1.25);
    t3.spawnCantorShot(cantor.x, cantor.z, 0.0, cT.x, cT.y, 0.0);
    t3.spawnChoirResonance(cantor.x, 0, cantor.z, 2.45);
  }
}

async function stage(plate: PlateId): Promise<void> {
  placed.clear();
  await plateTextures.load();
  applyLook(plate);
  setPlateFxView(camera.position.x, camera.position.y, camera.position.z);
  vfx.setPreviewBoost(plate === 'status');
  for (const actor of PLATE_STAGE[plate].actors) {
    if (actor.building) {
      await placeBuildingAt(actor.key, actor.sx, actor.sy, actor.yaw, actor.width ?? 2.7);
    } else if (actor.air) {
      await placeAirUnit(actor.key, actor.kind!, actor.sx, actor.sy, actor.yaw, actor.pose ?? 'Attack', actor.poseTime ?? 0.28, actor.lift ?? 0.8);
    } else {
      await placeGroundUnit(actor.key, actor.kind!, actor.sx, actor.sy, actor.yaw, actor.pose ?? 'Attack', actor.poseTime ?? 0.28);
    }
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
  setPlateFxView(camera.position.x, camera.position.y, camera.position.z);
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
  const anchors: Record<string, { sx: number; sy: number; x: number; z: number }> = {};
  const bounds: Record<string, { x0: number; y0: number; x1: number; y1: number; sx: number; sy: number }> = {};
  for (const actor of PLATE_STAGE[plate].actors) {
    const p = placed.get(actor.key);
    if (!p) continue;
    anchors[actor.key] = { sx: Math.round(p.sx), sy: Math.round(p.sy), x: p.x, z: p.z };
    const wrap = scene.children.find((child) => child.userData.stageKey === actor.key);
    if (wrap) bounds[actor.key] = screenBounds(wrap);
  }
  (window as unknown as { __vfxReady: boolean; __vfxAnchors: typeof anchors; __vfxBounds: typeof bounds }).__vfxAnchors = anchors;
  (window as unknown as { __vfxBounds: typeof bounds }).__vfxBounds = bounds;
  (window as unknown as { __vfxReady: boolean }).__vfxReady = true;
  requestAnimationFrame(frame);
}).catch((err) => {
  console.error(err);
  (window as unknown as { __vfxError: string }).__vfxError = String(err);
});
