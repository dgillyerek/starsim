import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import {
  createUnitConstructionRig,
  updateUnitConstructionRig,
  type TrainBayStyle,
} from './unitConstructionVfx';

declare global {
  interface Window {
    __CONSTRUCTION_PREVIEW_READY__?: boolean;
    __CONSTRUCTION_PREVIEW_ERROR__?: string;
  }
}

interface RowSpec {
  id: 'vanguard' | 'axiom' | 'xenovir';
  style: TrainBayStyle;
  glb: string;
  targetW: number;
  unitKind: number;
}

const ROWS: RowSpec[] = [
  { id: 'vanguard', style: 'gantry', glb: '/assets/models/vanguard_aegis.glb', targetW: 1.05, unitKind: 1 },
  { id: 'axiom', style: 'hologram', glb: '/assets/models/axiom_tessera.glb', targetW: 1.05, unitKind: 2 },
  { id: 'xenovir', style: 'cocoon', glb: '/assets/models/xenovir_nyx.glb', targetW: 1.05, unitKind: 3 },
];

const PROGRESS_STAGES = [0.20, 0.65, 0.98];

function createStudioEnvScene(): THREE.Scene {
  const envScene = new THREE.Scene();
  envScene.background = new THREE.Color(0x182030);

  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(16, 32, 20),
    new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      vertexShader: `
        varying vec3 vDir;
        void main() {
          vDir = position;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec3 vDir;
        void main() {
          vec3 n = normalize(vDir);
          float h = n.y;
          vec3 zenith = vec3(0.11, 0.16, 0.28);
          vec3 slate = vec3(0.22, 0.27, 0.36);
          vec3 horizon = vec3(0.32, 0.32, 0.38);
          vec3 ground = vec3(0.06, 0.07, 0.09);
          vec3 col = mix(ground, horizon, smoothstep(-0.42, 0.02, h));
          col = mix(col, slate, smoothstep(0.02, 0.38, h));
          col = mix(col, zenith, smoothstep(0.38, 0.92, h));
          gl_FragColor = vec4(col, 1.0);
        }
      `,
    }),
  );
  envScene.add(sky);

  const addCard = (col: number, intensity: number, sx: number, sy: number, x: number, y: number, z: number) => {
    const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide });
    mat.color.setHex(col).multiplyScalar(intensity);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(sx, sy), mat);
    m.position.set(x, y, z);
    m.lookAt(0, 0, 0);
    envScene.add(m);
  };
  addCard(0xeef4ff, 2.8, 10, 6, 8, 10, 8);
  addCard(0x9ac4ff, 1.9, 8, 6, -9, 7, -6);
  addCard(0xffddb0, 1.4, 6, 4, 6, 4, -8);
  return envScene;
}

