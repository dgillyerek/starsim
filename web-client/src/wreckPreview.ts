import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { UnitKind } from './simBridge';
import { UNIT_TARGET_WIDTH, WRECK_MODEL_PATHS } from './renderer/config';

interface PreviewEntry {
  kind: number;
  name: string;
  plate: string;
  cropX: number;
}

const ENTRIES: PreviewEntry[] = [
  { kind: UnitKind.VectorDrone, name: 'Axiom Vector', plate: '/assets/concept/vfx/axiom_unit_wrecks.jpg', cropX: 0 },
  { kind: UnitKind.Tessera, name: 'Axiom Tessera', plate: '/assets/concept/vfx/axiom_unit_wrecks.jpg', cropX: 50 },
  { kind: UnitKind.NaniteWeaver, name: 'Axiom Weaver', plate: '/assets/concept/vfx/axiom_unit_wrecks.jpg', cropX: 100 },
  { kind: UnitKind.Ranger, name: 'Vanguard Ranger', plate: '/assets/concept/vfx/vanguard_unit_wrecks.jpg', cropX: 0 },
  { kind: UnitKind.Aegis, name: 'Vanguard Aegis', plate: '/assets/concept/vfx/vanguard_unit_wrecks.jpg', cropX: 50 },
  { kind: UnitKind.Valkyrie, name: 'Vanguard Valkyrie', plate: '/assets/concept/vfx/vanguard_unit_wrecks.jpg', cropX: 100 },
  { kind: UnitKind.NyxLasher, name: 'Xenovir Nyx', plate: '/assets/concept/vfx/xenovir_unit_wrecks.jpg', cropX: 0 },
  { kind: UnitKind.VesperSlinger, name: 'Xenovir Vesper', plate: '/assets/concept/vfx/xenovir_unit_wrecks.jpg', cropX: 50 },
  { kind: UnitKind.MawLeviathan, name: 'Xenovir Maw', plate: '/assets/concept/vfx/xenovir_unit_wrecks.jpg', cropX: 100 },
];

const grid = document.getElementById('grid') as HTMLElement;
const loader = new GLTFLoader();

function makeCard(entry: PreviewEntry): { canvas: HTMLCanvasElement } {
  const card = document.createElement('section');
  card.className = 'card';
  card.innerHTML = `
    <h2>${entry.name}</h2>
    <div class="pair">
      <div class="crop" role="img" aria-label="${entry.name} concept crop" style="background-image:url('${entry.plate}');background-position:${entry.cropX}% 50%;"></div>
      <canvas></canvas>
    </div>
    <div class="meta">${WRECK_MODEL_PATHS[entry.kind]}</div>
  `;
  grid.appendChild(card);
  return { canvas: card.querySelector('canvas') as HTMLCanvasElement };
}

async function mountWreck(entry: PreviewEntry, canvas: HTMLCanvasElement): Promise<void> {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
  const width = canvas.clientWidth || 320;
  const heightPx = canvas.clientHeight || 220;
  renderer.setSize(width, heightPx, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.22;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1a2230);
  scene.add(new THREE.HemisphereLight(0xe8f0fa, 0x3a3228, 1.05));
  const sun = new THREE.DirectionalLight(0xfff1d6, 2.15);
  sun.position.set(2.4, 4.2, 2.8);
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0x9ec8ff, 0.85);
  fill.position.set(-2.6, 1.8, -1.4);
  scene.add(fill);

  const camera = new THREE.PerspectiveCamera(32, width / heightPx, 0.05, 40);
  const url = WRECK_MODEL_PATHS[entry.kind];
  if (!url) return;
  const gltf = await loader.loadAsync(url);
  const model = gltf.scene;
  model.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(model);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const targetW = UNIT_TARGET_WIDTH[entry.kind] ?? 1;
  const horiz = Math.max(size.x, size.z);
  const fit = horiz > 0.01 ? targetW / horiz : targetW;
  model.scale.setScalar(fit);
  model.position.set(-center.x * fit, -box.min.y * fit, -center.z * fit);
  scene.add(model);

  const fitted = new THREE.Box3().setFromObject(model);
  const fittedSize = fitted.getSize(new THREE.Vector3());
  const radius = Math.max(fittedSize.x, fittedSize.y, fittedSize.z, 0.45);
  camera.position.set(radius * 1.55, radius * 1.05, radius * 1.85);
  camera.lookAt(0, fittedSize.y * 0.38, 0);

  const tick = () => {
    model.rotation.y += 0.006;
    renderer.render(scene, camera);
    requestAnimationFrame(tick);
  };
  tick();
}

for (const entry of ENTRIES) {
  const { canvas } = makeCard(entry);
  void mountWreck(entry, canvas);
}
