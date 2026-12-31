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
  [UnitKind.Valkyrie]: 3.05,
  [UnitKind.VectorDrone]: 2.15,
  [UnitKind.Tessera]: 2.45,
  [UnitKind.RazorMite]: 1.05,
  [UnitKind.NyxLasher]: 2.2,
  [UnitKind.VesperSlinger]: 2.55,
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
  tex.repeat.set(6, 4);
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
  new THREE.PlaneGeometry(28, 18),
  new THREE.MeshStandardMaterial({ map: makeTileFloor(), color: 0xb8c0c8, roughness: 0.48, metalness: 0.18 }),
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
    fov: 32, cam: [0.1, 5.2, 10.6], look: [0.1, 0.95, 0.05], exposure: 1.12,
    bloom: [0.36, 0.3, 0.68], bg: 0x141820, sun: 0xfff1dc, fill: 0x8ec4ff,
    sunIntensity: 2.45, fillIntensity: 0.55, hemi: 0.78, grade: [0.01, 1.04, 1.08, 0.18],
  },
  axiom: {
    fov: 32, cam: [0.05, 5.4, 10.8], look: [0.0, 0.9, 0.0], exposure: 1.08,
    bloom: [0.38, 0.32, 0.66], bg: 0x10161e, sun: 0xe8f2ff, fill: 0x7eb8ff,
    sunIntensity: 2.3, fillIntensity: 0.62, hemi: 0.8, grade: [0.0, 1.02, 1.12, -0.12],
  },
  xenovir: {
    fov: 32, cam: [0.0, 5.3, 10.6], look: [0.0, 0.95, 0.05], exposure: 1.08,
    bloom: [0.3, 0.26, 0.74], bg: 0x0c1018, sun: 0xe4e8f4, fill: 0x9a7cff,
    sunIntensity: 2.2, fillIntensity: 0.58, hemi: 0.74, grade: [0.0, 1.03, 1.14, -0.08],
  },
  turrets: {
    fov: 32, cam: [0.0, 5.0, 9.8], look: [0.0, 0.9, 0.1], exposure: 1.1,
    bloom: [0.36, 0.3, 0.68], bg: 0x121820, sun: 0xfff1dc, fill: 0x8ec4ff,
    sunIntensity: 2.4, fillIntensity: 0.55, hemi: 0.78, grade: [0.01, 1.03, 1.08, 0.1],
  },
  status: {
    fov: 31, cam: [0.0, 5.2, 10.2], look: [0.0, 1.0, 0.0], exposure: 1.08,
    bloom: [0.3, 0.26, 0.74], bg: 0x121820, sun: 0xf2f6ff, fill: 0x8ec4ff,
    sunIntensity: 2.25, fillIntensity: 0.55, hemi: 0.8, grade: [0.0, 1.02, 1.1, -0.06],
  },
  axiom_t3: {
    fov: 32, cam: [0.05, 5.6, 11.2], look: [0.0, 0.85, 0.0], exposure: 1.08,
    bloom: [0.4, 0.32, 0.64], bg: 0x10161e, sun: 0xe8f2ff, fill: 0x7eb8ff,
    sunIntensity: 2.3, fillIntensity: 0.62, hemi: 0.8, grade: [0.0, 1.02, 1.12, -0.14],
  },
  vanguard_t3: {
    fov: 32, cam: [0.1, 5.4, 11.0], look: [0.05, 0.85, 0.05], exposure: 1.12,
    bloom: [0.4, 0.34, 0.62], bg: 0x161410, sun: 0xffe2c0, fill: 0xffc48a,
    sunIntensity: 2.5, fillIntensity: 0.5, hemi: 0.76, grade: [0.015, 1.05, 1.1, 0.28],
  },
  xenovir_t3: {
    fov: 32, cam: [0.0, 5.6, 11.2], look: [0.0, 0.85, 0.0], exposure: 1.08,
    bloom: [0.4, 0.32, 0.64], bg: 0x0c1018, sun: 0xe4e8f4, fill: 0xb07cff,
    sunIntensity: 2.15, fillIntensity: 0.6, hemi: 0.74, grade: [0.0, 1.03, 1.16, -0.04],
  },
};

