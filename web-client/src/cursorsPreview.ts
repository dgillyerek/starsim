import * as THREE from 'three';
import {
  ALL_CURSOR_KINDS,
  applyGameCursor,
  cursorAssetUrl,
  cursorHotspot,
  type GameCursorKind,
} from './ui/cursors';
import { WorldMarkerSystem } from './renderer/worldMarkers';
import './ui/cursorsPreview.css';

const SHEET = '/assets/concept/ui/hud_cursors_and_markers_sheet.jpg';

const CURSOR_LABELS: Record<GameCursorKind, string> = {
  select: 'Default / select',
  attack: 'Attack',
  move: 'Move',
  harvest: 'Harvest / resource',
  patrol: 'Patrol',
  forbid: "Can't / invalid",
};

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className?: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

export function mountCursorsPreview(root: HTMLElement = document.body): void {
  document.body.classList.add('cursors-preview');
  root.innerHTML = '';
  const page = el('div', 'cp-page');
  const header = el('header', 'cp-header');
  header.append(el('h1', undefined, 'StarSim cursors & markers'), el('p', undefined, 'Concept sheet vs extracted cursors and live in-world markers'));
  page.append(header);

  const compare = el('section', 'cp-compare');
  const sheetWrap = el('div', 'cp-sheet-wrap');
  const sheet = el('img', 'cp-sheet') as HTMLImageElement;
  sheet.src = SHEET;
  sheet.alt = 'HUD cursors and markers concept sheet';
  sheetWrap.append(el('h2', undefined, 'Concept sheet'), sheet);
  compare.append(sheetWrap);

  const live = el('div', 'cp-live');
  live.append(el('h2', undefined, 'Live markers'));
  const canvas = el('canvas', 'cp-canvas') as HTMLCanvasElement;
  live.append(canvas);
  compare.append(live);
  page.append(compare);

  const cursors = el('section', 'cp-cursors');
  cursors.append(el('h2', undefined, 'Cursors (1x / 2x, hotspot marked)'));
  const grid = el('div', 'cp-cursor-grid');
  for (const kind of ALL_CURSOR_KINDS) {
    const card = el('button', 'cp-cursor-card') as HTMLButtonElement;
    card.type = 'button';
    card.dataset.cursor = kind;
    const title = el('div', 'cp-cursor-title', CURSOR_LABELS[kind]);
    const row = el('div', 'cp-cursor-row');
    row.append(makeCursorPreview(kind, false), makeCursorPreview(kind, true));
    card.append(title, row);
    card.addEventListener('mouseenter', () => applyGameCursor(card, kind));
    card.addEventListener('click', () => applyGameCursor(document.body, kind));
    grid.append(card);
  }
  cursors.append(grid);
  page.append(cursors);

  const map = el('section', 'cp-map');
  map.append(el('h2', undefined, 'Sheet element → game state'));
  const table = el('table', 'cp-table');
  table.innerHTML = `
    <thead><tr><th>Sheet element</th><th>Game state</th></tr></thead>
    <tbody>
      <tr><td>Silver cyan arrow</td><td>Default / select; hover own unit or building; valid build placement</td></tr>
      <tr><td>Red targeting reticle</td><td>Attack-move mode (A); hover enemy unit or building with units selected</td></tr>
      <tr><td>Cyan circular arrows</td><td>Move: units selected and hovering ground; production building selected for rally</td></tr>
      <tr><td>Gold diamond clamps</td><td>Harvest: harvester selected and hovering a resource node</td></tr>
      <tr><td>Cyan chevron bolt</td><td>Patrol mode (P)</td></tr>
      <tr><td>Red prohibition</td><td>Can't-build: invalid placement (cliff, overlap, out of bounds)</td></tr>
      <tr><td>Vanguard gold flag pylon</td><td>Rally beacon for a selected Vanguard production building</td></tr>
      <tr><td>Axiom cyan crystal pylon</td><td>Rally beacon for a selected Axiom production building</td></tr>
      <tr><td>Xenovir magenta bio-spire</td><td>Rally beacon for a selected Xenovir production building</td></tr>
      <tr><td>Red concentric rings + diamond</td><td>Attack / attack-move / attack-building confirmation ping and attack waypoints</td></tr>
      <tr><td>Cyan nested diamonds</td><td>Move / gather / patrol confirmation ping and move waypoints</td></tr>
    </tbody>
  `;
  map.append(table);
  page.append(map);

  const grade = el('section', 'cp-grade');
  grade.id = 'cp-grade';
  grade.append(el('h2', undefined, 'Match grade'), el('p', 'cp-grade-value', 'Scoring…'));
  page.append(grade);

  root.append(page);
  applyGameCursor(document.body, 'select');
  startMarkerStage(canvas);
  void gradeAgainstSheet(sheet, grade.querySelector('.cp-grade-value') as HTMLElement);
}

