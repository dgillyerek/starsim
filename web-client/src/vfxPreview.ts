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
import { T12VfxSystem, STATUS_DOT, STATUS_PHALANX, STATUS_SLOW } from './renderer/t12Vfx';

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
};

type PlateId = 'axiom' | 'vanguard' | 'xenovir' | 'turrets' | 'status';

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
renderer.toneMappingExposure = 1.12;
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
const bloom = new UnrealBloomPass(new THREE.Vector2(PLATE_W, PLATE_H), 0.28, 0.26, 0.84);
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
    vfx.spawnVectorShot(-3.35, 0.75, 0.0, -1.95, -1.05, 0.0);
    vfx.spawnGoldOrbitsPublic(-3.35, 0.82, 0.75, 0.92, 1.1);
    vfx.spawnVectorShot(-1.35, 0.45, 0.0, 0.05, -1.35, 0.0);
    vfx.spawnGoldOrbitsPublic(-1.35, 0.82, 0.45, 0.92, 1.1);
    vfx.spawnTesseraShot(2.45, 0.05, 0.0, 1.05, -1.35, 0.0);
    vfx.spawnTesseraAura(2.45, 0, 0.05);
  } else if (plate === 'vanguard') {
    vfx.spawnRangerShot(-3.05, 0.15, 0.0, -0.75, 0.45, 0.0);
    vfx.spawnDashTrail(-3.65, -0.35, 0.0, -3.05, 0.15, 0.0);
    vfx.spawnAegisShot(0.05, 0.0, 0.0, 2.05, 0.45, 0.0);
    vfx.spawnPhalanxPulse(0.05, 0.0, 0.0, 2.55);
    vfx.spawnValkyrieShot(3.05, 0.05, 0.0, 5.15, 0.35, 0.0);
  } else if (plate === 'xenovir') {
    vfx.spawnNyxSlash(-3.15, 0.15, 0.0, -1.15, 0.75, 0.0);
    vfx.spawnVesperShot(0.05, 0.25, 0.0);
    vfx.spawnVesperImpact(-0.85, 0, 1.05, 1.25);
    vfx.spawnVesperImpact(0.2, 0, 1.35, 1.25);
    vfx.spawnVesperImpact(1.25, 0, 0.95, 1.25);
    vfx.spawnMawShot(3.15, 0.05, 0.0, 4.65, 0.45, 0.0);
    writeProj(0, 11, UnitKind.VesperSlinger, -0.7, 0.85, 0.95, -0.35, 0.45, 1.15);
    writeProj(1, 12, UnitKind.VesperSlinger, 0.15, 1.15, 0.9, 0.05, 0.55, 1.2);
    writeProj(2, 13, UnitKind.VesperSlinger, 0.95, 0.75, 0.92, 0.55, 0.35, 1.15);
    vfx.syncProjectiles(projBuf, 3, 1);
  } else if (plate === 'turrets') {
    vfx.spawnBastionShot(-3.35, 0.15, 0.0, -0.75, 2.05);
    vfx.spawnBastionImpact(-0.75, 0, 2.15, 1.45);
    vfx.spawnSentinelShot(0.05, 0.35, 0.0, 1.65, 2.35, 0.0);
    vfx.spawnSpineShot(3.35, 0.15, 0.0);
    vfx.spawnSpineImpact(2.05, 0, 1.25, 0.85);
    vfx.spawnSpineImpact(3.25, 0, 1.55, 0.85);
    writeProj(0, 21, PROJ_KIND_BASTION, -2.35, 0.85, 0.95, -2.85, 0.35, 1.05);
    writeProj(1, 22, PROJ_KIND_BASTION, -2.05, 1.15, 0.92, -2.65, 0.55, 1.05);
    writeProj(2, 23, PROJ_KIND_SPINE, 2.75, 0.85, 1.15, 3.15, 0.35, 1.35);
    writeProj(3, 24, PROJ_KIND_SPINE, 3.15, 1.15, 1.05, 3.4, 0.55, 1.3);
    vfx.syncProjectiles(projBuf, 4, 1);
  } else {
    writeStatusUnit(statusBuf, 0, 1, UnitKind.Ranger, -3.45, 0.05, 0.38, 0, true, 0);
    writeStatusUnit(statusBuf, 1, 2, UnitKind.Valkyrie, -1.15, 0.0, 0.55, STATUS_SLOW | STATUS_DOT, false, 0);
    writeStatusUnit(statusBuf, 2, 3, UnitKind.Aegis, 1.2, -0.05, 0.52, STATUS_PHALANX, true, 0);
    writeStatusUnit(statusBuf, 3, 4, UnitKind.VectorDrone, 3.45, 0.1, 0.4, 0, true, 0);
    vfx.syncStatus(statusBuf, 4, 1, performance.now() / 1000);
    vfx.spawnGoldOrbitsPublic(3.45, 0.82, 0.1, 1.0, 1.0);
  }
}

