import * as THREE from 'three';
import type { SharedCache } from './types';

let _cache: SharedCache | null = null;

export function poseModelAtIdleStart(model: THREE.Object3D, animations?: THREE.AnimationClip[]): void {
  if (!animations || animations.length === 0) return;
  const idleClip = animations.find((c) => c.name.toLowerCase().includes('idle')) ?? animations[0];
  if (!idleClip) return;
  const mixer = new THREE.AnimationMixer(model);
  mixer.clipAction(idleClip).play();
  mixer.setTime(0);
  model.updateMatrixWorld(true);
}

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

export function getSharedCache(): SharedCache {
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

  const scorchTex = createCanvasTex(128, (ctx, s) => {
    const c = s / 2;
    const lobes = [
      [0, 0, 0.42, 0.72],
      [-0.16, 0.08, 0.28, 0.50],
      [0.14, 0.10, 0.26, 0.48],
      [-0.06, -0.16, 0.24, 0.40],
      [0.10, -0.14, 0.22, 0.38],
    ];
    for (const [ox, oy, rad, alpha] of lobes) {
      const x = c + ox * s;
      const y = c + oy * s;
      const r = rad * s;
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0.0, `rgba(255,138,42,${alpha})`);
      g.addColorStop(0.28, `rgba(92,48,28,${alpha * 0.78})`);
      g.addColorStop(0.62, `rgba(42,32,28,${alpha * 0.55})`);
      g.addColorStop(1.0, 'rgba(24,20,18,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
    }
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
    scorchTex,
    vanguardDeckTex,
    vanguardRimTex,
    axiomDeckTex,
    xenovirRootTex,
    xenovirChitinTex,
    vanguardPadGeo: new THREE.CylinderGeometry(1, 1.07, 0.14, 8),
    vanguardDeckGeo: new THREE.CircleGeometry(1, 32),
    vanguardRimGeo: new THREE.RingGeometry(0.83, 1.0, 8),
    vanguardLugGeo: new THREE.BoxGeometry(0.11, 0.045, 0.09),
    vanguardBeaconPostGeo: new THREE.CylinderGeometry(0.030, 0.042, 0.07, 6),
    vanguardArmTurretGeo: new THREE.CylinderGeometry(0.115, 0.145, 0.13, 10),
    vanguardArmJointGeo: (() => {
      const geo = new THREE.CylinderGeometry(0.092, 0.092, 0.148, 12);
      geo.rotateX(Math.PI / 2);
      return geo;
    })(),
    vanguardVentGeo: new THREE.BoxGeometry(0.16, 0.04, 0.12),
    vanguardHazardTex: createCanvasTex(128, (ctx, s) => {
      ctx.fillStyle = '#1a1c20';
      ctx.fillRect(0, 0, s, s);
      ctx.fillStyle = '#d49b2a';
      for (let i = -s; i < s * 2; i += 18) {
        ctx.beginPath();
        ctx.moveTo(i, 0);
        ctx.lineTo(i + 10, 0);
        ctx.lineTo(i + 10 - s, s);
        ctx.lineTo(i - s, s);
        ctx.closePath();
        ctx.fill();
      }
    }),
    vanguardBoomGeo: (() => {
      const geo = new THREE.BoxGeometry(0.128, 1, 0.112);
      geo.translate(0, 0.5, 0);
      return geo;
    })(),
    vanguardUpperBoomGeo: (() => {
      const geo = new THREE.BoxGeometry(0.098, 1, 0.090);
      geo.translate(0, 0.5, 0);
      return geo;
    })(),
    vanguardHazardBandGeo: new THREE.BoxGeometry(0.142, 0.078, 0.126),
    vanguardPistonGeo: (() => {
      const geo = new THREE.CylinderGeometry(0.028, 0.028, 1, 10);
      geo.translate(0, 0.5, 0);
      return geo;
    })(),
    vanguardPistonRodGeo: (() => {
      const geo = new THREE.CylinderGeometry(0.016, 0.016, 1, 10);
      geo.translate(0, 0.5, 0);
      return geo;
    })(),
    vanguardCableGeo: (() => {
      const geo = new THREE.CylinderGeometry(0.012, 0.012, 1, 6);
      geo.translate(0, 0.5, 0);
      return geo;
    })(),
    vanguardTorchBodyGeo: new THREE.BoxGeometry(0.078, 0.092, 0.086),
    vanguardTorchNozzleGeo: (() => {
      const geo = new THREE.CylinderGeometry(0.016, 0.030, 0.11, 10);
      geo.translate(0, 0.055, 0);
      return geo;
    })(),
    vanguardBoltGeo: new THREE.CylinderGeometry(0.016, 0.016, 0.022, 6),
    vanguardHazardRingGeo: new THREE.RingGeometry(0.78, 0.88, 8),
    vanguardVentSlatGeo: new THREE.BoxGeometry(0.16, 0.014, 0.020),
    dropPodBodyGeo: new THREE.CylinderGeometry(0.145, 0.205, 0.50, 8),
    dropPodBandGeo: new THREE.CylinderGeometry(0.172, 0.186, 0.085, 8),
    dropPodCapGeo: new THREE.CylinderGeometry(0.098, 0.145, 0.11, 8),
    dropPodNoseGeo: new THREE.CylinderGeometry(0.208, 0.118, 0.13, 8),
    dropPodFlameGeo: new THREE.ConeGeometry(0.16, 1.05, 10, 1, true),
    dropPodNozzleGeo: new THREE.CylinderGeometry(0.034, 0.048, 0.09, 8),
    dropPodPanelGeo: new THREE.BoxGeometry(0.10, 0.18, 0.022),
    dropPodFinGeo: new THREE.BoxGeometry(0.022, 0.16, 0.085),
    dropPodHatchGeo: new THREE.BoxGeometry(0.09, 0.12, 0.018),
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
