import * as THREE from 'three';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';

export type TrainBayStyle = 'gantry' | 'hologram' | 'cocoon';

export interface UnitConstructionRigOptions {
  unitKind: number;
  style: TrainBayStyle;
  prefab: THREE.Object3D;
  targetW: number;
  team: number;
  buildingKey?: string;
  /** When true, omit solid architectural base/plinth/pylon meshes so the rig integrates cleanly inside an existing building model. */
  embedded?: boolean;
}

export interface UnitConstructionUpdateParams {
  progress: number;
  queueLen: number;
  elapsedSec: number;
  dt: number;
  worldBaseY: number;
  spawnSpark?: (x: number, y: number, z: number, color: number, count?: number) => void;
}

export interface UnitConstructionRig {
  kind: number;
  style: TrainBayStyle;
  embeddedGantry?: boolean;
  root: THREE.Group;
  solidModel: THREE.Object3D;
  upperModel?: THREE.Object3D;
  baseModelY: number;
  modelHeight: number;
  targetW: number;
  _state: RigInternalState;
}

interface VanguardArmRig {
  side: -1 | 1;
  turret: THREE.Group;
  lowerPivot: THREE.Group;
  upperPivot: THREE.Group;
  torchTip: THREE.Object3D;
  flashSprite: THREE.Sprite;
  basePos: THREE.Vector3;
  l1: number;
  l2: number;
}

interface RigInternalState {
  clipPlane: THREE.Plane;
  upperClipPlane: THREE.Plane;
  upperShaderMat?: THREE.ShaderMaterial;
  progressRingMat?: THREE.ShaderMaterial;
  queuePips: THREE.Mesh[];
  // Vanguard
  embeddedGantry?: boolean;
  underGrateMat?: THREE.ShaderMaterial;
  rectProgressMat?: THREE.ShaderMaterial;
  arms?: VanguardArmRig[];
  weldSeamRing?: THREE.Mesh;
  weldSeamMat?: THREE.ShaderMaterial;
  sparkPoints?: THREE.Points;
  sparkSeeds?: Float32Array;
  steamSprites?: THREE.Sprite[];
  steamSeeds?: Float32Array;
  beaconSprites?: THREE.Sprite[];
  sparkTimer: number;
  // Axiom
  outerHaloGroup?: THREE.Group;
  innerScanGroup?: THREE.Group;
  scanDiscMat?: THREE.ShaderMaterial;
  pylons?: THREE.Group[];
  floatingShards?: THREE.Mesh[];
  motes?: THREE.Points;
  moteSeeds?: Float32Array;
  shockwaveRing?: THREE.Mesh;
  // Xenovir
  cocoonMesh?: THREE.Mesh;
  cocoonMat?: THREE.ShaderMaterial;
  sporeInstanced?: THREE.InstancedMesh;
  sporeGlowSprites?: THREE.Sprite[];
  petalGroup?: THREE.Group;
  petalMeshes?: THREE.Mesh[];
  petalMat?: THREE.ShaderMaterial;
  mistSprites?: THREE.Sprite[];
  jellyPoints?: THREE.Points;
  jellySeeds?: Float32Array;
  cradleVeinsMat?: THREE.MeshStandardMaterial;
  localGeos: THREE.BufferGeometry[];
  localMats: THREE.Material[];
}

interface SharedCache {
  softGlowTex: THREE.CanvasTexture;
  starburstTex: THREE.CanvasTexture;
  steamTex: THREE.CanvasTexture;
  vanguardDeckTex: THREE.CanvasTexture;
  vanguardRimTex: THREE.CanvasTexture;
  axiomDeckTex: THREE.CanvasTexture;
  xenovirRootTex: THREE.CanvasTexture;
  xenovirChitinTex: THREE.CanvasTexture;
  sporeGeo: THREE.BufferGeometry;
  beaconGeo: THREE.BufferGeometry;
  pipBoxGeo: THREE.BufferGeometry;
  pipDiamondGeo: THREE.BufferGeometry;
  pylonGeo: THREE.BufferGeometry;
  pylonCollarGeo: THREE.BufferGeometry;
  cocoonGeo: THREE.BufferGeometry;
  petalGeo: THREE.BufferGeometry;
  chitinRibGeo: THREE.BufferGeometry;
  organicNestGeo: THREE.BufferGeometry;
}

let _cache: SharedCache | null = null;

