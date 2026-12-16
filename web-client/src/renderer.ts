import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import {
  EVENT_STRIDE,
  LINK_STRIDE,
  OBSTACLE_STRIDE,
  PROJ_STRIDE,
  SimEventKind,
  UNIT_STRIDE,
  UnitKind,
  ZONE_STRIDE,
  ZoneKind,
} from './simBridge';

export interface RenderedUnitInfo {
  id: number;
  team: number;
  kind: number;
  x: number;
  y: number;
  z: number;
  radius: number;
  hpRatio: number;
  shieldRatio: number;
  buffActive: boolean;
  abilityCdRatio: number;
  formMode: number;
  meshLinks: number;
}

export interface RenderedObstacleInfo {
  x: number;
  y: number;
  radius: number;
}

export interface RenderedZoneInfo {
  kind: number;
  team: number;
  x: number;
  y: number;
  radius: number;
}

interface UnitVisual {
  root: THREE.Group;
  modelRoot: THREE.Object3D;
  legL?: THREE.Object3D;
  legR?: THREE.Object3D;
  weapon?: THREE.Object3D;
  turret?: THREE.Object3D;
  shieldNode?: THREE.Object3D;
  coreNode?: THREE.Object3D;
  ringNode?: THREE.Object3D;
  platesNode?: THREE.Object3D;
  clawL?: THREE.Object3D;
  clawR?: THREE.Object3D;
  sacNode?: THREE.Object3D;
  ventsNode?: THREE.Object3D;
  selRing: THREE.Mesh;
  teamRing: THREE.Mesh;
  holdRing: THREE.Mesh;
  buffHalo: THREE.Mesh;
  flashTargets: THREE.Mesh[];
  flashRestoreMats: (THREE.Material | THREE.Material[])[];
  flashTimer: number;
  lastHealth: number;
  team: number;
  kind: number;
  recoil: number;
  mixer?: THREE.AnimationMixer;
  actions?: {
    idle?: THREE.AnimationAction;
    walk?: THREE.AnimationAction;
    attack?: THREE.AnimationAction;
  };
  activeActionName?: string;
}

interface ProjVisual {
  mesh: THREE.Mesh;
}

interface FxBeam {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
}

interface FxTracer {
  line: THREE.Line;
  life: number;
  maxLife: number;
}

interface FxRing {
  mesh: THREE.Mesh;
  life: number;
  maxLife: number;
  startScale: number;
  endScale: number;
}

interface FxBurst {
  mesh: THREE.Mesh;
  vx: number;
  vy: number;
  vz: number;
  gravity: number;
  life: number;
  maxLife: number;
}

interface PooledLight {
  light: THREE.PointLight;
  life: number;
  maxLife: number;
  baseIntensity: number;
}

interface HpBarDom {
  root: HTMLDivElement;
  shieldFill: HTMLDivElement;
  hpFill: HTMLDivElement;
}

const MODEL_PATHS: Record<number, string> = {
  [UnitKind.Ranger]: '/assets/models/vanguard_ranger.glb',
  [UnitKind.Aegis]: '/assets/models/vanguard_aegis.glb',
  [UnitKind.Valkyrie]: '/assets/models/vanguard_valkyrie.glb',
  [UnitKind.VectorDrone]: '/assets/models/axiom_vector.glb',
  [UnitKind.Tessera]: '/assets/models/axiom_tessera.glb',
  [UnitKind.NaniteWeaver]: '/assets/models/axiom_weaver.glb',
  [UnitKind.RazorMite]: '/assets/models/axiom_mite.glb',
  [UnitKind.NyxLasher]: '/assets/models/xenovir_nyx.glb',
  [UnitKind.VesperSlinger]: '/assets/models/xenovir_vesper.glb',
  [UnitKind.MawLeviathan]: '/assets/models/xenovir_maw.glb',
};

const TEAM_COLORS = {
  0: 0x3ba6ff,
  1: 0xff465a,
};

export class RtsRenderer {
  readonly scene: THREE.Scene;
  readonly camera: THREE.PerspectiveCamera;
  readonly renderer: THREE.WebGLRenderer;
  private composer: EffectComposer;
  private bloomPass: UnrealBloomPass;
  private microWearMap: THREE.CanvasTexture;

  private modelPrefabs = new Map<number, THREE.Group>();
  private modelAnimations = new Map<number, THREE.AnimationClip[]>();
  private levelGroup = new THREE.Group();
  private relayFloatNode?: THREE.Object3D;
  private basinMistMesh?: THREE.Mesh;
  private terrainRaycastMeshes: THREE.Object3D[] = [];
  private unitVisuals = new Map<number, UnitVisual>();
  private projVisuals = new Map<number, ProjVisual>();
  private zoneGroup = new THREE.Group();
  private zoneMeshes: THREE.Mesh[] = [];
  private linkLines!: THREE.LineSegments;
  private dustPoints!: THREE.Points;

  private tracers: FxTracer[] = [];
  private beams: FxBeam[] = [];
  private rings: FxRing[] = [];
  private bursts: FxBurst[] = [];
  private decals: FxRing[] = [];
  private pooledLights: PooledLight[] = [];
  private nextLightIdx = 0;

  private hpLayer: HTMLElement;
  private hpBars = new Map<number, HpBarDom>();
  private alwaysShowHp = false;

  camTarget = new THREE.Vector3(0, 0, 0);
  camDist = 42;
  camYaw = 0;
  camPitch = THREE.MathUtils.degToRad(50);
  private screenShake = 0;

  private ringGeo = new THREE.RingGeometry(0.84, 1.0, 28);
  private thinRingGeo = new THREE.RingGeometry(0.92, 1.04, 24);
  private holdGeo = new THREE.RingGeometry(0.66, 0.78, 6);
  private shadowDiscGeo = new THREE.CircleGeometry(1, 16);
  private sphereGeo = new THREE.SphereGeometry(1, 10, 8);
  private boxGeo = new THREE.BoxGeometry(1, 1, 1);
  private cylGeo = new THREE.CylinderGeometry(0.08, 0.08, 1, 8);

  private matShadowDisc = new THREE.MeshBasicMaterial({
    color: 0x04070d,
    transparent: true,
    opacity: 0.46,
    depthWrite: false,
  });
  private matHitFlash = new THREE.MeshBasicMaterial({ color: 0xeafbff });

  readonly lastRenderedUnits = new Map<number, RenderedUnitInfo>();
  readonly lastObstacles: RenderedObstacleInfo[] = [];
  readonly lastZones: RenderedZoneInfo[] = [];

  constructor(canvas: HTMLCanvasElement, hpLayer: HTMLElement) {
    this.hpLayer = hpLayer;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x090d16);
    this.scene.fog = new THREE.Fog(0x090d16, 62, 118);

    const w = canvas.clientWidth || window.innerWidth;
    const h = canvas.clientHeight || window.innerHeight;
    this.camera = new THREE.PerspectiveCamera(38, w / h, 0.5, 220);

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      powerPreference: 'high-performance',
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    this.renderer.setSize(w, h, false);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.12;