function applyLook(plate: PlateId): void {
  const look = PLATE_LOOK[plate];
  camera.fov = look.fov;
  camera.updateProjectionMatrix();
  camera.position.set(...look.cam);
  camera.lookAt(...look.look);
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
    vfx.spawnVectorShot(-3.55, 0.15, 1.28, -3.15, -1.85, 0.0);
    vfx.spawnGoldOrbitsPublic(-3.55, 1.85, 0.15, 1.18, 1.1);
    vfx.spawnVectorShot(-1.55, -0.15, 1.18, -0.85, -2.05, 0.0);
    vfx.spawnGoldOrbitsPublic(-1.55, 1.75, -0.15, 1.18, 1.1);
    vfx.spawnTesseraShot(2.55, -0.15, 0.0, 1.35, -1.65, 0.0);
    vfx.spawnTesseraAura(2.55, 0, -0.15);
  } else if (plate === 'vanguard') {
    vfx.spawnRangerShot(-3.05, 0.15, 0.0, -0.75, 0.45, 0.0);
    vfx.spawnDashTrail(-3.65, -0.35, 0.0, -3.05, 0.15, 0.0);
    vfx.spawnAegisShot(0.05, 0.0, 0.0, 2.05, 0.45, 0.0);
    vfx.spawnPhalanxPulse(0.05, 0.0, 0.0, 2.55);
    vfx.spawnValkyrieShot(3.05, 0.05, 0.0, 5.15, 0.35, 0.0);
  } else if (plate === 'xenovir') {
    vfx.spawnNyxSlash(-3.15, 0.15, 0.0, -1.15, 0.75, 0.0);
    vfx.spawnVesperShot(0.05, 0.25, 0.0);
    vfx.spawnVesperImpact(-0.95, 0, 1.55, 1.25);
    vfx.spawnVesperImpact(0.15, 0, 1.85, 1.25);
    vfx.spawnVesperImpact(1.15, 0, 1.45, 1.25);
    vfx.spawnMawShot(3.15, 0.05, 0.0, 4.65, 0.45, 0.0);
    writeProj(0, 11, UnitKind.VesperSlinger, -0.7, 0.85, 0.95, -0.35, 0.45, 1.15);
    writeProj(1, 12, UnitKind.VesperSlinger, 0.15, 1.15, 0.9, 0.05, 0.55, 1.2);
    writeProj(2, 13, UnitKind.VesperSlinger, 0.95, 0.75, 0.92, 0.55, 0.35, 1.15);
    vfx.syncProjectiles(projBuf, 3, 1);
    vfx.spawnPlatePlasmaPublic(-0.7, 0.85, 0.95);
    vfx.spawnPlatePlasmaPublic(0.15, 1.15, 0.9);
    vfx.spawnPlatePlasmaPublic(0.95, 0.75, 0.92);
  } else if (plate === 'turrets') {
    vfx.spawnBastionShot(-3.35, 0.15, 0.0, -1.15, 2.25);
    vfx.spawnBastionImpact(-1.15, 0, 2.35, 1.45);
    vfx.spawnSentinelShot(0.05, 0.35, 0.0, 1.85, 2.55, 0.0);
    vfx.spawnSpineShot(3.35, 0.15, 0.0);
    vfx.spawnSpineImpact(2.05, 0, 1.25, 0.85);
    vfx.spawnSpineImpact(3.25, 0, 1.55, 0.85);
    writeProj(0, 21, PROJ_KIND_BASTION, -2.35, 0.85, 0.95, -2.85, 0.35, 1.05);
    writeProj(1, 22, PROJ_KIND_BASTION, -2.05, 1.15, 0.92, -2.65, 0.55, 1.05);
    writeProj(2, 23, PROJ_KIND_SPINE, 2.75, 0.85, 1.15, 3.15, 0.35, 1.35);
    writeProj(3, 24, PROJ_KIND_SPINE, 3.15, 1.15, 1.05, 3.4, 0.55, 1.3);
    vfx.syncProjectiles(projBuf, 4, 1);
  } else if (plate === 'status') {
    writeStatusUnit(statusBuf, 0, 1, UnitKind.Ranger, -3.45, 0.05, 0.38, 0, true, 0);
    writeStatusUnit(statusBuf, 1, 2, UnitKind.Valkyrie, -1.15, 0.0, 0.55, STATUS_SLOW | STATUS_DOT, false, 0);
    writeStatusUnit(statusBuf, 2, 3, UnitKind.Aegis, 1.2, -0.05, 0.52, STATUS_PHALANX, true, 0);
    writeStatusUnit(statusBuf, 3, 4, UnitKind.VectorDrone, 3.45, 0.1, 0.4, 0, true, 0);
    vfx.syncStatus(statusBuf, 4, 1, performance.now() / 1000);
    vfx.spawnGoldOrbitsPublic(3.45, 0.72, 0.1, 0.72, 1.0);
  } else if (plate === 'axiom_t3') {
    t3.spawnObeliskShot(-3.35, 0.15, 0.0, -1.35, -1.55, 0.0);
    t3.spawnWardenSanctuary(0.05, 0, 0.15, 1.95);
    t3.spawnWeaverShot(3.25, 0.05, 0.0, 4.55, 0.35, 0.0);
    t3.spawnWeaverEmp(3.25, 0, 0.05, 1.7);
  } else if (plate === 'vanguard_t3') {
    t3.spawnVulcanShot(-3.35, 0.15, 0.0, -0.35, 1.55);
    t3.spawnVulcanImpact(-0.15, 0, 1.35, 1.35);
    t3.spawnArgusShot(3.15, 0.05, 0.0, 1.55, 0.85, 0.0);
    t3.spawnArgusFaraday(3.15, 0, 0.05, 1.75);
  } else if (plate === 'xenovir_t3') {
    t3.spawnBombardShot(-3.25, 0.15, 0.0);
    t3.spawnBombardShot(-2.85, 0.35, 0.0);
    t3.spawnBombardImpact(-1.15, 0, 1.25, 1.15);
    t3.spawnBombardImpact(-0.15, 0, 1.55, 1.25);
    t3.spawnCantorShot(3.15, 0.05, 0.0, 1.85, 0.55, 0.0);
    t3.spawnChoirResonance(3.15, 0, 0.05, 1.85);
  }
}