function createCanvasTex(size: number, draw: (ctx: CanvasRenderingContext2D, s: number) => void): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;
  draw(ctx, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

function buildCurvedChitinRibGeo(): THREE.BufferGeometry {
  const radialSegs = 7;
  const tubularSegs = 16;
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.0, 0.0, 0.0),
    new THREE.Vector3(0.26, 0.04, 0.0),
    new THREE.Vector3(0.50, 0.22, 0.0),
    new THREE.Vector3(0.54, 0.52, 0.0),
    new THREE.Vector3(0.40, 0.78, 0.0),
    new THREE.Vector3(0.22, 0.96, 0.0),
  ]);
  const frames = curve.computeFrenetFrames(tubularSegs, false);
  const positions: number[] = [];
  const normals: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  for (let i = 0; i <= tubularSegs; i++) {
    const u = i / tubularSegs;
    const pt = curve.getPointAt(u);
    const N = frames.normals[i];
    const B = frames.binormals[i];
    const ridge = 1.0 + 0.18 * Math.sin(u * Math.PI * 14.0) * (1.0 - u * 0.45);
    const r = Math.max(0.008, (0.11 * Math.pow(1.0 - u, 1.2) + 0.01) * ridge);

    for (let j = 0; j <= radialSegs; j++) {
      const v = j / radialSegs;
      const theta = v * Math.PI * 2;
      const cos = Math.cos(theta);
      const sin = Math.sin(theta);
      const nx = cos * N.x * 1.22 + sin * B.x * 0.72;
      const ny = cos * N.y * 1.22 + sin * B.y * 0.72;
      const nz = cos * N.z * 1.22 + sin * B.z * 0.72;
      const len = Math.hypot(nx, ny, nz) || 1;
      positions.push(pt.x + r * nx, pt.y + r * ny, pt.z + r * nz);
      normals.push(nx / len, ny / len, nz / len);
      uvs.push(u, v);
    }
  }

  const stride = radialSegs + 1;
  for (let i = 0; i < tubularSegs; i++) {
    for (let j = 0; j < radialSegs; j++) {
      const a = i * stride + j;
      const b = (i + 1) * stride + j;
      const c = (i + 1) * stride + (j + 1);
      const d = i * stride + (j + 1);
      indices.push(a, b, d, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  return geo;
}

function buildOrganicNestGeo(): THREE.BufferGeometry {
  // Compact gnarled obsidian-violet thorny bio-cup (high-frequency fibrous ridges, no flower lobes)
  const geo = new THREE.TorusGeometry(0.42, 0.135, 14, 36);
  geo.rotateX(Math.PI / 2);
  const pos = geo.getAttribute('position') as THREE.BufferAttribute;
  for (let i = 0; i < pos.count; i++) {
    let x = pos.getX(i);
    let y = pos.getY(i);
    let z = pos.getZ(i);
    const ang = Math.atan2(z, x);
    const rad = Math.hypot(x, z);
    const gnarled = 1.0 + 0.055 * Math.sin(ang * 17.0 + y * 14.0) + 0.04 * Math.cos(ang * 23.0 - rad * 18.0);
    const ribBump = 0.025 * Math.sin(ang * 10.0) * Math.sin(rad * 16.0);
    x *= gnarled;
    z *= gnarled;
    y = y * 0.72 + 0.11 + ribBump + Math.max(0, rad - 0.36) * 0.22;
    pos.setXYZ(i, x, y, z);
  }
  geo.computeVertexNormals();
  return geo;
}

function buildRupturedPetalGeo(): THREE.BufferGeometry {
  // Torn, jagged organic bioluminescent membrane shard fanning outward from center
  const segU = 12;
  const segV = 12;
  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  for (let iv = 0; iv <= segV; iv++) {
    const v = iv / segV;
    const baseWidth = Math.sin(Math.pow(v, 0.65) * Math.PI) * 0.42 + 0.12 * (1 - v);
    const zOut = 0.18 + v * 0.36 + Math.pow(v, 1.8) * 0.30;

    for (let iu = 0; iu <= segU; iu++) {
      const u = iu / segU;
      const s = (u - 0.5) * 2.0;
      // Torn jagged organic silhouette along upper edge
      const jagged =
        0.16 * Math.sin(u * Math.PI * 5.0) +
        0.09 * Math.cos(u * Math.PI * 9.0 + 1.2) +
        0.06 * Math.sin(u * Math.PI * 13.0);
      const height = v * (0.95 + jagged * Math.pow(v, 1.4));
      const x = s * baseWidth * (1.0 + 0.16 * Math.sin(u * Math.PI * 6.0) * v);
      const ruffle = Math.sin(u * Math.PI * 5.0 + v * 6.0) * 0.06 * v;
      const z = zOut + ruffle - (1.0 - s * s) * 0.08 * Math.sin(v * Math.PI);
      positions.push(x, height, z);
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

function getSharedCache(): SharedCache {
  if (_cache) return _cache;

  const softGlowTex = createCanvasTex(128, (ctx, s) => {
    const g = ctx.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
    g.addColorStop(0.0, 'rgba(255,255,255,1.0)');
    g.addColorStop(0.24, 'rgba(255,255,255,0.75)');
    g.addColorStop(0.55, 'rgba(255,255,255,0.20)');
    g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
  });

  const starburstTex = createCanvasTex(128, (ctx, s) => {
    const c = s / 2;
    const g = ctx.createRadialGradient(c, c, 0, c, c, c * 0.85);
    g.addColorStop(0.0, 'rgba(255,255,245,1.0)');
    g.addColorStop(0.16, 'rgba(255,215,130,0.95)');
    g.addColorStop(0.42, 'rgba(255,135,25,0.40)');
    g.addColorStop(1.0, 'rgba(255,90,5,0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
    ctx.save();
    ctx.translate(c, c);
    for (let i = 0; i < 16; i++) {
      ctx.rotate((Math.PI * 2) / 16);
      const len = i % 2 === 0 ? c * 0.96 : c * 0.56;
      const rg = ctx.createLinearGradient(0, 0, len, 0);
      rg.addColorStop(0, 'rgba(255,250,220,0.98)');
      rg.addColorStop(0.45, 'rgba(255,165,45,0.52)');
      rg.addColorStop(1, 'rgba(255,100,10,0.0)');
      ctx.fillStyle = rg;
      ctx.beginPath();
      ctx.moveTo(0, -1.5);
      ctx.lineTo(len, 0);
      ctx.lineTo(0, 1.5);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  });

  const steamTex = createCanvasTex(128, (ctx, s) => {
    const c = s / 2;
    const lobes = [
      [0, 0, 0.38, 0.65],
      [-0.14, -0.10, 0.25, 0.48],
      [0.16, -0.06, 0.24, 0.46],
      [-0.08, 0.14, 0.26, 0.42],
      [0.12, 0.12, 0.22, 0.38],
      [0.02, -0.18, 0.20, 0.36],
    ];
    for (const [ox, oy, rad, alpha] of lobes) {
      const x = c + ox * s;
      const y = c + oy * s;
      const r = rad * s;
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0.0, `rgba(236,242,248,${alpha})`);
      g.addColorStop(0.5, `rgba(202,214,226,${alpha * 0.50})`);
      g.addColorStop(1.0, 'rgba(175,190,206,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
    }
  });

  // Vanguard industrial steel grating deck (512x512)
  const vanguardDeckTex = createCanvasTex(512, (ctx, s) => {
    const c = s / 2;
    ctx.fillStyle = '#383d44';
    ctx.fillRect(0, 0, s, s);

    ctx.save();
    ctx.beginPath();
    ctx.arc(c, c, c * 0.90, 0, Math.PI * 2);
    ctx.clip();

    ctx.fillStyle = '#1b1e23';
    ctx.fillRect(0, 0, s, s);

    ctx.strokeStyle = '#444b54';
    ctx.lineWidth = 3.5;
    const step = 18;
    for (let x = 0; x <= s; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, s);
      ctx.stroke();
    }
    for (let y = 0; y <= s; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(s, y);
      ctx.stroke();
    }
    ctx.strokeStyle = '#2a2f36';
    ctx.lineWidth = 1.5;
    for (let x = step / 2; x <= s; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, s);
      ctx.stroke();
    }

    // Recessed circular track channel for amber progress arc
    ctx.strokeStyle = '#101216';
    ctx.lineWidth = 20;
    ctx.beginPath();
    ctx.arc(c, c, c * 0.72, 0, Math.PI * 2);
    ctx.stroke();

    for (const [r, lw] of [[0.86, 8], [0.76, 5], [0.67, 5], [0.50, 6], [0.30, 5]]) {
      ctx.strokeStyle = '#4c535d';
      ctx.lineWidth = lw;
      ctx.beginPath();
      ctx.arc(c, c, c * r, 0, Math.PI * 2);
      ctx.stroke();
    }

    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4;
      ctx.save();
      ctx.translate(c, c);
      ctx.rotate(a);
      ctx.fillStyle = '#3d434c';
      ctx.fillRect(c * 0.28, -5, c * 0.60, 10);
      ctx.fillStyle = '#606874';
      for (const rr of [0.36, 0.46, 0.56, 0.81]) {
        ctx.beginPath();
        ctx.arc(c * rr, 0, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    const vg = ctx.createRadialGradient(c, c, c * 0.2, c, c, c * 0.92);
    vg.addColorStop(0, 'rgba(0,0,0,0.0)');
    vg.addColorStop(0.75, 'rgba(0,0,0,0.16)');
    vg.addColorStop(1, 'rgba(0,0,0,0.52)');
    ctx.fillStyle = vg;
    ctx.fillRect(0, 0, s, s);
    ctx.restore();
  });

  // Vanguard weathered armored rim texture (panel seams, rivets, wear)
  const vanguardRimTex = createCanvasTex(512, (ctx, s) => {
    const c = s / 2;
    ctx.fillStyle = '#42474f';
    ctx.fillRect(0, 0, s, s);
    // Panel seam lines & rivets radiating around octagon
    ctx.strokeStyle = '#24282e';
    ctx.lineWidth = 4;
    for (let i = 0; i < 16; i++) {
      const a = (i * Math.PI * 2) / 16;
      ctx.beginPath();
      ctx.moveTo(c + Math.cos(a) * c * 0.5, c + Math.sin(a) * c * 0.5);
      ctx.lineTo(c + Math.cos(a) * c, c + Math.sin(a) * c);
      ctx.stroke();
    }
    ctx.strokeStyle = '#5a606a';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(c, c, c * 0.90, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = '#68707c';
    for (let i = 0; i < 32; i++) {
      const a = (i * Math.PI * 2) / 32;
      ctx.beginPath();
      ctx.arc(c + Math.cos(a) * c * 0.93, c + Math.sin(a) * c * 0.93, 3, 0, Math.PI * 2);
      ctx.fill();
    }
  });

  // Axiom obsidian-and-gold concentric plinth deck (512x512)
  const axiomDeckTex = createCanvasTex(512, (ctx, s) => {
    const c = s / 2;
    ctx.fillStyle = '#171b21';
    ctx.fillRect(0, 0, s, s);

    const bands: [number, string][] = [
      [0.95, '#1c2129'],
      [0.85, '#13171e'],
      [0.72, '#1f242d'],
      [0.54, '#14181f'],
      [0.36, '#1e232c'],
      [0.20, '#12161c'],
    ];
    for (const [r, col] of bands) {
      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.arc(c, c, c * r, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.strokeStyle = '#c59e52';
    ctx.lineWidth = 4;
    for (const r of [0.85, 0.71, 0.53, 0.35, 0.19]) {
      ctx.beginPath();
      ctx.arc(c, c, c * r, 0, Math.PI * 2);
      ctx.stroke();
    }

    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4;
      ctx.save();
      ctx.translate(c, c);
      ctx.rotate(a);
      ctx.fillStyle = '#242932';
      ctx.fillRect(c * 0.22, -10, c * 0.70, 20);
      ctx.strokeStyle = '#cfa85b';
      ctx.lineWidth = 2.5;
      ctx.strokeRect(c * 0.22, -10, c * 0.70, 20);
      ctx.fillStyle = '#3de8ff';
      ctx.fillRect(c * 0.38, -2, c * 0.15, 4);
      ctx.restore();
    }

    ctx.strokeStyle = 'rgba(62, 234, 255, 0.72)';
    ctx.lineWidth = 3;
    for (let i = 0; i < 8; i++) {
      const a0 = (i * Math.PI) / 4 + 0.14;
      const a1 = ((i + 1) * Math.PI) / 4 - 0.14;
      ctx.beginPath();
      ctx.arc(c, c, c * 0.62, a0, a1);
      ctx.stroke();
    }
    ctx.strokeStyle = 'rgba(62, 234, 255, 0.55)';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(c, c, c * 0.27, 0, Math.PI * 2);
    ctx.stroke();
  });

  // Xenovir BioBloom mycelial ground root decal (512x512)
  const xenovirRootTex = createCanvasTex(512, (ctx, s) => {
    const c = s / 2;
    ctx.clearRect(0, 0, s, s);

    const bg = ctx.createRadialGradient(c, c, 0, c, c, c * 0.86);
    bg.addColorStop(0.0, 'rgba(28, 15, 40, 0.95)');
    bg.addColorStop(0.45, 'rgba(24, 13, 35, 0.72)');
    bg.addColorStop(0.76, 'rgba(18, 10, 28, 0.26)');
    bg.addColorStop(1.0, 'rgba(16, 9, 25, 0.0)');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, s, s);

    let seed = 4219;
    const rand = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };

    for (let i = 0; i < 48; i++) {
      const baseAngle = (i * Math.PI * 2) / 48 + (rand() - 0.5) * 0.08;
      let px = c + Math.cos(baseAngle) * c * 0.14;
      let py = c + Math.sin(baseAngle) * c * 0.14;
      let ang = baseAngle;
      const steps = 12;
      for (let st = 0; st < steps; st++) {
        const t = st / steps;
        ang += (rand() - 0.5) * 0.36;
        const len = c * (0.064 + rand() * 0.032);
        const nx = px + Math.cos(ang) * len;
        const ny = py + Math.sin(ang) * len;
        ctx.strokeStyle = `rgba(50, 30, 68, ${(1 - t) * 0.92})`;
        ctx.lineWidth = (1 - t) * 5.2 + 1.0;
        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(nx, ny);
        ctx.stroke();
        ctx.strokeStyle = i % 2 === 0
          ? `rgba(76, 242, 255, ${(1 - t) * 0.38})`
          : `rgba(198, 82, 245, ${(1 - t) * 0.32})`;
        ctx.lineWidth = (1 - t) * 1.5 + 0.5;
        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(nx, ny);
        ctx.stroke();
        px = nx;
        py = ny;
      }
    }
  });

  // Xenovir organic fibrous sinewy chitin texture (256x256)
  const xenovirChitinTex = createCanvasTex(256, (ctx, s) => {
    ctx.fillStyle = '#261832';
    ctx.fillRect(0, 0, s, s);
    let seed = 9187;
    const rand = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    for (let i = 0; i < 90; i++) {
      const x = rand() * s;
      const y = rand() * s;
      const w = 16 + rand() * 54;
      const h = 4 + rand() * 14;
      ctx.strokeStyle = i % 3 === 0 ? 'rgba(92, 54, 118, 0.55)' : 'rgba(18, 10, 26, 0.72)';
      ctx.lineWidth = 2 + rand() * 3;
      ctx.beginPath();
      ctx.ellipse(x, y, w, h, rand() * Math.PI, 0, Math.PI * 2);
      ctx.stroke();
    }
    // Fine magenta-violet bioluminescent stress veins
    for (let i = 0; i < 24; i++) {
      ctx.strokeStyle = 'rgba(188, 62, 224, 0.34)';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      let px = rand() * s;
      let py = rand() * s;
      ctx.moveTo(px, py);
      for (let k = 0; k < 5; k++) {
        px += (rand() - 0.5) * 42;
        py += (rand() - 0.5) * 42;
        ctx.lineTo(px, py);
      }
      ctx.stroke();
    }
  });

  // Tall pointed-ovoid alien chrysalis geometry (narrows subtly toward crown like concept art!)
  const cocoonGeo = new THREE.SphereGeometry(1, 32, 24);
  const cPos = cocoonGeo.getAttribute('position') as THREE.BufferAttribute;
  for (let i = 0; i < cPos.count; i++) {
    const x = cPos.getX(i);
    const y = cPos.getY(i);
    const z = cPos.getZ(i);
    // Egg taper: slightly fuller at lower-mid, sleeker taper at top
    const taper = 1.0 - Math.max(0, y) * 0.16;
    cPos.setXYZ(i, x * 0.62 * taper, y * 1.18, z * 0.62 * taper);
  }
  cocoonGeo.computeVertexNormals();

  _cache = {
    softGlowTex,
    starburstTex,
    steamTex,
    vanguardDeckTex,
    vanguardRimTex,
    axiomDeckTex,
    xenovirRootTex,
    xenovirChitinTex,
    sporeGeo: new THREE.SphereGeometry(1, 16, 12),
    beaconGeo: new THREE.SphereGeometry(1, 10, 8),
    pipBoxGeo: new THREE.BoxGeometry(1, 1, 1),
    pipDiamondGeo: new THREE.OctahedronGeometry(1, 0),
    pylonGeo: new THREE.OctahedronGeometry(1, 0),
    pylonCollarGeo: new THREE.TorusGeometry(0.72, 0.14, 6, 8),
    cocoonGeo,
    petalGeo: buildRupturedPetalGeo(),
    chitinRibGeo: buildCurvedChitinRibGeo(),
    organicNestGeo: buildOrganicNestGeo(),
  };
  return _cache;
}

// ============================================================================
// Custom Shaders
// ============================================================================

function createProgressArcShader(
  activeColor: THREE.Color,
  hotCoreColor: THREE.Color,
  trackColor: THREE.Color,
  startAngle: number,
  innerR: number,
  outerR: number,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uProgress: { value: 0.2 },
      uTime: { value: 0 },
      uActiveColor: { value: activeColor },
      uHotColor: { value: hotCoreColor },
      uTrackColor: { value: trackColor },
      uStartAngle: { value: startAngle },
      uInnerR: { value: innerR },
      uOuterR: { value: outerR },
    },
    vertexShader: /* glsl */ `
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uProgress;
      uniform float uTime;
      uniform vec3 uActiveColor;
      uniform vec3 uHotColor;
      uniform vec3 uTrackColor;
      uniform float uStartAngle;
      uniform float uInnerR;
      uniform float uOuterR;
      varying vec3 vLocalPos;

      const float TWO_PI = 6.28318530718;

      void main() {
        float ang = atan(vLocalPos.y, vLocalPos.x);
        float rel = mod(uStartAngle - ang, TWO_PI) / TWO_PI;

        float r = length(vLocalPos.xy);
        float rNorm = clamp((r - uInnerR) / max(0.001, uOuterR - uInnerR), 0.0, 1.0);
        float coreBand = exp(-pow((rNorm - 0.5) * 4.2, 2.0));

        float isLit = 1.0 - smoothstep(uProgress - 0.006, uProgress + 0.006, rel);
        float pulse = 0.95 + 0.05 * sin(uTime * 5.0);

        float headDist = abs(rel - uProgress);
        float headGlow = exp(-pow(headDist * 32.0, 2.0)) * step(0.01, uProgress) * step(uProgress, 0.99);

        // Rich saturated glow without washing out to white
        vec3 litCol = uActiveColor * (1.20 * pulse) + uHotColor * (coreBand * 0.34 + headGlow * 0.65);
        vec3 col = mix(uTrackColor, litCol, isLit);

        float readyBoost = smoothstep(0.94, 0.99, uProgress);
        col += uHotColor * readyBoost * coreBand * 0.16;

        float alpha = mix(0.80, 0.98, isLit);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createVanguardWeldFlashSprite(): THREE.Sprite {
  const cache = getSharedCache();
  const mat = new THREE.SpriteMaterial({
    map: cache.starburstTex,
    color: 0xffc870,
    transparent: true,
    opacity: 0.96,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const sp = new THREE.Sprite(mat);
  sp.scale.setScalar(0.24);
  sp.visible = false;
  return sp;
}

function createRectProgressStripShader(halfX: number, halfZ: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uProgress: { value: 0.0 },
      uTime: { value: 0.0 },
      uHalfX: { value: halfX },
      uHalfZ: { value: halfZ },
      uColorStart: { value: new THREE.Color(0xff8414) },
      uColorEnd: { value: new THREE.Color(0xffdf82) },
      uTrackColor: { value: new THREE.Color(0x161c24) },
    },
    vertexShader: `
      varying vec2 vLocal;
      void main() {
        vLocal = position.xy;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform float uProgress;
      uniform float uTime;
      uniform float uHalfX;
      uniform float uHalfZ;
      uniform vec3 uColorStart;
      uniform vec3 uColorEnd;
      uniform vec3 uTrackColor;
      varying vec2 vLocal;

      void main() {
        vec2 d = abs(vLocal) - vec2(uHalfX, uHalfZ);
        float sdf = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
        // Sleek perimeter strip hugging the rectangular steel grate curb
        float band = 1.0 - smoothstep(0.018, 0.036, abs(sdf));
        if (band < 0.02) discard;

        // Compute normalized clockwise perimeter parameter t in [0, 1] starting from front-center
        float perim = 4.0 * (uHalfX + uHalfZ);
        float dist = 0.0;
        if (abs(vLocal.y - (-uHalfZ)) <= abs(vLocal.x - uHalfX) && vLocal.y <= 0.0 && abs(vLocal.x) <= uHalfX + 0.05) {
          // Front edge (y = -halfZ), moving left-to-right from x=0
          dist = (vLocal.x >= 0.0) ? vLocal.x : (perim + vLocal.x);
        } else if (vLocal.x > 0.0 && abs(vLocal.y) <= uHalfZ + 0.05) {
          // Right edge
          dist = uHalfX + (vLocal.y + uHalfZ);
        } else if (vLocal.y > 0.0 && abs(vLocal.x) <= uHalfX + 0.05) {
          // Back edge
          dist = uHalfX + 2.0 * uHalfZ + (uHalfX - vLocal.x);
        } else {
          // Left edge
          dist = 3.0 * uHalfX + 2.0 * uHalfZ + (uHalfZ - vLocal.y);
        }
        float t = clamp(dist / perim, 0.0, 1.0);
        float p = clamp(uProgress, 0.0, 1.0);

        float filled = smoothstep(p + 0.008, p - 0.008, t);
        float head = exp(-abs(t - p) * 48.0) * step(0.02, p) * step(p, 0.995);
        float pulse = 0.90 + 0.10 * sin(uTime * 5.0 + t * 22.0);

        // Subtle segmented industrial tick marks along the rail
        float ticks = 0.84 + 0.16 * smoothstep(0.35, 0.65, sin(t * 96.0 * 3.14159));

        vec3 fillCol = mix(uColorStart, uColorEnd, t) * (1.28 * pulse * ticks);
        vec3 col = mix(uTrackColor * 0.9, fillCol, filled) + vec3(1.0, 0.95, 0.78) * head * 1.45;
        float alpha = band * mix(0.38, 0.92, filled) + band * head * 0.4;
        gl_FragColor = vec4(col, clamp(alpha, 0.0, 1.0));
      }
    `,
  });
}

function createUnderGrateGlowShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0.0 },
      uIntensity: { value: 0.0 },
      uAmber: { value: new THREE.Color(0xff8a24) },
      uCyan: { value: new THREE.Color(0x28c8ff) },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform float uTime;
      uniform float uIntensity;
      uniform vec3 uAmber;
      uniform vec3 uCyan;
      varying vec2 vUv;

      void main() {
        vec2 c = (vUv - 0.5) * 2.0;
        float edgeX = smoothstep(1.0, 0.68, abs(c.x));
        float edgeY = smoothstep(1.0, 0.68, abs(c.y));
        float rectMask = edgeX * edgeY;
        float centerRad = length(c * vec2(1.0, 0.92));
        float core = exp(-centerRad * centerRad * 2.1);
        float scan = 0.85 + 0.15 * sin(uTime * 3.8 - centerRad * 8.0);
        vec3 col = mix(uAmber * 0.65, uCyan * 0.72, 0.38 + 0.25 * sin(uTime * 1.9)) * core * scan;
        float alpha = rectMask * core * uIntensity * 0.52;
        if (alpha < 0.004) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function createVanguardBlueprintShader(upperClipPlane: THREE.Plane): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    side: THREE.FrontSide,
    clipping: true,
    clippingPlanes: [upperClipPlane],
    uniforms: {
      uSeamY: { value: 0 },
      uTime: { value: 0 },
    },
    vertexShader: /* glsl */ `
      #include <clipping_planes_pars_vertex>
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        vec4 mvPosition = viewMatrix * wp;
        #include <clipping_planes_vertex>
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: /* glsl */ `
      #include <clipping_planes_pars_fragment>
      uniform float uSeamY;
      uniform float uTime;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;

      float gridLine(vec2 coord, float scale, float width) {
        vec2 g = abs(fract(coord * scale - 0.5) - 0.5) / max(fwidth(coord * scale), vec2(0.001));
        float line = min(g.x, g.y);
        return 1.0 - smoothstep(0.0, width, line);
      }

      void main() {
        #include <clipping_planes_fragment>
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float ndv = abs(dot(n, viewDir));
        float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.65);

        vec3 w = pow(abs(n), vec3(4.0));
        w /= max(0.001, w.x + w.y + w.z);

        float fine =
          gridLine(vWorldPos.yz, 12.0, 1.05) * w.x +
          gridLine(vWorldPos.xz, 12.0, 1.05) * w.y +
          gridLine(vWorldPos.xy, 12.0, 1.05) * w.z;

        float major =
          gridLine(vWorldPos.yz, 3.8, 1.30) * w.x +
          gridLine(vWorldPos.xz, 3.8, 1.30) * w.y +
          gridLine(vWorldPos.xy, 3.8, 1.30) * w.z;

        float scan = 0.90 + 0.10 * sin(vWorldPos.y * 56.0 - uTime * 4.5);
        float seamDist = abs(vWorldPos.y - uSeamY);
        float seamHot = exp(-seamDist * 19.0);
        float seamCore = exp(-seamDist * 48.0);

        // Sleek translucent holo-blue blueprint (matches Vanguard concept plate)
        vec3 deepHolo = vec3(0.04, 0.22, 0.42);
        vec3 lineCyan = vec3(0.28, 0.78, 1.02);
        vec3 rimCyan = vec3(0.46, 0.88, 1.08);
        vec3 amberHot = vec3(1.65, 0.62, 0.08);
        vec3 whiteHot = vec3(2.1, 1.75, 1.05);

        vec3 col = deepHolo * (0.58 + 0.35 * ndv);
        col = mix(col, lineCyan, clamp(fine * 0.45 + major * 0.75, 0.0, 1.0));
        col += rimCyan * fresnel * 0.72;
        col *= scan;
        col = mix(col, amberHot, clamp(seamHot * 0.95, 0.0, 1.0));
        col += whiteHot * seamCore * 0.65;

        float alpha = clamp(0.22 + fresnel * 0.52 + fine * 0.22 + major * 0.34 + seamHot * 0.55, 0.0, 0.92);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function createVanguardWeldSeamShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uIntensity: { value: 1.0 },
    },
    vertexShader: /* glsl */ `
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uIntensity;
      varying vec3 vLocalPos;
      void main() {
        float ang = atan(vLocalPos.z, vLocalPos.x);
        float shimmer = 0.85 + 0.15 * sin(ang * 10.0 + uTime * 11.0);
        float h1 = exp(-pow(sin((ang - 0.5) * 0.5), 2.0) * 16.0);
        float h2 = exp(-pow(sin((ang - 2.6) * 0.5), 2.0) * 16.0);
        float hot = clamp(h1 + h2, 0.0, 1.0);
        vec3 orange = vec3(1.35, 0.45, 0.05);
        vec3 whiteHot = vec3(1.90, 1.35, 0.55);
        vec3 col = mix(orange, whiteHot, hot * 0.72) * shimmer * uIntensity;
        gl_FragColor = vec4(col, 0.92 * uIntensity);
      }
    `,
  });
}

function createAxiomVoronoiShader(upperClipPlane: THREE.Plane): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    side: THREE.FrontSide,
    clipping: true,
    clippingPlanes: [upperClipPlane],
    uniforms: {
      uSeamY: { value: 0 },
      uTime: { value: 0 },
    },
    vertexShader: /* glsl */ `
      #include <clipping_planes_pars_vertex>
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        vec4 mvPosition = viewMatrix * wp;
        #include <clipping_planes_vertex>
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: /* glsl */ `
      #include <clipping_planes_pars_fragment>
      uniform float uSeamY;
      uniform float uTime;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;

      vec3 hash33(vec3 p) {
        p = fract(p * vec3(0.1031, 0.1030, 0.0973));
        p += dot(p, p.yxz + 33.33);
        return fract((p.xxy + p.yxx) * p.zyx);
      }

      float voronoiEdge(vec3 x) {
        vec3 n = floor(x);
        vec3 f = fract(x);
        float d1 = 8.0;
        float d2 = 8.0;
        for (int k = -1; k <= 1; k++) {
          for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
              vec3 g = vec3(float(i), float(j), float(k));
              vec3 o = hash33(n + g);
              o = 0.5 + 0.36 * sin(uTime * 0.7 + 6.2831 * o);
              vec3 r = g + o - f;
              float d = dot(r, r);
              if (d < d1) {
                d2 = d1;
                d1 = d;
              } else if (d < d2) {
                d2 = d;
              }
            }
          }
        }
        return sqrt(d2) - sqrt(d1);
      }

      void main() {
        #include <clipping_planes_fragment>
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float ndv = abs(dot(n, viewDir));
        float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.80);

        // Razor-sharp crystalline Voronoi wireframe lattice
        float edgeDist = voronoiEdge(vWorldPos * 9.5);
        float lattice = 1.0 - smoothstep(0.015, 0.085, edgeDist);
        float seamDist = abs(vWorldPos.y - uSeamY);
        float seamBand = exp(-seamDist * 22.0);

        vec3 deepCrystal = vec3(0.02, 0.15, 0.28);
        vec3 cyanLattice = vec3(0.22, 0.84, 1.05);
        vec3 rimCyan = vec3(0.34, 0.92, 1.10);
        vec3 goldSeam = vec3(1.32, 1.02, 0.42);

        vec3 col = deepCrystal * (0.55 + 0.35 * ndv);
        col = mix(col, cyanLattice, clamp(lattice * 0.92, 0.0, 1.0));
        col += rimCyan * fresnel * 0.65;
        col = mix(col, goldSeam, clamp(seamBand * 0.88, 0.0, 1.0));

        float alpha = clamp(0.24 + fresnel * 0.46 + lattice * 0.50 + seamBand * 0.42, 0.0, 0.92);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function createAxiomHexScanShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.9 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vPos;
      void main() {
        vPos = (uv - 0.5) * 2.0;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vPos;

      float hexDist(vec2 p) {
        p = abs(p);
        float c = dot(p, normalize(vec2(1.0, 1.7320508)));
        return max(c, p.x);
      }

      float hexGrid(vec2 uv, float scale) {
        uv *= scale;
        vec2 r = vec2(1.0, 1.7320508);
        vec2 h = r * 0.5;
        vec2 a = mod(uv, r) - h;
        vec2 b = mod(uv - h, r) - h;
        vec2 gv = dot(a, a) < dot(b, b) ? a : b;
        float d = 0.5 - hexDist(gv);
        return 1.0 - smoothstep(0.012, 0.048, d);
      }

      void main() {
        float dist = length(vPos);
        if (dist > 1.0) discard;

        float c = cos(uTime * 0.35);
        float s = sin(uTime * 0.35);
        vec2 rp = mat2(c, -s, s, c) * vPos;

        float hex = hexGrid(rp, 5.4);
        float outerRing = smoothstep(0.92, 0.97, dist) * (1.0 - smoothstep(0.97, 1.0, dist));

        // Sleek antique-gold + electric-cyan translucent hex grid
        vec3 gold = vec3(1.18, 0.88, 0.38);
        vec3 cyan = vec3(0.24, 0.88, 1.08);
        vec3 col = mix(cyan, gold, clamp(hex * 0.82 + outerRing * 0.65, 0.0, 1.0));

        float edgeFade = 1.0 - smoothstep(0.95, 1.0, dist);
        float alpha = clamp((0.03 + hex * 0.52 + outerRing * 0.88) * edgeFade * uOpacity, 0.0, 0.82);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function createXenovirChrysalisShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.FrontSide,
    uniforms: {
      uTime: { value: 0 },
      uProgress: { value: 0.2 },
      uOpacity: { value: 0.88 },
    },
    vertexShader: /* glsl */ `
      uniform float uTime;
      uniform float uProgress;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;
      void main() {
        vec3 p = position;
        float pulse = sin(uTime * 4.2 + p.y * 5.0 + p.x * 3.0) * (0.015 + uProgress * 0.012);
        p += normal * pulse;
        vLocalPos = p;
        vec4 wp = modelMatrix * vec4(p, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uProgress;
      uniform float uOpacity;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;

      float hash31(vec3 p) {
        p = fract(p * 0.1031);
        p += dot(p, p.yzx + 33.33);
        return fract((p.x + p.y) * p.z);
      }

      float noise3(vec3 x) {
        vec3 i = floor(x);
        vec3 f = fract(x);
        f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(mix(hash31(i + vec3(0,0,0)), hash31(i + vec3(1,0,0)), f.x),
              mix(hash31(i + vec3(0,1,0)), hash31(i + vec3(1,1,0)), f.x), f.y),
          mix(mix(hash31(i + vec3(0,0,1)), hash31(i + vec3(1,0,1)), f.x),
              mix(hash31(i + vec3(0,1,1)), hash31(i + vec3(1,1,1)), f.x), f.y),
          f.z
        );
      }

      float ridgedVein(vec3 p) {
        float v = 0.0;
        float amp = 0.65;
        for (int i = 0; i < 3; i++) {
          float n = noise3(p);
          float r = 1.0 - abs(n * 2.0 - 1.0);
          v += pow(r, 7.0) * amp;
          p = p * 2.2 + vec3(1.7, 3.1, 2.3);
          amp *= 0.48;
        }
        return clamp(v, 0.0, 1.0);
      }

      void main() {
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float ndv = abs(dot(n, viewDir));
        float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.85);

        vec3 q = vLocalPos * vec3(4.5, 2.6, 4.5) + vec3(0.0, -uTime * 0.16, 0.0);
        float veinA = ridgedVein(q);
        float veinB = ridgedVein(q * 1.7 + vec3(4.2, uTime * 0.14, 1.9));
        float veins = smoothstep(0.28, 0.78, veinA + veinB * 0.50);

        float magMix = smoothstep(0.32, 0.72, uProgress);
        vec3 cyanOpalescent = vec3(0.26, 0.90, 1.04);
        vec3 magentaVivid = vec3(1.10, 0.22, 1.06);
        vec3 deepMembrane = mix(vec3(0.06, 0.22, 0.30), vec3(0.05, 0.08, 0.14), magMix);

        // At 65%, veins concentrate near rim & top/bottom so the dark Xenovir unit inside is super clear!
        float centerWindow = mix(1.0, 0.28 + 0.72 * fresnel, magMix);
        vec3 veinCol = mix(cyanOpalescent, mix(cyanOpalescent, magentaVivid, smoothstep(-0.1, 0.5, veinB)), magMix);
        vec3 rimCol = mix(cyanOpalescent, mix(cyanOpalescent, magentaVivid, 0.16), magMix) * 1.22;

        vec3 lightDir = normalize(vec3(0.45, 0.8, 0.4));
        float spec = pow(max(0.0, dot(reflect(-lightDir, n), viewDir)), 28.0) * 0.55;

        vec3 col = deepMembrane * (0.36 + 0.28 * ndv)
          + veinCol * veins * 1.48 * centerWindow
          + rimCol * fresnel * 1.12
          + vec3(0.75, 0.96, 1.0) * spec;

        float centerAlpha = mix(0.58, 0.05, smoothstep(0.28, 0.58, uProgress));
        float alpha = clamp((centerAlpha + fresnel * 0.82 + veins * 0.44 * centerWindow) * uOpacity, 0.0, 0.90);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function createXenovirPetalShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.85 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float fresnel = pow(1.0 - abs(dot(n, viewDir)), 1.55);

        // Organic branching vein streaks radiating out to torn membrane edge
        float vein = pow(0.5 + 0.5 * sin(vUv.x * 28.0 + sin(vUv.y * 9.0) * 2.0), 6.0);
        float edgeGlow = smoothstep(0.70, 0.98, vUv.y) + smoothstep(0.38, 0.5, abs(vUv.x - 0.5));

        // Gossamer translucent opalescent violet-cyan bio-membrane (strictly NO white blowout!)
        float cell = 0.5 + 0.5 * sin(vUv.x * 34.0 + vUv.y * 18.0) * cos(vUv.y * 22.0 - vUv.x * 16.0);
        vec3 deepViolet = vec3(0.16, 0.08, 0.32);
        vec3 cyanRim = vec3(0.22, 0.62, 0.82);
        vec3 magentaVein = vec3(0.74, 0.18, 0.82);

        vec3 col = mix(deepViolet, cyanRim * 0.70, vUv.y * 0.45 + fresnel * 0.42);
        col += mix(cyanRim, magentaVein, 0.58) * (vein * 0.44 + edgeGlow * 0.32);

        float tipFade = 1.0 - smoothstep(0.88, 1.0, vUv.y);
        float gossamer = 0.62 + 0.38 * cell;
        float alpha = clamp((0.14 + fresnel * 0.25 + vein * 0.22 + edgeGlow * 0.20) * gossamer * tipFade * uOpacity, 0.0, 0.56);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

// ============================================================================
// Factory: createUnitConstructionRig
// ============================================================================

export function createUnitConstructionRig(options: UnitConstructionRigOptions): UnitConstructionRig {
  const { unitKind, style, prefab, targetW, team } = options;
  const embedded = Boolean(options.embedded);
  const cache = getSharedCache();
  const root = new THREE.Group();

  const clipPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
  const upperClipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  const localGeos: THREE.BufferGeometry[] = [];
  const localMats: THREE.Material[] = [];

  const solidModel = SkeletonUtils.clone(prefab);
  solidModel.updateMatrixWorld(true);
  const rawBox = new THREE.Box3().setFromObject(solidModel);
  const rawSize = rawBox.getSize(new THREE.Vector3());
  const maxHoriz = Math.max(0.01, rawSize.x, rawSize.z);
  const s = targetW / maxHoriz;
  const baseModelY = -rawBox.min.y * s;
  const modelHeight = Math.max(0.6, rawSize.y * s);

  solidModel.scale.setScalar(s);
  solidModel.userData._fullScale = s;
  solidModel.position.y = baseModelY;
  solidModel.rotation.y = team === 0 ? 0 : Math.PI;
  solidModel.traverse((obj) => {
    if ((obj as THREE.Mesh).isMesh) {
      const mesh = obj as THREE.Mesh;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      const srcMats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      const cloned = srcMats.map((m) => {
        const cm = m.clone();
        if (style === 'gantry' || style === 'hologram') {
          cm.clippingPlanes = [clipPlane];
          cm.clipShadows = true;
        }
        cm.needsUpdate = true;
        return cm;
      });
      mesh.material = Array.isArray(mesh.material) ? cloned : cloned[0];
    }
  });
  root.add(solidModel);

  const state: RigInternalState = {
    clipPlane,
    upperClipPlane,
    queuePips: [],
    sparkTimer: 0,
    localGeos,
    localMats,
  };

  let upperModel: THREE.Object3D | undefined;

  // ==========================================================================
  // VANGUARD COALITION
  // ==========================================================================
  if (style === 'gantry') {
    const isEmbeddedGantry = options.buildingKey === 'vanguard_gantry';
    state.embeddedGantry = isEmbeddedGantry;
    const padR = Math.max(0.82, targetW * 1.04);

    const blueprintMat = createVanguardBlueprintShader(upperClipPlane);
    localMats.push(blueprintMat);
    state.upperShaderMat = blueprintMat;

    upperModel = SkeletonUtils.clone(prefab);
    upperModel.scale.setScalar(s);
    upperModel.position.y = baseModelY;
    upperModel.rotation.y = solidModel.rotation.y;
    upperModel.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = false;
        mesh.receiveShadow = false;
        mesh.material = blueprintMat;
      }
    });
    root.add(upperModel);

    if (isEmbeddedGantry) {
      // Integrated Strider Gantry bay: keep the real rectangular steel grate floor visible!
      // Light up the recessed sub-deck pit underneath the 3D steel grating slats.
      const underGrateGeo = new THREE.PlaneGeometry(1.86, 2.02);
      localGeos.push(underGrateGeo);
      const underGrateMat = createUnderGrateGlowShader();
      localMats.push(underGrateMat);
      state.underGrateMat = underGrateMat;
      const underGrateMesh = new THREE.Mesh(underGrateGeo, underGrateMat);
      underGrateMesh.rotation.x = -Math.PI / 2;
      underGrateMesh.position.y = -0.024;
      root.add(underGrateMesh);

      // Sleek rectangular bay perimeter progress strip hugging the real steel grate curb
      const rectHalfX = 0.935;
      const rectHalfZ = 1.025;
      const rectProgGeo = new THREE.PlaneGeometry(rectHalfX * 2.0 + 0.14, rectHalfZ * 2.0 + 0.14);
      localGeos.push(rectProgGeo);
      const rectProgMat = createRectProgressStripShader(rectHalfX, rectHalfZ);
      localMats.push(rectProgMat);
      state.rectProgressMat = rectProgMat;
      const rectProgMesh = new THREE.Mesh(rectProgGeo, rectProgMat);
      rectProgMesh.rotation.x = -Math.PI / 2;
      rectProgMesh.position.y = 0.009;
      root.add(rectProgMesh);

      // Subtle amber glow boosts aligned directly over the Strider Gantry's 4 real corner bollards
      const beaconGlowMat = new THREE.SpriteMaterial({
        map: cache.softGlowTex,
        color: 0xff9a28,
        transparent: true,
        opacity: 0.65,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      localMats.push(beaconGlowMat);
      const beaconSprites: THREE.Sprite[] = [];
      const cornerCoords: [number, number][] = [
        [-0.983, -0.864],
        [ 0.983, -0.864],
        [-0.983,  0.864],
        [ 0.983,  0.864],
      ];
      for (const [bx, bz] of cornerCoords) {
        const glow = new THREE.Sprite(beaconGlowMat);
        glow.position.set(bx, 0.048, bz);
        glow.scale.setScalar(0.26);
        root.add(glow);
        beaconSprites.push(glow);
      }
      state.beaconSprites = beaconSprites;

      // 5 sleek queue LED pips tucked along the front steel grate curb
      const pipMat = new THREE.MeshBasicMaterial({ color: 0xff9d2e });
      localMats.push(pipMat);
      for (let i = 0; i < 5; i++) {
        const pip = new THREE.Mesh(cache.pipBoxGeo, pipMat);
        pip.scale.set(0.065, 0.020, 0.028);
        pip.position.set((i - 2) * 0.11, 0.016, rectHalfZ + 0.045);
        pip.visible = false;
        root.add(pip);
        state.queuePips.push(pip);
      }
    } else {
    const gunmetalMat = new THREE.MeshStandardMaterial({
      color: 0x46484b,
      roughness: 0.66,
      metalness: 0.36,
    });
    const rimPlateMat = new THREE.MeshStandardMaterial({
      map: cache.vanguardRimTex,
      roughness: 0.60,
      metalness: 0.45,
    });
    const darkSteelMat = new THREE.MeshStandardMaterial({
      color: 0x22262b,
      roughness: 0.64,
      metalness: 0.48,
    });
    const yellowArmMat = new THREE.MeshStandardMaterial({
      color: 0xb57f22,
      roughness: 0.54,
      metalness: 0.40,
    });
    const deckMat = new THREE.MeshStandardMaterial({
      map: cache.vanguardDeckTex,
      roughness: 0.64,
      metalness: 0.40,
    });
    localMats.push(gunmetalMat, rimPlateMat, darkSteelMat, yellowArmMat, deckMat);

    // Beveled octagonal armored base
    const padBaseGeo = new THREE.CylinderGeometry(padR, padR * 1.07, 0.14, 8);
    localGeos.push(padBaseGeo);
    const padBase = new THREE.Mesh(padBaseGeo, gunmetalMat);
    padBase.rotation.y = Math.PI / 8;
    padBase.position.y = -0.035;
    padBase.receiveShadow = true;
    root.add(padBase);

    const deckGeo = new THREE.CircleGeometry(padR * 0.85, 32);
    localGeos.push(deckGeo);
    const deck = new THREE.Mesh(deckGeo, deckMat);
    deck.rotation.x = -Math.PI / 2;
    deck.position.y = 0.036;
    deck.receiveShadow = true;
    root.add(deck);

    // Textured armored octagonal curb ring + 8 corner lug brackets
    const rimGeo = new THREE.RingGeometry(padR * 0.83, padR * 1.0, 8);
    localGeos.push(rimGeo);
    const rim = new THREE.Mesh(rimGeo, rimPlateMat);
    rim.rotation.x = -Math.PI / 2;
    rim.rotation.z = Math.PI / 8;
    rim.position.y = 0.042;
    root.add(rim);

    const lugGeo = new THREE.BoxGeometry(0.11, 0.045, 0.09);
    localGeos.push(lugGeo);
    for (let i = 0; i < 8; i++) {
      const a = Math.PI / 8 + (i * Math.PI) / 4;
      const lug = new THREE.Mesh(lugGeo, darkSteelMat);
      lug.position.set(Math.cos(a) * padR * 0.94, 0.045, Math.sin(a) * padR * 0.94);
      lug.rotation.y = -a;
      root.add(lug);
    }

    // Flush recessed circular amber floor progress arc (rich fiery amber-orange!)
    const progInner = padR * 0.60;
    const progOuter = padR * 0.655;
    const progGeo = new THREE.RingGeometry(progInner, progOuter, 64);
    localGeos.push(progGeo);
    const progMat = createProgressArcShader(
      new THREE.Color(0xff8414),
      new THREE.Color(0xffd878),
      new THREE.Color(0x16191e),
      -Math.PI * 0.62,
      progInner,
      progOuter,
    );
    localMats.push(progMat);
    state.progressRingMat = progMat;
    const progMesh = new THREE.Mesh(progGeo, progMat);
    progMesh.rotation.x = -Math.PI / 2;
    progMesh.position.y = 0.044;
    root.add(progMesh);

    // 4 Corner Amber Beacons
    const beaconMat = new THREE.MeshBasicMaterial({ color: 0xffb43c });
    const beaconGlowMat = new THREE.SpriteMaterial({
      map: cache.softGlowTex,
      color: 0xff8c1c,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(beaconMat, beaconGlowMat);
    const beaconSprites: THREE.Sprite[] = [];
    const postGeo = new THREE.CylinderGeometry(0.030, 0.042, 0.07, 6);
    localGeos.push(postGeo);

    for (let i = 0; i < 4; i++) {
      const a = Math.PI * 0.25 + i * Math.PI * 0.5;
      const bx = Math.cos(a) * padR * 0.85;
      const bz = Math.sin(a) * padR * 0.85;
      const post = new THREE.Mesh(postGeo, darkSteelMat);
      post.position.set(bx, 0.062, bz);
      root.add(post);

      const led = new THREE.Mesh(cache.beaconGeo, beaconMat);
      led.scale.setScalar(0.024);
      led.position.set(bx, 0.10, bz);
      root.add(led);

      const glow = new THREE.Sprite(beaconGlowMat);
      glow.position.set(bx, 0.103, bz);
      glow.scale.setScalar(0.20);
      root.add(glow);
      beaconSprites.push(glow);
    }
    state.beaconSprites = beaconSprites;

    // 5 Queue LED Pips
    const pipMat = new THREE.MeshBasicMaterial({ color: 0xff9d2e });
    localMats.push(pipMat);
    for (let i = 0; i < 5; i++) {
      const pip = new THREE.Mesh(cache.pipBoxGeo, pipMat);
      pip.scale.set(0.06, 0.022, 0.026);
      pip.position.set((i - 2) * 0.095, 0.052, padR * 0.90);
      pip.visible = false;
      root.add(pip);
      state.queuePips.push(pip);
    }

    // 2 Compact Heavy-Industrial Robotic Welding Arms
    const armTurretGeo = new THREE.CylinderGeometry(0.115, 0.145, 0.13, 10);
    const l1 = Math.max(0.40, modelHeight * 0.34);
    const l2 = Math.max(0.38, modelHeight * 0.32);
    const lowerBoomGeo = new THREE.BoxGeometry(0.098, l1, 0.098);
    lowerBoomGeo.translate(0, l1 * 0.5, 0);
    const sleeveGeo = new THREE.BoxGeometry(0.106, l1 * 0.32, 0.106);
    sleeveGeo.translate(0, l1 * 0.45, 0);
    const pistonGeo = new THREE.CylinderGeometry(0.022, 0.022, l1 * 0.85, 6);
    pistonGeo.translate(0, l1 * 0.45, -0.065);
    const jointGeo = new THREE.CylinderGeometry(0.072, 0.072, 0.125, 10);
    jointGeo.rotateX(Math.PI / 2);
    const upperBoomGeo = new THREE.BoxGeometry(0.076, l2, 0.076);
    upperBoomGeo.translate(0, l2 * 0.5, 0);
    const torchGeo = new THREE.CylinderGeometry(0.018, 0.038, 0.14, 8);
    torchGeo.translate(0, l2 + 0.065, 0);
    localGeos.push(armTurretGeo, lowerBoomGeo, sleeveGeo, pistonGeo, jointGeo, upperBoomGeo, torchGeo);

    const flashMat = new THREE.SpriteMaterial({
      map: cache.starburstTex,
      color: 0xffc870,
      transparent: true,
      opacity: 0.96,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(flashMat);

    const arms: VanguardArmRig[] = [];
    for (const side of [-1, 1] as const) {
      const basePos = new THREE.Vector3(side * padR * 0.73, 0.065, 0.04);
      const turret = new THREE.Group();
      turret.position.copy(basePos);

      const baseMesh = new THREE.Mesh(armTurretGeo, darkSteelMat);
      baseMesh.position.y = 0.04;
      turret.add(baseMesh);

      const lowerPivot = new THREE.Group();
      lowerPivot.position.y = 0.09;
      const lowerMesh = new THREE.Mesh(lowerBoomGeo, yellowArmMat);
      lowerMesh.castShadow = true;
      lowerPivot.add(lowerMesh);
      lowerPivot.add(new THREE.Mesh(sleeveGeo, darkSteelMat));
      lowerPivot.add(new THREE.Mesh(pistonGeo, darkSteelMat));
      lowerPivot.add(new THREE.Mesh(jointGeo, darkSteelMat));

      const upperPivot = new THREE.Group();
      upperPivot.position.y = l1;
      const elbowJoint = new THREE.Mesh(jointGeo, darkSteelMat);
      elbowJoint.scale.setScalar(0.84);
      upperPivot.add(elbowJoint);

      const upperMesh = new THREE.Mesh(upperBoomGeo, yellowArmMat);
      upperMesh.castShadow = true;
      upperPivot.add(upperMesh);

      const torchMesh = new THREE.Mesh(torchGeo, darkSteelMat);
      upperPivot.add(torchMesh);

      const torchTip = new THREE.Object3D();
      torchTip.position.set(0, l2 + 0.135, 0);
      upperPivot.add(torchTip);

      const flashSprite = new THREE.Sprite(flashMat);
      flashSprite.scale.setScalar(0.38);
      torchTip.add(flashSprite);

      lowerPivot.add(upperPivot);
      turret.add(lowerPivot);
      root.add(turret);

      arms.push({ side, turret, lowerPivot, upperPivot, torchTip, flashSprite, basePos, l1, l2 });
    }
    state.arms = arms;

    }

    // Tight glowing orange-hot weld seam belt hugging torso during mid-assembly (p > 0.35)
    const seamGeo = new THREE.TorusGeometry(targetW * 0.135, 0.013, 8, 32);
    seamGeo.rotateX(Math.PI / 2);
    localGeos.push(seamGeo);
    const seamMat = createVanguardWeldSeamShader();
    localMats.push(seamMat);
    state.weldSeamMat = seamMat;
    const weldSeamRing = new THREE.Mesh(seamGeo, seamMat);
    weldSeamRing.position.y = 0.2;
    root.add(weldSeamRing);
    state.weldSeamRing = weldSeamRing;

    // Directional amber sparks
    const sparkCount = 32;
    const sparkPos = new Float32Array(sparkCount * 3);
    const sparkSeeds = new Float32Array(sparkCount * 4);
    for (let i = 0; i < sparkCount; i++) {
      sparkSeeds[i * 4 + 0] = Math.random();
      sparkSeeds[i * 4 + 1] = i % 2 === 0 ? -1 : 1;
      sparkSeeds[i * 4 + 2] = (Math.random() - 0.5) * Math.PI * 1.4;
      sparkSeeds[i * 4 + 3] = 0.4 + Math.random() * 0.9;
    }
    const sparkGeo = new THREE.BufferGeometry();
    sparkGeo.setAttribute('position', new THREE.BufferAttribute(sparkPos, 3));
    localGeos.push(sparkGeo);
    const sparkMat = new THREE.PointsMaterial({
      map: cache.softGlowTex,
      color: 0xffa832,
      size: 0.10,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    localMats.push(sparkMat);
    const sparkPoints = new THREE.Points(sparkGeo, sparkMat);
    sparkPoints.frustumCulled = false;
    root.add(sparkPoints);
    state.sparkPoints = sparkPoints;
    state.sparkSeeds = sparkSeeds;

    // Hydraulic Floor Exhaust Grates + Wispy White Steam Plumes (p >= 0.94)
    if (!isEmbeddedGantry) {
      const ventDarkMat = new THREE.MeshStandardMaterial({ color: 0x22262b, roughness: 0.64, metalness: 0.48 });
      localMats.push(ventDarkMat);
    const ventGeo = new THREE.BoxGeometry(0.16, 0.04, 0.12);
    localGeos.push(ventGeo);
    for (const side of [-1, 1]) {
      const vent = new THREE.Mesh(ventGeo, ventDarkMat);
      vent.position.set(side * padR * 0.74, 0.055, 0.06);
      root.add(vent);
    }

    }

    const steamCount = 20;
    const steamSprites: THREE.Sprite[] = [];
    const steamSeeds = new Float32Array(steamCount * 3);
    for (let i = 0; i < steamCount; i++) {
      const sm = new THREE.SpriteMaterial({
        map: cache.steamTex,
        color: 0xe6eef6,
        transparent: true,
        opacity: 0.0,
        depthWrite: false,
      });
      localMats.push(sm);
      const sp = new THREE.Sprite(sm);
      sp.visible = false;
      root.add(sp);
      steamSprites.push(sp);
      steamSeeds[i * 3 + 0] = i % 2 === 0 ? -1 : 1;
      steamSeeds[i * 3 + 1] = i / steamCount;
      steamSeeds[i * 3 + 2] = (Math.random() - 0.5) * 0.07;
    }
    state.steamSprites = steamSprites;
    state.steamSeeds = steamSeeds;
  }

  // ==========================================================================
  // THE AXIOM COLLECTIVE
  // ==========================================================================
  else if (style === 'hologram') {
    const plinthR = Math.max(0.84, targetW * 1.08);

    const voronoiMat = createAxiomVoronoiShader(upperClipPlane);
    localMats.push(voronoiMat);
    state.upperShaderMat = voronoiMat;

    upperModel = SkeletonUtils.clone(prefab);
    upperModel.scale.setScalar(s);
    upperModel.position.y = baseModelY;
    upperModel.rotation.y = solidModel.rotation.y;
    upperModel.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = false;
        mesh.receiveShadow = false;
        mesh.material = voronoiMat;
      }
    });
    root.add(upperModel);

    const obsidianMat = new THREE.MeshStandardMaterial({
      color: 0x181c22,
      roughness: 0.42,
      metalness: 0.46,
    });
    const goldMat = new THREE.MeshStandardMaterial({
      color: 0xc9a154,
      roughness: 0.28,
      metalness: 0.86,
    });
    const axiomDeckMat = new THREE.MeshStandardMaterial({
      map: cache.axiomDeckTex,
      roughness: 0.42,
      metalness: 0.46,
    });
    const cyanEmissiveMat = new THREE.MeshBasicMaterial({ color: 0x4aefff });
    localMats.push(obsidianMat, goldMat, axiomDeckMat, cyanEmissiveMat);

    if (!embedded) {
      // 3-Tier Stepped Monumental Obsidian & Gold Plinth
      const outerBaseGeo = new THREE.CylinderGeometry(plinthR * 1.06, plinthR * 1.10, 0.07, 44);
      const step1Geo = new THREE.CylinderGeometry(plinthR * 0.86, plinthR * 0.92, 0.11, 8);
      const step2Geo = new THREE.CylinderGeometry(plinthR * 0.72, plinthR * 0.78, 0.10, 8);
      const deckGeo = new THREE.CircleGeometry(plinthR * 0.71, 32);
      localGeos.push(outerBaseGeo, step1Geo, step2Geo, deckGeo);

      const outerBase = new THREE.Mesh(outerBaseGeo, obsidianMat);
      outerBase.position.y = -0.02;
      outerBase.receiveShadow = true;
      root.add(outerBase);

      const step1 = new THREE.Mesh(step1Geo, obsidianMat);
      step1.rotation.y = Math.PI / 8;
      step1.position.y = 0.055;
      step1.receiveShadow = true;
      root.add(step1);

      const step2 = new THREE.Mesh(step2Geo, obsidianMat);
      step2.rotation.y = Math.PI / 8;
      step2.position.y = 0.14;
      step2.receiveShadow = true;
      root.add(step2);

      const deck = new THREE.Mesh(deckGeo, axiomDeckMat);
      deck.rotation.x = -Math.PI / 2;
      deck.position.y = 0.193;
      deck.receiveShadow = true;
      root.add(deck);

      // 8 Brushed-Gold Stepped Buttress Ribs
      const inlayGeo = new THREE.BoxGeometry(0.068, 0.08, plinthR * 0.30);
      localGeos.push(inlayGeo);
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        const inlay = new THREE.Mesh(inlayGeo, goldMat);
        inlay.position.set(Math.sin(a) * plinthR * 0.75, 0.12, Math.cos(a) * plinthR * 0.75);
        inlay.rotation.y = a;
        root.add(inlay);
      }
    }

    // Razor-thin Recessed Outer Electric-Cyan Progress Arc
    const progInner = plinthR * 0.955;
    const progOuter = plinthR * 0.992;
    const progGeo = new THREE.RingGeometry(progInner, progOuter, 64);
    localGeos.push(progGeo);
    const progMat = createProgressArcShader(
      new THREE.Color(0x28dcff),
      new THREE.Color(0x9cf8ff),
      new THREE.Color(0x10141c),
      -Math.PI * 0.62,
      progInner,
      progOuter,
    );
    localMats.push(progMat);
    state.progressRingMat = progMat;
    const progMesh = new THREE.Mesh(progGeo, progMat);
    progMesh.rotation.x = -Math.PI / 2;
    progMesh.position.y = embedded ? 0.015 : 0.022;
    root.add(progMesh);

    if (!embedded) {
      // 4 Tall Sleek Hovering Faceted Obsidian & Gold Crystal Pylons
      const pylons: THREE.Group[] = [];
      for (let i = 0; i < 4; i++) {
        const a = Math.PI * 0.25 + i * Math.PI * 0.5;
        const pg = new THREE.Group();
        const body = new THREE.Mesh(cache.pylonGeo, obsidianMat);
        body.scale.set(0.072, 0.30, 0.072);
        pg.add(body);

        const collar = new THREE.Mesh(cache.pylonCollarGeo, goldMat);
        collar.rotation.x = Math.PI / 2;
        collar.scale.setScalar(0.095);
        pg.add(collar);

        pg.position.set(Math.cos(a) * plinthR * 0.88, 0.42, Math.sin(a) * plinthR * 0.88);
        root.add(pg);
        pylons.push(pg);
      }
      state.pylons = pylons;

      // 4 Small Floating Gold Crystal Shards above gyro ring
      const floatingShards: THREE.Mesh[] = [];
      for (let i = 0; i < 4; i++) {
        const sh = new THREE.Mesh(cache.pipDiamondGeo, goldMat);
        sh.scale.set(0.030, 0.11, 0.030);
        root.add(sh);
        floatingShards.push(sh);
      }
      state.floatingShards = floatingShards;
    }

    for (let i = 0; i < 5; i++) {
      const pip = new THREE.Mesh(cache.pipDiamondGeo, cyanEmissiveMat);
      pip.scale.set(0.032, 0.064, 0.032);
      pip.position.set((i - 2) * 0.095, embedded ? 0.04 : 0.14, plinthR * 1.04);
      pip.visible = false;
      root.add(pip);
      state.queuePips.push(pip);
    }

    // Sleek Outer/Lower Steady Brushed-Gold Gyroscopic Halo Ring (standalone only)
    const haloR = Math.max(0.60, targetW * 0.80);
    if (!embedded) {
      const outerHaloGroup = new THREE.Group();
      const outerTorusGeo = new THREE.TorusGeometry(haloR, 0.017, 8, 48);
      outerTorusGeo.rotateX(Math.PI / 2);
      const outerCyanGeo = new THREE.TorusGeometry(haloR * 0.94, 0.007, 6, 48);
      outerCyanGeo.rotateX(Math.PI / 2);
      localGeos.push(outerTorusGeo, outerCyanGeo);

      outerHaloGroup.add(new THREE.Mesh(outerTorusGeo, goldMat));
      outerHaloGroup.add(new THREE.Mesh(outerCyanGeo, cyanEmissiveMat));

      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI * 2) / 6;
        const node = new THREE.Mesh(cache.beaconGeo, cyanEmissiveMat);
        node.scale.setScalar(0.025);
        node.position.set(Math.cos(a) * haloR, 0, Math.sin(a) * haloR);
        outerHaloGroup.add(node);
      }
      outerHaloGroup.position.y = modelHeight * 0.44;
      root.add(outerHaloGroup);
      state.outerHaloGroup = outerHaloGroup;
    }

    // Inner/Upper Scan-Frame Ring + Sleek Golden-Cyan Hexagonal Scan Plane
    const scanR = haloR * 0.90;
    const innerScanGroup = new THREE.Group();
    const innerTorusGeo = new THREE.TorusGeometry(scanR, 0.015, 8, 48);
    innerTorusGeo.rotateX(Math.PI / 2);
    const scanDiscGeo = new THREE.CircleGeometry(scanR * 0.97, 40);
    scanDiscGeo.rotateX(-Math.PI / 2);
    localGeos.push(innerTorusGeo, scanDiscGeo);

    let scanRingMat: THREE.Material = goldMat;
    if (embedded) {
      scanRingMat = new THREE.MeshBasicMaterial({
        color: 0x4aefff,
        transparent: true,
        opacity: 0.65,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      localMats.push(scanRingMat);
    }
    innerScanGroup.add(new THREE.Mesh(innerTorusGeo, scanRingMat));
    const scanDiscMat = createAxiomHexScanShader();
    localMats.push(scanDiscMat);
    state.scanDiscMat = scanDiscMat;
    innerScanGroup.add(new THREE.Mesh(scanDiscGeo, scanDiscMat));

    for (let i = 0; i < 4; i++) {
      const a = (i * Math.PI) / 2;
      const node = new THREE.Mesh(cache.beaconGeo, cyanEmissiveMat);
      node.scale.setScalar(0.022);
      node.position.set(Math.cos(a) * scanR, 0, Math.sin(a) * scanR);
      innerScanGroup.add(node);
    }
    root.add(innerScanGroup);
    state.innerScanGroup = innerScanGroup;

    // Fine Shimmering Gold & Cyan Dust Motes Orbiting Halo
    const moteCount = 64;
    const motePos = new Float32Array(moteCount * 3);
    const moteCol = new Float32Array(moteCount * 3);
    const moteSeeds = new Float32Array(moteCount * 3);
    const goldCol = new THREE.Color(0xffd268);
    const cyanCol = new THREE.Color(0x42eeff);
    for (let i = 0; i < moteCount; i++) {
      moteSeeds[i * 3 + 0] = Math.random() * Math.PI * 2;
      moteSeeds[i * 3 + 1] = 0.85 + Math.random() * 0.30;
      moteSeeds[i * 3 + 2] = Math.random();
      const c = i % 4 === 0 ? cyanCol : goldCol;
      moteCol[i * 3 + 0] = c.r;
      moteCol[i * 3 + 1] = c.g;
      moteCol[i * 3 + 2] = c.b;
    }
    const moteGeo = new THREE.BufferGeometry();
    moteGeo.setAttribute('position', new THREE.BufferAttribute(motePos, 3));
    moteGeo.setAttribute('color', new THREE.BufferAttribute(moteCol, 3));
    localGeos.push(moteGeo);
    const moteMat = new THREE.PointsMaterial({
      map: cache.softGlowTex,
      size: 0.085,
      vertexColors: true,
      transparent: true,
      opacity: 0.90,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    localMats.push(moteMat);
    const motes = new THREE.Points(moteGeo, moteMat);
    motes.frustumCulled = false;
    root.add(motes);
    state.motes = motes;
    state.moteSeeds = moteSeeds;

    // Resonant Completion Aura Ring
    const swGeo = new THREE.RingGeometry(haloR * 0.93, haloR * 1.07, 48);
    swGeo.rotateX(-Math.PI / 2);
    localGeos.push(swGeo);
    const swMat = new THREE.MeshBasicMaterial({
      color: 0xffcc66,
      transparent: true,
      opacity: 0.0,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    localMats.push(swMat);
    const shockwaveRing = new THREE.Mesh(swGeo, swMat);
    shockwaveRing.position.y = modelHeight * 0.44;
    root.add(shockwaveRing);
    state.shockwaveRing = shockwaveRing;
  }

  // ==========================================================================
  // THE XENOVIR
  // ==========================================================================
  else {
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

    // Organic sculpted chitin nest bowl with fibrous sinewy texture (ZERO flat cylinder!)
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

    // 10 Organic Curved Chitin Horn-Ribs framing the cradle (shorter in front so unit is unobstructed!)
    const ribCount = 10;
    for (let i = 0; i < ribCount; i++) {
      const a = (i * Math.PI * 2) / ribCount + 0.2;
      const rib = new THREE.Mesh(cache.chitinRibGeo, chitinMat);
      const frontFactor = Math.sin(a); // +1 front (+Z), -1 back (-Z)
      const hScale = cradleR * (frontFactor > 0.25 ? 0.56 : frontFactor < -0.25 ? 0.98 : 0.78);
      const rScale = cradleR * 0.88;
      rib.scale.set(rScale, hScale, rScale);
      rib.rotation.y = -a;
      rib.position.y = 0.04;
      rib.castShadow = true;
      rib.receiveShadow = true;
      root.add(rib);
    }

    // 16 Instanced Perimeter BioBloom Spore-Node Buds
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

    // Swelling Elongated Pointed-Ovoid Chrysalis Cocoon
    const cocoonMat = createXenovirChrysalisShader();
    localMats.push(cocoonMat);
    state.cocoonMat = cocoonMat;
    const cocoonMesh = new THREE.Mesh(cache.cocoonGeo, cocoonMat);
    cocoonMesh.renderOrder = 4;
    root.add(cocoonMesh);
    state.cocoonMesh = cocoonMesh;

    // 7 Outward-Peeling Torn Opalescent Rupture Membrane Petals framing behind & sides of hatched Nyx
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

    // Subtle Bioluminescent Mist Sprites behind hatched unit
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

    // 36 Rising Jellyfish Spore-Motes on hatching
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

  return {
    kind: unitKind,
    style,
    embeddedGantry: state.embeddedGantry,
    root,
    solidModel,
    upperModel,
    baseModelY,
    modelHeight,
    targetW,
    _state: state,
  };
}

const _scratchTipWorld = new THREE.Vector3();
const _scratchColor = new THREE.Color();
const _dormantColor = new THREE.Color(0x1f122a);
const _sporeCyan = new THREE.Color(0x4cf2ff);
const _sporeMagenta = new THREE.Color(0xe84aff);

function solveVanguardArmIK(
  arm: VanguardArmRig,
  targetLocalX: number,
  targetLocalY: number,
  targetLocalZ: number,
): void {
  const bx = arm.basePos.x;
  const by = arm.basePos.y + 0.09;
  const bz = arm.basePos.z;

  const dx = targetLocalX - bx;
  const dy = targetLocalY - by;
  const dz = targetLocalZ - bz;

  const horiz = Math.hypot(dx, dz);
  arm.turret.rotation.y = Math.atan2(dx, dz);

  const l1 = arm.l1;
  const l2 = arm.l2 + 0.135;
  const maxReach = (l1 + l2) * 0.985;
  const minReach = Math.abs(l1 - l2) + 0.06;
  const dist = Math.max(minReach, Math.min(maxReach, Math.hypot(horiz, dy)));

  const baseAngle = Math.atan2(horiz, dy);
  const cosA = Math.max(-1, Math.min(1, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)));
  const cosB = Math.max(-1, Math.min(1, (l1 * l1 + l2 * l2 - dist * dist) / (2 * l1 * l2)));
  const a = Math.acos(cosA);
  const b = Math.acos(cosB);

  arm.lowerPivot.rotation.x = baseAngle - a;
  arm.upperPivot.rotation.x = Math.PI - b;
}

export function updateUnitConstructionRig(
  rig: UnitConstructionRig,
  params: UnitConstructionUpdateParams,
): void {
  const { queueLen, elapsedSec, dt, worldBaseY } = params;
  const p = Math.max(0.02, Math.min(1.0, params.progress));
  const st = rig._state;

  const extraQueued = Math.max(0, Math.min(st.queuePips.length, queueLen - 1));
  for (let i = 0; i < st.queuePips.length; i++) {
    st.queuePips[i].visible = i < extraQueued;
  }

  // VANGUARD
  if (rig.style === 'gantry') {
    const padR = Math.max(0.82, rig.targetW * 1.04);
    const seamLocalY = p * rig.modelHeight;
    const seamWorldY = worldBaseY + seamLocalY;

    st.clipPlane.normal.set(0, -1, 0);
    st.clipPlane.constant = seamWorldY;
    st.upperClipPlane.normal.set(0, 1, 0);
    st.upperClipPlane.constant = -seamWorldY;

    if (st.upperShaderMat) {
      st.upperShaderMat.uniforms.uSeamY.value = seamWorldY;
      st.upperShaderMat.uniforms.uTime.value = elapsedSec;
    }
    if (st.progressRingMat) {
      st.progressRingMat.uniforms.uProgress.value = p;
      st.progressRingMat.uniforms.uTime.value = elapsedSec;
    }
    if (st.rectProgressMat) {
      st.rectProgressMat.uniforms.uProgress.value = p;
      st.rectProgressMat.uniforms.uTime.value = elapsedSec;
    }
    if (st.underGrateMat) {
      const fadeIn = Math.min(1, p / 0.08);
      const fadeOut = p > 0.94 ? Math.max(0, (1.0 - p) / 0.06) : 1.0;
      st.underGrateMat.uniforms.uTime.value = elapsedSec;
      st.underGrateMat.uniforms.uIntensity.value = fadeIn * (0.65 + 0.35 * fadeOut);
    }

    const weldingActive = p > 0.04 && p < 0.94;
    const retractT = p >= 0.91 ? Math.min(1, (p - 0.91) / 0.05) : 0;

    // Hot weld seam belt visible cleanly around torso during mid-assembly (not floating between ankles at 20%)
    if (st.weldSeamRing && st.weldSeamMat) {
      const midFade = Math.min(1, Math.max(0, (p - 0.30) / 0.14)) * Math.min(1, Math.max(0, (0.93 - p) / 0.07));
      st.weldSeamRing.visible = weldingActive && midFade > 0.02;
      st.weldSeamRing.position.y = seamLocalY;
      const taper = 0.85 + 0.18 * Math.sin(p * Math.PI);
      st.weldSeamRing.scale.set(taper, 1.0, taper);
      st.weldSeamMat.uniforms.uTime.value = elapsedSec;
      st.weldSeamMat.uniforms.uIntensity.value = midFade;
    }

    if (st.arms) {
      const unitRad = rig.targetW * (0.24 + 0.08 * Math.sin(p * Math.PI));
      for (const arm of st.arms) {
        if (retractT >= 0.99) {
          arm.turret.visible = false;
          continue;
        }
        arm.turret.visible = true;
        arm.turret.position.y = arm.basePos.y - retractT * 0.35;
        const sweep = Math.sin(elapsedSec * 2.2 + (arm.side === -1 ? 0 : 1.9));
        const tx = arm.side * (unitRad + retractT * 0.42);
        const ty = Math.max(0.14, seamLocalY + sweep * 0.035 * (1 - retractT));
        const tz = 0.12 + sweep * 0.14 * (1 - retractT);
        solveVanguardArmIK(arm, tx, ty, tz);

        const flicker = 0.80 + 0.20 * Math.sin(elapsedSec * 31.0 + arm.side * 4.0);
        arm.flashSprite.visible = weldingActive;
        arm.flashSprite.scale.setScalar(0.36 * flicker);
      }
    }

    if (st.sparkPoints && st.sparkSeeds) {
      st.sparkPoints.visible = weldingActive;
      if (weldingActive) {
        const posAttr = st.sparkPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
        const arr = posAttr.array as Float32Array;
        const count = arr.length / 3;
        const unitRad = rig.targetW * (0.25 + 0.08 * Math.sin(p * Math.PI));
        for (let i = 0; i < count; i++) {
          const phase = (st.sparkSeeds[i * 4 + 0] + elapsedSec * (1.8 + st.sparkSeeds[i * 4 + 3])) % 1.0;
          const side = st.sparkSeeds[i * 4 + 1];
          const spread = st.sparkSeeds[i * 4 + 2];
          const spd = st.sparkSeeds[i * 4 + 3];
          arr[i * 3 + 0] = side * unitRad + side * Math.cos(spread) * phase * 0.34 * spd;
          arr[i * 3 + 1] = seamLocalY + (0.24 * phase - 0.58 * phase * phase) * spd;
          arr[i * 3 + 2] = 0.12 + Math.sin(spread) * phase * 0.30 * spd;
        }
        posAttr.needsUpdate = true;
      }
    }

    if (st.beaconSprites) {
      const bPulse = 0.88 + 0.12 * Math.sin(elapsedSec * 4.5);
      for (const sp of st.beaconSprites) sp.scale.setScalar(0.20 * bPulse);
    }

    if (st.steamSprites && st.steamSeeds) {
      const steamFactor = p >= 0.93 ? Math.min(1, (p - 0.93) / 0.04) : 0;
      for (let i = 0; i < st.steamSprites.length; i++) {
        const sp = st.steamSprites[i];
        if (steamFactor <= 0.01) {
          sp.visible = false;
          continue;
        }
        sp.visible = true;
        const side = st.steamSeeds[i * 3 + 0];
        const phase = (st.steamSeeds[i * 3 + 1] + elapsedSec * 0.58) % 1.0;
        const drift = st.steamSeeds[i * 3 + 2];
        const ventX = st.embeddedGantry ? 0.84 : padR * 0.74;
        sp.position.set(
          side * ventX + drift * phase * 1.1 + side * phase * 0.05,
          0.08 + phase * rig.modelHeight * 0.62,
          0.06 + Math.sin(elapsedSec * 2.5 + i) * 0.03 * phase,
        );
        const sc = (0.14 + phase * 0.34) * rig.targetW * 0.86;
        sp.scale.setScalar(sc);
        const alpha = Math.sin(phase * Math.PI) * 0.68 * steamFactor;
        (sp.material as THREE.SpriteMaterial).opacity = alpha;
      }
    }

    if (weldingActive && params.spawnSpark) {
      st.sparkTimer += dt;
      if (st.sparkTimer >= 0.11) {
        st.sparkTimer = 0;
        if (st.arms && st.arms[0]) {
          st.arms[0].torchTip.getWorldPosition(_scratchTipWorld);
          params.spawnSpark(_scratchTipWorld.x, _scratchTipWorld.y, _scratchTipWorld.z, 0xffaa33, 3);
        }
      }
    }
  }

  // AXIOM
  else if (rig.style === 'hologram') {
    const hoverOffset = 0.24 + Math.sin(elapsedSec * 2.6) * 0.03;
    rig.solidModel.position.y = rig.baseModelY + hoverOffset;
    if (rig.upperModel) rig.upperModel.position.y = rig.baseModelY + hoverOffset;

    const seamLocalY = hoverOffset + p * rig.modelHeight;
    const seamWorldY = worldBaseY + seamLocalY;

    st.clipPlane.normal.set(0, -1, 0);
    st.clipPlane.constant = seamWorldY;
    st.upperClipPlane.normal.set(0, 1, 0);
    st.upperClipPlane.constant = -seamWorldY;

    if (st.upperShaderMat) {
      st.upperShaderMat.uniforms.uSeamY.value = seamWorldY;
      st.upperShaderMat.uniforms.uTime.value = elapsedSec;
    }
    if (st.progressRingMat) {
      st.progressRingMat.uniforms.uProgress.value = p;
      st.progressRingMat.uniforms.uTime.value = elapsedSec;
    }

    if (st.pylons) {
      for (let i = 0; i < st.pylons.length; i++) {
        st.pylons[i].position.y = 0.42 + Math.sin(elapsedSec * 2.1 + i * 1.5) * 0.04;
        st.pylons[i].rotation.y = elapsedSec * 0.45 + i * 0.8;
      }
    }

    if (st.floatingShards) {
      const haloR = Math.max(0.60, rig.targetW * 0.80);
      for (let i = 0; i < st.floatingShards.length; i++) {
        const a = Math.PI * 0.25 + i * Math.PI * 0.5 + elapsedSec * 0.32;
        st.floatingShards[i].position.set(
          Math.cos(a) * haloR * 1.03,
          hoverOffset + rig.modelHeight * 0.48 + Math.sin(elapsedSec * 2.8 + i * 1.7) * 0.05,
          Math.sin(a) * haloR * 1.03,
        );
        st.floatingShards[i].rotation.y = -elapsedSec * 0.9 + i;
      }
    }

    if (st.outerHaloGroup) {
      st.outerHaloGroup.rotation.y = elapsedSec * 0.55;
      st.outerHaloGroup.position.y = hoverOffset + rig.modelHeight * 0.36;
      st.outerHaloGroup.scale.setScalar(1.0 + Math.sin(elapsedSec * 3.5) * 0.015);
    }

    if (st.innerScanGroup && st.scanDiscMat) {
      const scanActive = p > 0.26 && p < 0.94;
      const fadeIn = Math.min(1, Math.max(0, (p - 0.26) / 0.14));
      const fadeOut = Math.min(1, Math.max(0, (0.94 - p) / 0.08));
      const visAlpha = scanActive ? Math.min(fadeIn, fadeOut) : 0;

      st.innerScanGroup.visible = visAlpha > 0.02;
      st.innerScanGroup.position.y = seamLocalY;
      st.innerScanGroup.rotation.y = -elapsedSec * 0.85;
      const crownScale = 1.0 - Math.max(0, p - 0.78) * 0.45;
      st.innerScanGroup.scale.setScalar(crownScale);
      st.scanDiscMat.uniforms.uTime.value = elapsedSec;
      st.scanDiscMat.uniforms.uOpacity.value = visAlpha * 0.90;
    }

    if (st.motes && st.moteSeeds) {
      const posAttr = st.motes.geometry.getAttribute('position') as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const count = arr.length / 3;
      const haloR = Math.max(0.60, rig.targetW * 0.80);
      const baseH = hoverOffset + rig.modelHeight * 0.36;
      for (let i = 0; i < count; i++) {
        const ang0 = st.moteSeeds[i * 3 + 0];
        const rMul = st.moteSeeds[i * 3 + 1];
        const phase = (st.moteSeeds[i * 3 + 2] + elapsedSec * 0.38) % 1.0;
        const a = ang0 + elapsedSec * 0.75 + phase * 1.4;
        const r = haloR * (0.86 + 0.22 * rMul) * (1.0 - phase * 0.10);
        arr[i * 3 + 0] = Math.cos(a) * r;
        arr[i * 3 + 1] = baseH - 0.08 + phase * rig.modelHeight * 0.44;
        arr[i * 3 + 2] = Math.sin(a) * r;
      }
      posAttr.needsUpdate = true;
    }

    if (st.shockwaveRing) {
      const ready = p >= 0.93 ? Math.min(1, (p - 0.93) / 0.05) : 0;
      st.shockwaveRing.visible = ready > 0.01;
      st.shockwaveRing.scale.setScalar(1.0 + 0.05 * Math.sin(elapsedSec * 5.0));
      st.shockwaveRing.position.y = hoverOffset + rig.modelHeight * 0.36;
      (st.shockwaveRing.material as THREE.MeshBasicMaterial).opacity = ready * 0.16;
    }
  }

  // XENOVIR
  else {
    const cradleR = Math.max(0.76, rig.targetW * 1.02);
    const hatchingT = p >= 0.90 ? Math.min(1, (p - 0.90) / 0.08) : 0;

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
          (glowSp.material as THREE.SpriteMaterial).opacity = (0.56 + hatchingT * 0.24) * pulse;
          glowSp.scale.setScalar((0.28 + hatchingT * 0.06) * pulse);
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

    const fullS = (rig.solidModel.userData._fullScale as number) || rig.solidModel.scale.x;
    const unitScaleRatio = p < 0.30
      ? 0.24 + (p / 0.30) * 0.20
      : 0.68 + ((p - 0.30) / 0.70) * 0.32;
    rig.solidModel.scale.setScalar(fullS * unitScaleRatio);
    rig.solidModel.position.y = rig.baseModelY * unitScaleRatio + 0.18;
    rig.solidModel.visible = p > 0.26;

    if (st.cocoonMesh && st.cocoonMat) {
      const intactAlpha = 1.0 - hatchingT;
      st.cocoonMesh.visible = intactAlpha > 0.02;
      const swell = p < 0.25
        ? 0.36 + (p / 0.25) * 0.10
        : 0.48 + Math.min(1, (p - 0.25) / 0.42) * 0.58;
      const sx = rig.targetW * 0.86 * swell;
      const sy = rig.modelHeight * 0.76 * swell;
      st.cocoonMesh.scale.set(sx, sy, sx);
      st.cocoonMesh.position.y = 0.14 + sy * 0.96;
      st.cocoonMat.uniforms.uTime.value = elapsedSec;
      st.cocoonMat.uniforms.uProgress.value = p;
      st.cocoonMat.uniforms.uOpacity.value = intactAlpha * 0.90;
    }

    if (st.petalGroup && st.petalMat && st.petalMeshes) {
      st.petalGroup.visible = hatchingT > 0.02;
      if (hatchingT > 0.02) {
        const petalScale = rig.modelHeight * (0.72 + hatchingT * 0.24);
        st.petalGroup.scale.set(rig.targetW * 0.96, petalScale, rig.targetW * 0.96);
        st.petalMat.uniforms.uTime.value = elapsedSec;
        st.petalMat.uniforms.uOpacity.value = Math.min(1, hatchingT * 1.15) * 0.88;
        for (let i = 0; i < st.petalMeshes.length; i++) {
          st.petalMeshes[i].rotation.x = 0.10 + hatchingT * 0.16 + Math.sin(elapsedSec * 2.4 + i) * 0.03;
        }
      }
    }

    if (st.mistSprites) {
      for (let i = 0; i < st.mistSprites.length; i++) {
        const ms = st.mistSprites[i];
        ms.visible = hatchingT > 0.05;
        if (ms.visible) {
          const a = Math.PI * 0.55 + (i / (st.mistSprites.length - 1)) * Math.PI * 0.9;
          const r = cradleR * 0.55;
          ms.position.set(
            Math.cos(a) * r,
            0.38 + (i % 3) * 0.28 * rig.modelHeight,
            Math.sin(a) * r - 0.18,
          );
          ms.scale.setScalar(rig.targetW * 0.78);
          (ms.material as THREE.SpriteMaterial).opacity = hatchingT * 0.20;
        }
      }
    }

    if (st.jellyPoints && st.jellySeeds) {
      st.jellyPoints.visible = hatchingT > 0.05;
      (st.jellyPoints.material as THREE.PointsMaterial).opacity = hatchingT * 0.95;
      if (st.jellyPoints.visible) {
        const posAttr = st.jellyPoints.geometry.getAttribute('position') as THREE.BufferAttribute;
        const arr = posAttr.array as Float32Array;
        const count = arr.length / 3;
        for (let i = 0; i < count; i++) {
          const ang = st.jellySeeds[i * 4 + 0];
          const rad = st.jellySeeds[i * 4 + 1] * cradleR * 1.20;
          const phase = (st.jellySeeds[i * 4 + 2] + elapsedSec * 0.20 * st.jellySeeds[i * 4 + 3]) % 1.0;
          arr[i * 3 + 0] = Math.cos(ang + elapsedSec * 0.15) * rad * (0.58 + phase * 0.68);
          arr[i * 3 + 1] = 0.42 + phase * rig.modelHeight * 1.32;
          arr[i * 3 + 2] = Math.sin(ang + elapsedSec * 0.15) * rad * (0.58 + phase * 0.68);
        }
        posAttr.needsUpdate = true;
      }
    }
  }
}

export function disposeUnitConstructionRig(rig: UnitConstructionRig): void {
  const st = rig._state;

  rig.solidModel.traverse((obj) => {
    const m = obj as THREE.Mesh;
    if (m.isMesh) {
      const mats = Array.isArray(m.material) ? m.material : [m.material];
      for (const mat of mats) {
        if (mat) mat.dispose();
      }
    }
  });

  for (const g of st.localGeos) g.dispose();
  for (const m of st.localMats) m.dispose();
  st.localGeos.length = 0;
  st.localMats.length = 0;

  if (rig.root.parent) {
    rig.root.parent.remove(rig.root);
  }
}