    // Real HDR IBL environment reflections for metallic/obsidian/chitin PBR shading
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environment = envTex;
    this.scene.environmentIntensity = 0.65;
    pmrem.dispose();

    this.microWearMap = this.createMicroWearTexture();

    // Selective HDR Bloom pipeline
    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.36, 0.38, 0.84);
    this.composer.addPass(this.bloomPass);
    this.composer.addPass(new OutputPass());

    this.setupLighting();
    this.setupPooledLights();
    this.setupMeshLinkLines();
    this.setupAtmosphereDust();
    this.setupBasinMist();

    this.scene.add(this.levelGroup);
    this.scene.add(this.zoneGroup);
    this.updateCameraTransform();
  }

  private createTerrainPbrSet(baseHex: string, seamHex: string, highlightHex: string, isGrate: boolean, isCliff: boolean): {
    map: THREE.CanvasTexture;
    bump: THREE.CanvasTexture;
    rough: THREE.CanvasTexture;
  } {
    const size = 1024;
    const cCanvas = document.createElement('canvas');
    const bCanvas = document.createElement('canvas');
    const rCanvas = document.createElement('canvas');
    cCanvas.width = bCanvas.width = rCanvas.width = size;
    cCanvas.height = bCanvas.height = rCanvas.height = size;
    const c = cCanvas.getContext('2d')!;
    const b = bCanvas.getContext('2d')!;
    const r = rCanvas.getContext('2d')!;

    c.fillStyle = baseHex;
    c.fillRect(0, 0, size, size);
    b.fillStyle = '#808080';
    b.fillRect(0, 0, size, size);
    r.fillStyle = isCliff ? '#d8d8d8' : '#a8a8a8';
    r.fillRect(0, 0, size, size);

    // Micro weathering & mineral fractures
    for (let i = 0; i < 6500; i++) {
      const rx = (i * 197 + 31) % size;
      const ry = (i * 353 + 79) % size;
      const sz = isCliff ? (i % 5) + 2 : (i % 3) + 1;
      c.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.035)' : 'rgba(0,0,0,0.09)';
      c.fillRect(rx, ry, sz, sz);
      b.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.10)' : 'rgba(0,0,0,0.14)';
      b.fillRect(rx, ry, sz, sz);
      r.fillStyle = i % 3 === 0 ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.08)';
      r.fillRect(rx, ry, sz, sz);
    }

    if (isCliff) {
      // Jagged basalt strata seams
      b.strokeStyle = '#202020';
      c.strokeStyle = 'rgba(0,0,0,0.35)';
      for (let i = 0; i < 28; i++) {
        const y = (i * 37) % size;
        b.lineWidth = 3 + (i % 3);
        c.lineWidth = 2;
        b.beginPath();
        c.beginPath();
        b.moveTo(0, y);
        c.moveTo(0, y);
        for (let x = 64; x <= size; x += 64) {
          const j = Math.sin(x * 0.03 + i) * 14;
          b.lineTo(x, y + j);
          c.lineTo(x, y + j);
        }
        b.stroke();
        c.stroke();
      }
    } else if (isGrate) {
      // Industrial diamond/slotted ramp treads
      for (let y = 0; y < size; y += 32) {
        c.fillStyle = 'rgba(255,255,255,0.05)';
        c.fillRect(0, y, size, 10);
        b.fillStyle = '#c8c8c8';
        b.fillRect(0, y, size, 10);
        r.fillStyle = '#707070';
        r.fillRect(0, y, size, 10);
      }
      for (let x = 0; x < size; x += 128) {
        c.fillStyle = seamHex;
        c.fillRect(x, 0, 6, size);
      }
    } else {
      // Armor deck plating tiles + bevels + rivets
      const step = size / 4;
      for (let gx = 0; gx < 4; gx++) {
        for (let gy = 0; gy < 4; gy++) {
          const px = gx * step;
          const py = gy * step;
          c.fillStyle = (gx + gy) % 2 === 0 ? 'rgba(255,255,255,0.028)' : 'rgba(0,0,0,0.05)';
          c.fillRect(px + 6, py + 6, step - 12, step - 12);

          c.strokeStyle = seamHex;
          c.lineWidth = 5;
          c.strokeRect(px + 2, py + 2, step - 4, step - 4);
          b.strokeStyle = '#262626';
          b.lineWidth = 6;
          b.strokeRect(px + 2, py + 2, step - 4, step - 4);

          c.strokeStyle = highlightHex;
          c.lineWidth = 1.5;
          c.strokeRect(px + 8, py + 8, step - 16, step - 16);
          b.strokeStyle = '#b4b4b4';
          b.lineWidth = 2;
          b.strokeRect(px + 8, py + 8, step - 16, step - 16);

          c.fillStyle = highlightHex;
          b.fillStyle = '#dcdcdc';
          for (const [ox, oy] of [
            [18, 18],
            [step - 18, 18],
            [18, step - 18],
            [step - 18, step - 18],
          ]) {
            c.fillRect(px + ox - 2, py + oy - 2, 4, 4);
            b.fillRect(px + ox - 2, py + oy - 2, 4, 4);
          }
        }
      }
    }

    const maxAniso = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
    const makeTex = (cv: HTMLCanvasElement, srgb: boolean) => {
      const t = new THREE.CanvasTexture(cv);
      if (srgb) t.colorSpace = THREE.SRGBColorSpace;
      t.wrapS = THREE.RepeatWrapping;
      t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = maxAniso;
      return t;
    };
    return {
      map: makeTex(cCanvas, true),
      bump: makeTex(bCanvas, false),
      rough: makeTex(rCanvas, false),
    };
  }

  private createMicroWearTexture(): THREE.CanvasTexture {
    const size = 256;
    const cv = document.createElement('canvas');
    cv.width = cv.height = size;
    const ctx = cv.getContext('2d')!;
    ctx.fillStyle = '#808080';
    ctx.fillRect(0, 0, size, size);
    for (let i = 0; i < 900; i++) {
      const x = (i * 73 + 11) % size;
      const y = (i * 139 + 29) % size;
      ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.12)' : 'rgba(0,0,0,0.12)';
      ctx.fillRect(x, y, 2 + (i % 5), 1);
    }
    const t = new THREE.CanvasTexture(cv);
    t.wrapS = THREE.RepeatWrapping;
    t.wrapT = THREE.RepeatWrapping;
    return t;
  }

  async loadAssets(): Promise<void> {
    const loader = new GLTFLoader();

    const basinSet = this.createTerrainPbrSet('#161e2e', '#0a0e16', 'rgba(110,150,210,0.10)', false, false);
    const plateauSet = this.createTerrainPbrSet('#1e283b', '#0d121c', 'rgba(140,180,240,0.14)', false, false);
    const rampSet = this.createTerrainPbrSet('#252f42', '#0e131c', 'rgba(220,170,80,0.18)', true, false);
    const cliffSet = this.createTerrainPbrSet('#121722', '#07090e', 'rgba(90,110,145,0.08)', false, true);

    const loadLevel = loader.loadAsync('/assets/levels/sector09.glb').then((gltf) => {
      const root = gltf.scene;
      root.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mesh = obj as THREE.Mesh;
          mesh.receiveShadow = true;
          mesh.castShadow = !mesh.name.includes('Terrain');
          if (mesh.name.includes('Terrain') || mesh.name.includes('Pad')) {
            this.terrainRaycastMeshes.push(mesh);
          }
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          for (const mat of mats) {
            if (!(mat instanceof THREE.MeshStandardMaterial)) continue;
            if (mat.name === 'BasinDeck') {
              mat.map = basinSet.map;
              mat.bumpMap = basinSet.bump;
              mat.roughnessMap = basinSet.rough;
              mat.bumpScale = 0.08;
              mat.needsUpdate = true;
            } else if (mat.name === 'PlateauPlate') {
              mat.map = plateauSet.map;
              mat.bumpMap = plateauSet.bump;
              mat.roughnessMap = plateauSet.rough;
              mat.bumpScale = 0.08;
              mat.needsUpdate = true;
            } else if (mat.name === 'RampGrate') {
              mat.map = rampSet.map;
              mat.bumpMap = rampSet.bump;
              mat.roughnessMap = rampSet.rough;
              mat.bumpScale = 0.10;
              mat.needsUpdate = true;
            } else if (mat.name === 'BasaltCliff') {
              mat.map = cliffSet.map;
              mat.bumpMap = cliffSet.bump;
              mat.roughnessMap = cliffSet.rough;
              mat.bumpScale = 0.16;
              mat.needsUpdate = true;
            } else if (mat.name.startsWith('Struct')) {
              mat.bumpMap = this.microWearMap;
              mat.bumpScale = 0.03;
              mat.envMapIntensity = 1.25;
              if (mat.name === 'StructBasalt') {
                mat.roughness = 0.72;
              }
            }
          }
        }
      });
      this.relayFloatNode = root.getObjectByName('RelayCore_Float');
      this.levelGroup.add(root);
      this.renderer.shadowMap.needsUpdate = true;
    });

    const loadModels = Object.entries(MODEL_PATHS).map(async ([k, url]) => {
      const gltf = await loader.loadAsync(url);
      gltf.scene.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = obj as THREE.Mesh;
          m.castShadow = m.name === 'Torso' || m.name === 'Chassis' || m.name === 'Cockpit' || m.name === 'Body' || m.name === 'Hull' || m.name === 'Bell';
          m.receiveShadow = true;
          if (m.material instanceof THREE.MeshStandardMaterial) {
            if (m.material.emissiveIntensity === 0) {
              m.material.bumpMap = this.microWearMap;
              m.material.bumpScale = 0.018;
            }
            m.material.envMapIntensity = 1.25;
          }
        }
      });
      this.modelPrefabs.set(Number(k), gltf.scene);
      this.modelAnimations.set(Number(k), gltf.animations || []);
    });

    await Promise.all([loadLevel, ...loadModels]);
  }

  private setupLighting(): void {
    const hemi = new THREE.HemisphereLight(0xbcd6ff, 0x1b2334, 1.05);
    this.scene.add(hemi);

    const sun = new THREE.DirectionalLight(0xfff0d6, 2.05);
    sun.position.set(24, 44, 18);
    sun.castShadow = true;
    sun.shadow.mapSize.width = 2048;
    sun.shadow.mapSize.height = 2048;
    sun.shadow.camera.near = 8;
    sun.shadow.camera.far = 110;
    const d = 42;
    sun.shadow.camera.left = -d;
    sun.shadow.camera.right = d;
    sun.shadow.camera.top = d;
    sun.shadow.camera.bottom = -d;
    sun.shadow.bias = -0.0005;
    this.scene.add(sun);

    const rim = new THREE.DirectionalLight(0x63b5ff, 0.85);
    rim.position.set(-30, 20, -24);
    this.scene.add(rim);
  }

  private setupPooledLights(): void {
    for (let i = 0; i < 3; i++) {
      const light = new THREE.PointLight(0xffffff, 0, 14, 2);
      light.position.set(0, -10, 0);
      this.scene.add(light);
      this.pooledLights.push({
        light,
        life: 0,
        maxLife: 0.25,
        baseIntensity: 0,
      });
    }
  }

  private setupMeshLinkLines(): void {
    const maxVerts = 256;
    const pos = new Float32Array(maxVerts * 3);
    const col = new Float32Array(maxVerts * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
    geo.setDrawRange(0, 0);
    const mat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.72,
    });
    this.linkLines = new THREE.LineSegments(geo, mat);
    this.linkLines.frustumCulled = false;
    this.scene.add(this.linkLines);
  }

  private setupAtmosphereDust(): void {
    const count = 140;
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 68;
      pos[i * 3 + 1] = 0.6 + Math.random() * 5.2;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 52;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const mat = new THREE.PointsMaterial({
      color: 0x7acbff,
      size: 0.14,
      transparent: true,
      opacity: 0.38,
    });
    this.dustPoints = new THREE.Points(geo, mat);
    this.scene.add(this.dustPoints);
  }

  private setupBasinMist(): void {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 256;
    const ctx = cv.getContext('2d')!;
    const grad = ctx.createRadialGradient(128, 128, 12, 128, 128, 126);
    grad.addColorStop(0.0, 'rgba(56, 175, 255, 0.24)');
    grad.addColorStop(0.5, 'rgba(32, 96, 168, 0.14)');
    grad.addColorStop(1.0, 'rgba(12, 20, 36, 0.0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 256, 256);

    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    const mat = new THREE.MeshBasicMaterial({
      map: tex,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(30, 34), mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(0, 0.26, 0);
    this.scene.add(mesh);
    this.basinMistMesh = mesh;
  }

  private triggerLight(
    x: number,
    y: number,
    z: number,
    colorHex: number,
    intensity: number,
    duration: number,
  ): void {
    let slot = this.pooledLights.find((p) => p.life <= 0);
    if (!slot) {
      slot = this.pooledLights[this.nextLightIdx % this.pooledLights.length];
      this.nextLightIdx++;
    }
    slot.light.color.setHex(colorHex);
    slot.light.position.set(x, y, z);
    slot.light.intensity = intensity;
    slot.baseIntensity = intensity;
    slot.life = duration;
    slot.maxLife = duration;
  }

  setObstacles(data: Float32Array, count: number): void {
    this.lastObstacles.length = 0;
    for (let i = 0; i < count; i++) {
      const off = i * OBSTACLE_STRIDE;
      this.lastObstacles.push({
        x: data[off],
        y: data[off + 1],
        radius: data[off + 2],
      });
    }
  }

  setAlwaysShowHp(v: boolean): void {
    this.alwaysShowHp = v;
  }

  resize(width: number, height: number): void {
    if (width <= 0 || height <= 0) return;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
    this.composer.setSize(width, height);
    this.bloomPass.setSize(width, height);
  }

  panCamera(dx: number, dz: number): void {
    this.camTarget.x = THREE.MathUtils.clamp(this.camTarget.x + dx, -30, 30);
    this.camTarget.z = THREE.MathUtils.clamp(this.camTarget.z + dz, -22, 22);
    this.updateCameraTransform();
  }

  centerCamera(x: number, y: number): void {
    this.camTarget.set(
      THREE.MathUtils.clamp(x, -30, 30),
      0.8,
      THREE.MathUtils.clamp(y, -22, 22),
    );
    this.updateCameraTransform();
  }

  zoomCamera(delta: number): void {
    this.camDist = THREE.MathUtils.clamp(this.camDist + delta, 10, 68);
    this.updateCameraTransform();
  }

  toggleShowcaseAngle(focus?: { x: number; y: number }): void {
    const close = this.camDist < 22;
    this.camDist = close ? 42 : 16;
    this.camPitch = THREE.MathUtils.degToRad(close ? 50 : 32);
    if (!close && focus) {
      this.camTarget.set(
        THREE.MathUtils.clamp(focus.x, -30, 30),
        0.9,
        THREE.MathUtils.clamp(focus.y, -22, 22),
      );
    } else if (close) {
      this.camTarget.set(0, 0.8, 0);
    }
    this.updateCameraTransform();
  }

  private updateCameraTransform(): void {
    const horiz = Math.cos(this.camPitch) * this.camDist;
    const vert = Math.sin(this.camPitch) * this.camDist;
    const sx = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
    const sz = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
    this.camera.position.set(
      this.camTarget.x + Math.sin(this.camYaw) * horiz + sx,
      this.camTarget.y + vert,
      this.camTarget.z + Math.cos(this.camYaw) * horiz + sz,
    );
    this.camera.lookAt(this.camTarget.x, this.camTarget.y, this.camTarget.z);
  }

  getViewportGroundBounds(): { minX: number; maxX: number; minZ: number; maxZ: number } | null {
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const ray = new THREE.Raycaster();
    const hit = new THREE.Vector3();
    const corners = [
      new THREE.Vector2(-1, -1),
      new THREE.Vector2(1, -1),
      new THREE.Vector2(1, 1),
      new THREE.Vector2(-1, 1),
    ];
    let minX = Infinity;
    let maxX = -Infinity;
    let minZ = Infinity;
    let maxZ = -Infinity;
    let any = false;
    for (const c of corners) {
      ray.setFromCamera(c, this.camera);
      if (ray.ray.intersectPlane(plane, hit)) {
        any = true;
        minX = Math.min(minX, hit.x);
        maxX = Math.max(maxX, hit.x);
        minZ = Math.min(minZ, hit.z);
        maxZ = Math.max(maxZ, hit.z);
      }
    }
    return any ? { minX, maxX, minZ, maxZ } : null;
  }

  screenToGround(clientX: number, clientY: number): THREE.Vector2 | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
    const ndcY = -((clientY - rect.top) / rect.height) * 2 + 1;
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(new THREE.Vector2(ndcX, ndcY), this.camera);

    if (this.terrainRaycastMeshes.length > 0) {
      const hits = raycaster.intersectObjects(this.terrainRaycastMeshes, false);
      if (hits.length > 0) {
        return new THREE.Vector2(hits[0].point.x, hits[0].point.z);
      }
    }

    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const hit = new THREE.Vector3();
    if (raycaster.ray.intersectPlane(plane, hit)) {
      return new THREE.Vector2(hit.x, hit.z);
    }
    return null;
  }

  worldToScreen(wx: number, wy: number, wz: number): { x: number; y: number; visible: boolean } {
    const v = new THREE.Vector3(wx, wy, wz);
    v.project(this.camera);
    const rect = this.renderer.domElement.getBoundingClientRect();
    return {
      x: (v.x * 0.5 + 0.5) * rect.width,
      y: (-v.y * 0.5 + 0.5) * rect.height,
      visible: v.z >= -1 && v.z <= 1,
    };
  }

  spawnGroundPing(x: number, y: number, colorHex: number, z = 0.05): void {
    const mat = new THREE.MeshBasicMaterial({
      color: colorHex,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.ringGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.08, y);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: 0.36,
      maxLife: 0.36,
      startScale: 0.85,
      endScale: 0.1,
    });
  }

  ingestSimEvents(data: Float32Array, count: number, getTerrainZ: (x: number, y: number) => number): void {
    for (let i = 0; i < count; i++) {
      const off = i * EVENT_STRIDE;
      const kind = Math.round(data[off]);
      const team = Math.round(data[off + 1]);
      const x = data[off + 2];
      const y = data[off + 3];
      const tx = data[off + 4];
      const ty = data[off + 5];
      const rad = data[off + 6];
      const z0 = getTerrainZ(x, y);
      const z1 = getTerrainZ(tx, ty);

      if (kind === SimEventKind.ShotFired) {
        const uk = Math.round(rad);
        const col =
          uk <= UnitKind.Valkyrie
            ? 0x7ce4ff
            : uk <= UnitKind.RazorMite
              ? 0x52ffec
              : 0xd55eff;
        if (uk !== UnitKind.NyxLasher && uk !== UnitKind.MawLeviathan && uk !== UnitKind.RazorMite) {
          this.spawnTracer(x, z0 + 0.65, y, tx, z1 + 0.55, ty, col, 0.09);
          this.triggerLight(x, z0 + 0.8, y, col, 1.5, 0.08);
        }
      } else if (kind === SimEventKind.RailBeam) {
        this.spawnRailBeam(x, rad, y, tx, z1 + 0.6, ty, team === 0 ? 0x4de2ff : 0xff6e7a);
        this.triggerLight(x, rad + 0.6, y, 0x4de2ff, 4.2, 0.22);
        this.screenShake = Math.min(0.24, this.screenShake + 0.08);
      } else if (kind === SimEventKind.HitImpact) {
        this.spawnSparkBurst(x, z0 + 0.5, y, team === 0 ? 0x72ebff : 0xff7755, 4, 3.2, 14);
      } else if (kind === SimEventKind.SplashExplosion) {
        const col = 0x2df5c8;
        this.spawnRing(x, z0, y, rad, col, 0.34);
        this.spawnScorchDecal(x, z0, y, rad * 0.72, 0x2c1142);
        this.spawnSparkBurst(x, z0 + 0.4, y, col, 10, 5.2, 13);
        this.triggerLight(x, z0 + 1.0, y, col, 4.2, 0.24);
      } else if (kind === SimEventKind.EmpPulse) {
        this.spawnRing(x, z0, y, rad, 0x4ce8ff, 0.42);
        this.spawnRing(x, z0 + 0.3, y, rad * 0.65, 0xffd15c, 0.30);
        this.triggerLight(x, z0 + 1.2, y, 0x4ce8ff, 5.5, 0.32);
        this.screenShake = Math.min(0.26, this.screenShake + 0.09);
      } else if (kind === SimEventKind.BioNova) {
        this.spawnRing(x, z0, y, rad, 0xff3ab8, 0.45);
        this.spawnRing(x, z0 + 0.2, y, rad * 0.7, 0x2df5c8, 0.35);
        this.spawnSparkBurst(x, z0 + 0.5, y, 0xff3ab8, 16, 6.2, 12);
        this.triggerLight(x, z0 + 1.2, y, 0xff3ab8, 5.8, 0.34);
        this.screenShake = Math.min(0.30, this.screenShake + 0.12);
      } else if (kind === SimEventKind.UnitDied) {
        const color = team === 0 ? TEAM_COLORS[0] : TEAM_COLORS[1];
        this.spawnSparkBurst(x, tx + 0.45, y, color, 8, 4.2, 15);
      } else if (kind === SimEventKind.DashOrBuff) {
        this.spawnRing(x, z0, y, rad, 0x5be3ff, 0.30);
        if (x !== tx || y !== ty) {
          this.spawnTracer(x, z0 + 0.5, y, tx, z1 + 0.5, ty, 0x5be3ff, 0.16);
        }
      } else if (kind === SimEventKind.PounceOrShift) {
        this.spawnRing(x, z0, y, 1.0, 0xd45aff, 0.28);
        this.spawnRing(tx, z1, y, 1.1, 0x2df5c8, 0.28);
      }
    }
  }

  private spawnRailBeam(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    const len = start.distanceTo(end);
    const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.96 });
    const mesh = new THREE.Mesh(this.cylGeo, mat);
    mesh.scale.set(1.4, len, 1.4);
    mesh.position.copy(start).lerp(end, 0.5);
    mesh.quaternion.setFromUnitVectors(
      new THREE.Vector3(0, 1, 0),
      end.clone().sub(start).normalize(),
    );
    this.scene.add(mesh);
    this.beams.push({ mesh, life: 0.26, maxLife: 0.26 });
  }

  private spawnTracer(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    dur: number,
  ): void {
    const pts = [new THREE.Vector3(x0, y0, z0), new THREE.Vector3(x1, y1, z1)];
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    const mat = new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.96 });
    const line = new THREE.Line(geo, mat);
    this.scene.add(line);
    this.tracers.push({ line, life: dur, maxLife: dur });
  }

  private spawnRing(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.9,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.ringGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.08, z);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: dur,
      maxLife: dur,
      startScale: 0.22,
      endScale: radius,
    });
  }

  private spawnScorchDecal(x: number, y: number, z: number, radius: number, color: number): void {
    if (this.decals.length > 48) {
      const old = this.decals.shift()!;
      this.scene.remove(old.mesh);
      (old.mesh.material as THREE.Material).dispose();
      old.mesh.geometry.dispose();
    }
    const geo = new THREE.CircleGeometry(radius, 12);
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.42,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.03, z);
    this.scene.add(mesh);
    this.decals.push({ mesh, life: 5.5, maxLife: 5.5, startScale: 1, endScale: 1 });
  }

  private spawnSparkBurst(
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    speed: number,
    gravity: number,
  ): void {
    if (this.bursts.length > 200) return;
    for (let i = 0; i < count; i++) {
      const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 1 });
      const mesh = new THREE.Mesh(this.boxGeo, mat);
      mesh.scale.setScalar(0.11);
      mesh.position.set(x, y, z);
      const ang = Math.random() * Math.PI * 2;
      const spd = (0.4 + Math.random() * 0.8) * speed;
      this.scene.add(mesh);
      this.bursts.push({
        mesh,
        vx: Math.cos(ang) * spd,
        vy: 1.5 + Math.random() * speed * 0.65,
        vz: Math.sin(ang) * spd,
        gravity,
        life: 0.25 + Math.random() * 0.14,
        maxLife: 0.4,
      });
    }
  }

  private createUnitVisual(team: number, kind: number, radius: number): UnitVisual {
    const root = new THREE.Group();
    const prefab = this.modelPrefabs.get(kind);
    const modelRoot = prefab ? SkeletonUtils.clone(prefab) : new THREE.Mesh(this.sphereGeo, this.matHitFlash);
    root.add(modelRoot);

    // Subtle grounding shadow disc
    const shadowDisc = new THREE.Mesh(this.shadowDiscGeo, this.matShadowDisc);
    shadowDisc.rotation.x = -Math.PI / 2;
    shadowDisc.scale.setScalar(radius * 1.15);
    shadowDisc.position.y = 0.025;
    root.add(shadowDisc);

    // Team affiliation rim ring so mirror matches (e.g. Vanguard vs Vanguard) read instantly
    const teamColor = team === 0 ? TEAM_COLORS[0] : TEAM_COLORS[1];
    const teamMat = new THREE.MeshBasicMaterial({
      color: teamColor,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
    });
    const teamRing = new THREE.Mesh(this.thinRingGeo, teamMat);
    teamRing.rotation.x = -Math.PI / 2;
    teamRing.scale.setScalar(radius * 1.12);
    teamRing.position.y = 0.032;
    root.add(teamRing);

    const selMat = new THREE.MeshBasicMaterial({
      color: 0x42ff93,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
    });
    const selRing = new THREE.Mesh(this.ringGeo, selMat);
    selRing.rotation.x = -Math.PI / 2;
    selRing.scale.setScalar(radius * 1.36);
    selRing.position.y = 0.04;
    selRing.visible = false;
    root.add(selRing);

    const holdMat = new THREE.MeshBasicMaterial({
      color: 0xffd24c,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.82,
      depthWrite: false,
    });
    const holdRing = new THREE.Mesh(this.holdGeo, holdMat);
    holdRing.rotation.x = -Math.PI / 2;
    holdRing.scale.setScalar(radius * 1.24);
    holdRing.position.y = 0.038;
    holdRing.visible = false;
    root.add(holdRing);

    const buffMat = new THREE.MeshBasicMaterial({
      color: 0x4de8ff,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    const buffHalo = new THREE.Mesh(this.ringGeo, buffMat);
    buffHalo.rotation.x = -Math.PI / 2;
    buffHalo.scale.setScalar(radius * 1.52);
    buffHalo.position.y = 0.045;
    root.add(buffHalo);

    // Find named sub-nodes from the Blender GLB for crisp procedural animation
    const flashTargets: THREE.Mesh[] = [];
    const flashRestoreMats: (THREE.Material | THREE.Material[])[] = [];
    modelRoot.traverse((obj) => {
      if ((obj as THREE.SkinnedMesh).isSkinnedMesh) {
        obj.frustumCulled = false;
      }
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        if (!m.name.includes('ShieldPane')) {
          flashTargets.push(m);
          flashRestoreMats.push(m.material);
        }
      }
    });

    let mixer: THREE.AnimationMixer | undefined;
    let actions: UnitVisual['actions'] | undefined;
    let activeActionName: string | undefined;
    const clips = this.modelAnimations.get(kind);
    if (clips && clips.length > 0) {
      mixer = new THREE.AnimationMixer(modelRoot);
      const findClip = (needle: string) =>
        clips.find((c) => c.name.toLowerCase().includes(needle));
      const idleClip = findClip('idle') ?? clips[0];
      const walkClip = findClip('walk');
      const attackClip = findClip('attack');
      actions = {
        idle: idleClip ? mixer.clipAction(idleClip) : undefined,
        walk: walkClip ? mixer.clipAction(walkClip) : undefined,
        attack: attackClip ? mixer.clipAction(attackClip) : undefined,
      };
      if (actions.idle) {
        actions.idle.play();
        actions.idle.time = Math.random() * idleClip.duration;
        activeActionName = 'idle';
      }
    }

    this.scene.add(root);
    return {
      root,
      modelRoot,
      legL: modelRoot.getObjectByName('LegL'),
      legR: modelRoot.getObjectByName('LegR'),
      weapon: modelRoot.getObjectByName('Weapon'),
      turret: modelRoot.getObjectByName('Turret'),
      shieldNode: modelRoot.getObjectByName('Shield'),
      coreNode: modelRoot.getObjectByName('Core'),
      ringNode: modelRoot.getObjectByName('Ring'),
      platesNode: modelRoot.getObjectByName('Plates'),
      clawL: modelRoot.getObjectByName('ClawL'),
      clawR: modelRoot.getObjectByName('ClawR'),
      sacNode: modelRoot.getObjectByName('Sac'),
      ventsNode: modelRoot.getObjectByName('Vents'),
      selRing,
      teamRing,
      holdRing,
      buffHalo,
      flashTargets,
      flashRestoreMats,
      flashTimer: 0,
      lastHealth: 2,
      team,
      kind,
      recoil: 0,
      mixer,
      actions,
      activeActionName,
    };
  }

  private getOrCreateHpBar(id: number, team: number, hasShield: boolean): HpBarDom {
    let dom = this.hpBars.get(id);
    if (dom) return dom;

    const root = document.createElement('div');
    root.className = `hp-bar ${team === 0 ? 'team0' : 'team1'}`;

    const shieldFill = document.createElement('div');
    shieldFill.className = 'shield-fill';
    if (!hasShield) shieldFill.style.display = 'none';

    const hpFill = document.createElement('div');
    hpFill.className = 'hp-fill';

    root.appendChild(shieldFill);
    root.appendChild(hpFill);
    this.hpLayer.appendChild(root);

    dom = { root, shieldFill, hpFill };
    this.hpBars.set(id, dom);
    return dom;
  }

  renderFrame(
    unitData: Float32Array,
    unitCount: number,
    projData: Float32Array,
    projCount: number,
    zoneData: Float32Array,
    zoneCount: number,
    linkData: Float32Array,
    linkCount: number,
    selectedIds: ReadonlySet<number>,
    alpha: number,
    dt: number,
    elapsedSec: number,
  ): void {
    const aliveIds = new Set<number>();
    this.lastRenderedUnits.clear();
    this.renderer.shadowMap.enabled = unitCount <= 120;

    for (let i = 0; i < unitCount; i++) {
      const off = i * UNIT_STRIDE;
      const id = Math.round(unitData[off]);
      const team = Math.round(unitData[off + 1]);
      const kind = Math.round(unitData[off + 2]);
      const x = unitData[off + 3];
      const y = unitData[off + 4];
      const z = unitData[off + 5];
      const px = unitData[off + 6];
      const py = unitData[off + 7];
      const pz = unitData[off + 8];
      const facing = unitData[off + 9];
      const hpRatio = unitData[off + 10];
      const shieldRatio = unitData[off + 11];
      const radius = unitData[off + 12];
      const animState = Math.round(unitData[off + 13]);
      const animPhase = unitData[off + 14];
      const buffActive = unitData[off + 15] > 0.5;
      const abilityCdRatio = unitData[off + 16];
      const orderFlag = Math.round(unitData[off + 17]);
      const formMode = Math.round(unitData[off + 18]);
      const meshLinks = Math.round(unitData[off + 19]);

      aliveIds.add(id);

      const ix = px + (x - px) * alpha;
      const iy = py + (y - py) * alpha;
      const iz = pz + (z - pz) * alpha;

      this.lastRenderedUnits.set(id, {
        id,
        team,
        kind,
        x: ix,
        y: iy,
        z: iz,
        radius,
        hpRatio,
        shieldRatio,
        buffActive,
        abilityCdRatio,
        formMode,
        meshLinks,
      });

      let vis = this.unitVisuals.get(id);
      if (vis && (vis.kind !== kind || vis.team !== team)) {
        this.scene.remove(vis.root);
        this.unitVisuals.delete(id);
        const oldHp = this.hpBars.get(id);
        if (oldHp) {
          oldHp.root.remove();
          this.hpBars.delete(id);
        }
        vis = undefined;
      }
      if (!vis) {
        vis = this.createUnitVisual(team, kind, radius);
        this.unitVisuals.set(id, vis);
      }

      const totalHealth = hpRatio + shieldRatio;
      if (totalHealth < vis.lastHealth - 0.002) {
        vis.flashTimer = 0.075;
        for (const m of vis.flashTargets) {
          m.material = this.matHitFlash;
        }
      }
      vis.lastHealth = totalHealth;

      if (vis.flashTimer > 0) {
        vis.flashTimer -= dt;
        if (vis.flashTimer <= 0) {
          for (let k = 0; k < vis.flashTargets.length; k++) {
            vis.flashTargets[k].material = vis.flashRestoreMats[k];
          }
        }
      }

      vis.root.position.set(ix, iz, iy);
      vis.modelRoot.rotation.y = -facing;

      const isMoving = animState === 1;
      const isFiring = animState === 2;
      const isPouncing = animState === 4;

      if (vis.legL && vis.legR) {
        const swing = isMoving ? Math.sin(animPhase * 2.1) * 0.42 : 0;
        vis.legL.rotation.z = swing;
        vis.legR.rotation.z = -swing;
      }
      if (vis.coreNode) {
        vis.coreNode.rotation.y += dt * 2.4;
      }
      if (vis.ringNode) {
        vis.ringNode.rotation.z += dt * 1.9;
      }
      if (vis.platesNode) {
        vis.platesNode.rotation.y += dt * (formMode === 1 ? 3.5 : 1.1);
        const s = formMode === 1 ? 1.35 : 1.0;
        vis.platesNode.scale.setScalar(s);
      }
      if (vis.clawL && vis.clawR) {
        const slash = isPouncing || isFiring ? 0.65 : isMoving ? Math.sin(animPhase * 2.4) * 0.25 : 0;
        vis.clawL.rotation.y = slash;
        vis.clawR.rotation.y = -slash;
      }
      if (vis.sacNode) {
        const pulse = 1.0 + Math.sin(elapsedSec * 7 + id) * 0.1;
        vis.sacNode.scale.setScalar(pulse);
      }
      if (vis.shieldNode) {
        vis.shieldNode.scale.setScalar(buffActive ? 1.25 : 1.0);
      }
      if (isFiring) {
        vis.recoil = 0.14;
      } else {
        vis.recoil = Math.max(0, vis.recoil - dt * 0.9);
      }
      if (vis.weapon) {
        vis.weapon.position.x = (kind === UnitKind.Valkyrie ? 0.35 : 0.24) - vis.recoil;
      }

      if (vis.mixer && vis.actions) {
        const nextName: 'attack' | 'walk' | 'idle' =
          isFiring && vis.actions.attack
            ? 'attack'
            : isMoving && vis.actions.walk
              ? 'walk'
              : 'idle';
        if (nextName !== vis.activeActionName) {
          const prevAction = vis.activeActionName
            ? vis.actions[vis.activeActionName as 'idle' | 'walk' | 'attack']
            : undefined;
          const nextAction = vis.actions[nextName];
          if (nextAction) {
            nextAction.reset().play();
            if (prevAction && prevAction !== nextAction) {
              prevAction.crossFadeTo(nextAction, 0.14, true);
            }
            vis.activeActionName = nextName;
          }
        }
        vis.mixer.update(dt);
      }

      const hoverBob =
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver ||
        kind === UnitKind.VesperSlinger
          ? Math.sin(elapsedSec * 4.2 + id) * 0.09
          : !vis.mixer && isMoving
            ? Math.abs(Math.sin(animPhase * 1.5)) * 0.055
            : 0;
      vis.modelRoot.position.y = hoverBob;

      (vis.buffHalo.material as THREE.MeshBasicMaterial).opacity =
        buffActive || formMode === 1 ? 0.55 + Math.sin(elapsedSec * 12) * 0.2 : 0;

      const isSelected = selectedIds.has(id);
      vis.selRing.visible = isSelected;
      vis.holdRing.visible = orderFlag === 1;

      const hasShield =
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver ||
        kind === UnitKind.RazorMite;
      const showHp = this.alwaysShowHp || isSelected || hpRatio < 0.99 || (hasShield && shieldRatio < 0.99);
      const hpDom = this.getOrCreateHpBar(id, team, hasShield);
      if (showHp) {
        const hOffset = kind === UnitKind.Valkyrie || kind === UnitKind.MawLeviathan ? 1.6 : 1.15;
        const scr = this.worldToScreen(ix, iz + hOffset, iy);
        if (scr.visible) {
          hpDom.root.style.display = 'block';
          const barW =
            kind === UnitKind.Valkyrie || kind === UnitKind.MawLeviathan
              ? 44
              : kind === UnitKind.Tessera || kind === UnitKind.NaniteWeaver || kind === UnitKind.Aegis
                ? 34
                : 26;
          hpDom.root.style.width = `${barW}px`;
          hpDom.root.style.transform = `translate(${Math.round(scr.x - barW * 0.5)}px, ${Math.round(scr.y - 14)}px)`;
          hpDom.hpFill.style.width = `${Math.round(hpRatio * 100)}%`;
          if (hasShield) {
            hpDom.shieldFill.style.width = `${Math.round(shieldRatio * 100)}%`;
          }
        } else {
          hpDom.root.style.display = 'none';
        }
      } else {
        hpDom.root.style.display = 'none';
      }
    }

    for (const [id, vis] of this.unitVisuals.entries()) {
      if (!aliveIds.has(id)) {
        this.scene.remove(vis.root);
        this.unitVisuals.delete(id);
      }
    }
    for (const [id, dom] of this.hpBars.entries()) {
      if (!aliveIds.has(id)) {
        dom.root.remove();
        this.hpBars.delete(id);
      }
    }

    // Update projectiles
    const activeProjs = new Set<number>();
    for (let i = 0; i < projCount; i++) {
      const off = i * PROJ_STRIDE;
      const pid = Math.round(projData[off]);
      const kind = Math.round(projData[off + 2]);
      const x = projData[off + 3];
      const y = projData[off + 4];
      const z = projData[off + 5];
      const px = projData[off + 6];
      const py = projData[off + 7];
      const pz = projData[off + 8];
      const rad = projData[off + 9];

      activeProjs.add(pid);
      let pv = this.projVisuals.get(pid);
      if (!pv) {
        const isVesper = kind === UnitKind.VesperSlinger;
        const mat = new THREE.MeshBasicMaterial({
          color: isVesper ? 0x2df5c8 : 0x52ecff,
        });
        const mesh = new THREE.Mesh(this.sphereGeo, mat);
        mesh.scale.setScalar(rad * 1.1);
        this.scene.add(mesh);
        pv = { mesh };
        this.projVisuals.set(pid, pv);
      }
      pv.mesh.position.set(
        px + (x - px) * alpha,
        pz + (z - pz) * alpha,
        py + (y - py) * alpha,
      );
    }
    for (const [pid, pv] of this.projVisuals.entries()) {
      if (!activeProjs.has(pid)) {
        this.scene.remove(pv.mesh);
        (pv.mesh.material as THREE.Material).dispose();
        this.projVisuals.delete(pid);
      }
    }

    // Update GroundZones (BioBloom pools, Phalanx Auras, Relay Auras)
    this.updateGroundZones(zoneData, zoneCount, elapsedSec);

    // Update Axiom Mesh-Link Tethers
    this.updateMeshLinkLines(linkData, linkCount);

    // Gentle atmospheric dust drift & floating Relay Core crystal crown
    if (this.dustPoints) {
      this.dustPoints.rotation.y = elapsedSec * 0.015;
    }
    if (this.relayFloatNode) {
      this.relayFloatNode.position.y = 2.55 + Math.sin(elapsedSec * 2.1) * 0.16;
      this.relayFloatNode.rotation.y = elapsedSec * 0.35;
    }
    if (this.basinMistMesh) {
      this.basinMistMesh.rotation.z = elapsedSec * 0.025;
    }

    this.stepVfx(dt);

    if (this.screenShake > 0) {
      this.screenShake = Math.max(0, this.screenShake - dt * 1.4);
      this.updateCameraTransform();
    }

    this.composer.render();
  }

  private updateGroundZones(zoneData: Float32Array, zoneCount: number, elapsedSec: number): void {
    this.lastZones.length = 0;
    while (this.zoneMeshes.length < zoneCount) {
      const mat = new THREE.MeshBasicMaterial({
        color: 0x2df5c8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.28,
        depthWrite: false,
      });
      const mesh = new THREE.Mesh(this.shadowDiscGeo, mat);
      mesh.rotation.x = -Math.PI / 2;
      this.zoneGroup.add(mesh);
      this.zoneMeshes.push(mesh);
    }
    for (let i = 0; i < this.zoneMeshes.length; i++) {
      const m = this.zoneMeshes[i];
      if (i >= zoneCount) {
        m.visible = false;
        continue;
      }
      const off = i * ZONE_STRIDE;
      const zkind = Math.round(zoneData[off]);
      const team = Math.round(zoneData[off + 1]);
      const x = zoneData[off + 2];
      const y = zoneData[off + 3];
      const z = zoneData[off + 4];
      const rad = zoneData[off + 5];
      this.lastZones.push({ kind: zkind, team, x, y, radius: rad });

      m.visible = true;
      m.position.set(x, z + 0.045, y);
      const pulse = 1.0 + Math.sin(elapsedSec * 4 + i) * 0.04;
      m.scale.setScalar(rad * pulse);
      const mat = m.material as THREE.MeshBasicMaterial;
      if (zkind === ZoneKind.BioBloom) {
        mat.color.setHex(0xb833ff);
        mat.opacity = 0.24;
      } else if (zkind === ZoneKind.PhalanxAura) {
        mat.color.setHex(0x3ba6ff);
        mat.opacity = 0.22;
      } else {
        mat.color.setHex(0x47f5ff);
        mat.opacity = 0.20;
      }
    }
  }

  private updateMeshLinkLines(linkData: Float32Array, linkCount: number): void {
    const posAttr = this.linkLines.geometry.getAttribute('position') as THREE.BufferAttribute;
    const colAttr = this.linkLines.geometry.getAttribute('color') as THREE.BufferAttribute;
    const maxSegs = Math.min(linkCount, 128);

    for (let i = 0; i < maxSegs; i++) {
      const off = i * LINK_STRIDE;
      const team = Math.round(linkData[off]);
      const x0 = linkData[off + 1];
      const y0 = linkData[off + 2];
      const z0 = linkData[off + 3];
      const x1 = linkData[off + 4];
      const y1 = linkData[off + 5];
      const z1 = linkData[off + 6];

      const v = i * 2;
      posAttr.setXYZ(v, x0, z0 + 0.35, y0);
      posAttr.setXYZ(v + 1, x1, z1 + 0.35, y1);
      if (team === 0) {
        colAttr.setXYZ(v, 0.25, 0.92, 1.0);
        colAttr.setXYZ(v + 1, 0.25, 0.92, 1.0);
      } else {
        colAttr.setXYZ(v, 1.0, 0.72, 0.25);
        colAttr.setXYZ(v + 1, 1.0, 0.72, 0.25);
      }
    }
    posAttr.needsUpdate = true;
    colAttr.needsUpdate = true;
    this.linkLines.geometry.setDrawRange(0, maxSegs * 2);
  }

  private stepVfx(dt: number): void {
    for (const pl of this.pooledLights) {
      if (pl.life > 0) {
        pl.life -= dt;
        pl.light.intensity = pl.life <= 0 ? 0 : pl.baseIntensity * (pl.life / pl.maxLife);
      }
    }

    for (let i = this.beams.length - 1; i >= 0; i--) {
      const b = this.beams[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.scene.remove(b.mesh);
        (b.mesh.material as THREE.Material).dispose();
        this.beams.splice(i, 1);
      } else {
        const p = b.life / b.maxLife;
        (b.mesh.material as THREE.MeshBasicMaterial).opacity = p;
        b.mesh.scale.x = 1.4 * p;
        b.mesh.scale.z = 1.4 * p;
      }
    }

    for (let i = this.tracers.length - 1; i >= 0; i--) {
      const tr = this.tracers[i];
      tr.life -= dt;
      if (tr.life <= 0) {
        this.scene.remove(tr.line);
        tr.line.geometry.dispose();
        (tr.line.material as THREE.Material).dispose();
        this.tracers.splice(i, 1);
      } else {
        (tr.line.material as THREE.LineBasicMaterial).opacity = tr.life / tr.maxLife;
      }
    }

    for (let i = this.rings.length - 1; i >= 0; i--) {
      const r = this.rings[i];
      r.life -= dt;
      if (r.life <= 0) {
        this.scene.remove(r.mesh);
        (r.mesh.material as THREE.Material).dispose();
        this.rings.splice(i, 1);
      } else {
        const p = 1 - r.life / r.maxLife;
        const s = r.startScale + (r.endScale - r.startScale) * p;
        r.mesh.scale.setScalar(s);
        (r.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.9;
      }
    }

    for (let i = this.bursts.length - 1; i >= 0; i--) {
      const b = this.bursts[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.scene.remove(b.mesh);
        (b.mesh.material as THREE.Material).dispose();
        this.bursts.splice(i, 1);
      } else {
        b.vy -= b.gravity * dt;
        b.mesh.position.x += b.vx * dt;
        b.mesh.position.y = Math.max(0.05, b.mesh.position.y + b.vy * dt);
        b.mesh.position.z += b.vz * dt;
        (b.mesh.material as THREE.MeshBasicMaterial).opacity = b.life / b.maxLife;
      }
    }

    for (let i = this.decals.length - 1; i >= 0; i--) {
      const d = this.decals[i];
      d.life -= dt;
      if (d.life <= 0) {
        this.scene.remove(d.mesh);
        d.mesh.geometry.dispose();
        (d.mesh.material as THREE.Material).dispose();
        this.decals.splice(i, 1);
      } else if (d.life < 1.2) {
        (d.mesh.material as THREE.MeshBasicMaterial).opacity = (d.life / 1.2) * 0.42;
      }
    }
  }

  clearTransientState(): void {
    for (const vis of this.unitVisuals.values()) {
      this.scene.remove(vis.root);
    }
    this.unitVisuals.clear();
    for (const dom of this.hpBars.values()) {
      dom.root.remove();
    }
    this.hpBars.clear();
    for (const pv of this.projVisuals.values()) {
      this.scene.remove(pv.mesh);
      (pv.mesh.material as THREE.Material).dispose();
    }
    this.projVisuals.clear();
    for (const pl of this.pooledLights) {
      pl.life = 0;
      pl.light.intensity = 0;
    }
    for (const b of this.beams) {
      this.scene.remove(b.mesh);
      (b.mesh.material as THREE.Material).dispose();
    }
    this.beams = [];
    for (const tr of this.tracers) {
      this.scene.remove(tr.line);
      tr.line.geometry.dispose();
      (tr.line.material as THREE.Material).dispose();
    }
    this.tracers = [];
    for (const r of this.rings) {
      this.scene.remove(r.mesh);
      (r.mesh.material as THREE.Material).dispose();
    }
    this.rings = [];
    for (const b of this.bursts) {
      this.scene.remove(b.mesh);
      (b.mesh.material as THREE.Material).dispose();
    }
    this.bursts = [];
    for (const d of this.decals) {
      this.scene.remove(d.mesh);
      d.mesh.geometry.dispose();
      (d.mesh.material as THREE.Material).dispose();
    }
    this.decals = [];
  }
}