export async function runConstructionPreviewMode(): Promise<void> {
  // Hide game boot screen & HUD immediately
  const boot = document.getElementById('boot-screen');
  if (boot) boot.style.display = 'none';
  const hud = document.getElementById('hud');
  if (hud) hud.style.display = 'none';
  const hpLayer = document.getElementById('hp-layer');
  if (hpLayer) hpLayer.style.display = 'none';
  const selBox = document.getElementById('selection-box');
  if (selBox) selBox.style.display = 'none';

  const params = new URLSearchParams(window.location.search);
  const factionParam = (params.get('faction') || 'all').toLowerCase();
  const activeRows =
    factionParam === 'vanguard' || factionParam === 'axiom' || factionParam === 'xenovir'
      ? ROWS.filter((r) => r.id === factionParam)
      : ROWS;

  const canvas = document.getElementById('viewport') as HTMLCanvasElement;
  const w = window.innerWidth || 1200;
  const h = window.innerHeight || 1600;

  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  });
  renderer.setPixelRatio(1);
  renderer.setSize(w, h, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.localClippingEnabled = true;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x2f343c);

  // PMREM studio IBL matching StarSim renderer
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileCubemapShader();
  const envScene = createStudioEnvScene();
  const envTex = pmrem.fromScene(envScene, 0.035, 0.1, 40).texture;
  scene.environment = envTex;
  scene.environmentIntensity = 1.05;
  pmrem.dispose();

  // Studio 3-point lighting tuned to StarSim's twilight studio + concept plate readability
  const hemi = new THREE.HemisphereLight(0x9ab2dc, 0x181c24, 0.55);
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(0xeef5ff, 1.85);
  keyLight.position.set(12, 22, 14);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(2048, 2048);
  keyLight.shadow.camera.near = 2;
  keyLight.shadow.camera.far = 80;
  const sd = 14;
  keyLight.shadow.camera.left = -sd;
  keyLight.shadow.camera.right = sd;
  keyLight.shadow.camera.top = sd;
  keyLight.shadow.camera.bottom = -sd;
  keyLight.shadow.bias = -0.0004;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0xc2d4f0, 0.90);
  rimLight.position.set(-16, 12, -14);
  scene.add(rimLight);

  const fillLight = new THREE.DirectionalLight(0xd8e2f0, 0.55);
  fillLight.position.set(0, 8, 16);
  scene.add(fillLight);

  // Subtle shadow-catching studio floor plane matching #23272d
  const floorMat = new THREE.ShadowMaterial({ opacity: 0.34 });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.06;
  floor.receiveShadow = true;
  scene.add(floor);

  // Load real StarSim unit GLBs
  const loader = new GLTFLoader();
  const prefabs = new Map<string, THREE.Object3D>();
  try {
    for (const row of activeRows) {
      let lastErr: unknown;
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          const gltf = await loader.loadAsync(row.glb);
          prefabs.set(row.id, gltf.scene);
          lastErr = null;
          break;
        } catch (e) {
          lastErr = e;
          await new Promise((r) => setTimeout(r, 150));
        }
      }
      if (lastErr) throw lastErr;
    }
  } catch (err) {
    window.__CONSTRUCTION_PREVIEW_ERROR__ = String(err);
    throw err;
  }

  // Build rigs in deterministic grid (each cell rendered with its own clean isometric viewport so all 3x3 cells have identical 35-deg framing!)
  const rigs: { rowIdx: number; colIdx: number; progress: number; rig: ReturnType<typeof createUnitConstructionRig>; group: THREE.Group }[] = [];
  const colSpacing = 6.0;
  const rowSpacing = 6.0;

  for (let r = 0; r < activeRows.length; r++) {
    const spec = activeRows[r];
    const prefab = prefabs.get(spec.id)!;
    for (let c = 0; c < PROGRESS_STAGES.length; c++) {
      const progress = PROGRESS_STAGES[c];
      const rig = createUnitConstructionRig({
        unitKind: spec.unitKind,
        style: spec.style,
        prefab,
        targetW: spec.targetW,
        team: 0,
      });
      // Rotate unit to face 3/4 toward isometric camera
      const faceYaw = spec.id === 'xenovir' ? -Math.PI * 0.42 : -Math.PI * 0.42;
      rig.solidModel.rotation.y = faceYaw;
      if (rig.upperModel) rig.upperModel.rotation.y = faceYaw;

      const cellGroup = new THREE.Group();
      cellGroup.position.set(c * colSpacing, 0, r * rowSpacing);
      cellGroup.add(rig.root);
      scene.add(cellGroup);

      // Update at deterministic timestamp t = 1.65s
      updateUnitConstructionRig(rig, {
        progress,
        queueLen: 1,
        elapsedSec: 1.65,
        dt: 1 / 60,
        worldBaseY: 0,
      });
      rigs.push({ rowIdx: r, colIdx: c, progress, rig, group: cellGroup });
    }
  }

  // Render each cell into its own exact tile on the canvas with identical 35-deg isometric camera + UnrealBloomPass!
  // Using orthographic-like narrow FOV (28 deg) at 35 deg elevation so every cell matches the concept plates identically.
  const nRows = activeRows.length;
  const nCols = PROGRESS_STAGES.length;
  const cellW = Math.floor(w / nCols);
  const cellH = Math.floor(h / nRows);

  const camera = new THREE.PerspectiveCamera(26, cellW / cellH, 0.1, 80);

  // Use EffectComposer with StarSim's exact UnrealBloomPass settings
  const composer = new EffectComposer(renderer);
  composer.setSize(cellW, cellH);
  const renderPass = new RenderPass(scene, camera);
  composer.addPass(renderPass);
  const bloomPass = new UnrealBloomPass(new THREE.Vector2(cellW, cellH), 0.30, 0.34, 1.18);
  composer.addPass(bloomPass);
  composer.addPass(new OutputPass());

  // Composite all cells onto a 2D canvas overlay (or directly via offscreen WebGL canvas -> visible 2D canvas)
  // so every cell gets full EffectComposer bloom without scissor-clipping issues!
  const outCanvas = document.createElement('canvas');
  outCanvas.width = w;
  outCanvas.height = h;
  outCanvas.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;display:block;z-index:500;';
  document.body.appendChild(outCanvas);
  const outCtx = outCanvas.getContext('2d')!;
  outCtx.fillStyle = '#23272d';
  outCtx.fillRect(0, 0, w, h);

  renderer.setSize(cellW, cellH, false);
  composer.setSize(cellW, cellH);

  // Render each cell isolated so neighbors never intrude into the frame
  for (const item of rigs) item.group.visible = false;

  for (const item of rigs) {
    item.group.visible = true;
    const cx = item.colIdx * colSpacing;
    const cz = item.rowIdx * rowSpacing;
    // Center slightly above base at 35° isometric elevation
    const lookY = item.rig.modelHeight * 0.44 + (item.rig.style === 'hologram' ? 0.14 : 0.0);
    const dist = 7.75;
    const elev = (27 * Math.PI) / 180;
    const azim = (10 * Math.PI) / 180;
    camera.position.set(
      cx + Math.sin(azim) * Math.cos(elev) * dist,
      lookY + Math.sin(elev) * dist,
      cz + Math.cos(azim) * Math.cos(elev) * dist,
    );
    camera.lookAt(cx, lookY, cz);
    camera.updateMatrixWorld(true);

    composer.render();

    const destX = item.colIdx * cellW;
    const destY = item.rowIdx * cellH;
    outCtx.drawImage(canvas, destX, destY, cellW, cellH);

    item.group.visible = false;
  }

  // Subtle horizontal divider lines between rows for 3x3 overview (matching unit_construction_master.png)
  if (nRows > 1) {
    outCtx.strokeStyle = 'rgba(255,255,255,0.06)';
    outCtx.lineWidth = 2;
    for (let r = 1; r < nRows; r++) {
      outCtx.beginPath();
      outCtx.moveTo(0, r * cellH);
      outCtx.lineTo(w, r * cellH);
      outCtx.stroke();
      outCtx.moveTo(0, r * cellH);
      outCtx.lineTo(w, r * cellH);
      outCtx.stroke();
    }
  }

  window.__CONSTRUCTION_PREVIEW_READY__ = true;
}
