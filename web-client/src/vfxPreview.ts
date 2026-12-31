import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { PROJ_STRIDE, UNIT_STRIDE, UnitKind } from './simBridge';
import { PROJ_KIND_BASTION, PROJ_KIND_SPINE } from './renderer/t12Vfx';
import { MODEL_PATHS } from './renderer/config';
import { T12VfxSystem, STATUS_DOT, STATUS_PHALANX, STATUS_SHIELD, STATUS_SLOW } from './renderer/t12Vfx';

const PLATE_W = 1344;
const PLATE_H = 756;

const BUILDING_PATHS: Record<string, string> = {
  sentinel: '/assets/models/axiom_turret_sentinel.glb',
  bastion: '/assets/models/vanguard_turret_bastion.glb',
  spine: '/assets/models/xenovir_turret_spine.glb',
};

const PREVIEW_WIDTH: Record<number, number> = {
  [UnitKind.Ranger]: 1.55,
  [UnitKind.Aegis]: 2.15,
  [UnitKind.Valkyrie]: 2.55,
  [UnitKind.VectorDrone]: 1.7,
  [UnitKind.Tessera]: 2.35,
  [UnitKind.RazorMite]: 0.85,
  [UnitKind.NyxLasher]: 1.7,
  [UnitKind.VesperSlinger]: 2.15,
  [UnitKind.MawLeviathan]: 2.7,
};

type PlateId = 'axiom' | 'vanguard' | 'xenovir' | 'turrets' | 'status';

const canvas = document.getElementById('viewport') as HTMLCanvasElement;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(PLATE_W, PLATE_H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.02;
renderer.shadowMap.enabled = true;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b1018);
scene.fog = new THREE.FogExp2(0x0b1018, 0.012);

const camera = new THREE.PerspectiveCamera(34, PLATE_W / PLATE_H, 0.1, 80);
camera.position.set(0.15, 5.4, 8.4);
camera.lookAt(0, 0.7, 0);

scene.add(new THREE.HemisphereLight(0x9eb6d8, 0x1a140e, 0.62));
const sun = new THREE.DirectionalLight(0xfff1d6, 1.45);
sun.position.set(4, 10, 6);
sun.castShadow = true;
scene.add(sun);
const fill = new THREE.DirectionalLight(0x6aa8ff, 0.4);
fill.position.set(-6, 4, -3);
scene.add(fill);

const floor = new THREE.Mesh(
  new THREE.PlaneGeometry(28, 18),
  new THREE.MeshStandardMaterial({ color: 0x1a1f28, roughness: 0.82, metalness: 0.18 }),
);
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);
const grid = new THREE.GridHelper(28, 28, 0x2a3344, 0x222a38);
grid.position.y = 0.01;
scene.add(grid);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(PLATE_W, PLATE_H), 0.16, 0.22, 0.92);
composer.addPass(bloom);
composer.addPass(new OutputPass());

const vfx = new T12VfxSystem(scene);
const loader = new GLTFLoader();
const cache = new Map<string, THREE.Object3D>();

