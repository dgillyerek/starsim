import * as THREE from 'three';

function canvasTex(size: number, draw: (ctx: CanvasRenderingContext2D, s: number) => void): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const ctx = c.getContext('2d')!;
  draw(ctx, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

function hash(x: number, y: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return n - Math.floor(n);
}

function noise2(x: number, y: number): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const ux = fx * fx * (3 - 2 * fx);
  const uy = fy * fy * (3 - 2 * fy);
  const a = hash(ix, iy);
  const b = hash(ix + 1, iy);
  const c = hash(ix, iy + 1);
  const d = hash(ix + 1, iy + 1);
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}

function fbm(x: number, y: number): number {
  let v = 0;
  let a = 0.5;
  let f = 1;
  for (let i = 0; i < 5; i++) {
    v += a * noise2(x * f, y * f);
    f *= 2.03;
    a *= 0.5;
  }
  return v;
}

export function makeGlowTexture(): THREE.CanvasTexture {
  return canvasTex(128, (ctx, s) => {
    const g = ctx.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
    g.addColorStop(0.0, 'rgba(255,255,255,1)');
    g.addColorStop(0.18, 'rgba(255,255,255,0.85)');
    g.addColorStop(0.48, 'rgba(255,255,255,0.22)');
    g.addColorStop(1.0, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
  });
}

export function makeSmokeTexture(): THREE.CanvasTexture {
  return canvasTex(256, (ctx, s) => {
    const img = ctx.createImageData(s, s);
    const m = s / 2;
    for (let y = 0; y < s; y++) {
      for (let x = 0; x < s; x++) {
        const dx = (x - m) / m;
        const dy = (y - m) / m;
        const r = Math.hypot(dx, dy);
        const n = fbm(x * 0.035, y * 0.035);
        const n2 = fbm(x * 0.09 + 12, y * 0.09 - 4);
        const edge = Math.max(0, 1 - r * (0.92 + n * 0.35));
        const dens = Math.pow(edge, 1.35) * (0.45 + n * 0.7) * (0.7 + n2 * 0.4);
        const i = (y * s + x) * 4;
        const shade = 170 + n * 50;
        img.data[i] = shade;
        img.data[i + 1] = shade;
        img.data[i + 2] = shade + 6;
        img.data[i + 3] = Math.min(255, dens * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
  });
}

export function makeFireTexture(): THREE.CanvasTexture {
  return canvasTex(256, (ctx, s) => {
    const img = ctx.createImageData(s, s);
    const m = s / 2;
    for (let y = 0; y < s; y++) {
      for (let x = 0; x < s; x++) {
        const dx = (x - m) / m;
        const dy = (y - m) / m;
        const r = Math.hypot(dx, dy * 0.85);
        const n = fbm(x * 0.05, y * 0.05);
        const lick = Math.max(0, 1 - r * (1.05 + n * 0.4));
        const core = Math.pow(lick, 1.6);
        const i = (y * s + x) * 4;
        img.data[i] = 255;
        img.data[i + 1] = Math.min(255, 140 + core * 115);
        img.data[i + 2] = Math.min(255, 40 + core * 160);
        img.data[i + 3] = Math.min(255, core * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
  });
}

export function makePlasmaTexture(): THREE.CanvasTexture {
  return canvasTex(256, (ctx, s) => {
    const img = ctx.createImageData(s, s);
    const m = s / 2;
    for (let y = 0; y < s; y++) {
      for (let x = 0; x < s; x++) {
        const dx = (x - m) / m;
        const dy = (y - m) / m;
        const r = Math.hypot(dx, dy);
        const n = fbm(x * 0.04, y * 0.04);
        const blob = Math.max(0, 1 - r * (0.95 + n * 0.45));
        const core = Math.pow(blob, 1.25);
        const i = (y * s + x) * 4;
        img.data[i] = 255;
        img.data[i + 1] = Math.min(255, 70 + core * 140);
        img.data[i + 2] = 255;
        img.data[i + 3] = Math.min(255, core * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
  });
}

export function makeSparkTexture(): THREE.CanvasTexture {
  return canvasTex(64, (ctx, s) => {
    const g = ctx.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
    g.addColorStop(0.0, 'rgba(255,255,255,1)');
    g.addColorStop(0.25, 'rgba(255,230,180,0.8)');
    g.addColorStop(1.0, 'rgba(255,180,60,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s, s);
  });
}