async function stage(plate: PlateId): Promise<void> {
  if (plate === 'axiom') {
    camera.position.set(0.05, 7.2, 11.8);
    camera.lookAt(0.0, 0.55, 0.0);
    scene.background = new THREE.Color(0x0e141c);
    sun.color.setHex(0xe8f2ff);
    fill.color.setHex(0x7eb8ff);
    await placeUnit(UnitKind.VectorDrone, -3.35, 0.75, 0.72);
    await placeUnit(UnitKind.VectorDrone, -1.35, 0.45, 0.62);
    await placeUnit(UnitKind.Tessera, 2.45, 0.05, 0.22);
    await placeUnit(UnitKind.RazorMite, 1.25, 1.05, 0.4);
    await placeUnit(UnitKind.RazorMite, 3.45, 0.95, -0.4);
    await placeUnit(UnitKind.RazorMite, 3.55, -0.75, 2.2);
    await placeUnit(UnitKind.RazorMite, 1.35, -0.85, 1.6);
  } else if (plate === 'vanguard') {
    camera.position.set(0.05, 6.6, 12.2);
    camera.lookAt(0.2, 0.7, 0.0);
    scene.background = new THREE.Color(0x121820);
    sun.color.setHex(0xfff1dc);
    fill.color.setHex(0x8ec4ff);
    await placeUnit(UnitKind.Ranger, -3.05, 0.15, 0.42);
    await placeUnit(UnitKind.Aegis, 0.05, 0.0, 0.32);
    await placeUnit(UnitKind.Valkyrie, 3.05, 0.05, 0.28);
  } else if (plate === 'xenovir') {
    camera.position.set(0.0, 6.9, 11.6);
    camera.lookAt(0.0, 0.7, 0.0);
    scene.background = new THREE.Color(0x0c1018);
    sun.color.setHex(0xe4e8f4);
    fill.color.setHex(0x9a7cff);
    await placeUnit(UnitKind.NyxLasher, -3.15, 0.15, 0.48);
    await placeUnit(UnitKind.VesperSlinger, 0.05, 0.25, 0.18);
    await placeUnit(UnitKind.MawLeviathan, 3.15, 0.05, 0.32);
  } else if (plate === 'turrets') {
    camera.position.set(0.0, 6.2, 9.4);
    camera.lookAt(0.0, 0.68, 0.0);
    scene.background = new THREE.Color(0x10161e);
    sun.color.setHex(0xfff1dc);
    fill.color.setHex(0x8ec4ff);
    await placeBuilding('bastion', -3.35, 0.15, 0.62, 2.95);
    await placeBuilding('sentinel', 0.05, 0.35, 0.18, 2.75);
    await placeBuilding('spine', 3.35, 0.15, -0.12, 2.85);
  } else {
    camera.position.set(0.0, 6.5, 10.8);
    camera.lookAt(0.0, 0.78, 0.0);
    scene.background = new THREE.Color(0x10161e);
    sun.color.setHex(0xf2f6ff);
    fill.color.setHex(0x8ec4ff);
    await placeUnit(UnitKind.Ranger, -3.45, 0.05, 0.38);
    await placeUnit(UnitKind.Valkyrie, -1.15, 0.0, 0.18);
    await placeUnit(UnitKind.Aegis, 1.2, -0.05, 0.12);
    await placeUnit(UnitKind.VectorDrone, 3.45, 0.1, -0.12);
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