async function loadModel(path: string): Promise<THREE.Object3D> {
  const hit = cache.get(path);
  if (hit) return SkeletonUtils.clone(hit);
  const gltf = await loader.loadAsync(path);
  cache.set(path, gltf.scene);
  return SkeletonUtils.clone(gltf.scene);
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

async function placeUnit(kind: number, x: number, z: number, yaw: number): Promise<void> {
  const root = await loadModel(MODEL_PATHS[kind]);
  fitWidth(root, PREVIEW_WIDTH[kind] ?? 1.6);
  const wrap = new THREE.Group();
  wrap.add(root);
  wrap.position.set(x, 0, z);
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
  const root = await loadModel(BUILDING_PATHS[key]);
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

function firePlate(plate: PlateId): void {
  if (plate === 'axiom') {
    vfx.spawnVectorShot(-3.5, 1.15, 0.0, -2.15, -1.55, 0.0);
    vfx.spawnVectorShot(-2.15, 0.05, 0.0, -0.55, -1.75, 0.0);
    vfx.spawnTesseraShot(2.55, 0.15, 0.0, 1.15, -1.55, 0.0);
    vfx.spawnTesseraAura(2.55, 0, 0.15);
  } else if (plate === 'vanguard') {
    vfx.spawnRangerShot(-3.15, 0.25, 0.0, -0.85, -0.95, 0.0);
    vfx.spawnDashTrail(-3.85, 0.95, 0.0, -3.15, 0.25, 0.0);
    vfx.spawnAegisShot(0.05, 0.05, 0.0, 2.35, -0.95, 0.0);
    vfx.spawnPhalanxPulse(0.05, 0, 0.05, 2.4);
    vfx.spawnValkyrieShot(3.25, 0.05, 0.0, 6.1, -1.05, 0.0);
  } else if (plate === 'xenovir') {
    vfx.spawnNyxSlash(-3.15, 0.2, 0.0, -1.35, -1.25, 0.0);
    vfx.spawnVesperShot(0.0, 0.95, 0.0);
    vfx.spawnVesperImpact(-0.95, 0, -1.25, 1.15);
    vfx.spawnVesperImpact(0.25, 0, -1.55, 1.15);
    vfx.spawnVesperImpact(1.25, 0, -1.05, 1.15);
    vfx.spawnMawShot(3.25, 0.1, 0.0, 4.7, -1.25, 0.0);
    writeProj(0, 11, UnitKind.VesperSlinger, -0.55, -0.35, 0.85, -0.25, 0.35, 0.95);
    writeProj(1, 12, UnitKind.VesperSlinger, 0.15, -0.85, 0.8, 0.05, -0.15, 0.95);
    writeProj(2, 13, UnitKind.VesperSlinger, 0.85, -0.45, 0.82, 0.45, 0.25, 0.95);
    vfx.syncProjectiles(projBuf, 3, 1);
  } else if (plate === 'turrets') {
    vfx.spawnBastionShot(-3.55, 0.45, 0.0, -1.45, -1.55);
    vfx.spawnBastionImpact(-1.35, 0, -1.75, 1.45);
    vfx.spawnSentinelShot(0.0, 0.75, 0.0, 1.35, -1.85, 0.0);
    vfx.spawnSpineShot(3.55, 0.4, 0.0);
    vfx.spawnSpineImpact(2.25, 0, -1.45, 0.75);
    vfx.spawnSpineImpact(3.45, 0, -1.75, 0.75);
    writeProj(0, 21, PROJ_KIND_BASTION, -2.35, -0.55, 0.95, -2.85, 0.05, 1.05);
    writeProj(1, 22, PROJ_KIND_BASTION, -2.15, -0.75, 0.92, -2.75, -0.15, 1.05);
    writeProj(2, 23, PROJ_KIND_SPINE, 2.85, -0.55, 1.15, 3.25, 0.05, 1.35);
    writeProj(3, 24, PROJ_KIND_SPINE, 3.15, -0.95, 1.05, 3.4, -0.25, 1.3);
    vfx.syncProjectiles(projBuf, 4, 1);
  } else {
    writeStatusUnit(statusBuf, 0, 1, UnitKind.Ranger, -3.55, 0.15, 0.32, 0, true, 0);
    writeStatusUnit(statusBuf, 1, 2, UnitKind.Valkyrie, -1.25, 0.1, 0.5, STATUS_SLOW | STATUS_DOT, false, 0);
    writeStatusUnit(statusBuf, 2, 3, UnitKind.Aegis, 1.25, 0.05, 0.48, STATUS_PHALANX, true, 0);
    writeStatusUnit(statusBuf, 3, 4, UnitKind.VectorDrone, 3.45, 0.2, 0.36, STATUS_SHIELD, true, 1);
    vfx.syncStatus(statusBuf, 4, 1, performance.now() / 1000);
    vfx.spawnOverclockPulse(3.45, 0, 0.2);
  }
}

async function stage(plate: PlateId): Promise<void> {
  if (plate === 'axiom') {
    camera.position.set(0.05, 5.2, 8.1);
    camera.lookAt(0.05, 0.7, 0.05);
    await placeUnit(UnitKind.VectorDrone, -3.5, 1.15, 0.7);
    await placeUnit(UnitKind.VectorDrone, -2.15, 0.05, 0.55);
    await placeUnit(UnitKind.Tessera, 2.55, 0.15, -0.4);
    await placeUnit(UnitKind.RazorMite, 1.25, -1.15, 0.4);
    await placeUnit(UnitKind.RazorMite, 3.55, -1.05, -0.6);
    await placeUnit(UnitKind.RazorMite, 3.75, 1.15, 2.4);
    await placeUnit(UnitKind.RazorMite, 1.45, 1.25, 1.8);
  } else if (plate === 'vanguard') {
    camera.position.set(0.0, 4.9, 8.0);
    camera.lookAt(0.0, 0.85, 0.0);
    await placeUnit(UnitKind.Ranger, -3.35, 0.25, 0.85);
    await placeUnit(UnitKind.Aegis, -0.15, 0.05, 0.7);
    await placeUnit(UnitKind.Valkyrie, 3.15, 0.05, 0.75);
  } else if (plate === 'xenovir') {
    camera.position.set(0.0, 5.1, 8.2);
    camera.lookAt(0.0, 0.8, 0.0);
    await placeUnit(UnitKind.NyxLasher, -3.45, 0.2, 0.9);
    await placeUnit(UnitKind.VesperSlinger, 0.0, 0.95, 0.2);
    await placeUnit(UnitKind.MawLeviathan, 3.25, 0.1, 0.55);
  } else if (plate === 'turrets') {
    camera.position.set(0.0, 5.6, 9.0);
    camera.lookAt(0.0, 0.9, 0.0);
    await placeBuilding('bastion', -3.55, 0.45, 0.7, 2.55);
    await placeBuilding('sentinel', 0.0, 0.75, 0.15, 2.35);
    await placeBuilding('spine', 3.55, 0.4, -0.35, 2.45);
  } else {
    camera.position.set(0.0, 4.8, 8.2);
    camera.lookAt(0.0, 0.85, 0.0);
    await placeUnit(UnitKind.Ranger, -3.55, 0.15, 0.4);
    await placeUnit(UnitKind.Valkyrie, -1.25, 0.1, 0.2);
    await placeUnit(UnitKind.Aegis, 1.25, 0.05, 0.15);
    await placeUnit(UnitKind.VectorDrone, 3.45, 0.2, -0.3);
  }
  firePlate(plate);
}

const params = new URLSearchParams(window.location.search);
const plate = (params.get('plate') || 'axiom') as PlateId;

let last = performance.now();
let retrigger = 0;
function frame(now: number): void {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  retrigger += dt;
  if (retrigger > 1.2) {
    retrigger = 0;
    vfx.clearTransient();
    firePlate(plate);
  }
  vfx.step(dt);
  composer.render();
  requestAnimationFrame(frame);
}

stage(plate).then(() => {
  (window as unknown as { __vfxReady: boolean }).__vfxReady = true;
  requestAnimationFrame(frame);
}).catch((err) => {
  console.error(err);
  (window as unknown as { __vfxError: string }).__vfxError = String(err);
});