async function stage(plate: PlateId): Promise<void> {
  await plateTextures.load();
  applyLook(plate);
  if (plate === 'axiom') {
    await placeUnit(UnitKind.VectorDrone, -3.55, 0.15, 0.55, 'Attack', 0.42, 1.28);
    await placeUnit(UnitKind.VectorDrone, -1.55, -0.15, 0.48, 'Attack', 0.42, 1.18);
    await placeUnit(UnitKind.Tessera, 2.55, -0.15, 0.22, 'Attack', 0.34);
    await placeUnit(UnitKind.RazorMite, 1.25, 1.05, 0.4, 'Idle', 0.1);
    await placeUnit(UnitKind.RazorMite, 3.45, 0.95, -0.4, 'Idle', 0.1);
    await placeUnit(UnitKind.RazorMite, 3.55, -0.75, 2.2, 'Idle', 0.1);
    await placeUnit(UnitKind.RazorMite, 1.35, -0.85, 1.6, 'Idle', 0.1);
  } else if (plate === 'vanguard') {
    await placeUnit(UnitKind.Ranger, -3.05, 0.15, 0.92, 'Attack', 0.42);
    await placeUnit(UnitKind.Aegis, 0.05, 0.0, 0.72, 'Attack', 0.36);
    await placeUnit(UnitKind.Valkyrie, 3.05, 0.05, 0.58, 'Attack', 0.38);
  } else if (plate === 'xenovir') {
    await placeUnit(UnitKind.NyxLasher, -3.15, 0.15, 0.78, 'Attack', 0.42);
    await placeUnit(UnitKind.VesperSlinger, 0.05, 0.25, 0.12, 'Attack', 0.34);
    await placeUnit(UnitKind.MawLeviathan, 3.15, 0.05, 0.62, 'Attack', 0.36);
  } else if (plate === 'turrets') {
    await placeBuilding('bastion', -3.35, 0.15, 0.62, 2.95);
    await placeBuilding('sentinel', 0.05, 0.35, 0.18, 2.75);
    await placeBuilding('spine', 3.35, 0.15, -0.12, 2.85);
  } else if (plate === 'status') {
    await placeUnit(UnitKind.Ranger, -3.45, 0.05, 0.22, 'Idle', 0.18);
    await placeUnit(UnitKind.Valkyrie, -1.15, 0.0, 0.08, 'Idle', 0.18);
    await placeUnit(UnitKind.Aegis, 1.2, -0.05, 0.05, 'Idle', 0.18);
    await placeUnit(UnitKind.VectorDrone, 3.45, 0.1, -0.08, 'Idle', 0.18, 0.55);
  } else if (plate === 'axiom_t3') {
    await placeUnit(UnitKind.PrismObelisk, -3.35, 0.15, 0.55, 'Attack', 0.34);
    await placeUnit(UnitKind.SanctumWarden, 0.05, 0.15, 0.08, 'Idle', 0.2);
    await placeUnit(UnitKind.NaniteWeaver, 3.25, 0.05, 0.42, 'Attack', 0.3);
  } else if (plate === 'vanguard_t3') {
    await placeUnit(UnitKind.Vulcan, -3.35, 0.15, 0.72, 'Attack', 0.34);
    await placeUnit(UnitKind.Argus, 3.15, 0.05, 0.28, 'Attack', 0.3);
  } else {
    await placeUnit(UnitKind.UmbraBombard, -3.25, 0.15, 0.62, 'Attack', 0.32);
    await placeUnit(UnitKind.VeilCantor, 3.15, 0.05, 0.18, 'Attack', 0.3);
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