function makeCursorPreview(kind: GameCursorKind, hidpi: boolean): HTMLElement {
  const wrap = el('div', hidpi ? 'cp-cursor-art hidpi' : 'cp-cursor-art');
  const img = el('img') as HTMLImageElement;
  img.src = cursorAssetUrl(kind, hidpi);
  img.alt = `${kind}${hidpi ? ' 2x' : ' 1x'}`;
  const [hx, hy] = cursorHotspot(kind, hidpi);
  const size = hidpi ? 128 : 64;
  const mark = el('span', 'cp-hotspot');
  mark.style.left = `${(hx / size) * 100}%`;
  mark.style.top = `${(hy / size) * 100}%`;
  wrap.append(img, mark, el('em', undefined, hidpi ? '2x' : '1x'));
  return wrap;
}

function startMarkerStage(canvas: HTMLCanvasElement): void {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setClearColor(0x1c2128, 1);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 80);
  camera.position.set(0, 7.4, 11.2);
  camera.lookAt(0, 0.6, 0);

  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(9.5, 48),
    new THREE.MeshBasicMaterial({ color: 0x23282f }),
  );
  ground.rotation.x = -Math.PI / 2;
  scene.add(ground);

  const markers = new WorldMarkerSystem(scene);
  const buildings = new Map();
  const place = [
    { id: 1, faction: 0, x: -5.2 },
    { id: 2, faction: 1, x: -1.8 },
    { id: 3, faction: 2, x: 1.8 },
  ];
  for (const p of place) {
    buildings.set(p.id, {
      id: p.id,
      team: 0,
      faction: p.faction,
      kind: 0,
      x: p.x,
      y: 1.6,
      z: 0,
      radius: 1,
      hpRatio: 1,
      shieldRatio: 0,
      targetNodeId: 0,
      trainProgress: 0,
      queueLen: 0,
      activeTrainKind: 0,
      queue: [],
      constructProgress: 1,
      rallySet: true,
      rallyX: p.x,
      rallyY: -0.4,
      rallyNodeId: 0,
      builderId: 0,
      turretTargetId: 0,
      attackFlashTicks: 0,
    });
  }

  const units = new Map();
  units.set(10, { id: 10, team: 0, kind: 0, x: 4.6, y: 1.8, z: 0, radius: 0.5, hpRatio: 1, shieldRatio: 0, buffActive: false, abilityCdRatio: 0, formMode: 0, meshLinks: 0 });
  const queue = new Float32Array([
    10, 1, 1, 5.4, -0.2, 0,
    10, 2, 2, 6.3, -1.4, 0,
  ]);

  let lastPing = 0;
  const resize = () => {
    const w = canvas.clientWidth || 720;
    const h = canvas.clientHeight || 420;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  window.addEventListener('resize', resize);

  void markers.ensureLoaded().then(() => {
    markers.spawnPing('attack', 4.4, -2.3, 0);
    markers.spawnPing('move', 6.2, -2.3, 0);
  });

  let prev = performance.now();
  const loop = (now: number) => {
    requestAnimationFrame(loop);
    const dt = Math.min(0.05, (now - prev) / 1000);
    prev = now;
    const t = now / 1000;
    // Cycle selected rally so all three faction beacons are visible by parking all three buildings as "selected" via repeated syncs.
    markers.syncPersistent(new Set([10]), 1, queue, 2, units, buildings, t, () => 0);
    markers.syncPreviewRallies(buildings, t, () => 0);
    if (t - lastPing > 1.4) {
      lastPing = t;
      markers.spawnPing('attack', 4.4, -2.3, 0);
      markers.spawnPing('move', 6.2, -2.3, 0);
    }
    markers.update(dt, t);
    renderer.render(scene, camera);
  };
  requestAnimationFrame(loop);
}

