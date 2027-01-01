import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { createUnitConstructionRig, updateUnitConstructionRig } from './constructionVfx';
import { UnitKind } from './simBridge';

const PLATE_W = 1280;
const PLATE_H = 960;

const UNIT_PATHS: Record<string, string> = {
  valkyrie: '/assets/models/vanguard_valkyrie.glb',
  vulcan: '/assets/models/vanguard_vulcan.glb',
  argus: '/assets/models/vanguard_argus.glb',
  scavenger: '/assets/models/vanguard_scavenger.glb',
  ranger: '/assets/models/vanguard_ranger.glb',
  aegis: '/assets/models/vanguard_aegis.glb',
};

const UNIT_KIND: Record<string, number> = {
  valkyrie: UnitKind.Valkyrie,
  vulcan: UnitKind.Vulcan,
  argus: UnitKind.Argus,
  scavenger: UnitKind.ScavengerRig,
  ranger: UnitKind.Ranger,
  aegis: UnitKind.Aegis,
};

const UNIT_WIDTH: Record<string, number> = {
  valkyrie: 1.55,
  vulcan: 2.05,
  argus: 1.48,
  scavenger: 1.17,
  ranger: 0.7,
  aegis: 1.05,
};

const query = new URLSearchParams(location.search);
const mode = (query.get('mode') || 'gantry').toLowerCase();
const unitKey = (query.get('unit') || (mode === 'drop_pod' ? 'ranger' : 'valkyrie')).toLowerCase();
const progress = THREE.MathUtils.clamp(Number(query.get('progress') ?? (mode === 'drop_pod' ? 0.66 : 0.5)), 0, 1);
const queueLen = Math.max(0, Math.min(5, Number(query.get('queue') ?? 3)));
const freezeTime = Number(query.get('time') ?? 1.35);

const canvas = document.getElementById('viewport') as HTMLCanvasElement;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(PLATE_W, PLATE_H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.12;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.localClippingEnabled = true;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x23272d);

const camera = new THREE.PerspectiveCamera(32, PLATE_W / PLATE_H, 0.05, 80);
if (mode === 'drop_pod') {
  if (progress >= 0.9) {
    camera.position.set(4.55, 3.15, 5.05);
    camera.lookAt(0.35, 0.35, 0.15);
  } else {
    camera.position.set(5.15, 5.05, 5.55);
    camera.lookAt(-0.35, 2.15, 0.05);
  }
} else {
  camera.position.set(3.55, 3.15, 4.35);
  camera.lookAt(0, 1.05, 0);
}

scene.add(new THREE.HemisphereLight(0xe4ebf4, 0x3a342c, 0.95));
const sun = new THREE.DirectionalLight(0xfff1dc, 2.15);
sun.position.set(4.2, 9.5, 5.4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.near = 0.5;
sun.shadow.camera.far = 28;
sun.shadow.camera.left = -6;
sun.shadow.camera.right = 6;
sun.shadow.camera.top = 6;
sun.shadow.camera.bottom = -6;
scene.add(sun);
const fill = new THREE.DirectionalLight(0xd8c8b0, 0.72);
fill.position.set(-5.5, 4.2, 2.2);
scene.add(fill);
const rim = new THREE.DirectionalLight(0xffe2b8, 0.38);
rim.position.set(0.4, 3.2, -5.5);
scene.add(rim);

const floor = new THREE.Mesh(
  new THREE.CircleGeometry(8, 48),
  new THREE.MeshStandardMaterial({ color: 0x2a2e34, roughness: 0.92, metalness: 0.04 }),
);
floor.rotation.x = -Math.PI / 2;
floor.position.y = mode === 'drop_pod' ? -0.92 : 0;
floor.receiveShadow = true;
scene.add(floor);

const loader = new GLTFLoader();

async function loadScene(path: string): Promise<THREE.Object3D> {
  const gltf = await loader.loadAsync(path);
  return gltf.scene;
}

function fitBuilding(root: THREE.Object3D, radius: number): void {
  root.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(root);
  const size = box.getSize(new THREE.Vector3());
  const maxHoriz = Math.max(0.01, size.x, size.z);
  const s = (radius * 2) / maxHoriz;
  root.scale.setScalar(s);
  root.updateMatrixWorld(true);
  const fitted = new THREE.Box3().setFromObject(root);
  root.position.y -= fitted.min.y;
}

async function boot(): Promise<void> {
  const unitPath = UNIT_PATHS[unitKey] ?? UNIT_PATHS.valkyrie;
  const prefab = await loadScene(unitPath);
  prefab.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh) return;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
  });

  if (mode === 'drop_pod') {
    const armory = await loadScene('/assets/models/vanguard_t12_drop_armory.glb');
    fitBuilding(armory, 2.1);
    armory.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
    });
    scene.add(armory);
  }

  const rig = createUnitConstructionRig({
    unitKind: UNIT_KIND[unitKey] ?? UnitKind.Valkyrie,
    style: mode === 'drop_pod' ? 'drop_pod' : 'gantry',
    prefab,
    targetW: UNIT_WIDTH[unitKey] ?? 1.55,
    team: 0,
    buildingKey: mode === 'drop_pod' ? 'vanguard_armory' : undefined,
    bayRadius: mode === 'drop_pod' ? 2.1 : undefined,
  });
  scene.add(rig.root);

  const sparks: THREE.Points[] = [];
  const spawnSpark = (x: number, y: number, z: number, color: number, count = 3): void => {
    const geo = new THREE.BufferGeometry();
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      pos[i * 3] = x + (Math.random() - 0.5) * 0.08;
      pos[i * 3 + 1] = y + Math.random() * 0.06;
      pos[i * 3 + 2] = z + (Math.random() - 0.5) * 0.08;
    }
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const pts = new THREE.Points(
      geo,
      new THREE.PointsMaterial({ color, size: 0.045, transparent: true, opacity: 0.9, depthWrite: false }),
    );
    scene.add(pts);
    sparks.push(pts);
  };

  for (let i = 0; i < 8; i++) {
    updateUnitConstructionRig(rig, {
      progress,
      queueLen,
      elapsedSec: freezeTime,
      dt: 1 / 60,
      worldBaseY: 0,
      bayRadius: mode === 'drop_pod' ? 2.1 : undefined,
      facingDir: 1,
      spawnSpark,
      spawnSparkBurst: (x, y, z, color, count) => spawnSpark(x, y, z, color, count),
    });
  }

  renderer.render(scene, camera);
  (window as unknown as { __constructionPreviewReady?: boolean }).__constructionPreviewReady = true;
}

boot().catch((err) => {
  console.error(err);
  (window as unknown as { __constructionPreviewError?: string }).__constructionPreviewError = String(err);
});
