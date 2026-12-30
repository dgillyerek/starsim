import * as THREE from 'three';

let glowTex: THREE.CanvasTexture | null = null;
let flameTex: THREE.CanvasTexture | null = null;
let smokeTex: THREE.CanvasTexture | null = null;
let hazardTex: THREE.CanvasTexture | null = null;
let crackTex: THREE.CanvasTexture | null = null;
let slimeTex: THREE.CanvasTexture | null = null;

function canvasTex(draw: (ctx: CanvasRenderingContext2D, s: number) => void, size = 128): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  const ctx = c.getContext('2d')!;
  draw(ctx, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

export function getGlowTex(): THREE.CanvasTexture {
  if (glowTex) return glowTex;
  glowTex = canvasTex((ctx, s) => {
    const g = ctx.createRadialGradient(s / 2, s / 2, 2, s / 2, s / 2, s / 2);
    g.addColorStop(0, 'rgba(255,255,255,1)');
    g.addColorStop(0.28, 'rgba(255,255,255,0.55)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
  });
  return glowTex;
}

export function getFlameTex(): THREE.CanvasTexture {
  if (flameTex) return flameTex;
  flameTex = canvasTex((ctx, s) => {
    ctx.clearRect(0, 0, s, s);
    const g = ctx.createRadialGradient(s * 0.5, s * 0.72, 4, s * 0.5, s * 0.42, s * 0.48);
    g.addColorStop(0, 'rgba(255,245,210,1)');
    g.addColorStop(0.22, 'rgba(255,170,50,0.95)');
    g.addColorStop(0.55, 'rgba(255,70,12,0.55)');
    g.addColorStop(1, 'rgba(40,8,0,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.moveTo(s * 0.5, s * 0.06);
    ctx.bezierCurveTo(s * 0.78, s * 0.32, s * 0.86, s * 0.62, s * 0.5, s * 0.96);
    ctx.bezierCurveTo(s * 0.14, s * 0.62, s * 0.22, s * 0.32, s * 0.5, s * 0.06);
    ctx.fill();
  });
  return flameTex;
}

export function getSmokeTex(): THREE.CanvasTexture {
  if (smokeTex) return smokeTex;
  smokeTex = canvasTex((ctx, s) => {
    const g = ctx.createRadialGradient(s / 2, s / 2, 4, s / 2, s / 2, s / 2);
    g.addColorStop(0, 'rgba(255,255,255,0.72)');
    g.addColorStop(0.45, 'rgba(255,255,255,0.28)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
  });
  return smokeTex;
}

export function getHazardTex(): THREE.CanvasTexture {
  if (hazardTex) return hazardTex;
  hazardTex = canvasTex((ctx, s) => {
    ctx.fillStyle = '#d4a017';
    ctx.fillRect(0, 0, s, s);
    ctx.fillStyle = '#1a1c20';
    for (let i = -s; i < s * 2; i += 18) {
      ctx.beginPath();
      ctx.moveTo(i, 0);
      ctx.lineTo(i + 10, 0);
      ctx.lineTo(i + 10 + s, s);
      ctx.lineTo(i + s, s);
      ctx.closePath();
      ctx.fill();
    }
  }, 64);
  hazardTex.wrapS = THREE.RepeatWrapping;
  hazardTex.wrapT = THREE.RepeatWrapping;
  hazardTex.repeat.set(4, 1);
  return hazardTex;
}

export function getCrackTex(): THREE.CanvasTexture {
  if (crackTex) return crackTex;
  crackTex = canvasTex((ctx, s) => {
    ctx.clearRect(0, 0, s, s);
    ctx.strokeStyle = 'rgba(18,14,12,0.85)';
    ctx.lineWidth = 2.2;
    const cracks = [
      [0.5, 0.5, 0.18, 0.22],
      [0.5, 0.5, 0.82, 0.28],
      [0.5, 0.5, 0.74, 0.8],
      [0.5, 0.5, 0.22, 0.76],
      [0.42, 0.38, 0.3, 0.12],
      [0.62, 0.58, 0.9, 0.62],
    ];
    for (const [x0, y0, x1, y1] of cracks) {
      ctx.beginPath();
      ctx.moveTo(x0 * s, y0 * s);
      ctx.lineTo(x1 * s, y1 * s);
      ctx.stroke();
    }
    const g = ctx.createRadialGradient(s / 2, s / 2, s * 0.08, s / 2, s / 2, s * 0.5);
    g.addColorStop(0, 'rgba(12,10,8,0.55)');
    g.addColorStop(1, 'rgba(12,10,8,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
  });
  return crackTex;
}

export function getSlimeTex(): THREE.CanvasTexture {
  if (slimeTex) return slimeTex;
  slimeTex = canvasTex((ctx, s) => {
    const g = ctx.createRadialGradient(s / 2, s / 2, 6, s / 2, s / 2, s / 2);
    g.addColorStop(0, 'rgba(70, 210, 190, 0.55)');
    g.addColorStop(0.45, 'rgba(90, 40, 120, 0.38)');
    g.addColorStop(1, 'rgba(20, 10, 24, 0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
  });
  return slimeTex;
}

export function makeSprite(
  map: THREE.Texture,
  color: number,
  scale: number,
  additive = false,
): THREE.Sprite {
  const mat = new THREE.SpriteMaterial({
    map,
    color,
    transparent: true,
    opacity: 0,
    depthWrite: false,
    blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
  });
  const spr = new THREE.Sprite(mat);
  spr.scale.setScalar(scale);
  spr.visible = false;
  return spr;
}

export function stdMat(
  color: number,
  roughness: number,
  metalness: number,
  extras?: Partial<THREE.MeshStandardMaterialParameters>,
): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({
    color,
    roughness,
    metalness,
    ...extras,
  });
}

export function boxMesh(
  w: number,
  h: number,
  d: number,
  mat: THREE.Material,
  x = 0,
  y = 0,
  z = 0,
): THREE.Mesh {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  mesh.position.set(x, y, z);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

export function cylMesh(
  rTop: number,
  rBot: number,
  h: number,
  mat: THREE.Material,
  segs = 10,
): THREE.Mesh {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(rTop, rBot, h, segs), mat);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

export function hash01(n: number): number {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

export function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = THREE.MathUtils.clamp((x - edge0) / Math.max(1e-5, edge1 - edge0), 0, 1);
  return t * t * (3 - 2 * t);
}

export function disposeOwned(root: THREE.Object3D, mats: THREE.Material[], geos?: THREE.BufferGeometry[]): void {
  for (const m of mats) m.dispose();
  mats.length = 0;
  if (geos) {
    for (const g of geos) g.dispose();
    geos.length = 0;
  }
  root.traverse((obj) => {
    const light = obj as THREE.PointLight;
    if (light.isPointLight) light.dispose();
  });
}