async function gradeAgainstSheet(sheet: HTMLImageElement, out: HTMLElement): Promise<void> {
  await sheet.decode().catch(() => undefined);
  const scores: string[] = [];
  let total = 0;
  let n = 0;
  const crops: Record<GameCursorKind, [number, number, number, number]> = {
    select: [90, 120, 250, 310],
    attack: [280, 120, 460, 310],
    move: [490, 120, 655, 310],
    harvest: [680, 120, 865, 310],
    patrol: [885, 120, 1060, 310],
    forbid: [1085, 120, 1260, 310],
  };
  const sheetImg = await loadImage(SHEET);
  for (const kind of ALL_CURSOR_KINDS) {
    const extracted = await loadImage(cursorAssetUrl(kind, true));
    const score = compareAligned(sheetImg, crops[kind], extracted);
    scores.push(`${kind} ${score.toFixed(1)}`);
    total += score;
    n++;
  }
  const markerCrops: Array<[string, [number, number, number, number]]> = [
    ['rally_vanguard', [50, 360, 290, 690]],
    ['rally_axiom', [300, 360, 545, 690]],
    ['rally_xenovir', [545, 360, 800, 690]],
    ['ping_attack', [800, 360, 1045, 690]],
    ['ping_move', [1040, 360, 1300, 690]],
  ];
  for (const [name, box] of markerCrops) {
    const extracted = await loadImage(`/assets/ui/markers/${name}.png`);
    const score = compareAligned(sheetImg, box, extracted);
    scores.push(`${name} ${score.toFixed(1)}`);
    total += score;
    n++;
  }
  const avg = total / Math.max(1, n);
  out.textContent = `${avg.toFixed(1)} / 100  (${scores.join(' · ')})`;
  out.dataset.score = avg.toFixed(2);
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(src));
    img.src = src;
  });
}

function compareAligned(
  sheet: HTMLImageElement,
  box: [number, number, number, number],
  extracted: HTMLImageElement,
): number {
  const src = contentCanvas(sheet, box, false);
  const dst = contentCanvas(extracted, null, true);
  return similarity(src, dst);
}

function contentCanvas(
  img: HTMLImageElement,
  box: [number, number, number, number] | null,
  keyed: boolean,
): ImageData {
  const c = document.createElement('canvas');
  if (box) {
    const [x0, y0, x1, y1] = box;
    c.width = x1 - x0;
    c.height = y1 - y0;
    c.getContext('2d')!.drawImage(img, x0, y0, x1 - x0, y1 - y0, 0, 0, c.width, c.height);
  } else {
    c.width = img.width;
    c.height = img.height;
    c.getContext('2d')!.drawImage(img, 0, 0);
  }
  const data = c.getContext('2d')!.getImageData(0, 0, c.width, c.height);
  const bg = [30, 35, 41];
  let minX = c.width;
  let minY = c.height;
  let maxX = 0;
  let maxY = 0;
  for (let y = 0; y < c.height; y++) {
    for (let x = 0; x < c.width; x++) {
      const i = (y * c.width + x) * 4;
      const dist = Math.abs(data.data[i] - bg[0]) + Math.abs(data.data[i + 1] - bg[1]) + Math.abs(data.data[i + 2] - bg[2]);
      const hit = keyed ? data.data[i + 3] > 20 : dist > 18;
      if (hit) {
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
      }
    }
  }
  const w = Math.max(1, maxX - minX + 1);
  const h = Math.max(1, maxY - minY + 1);
  const out = document.createElement('canvas');
  out.width = 128;
  out.height = 128;
  const ctx = out.getContext('2d')!;
  ctx.fillStyle = '#1e2329';
  ctx.fillRect(0, 0, 128, 128);
  const scale = Math.min(120 / w, 120 / h);
  const dw = w * scale;
  const dh = h * scale;
  ctx.drawImage(c, minX, minY, w, h, (128 - dw) / 2, (128 - dh) / 2, dw, dh);
  return ctx.getImageData(0, 0, 128, 128);
}

function similarity(a: ImageData, b: ImageData): number {
  let err = 0;
  const n = a.data.length / 4;
  for (let i = 0; i < a.data.length; i += 4) {
    const dr = a.data[i] - b.data[i];
    const dg = a.data[i + 1] - b.data[i + 1];
    const db = a.data[i + 2] - b.data[i + 2];
    err += Math.sqrt(dr * dr + dg * dg + db * db) / 441.67;
  }
  return Math.max(0, Math.min(100, (1 - err / n) * 100));
}

if (document.getElementById('preview-root')) {
  mountCursorsPreview(document.getElementById('preview-root')!);
}
