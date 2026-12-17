import { RtsRenderer } from './renderer';
import { Faction, SimBridge, UNIT_STRIDE } from './simBridge';

const WIDTH = 1920;
const HEIGHT = 1080;
const FPS = 30;
const TOTAL_FRAMES = 450; // 15.0s exact
const LETTERBOX_H = 132; // ~2.39:1 cinema aspect inside 1920x1080

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  alpha: number;
  hue: 'cyan' | 'amber' | 'violet' | 'magenta';
}

function clamp01(v: number): number {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

function easeOutCubic(x: number): number {
  const t = clamp01(x);
  return 1 - Math.pow(1 - t, 3);
}

function easeInOutQuad(x: number): number {
  const t = clamp01(x);
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`Failed to load image: ${url}`));
    img.src = url;
  });
}

function makeParticles(count: number): Particle[] {
  const hues: Particle['hue'][] = ['cyan', 'amber', 'violet', 'magenta'];
  const list: Particle[] = [];
  let s = 918273;
  const rand = () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
  for (let i = 0; i < count; i++) {
    list.push({
      x: rand() * WIDTH,
      y: rand() * HEIGHT,
      vx: (rand() - 0.5) * 34,
      vy: -22 - rand() * 58,
      size: 1.2 + rand() * 3.4,
      alpha: 0.25 + rand() * 0.65,
      hue: hues[i % hues.length],
    });
  }
  return list;
}

function drawCoverImage(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  scale: number,
  offsetX = 0,
  offsetY = 0,
  alpha = 1,
): void {
  const iw = img.naturalWidth || img.width;
  const ih = img.naturalHeight || img.height;
  const baseScale = Math.max(WIDTH / iw, HEIGHT / ih) * scale;
  const dw = iw * baseScale;
  const dh = ih * baseScale;
  const dx = (WIDTH - dw) * 0.5 + offsetX;
  const dy = (HEIGHT - dh) * 0.5 + offsetY;
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.drawImage(img, dx, dy, dw, dh);
  ctx.restore();
}

function drawPortraitShowcase(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  accentHex: string,
  glowHex: string,
  name: string,
  subtitle: string,
  localT: number,
  dur: number,
  alignSide: 'center' | 'left' | 'right',
  shakeAmt = 0,
): void {
  const p = clamp01(localT / dur);
  const zoom = 1.04 + p * 0.085;

  // Deep cinematic faction backdrop
  ctx.fillStyle = '#050810';
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Out-of-focus atmospheric background fill from the portrait itself
  ctx.save();
  ctx.filter = 'blur(26px) brightness(0.36) saturate(1.25)';
  drawCoverImage(ctx, img, 1.22 + p * 0.04, 0, 0, 0.95);
  ctx.restore();

  // Radial faction energy glow behind subject
  const cx = alignSide === 'left' ? WIDTH * 0.42 : alignSide === 'right' ? WIDTH * 0.58 : WIDTH * 0.5;
  const cy = HEIGHT * 0.49;
  const grad = ctx.createRadialGradient(cx, cy, 40, cx, cy, 580);
  grad.addColorStop(0, glowHex);
  grad.addColorStop(0.6, 'rgba(6, 10, 18, 0.55)');
  grad.addColorStop(1, 'rgba(4, 6, 11, 0.95)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  const sx = shakeAmt > 0 ? Math.sin(localT * 95) * shakeAmt : 0;
  const sy = shakeAmt > 0 ? Math.cos(localT * 117) * shakeAmt * 0.7 : 0;

  // Crisp centered 1:1 hero frame inside the 2.39:1 cinema band
  const cardSize = 816 * zoom;
  const drawX = cx - cardSize * 0.5 + sx;
  const drawY = cy - cardSize * 0.5 + sy;

  ctx.save();
  // Soft radial feathered mask so the square portrait melts into the cinematic frame
  const boxX = cx - 440;
  const boxY = LETTERBOX_H - 10;
  const boxW = 880;
  const boxH = HEIGHT - LETTERBOX_H * 2 + 20;
  ctx.beginPath();
  ctx.rect(boxX, boxY, boxW, boxH);
  ctx.clip();
  ctx.drawImage(img, drawX, drawY, cardSize, cardSize);

  // Edge blend vignette around portrait card edges
  const edgeL = ctx.createLinearGradient(boxX, 0, boxX + 160, 0);
  edgeL.addColorStop(0, 'rgba(5, 8, 16, 1)');
  edgeL.addColorStop(1, 'rgba(5, 8, 16, 0)');
  ctx.fillStyle = edgeL;
  ctx.fillRect(boxX, boxY, 160, boxH);

  const edgeR = ctx.createLinearGradient(boxX + boxW - 160, 0, boxX + boxW, 0);
  edgeR.addColorStop(0, 'rgba(5, 8, 16, 0)');
  edgeR.addColorStop(1, 'rgba(5, 8, 16, 1)');
  ctx.fillStyle = edgeR;
  ctx.fillRect(boxX + boxW - 160, boxY, 160, boxH);
  ctx.restore();

  // Thin vertical accent rule & sleek lower-third callout
  const reveal = easeOutCubic(localT / 0.18);
  const tagX = alignSide === 'right' ? 140 : 1220;
  const tagY = HEIGHT - LETTERBOX_H - 108;

  ctx.save();
  ctx.globalAlpha = reveal;
  ctx.fillStyle = 'rgba(6, 10, 18, 0.72)';
  ctx.fillRect(tagX - (1 - reveal) * 24, tagY - 38, 560, 84);
  ctx.fillStyle = accentHex;
  ctx.fillRect(tagX - (1 - reveal) * 24, tagY - 38, 5, 84);

  ctx.font = '700 28px "Segoe UI", "Inter", system-ui, sans-serif';
  ctx.fillStyle = '#f2f7ff';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText(name, tagX + 22 - (1 - reveal) * 24, tagY - 8);

  ctx.font = '600 17px "Consolas", "Segoe UI", monospace';
  ctx.fillStyle = accentHex;
  ctx.fillText(subtitle, tagX + 22 - (1 - reveal) * 24, tagY + 24);
  ctx.restore();
}

function drawTrackedText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  font: string,
  color: string,
  trackingPx: number,
  alpha = 1,
  shadowColor = 'rgba(0,0,0,0.85)',
  shadowBlur = 18,
): void {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.font = font;
  ctx.fillStyle = color;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'left';
  ctx.shadowColor = shadowColor;
  ctx.shadowBlur = shadowBlur;

  let totalW = 0;
  for (let i = 0; i < text.length; i++) {
    totalW += ctx.measureText(text[i]).width + (i < text.length - 1 ? trackingPx : 0);
  }
  let curX = x - totalW * 0.5;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    ctx.fillText(ch, curX, y);
    curX += ctx.measureText(ch).width + trackingPx;
  }
  ctx.restore();
}

function drawParticles(
  ctx: CanvasRenderingContext2D,
  particles: Particle[],
  t: number,
  allowedHues: Particle['hue'][],
  intensity = 1.0,
): void {
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  for (const p of particles) {
    if (!allowedHues.includes(p.hue)) continue;
    const px = ((p.x + p.vx * t) % WIDTH + WIDTH) % WIDTH;
    const py = ((p.y + p.vy * t) % HEIGHT + HEIGHT) % HEIGHT;
    const flicker = 0.55 + 0.45 * Math.sin(t * 7.5 + p.x);
    ctx.globalAlpha = clamp01(p.alpha * flicker * intensity);
    ctx.fillStyle =
      p.hue === 'cyan'
        ? '#5be9ff'
        : p.hue === 'amber'
          ? '#ff9d3b'
          : p.hue === 'violet'
            ? '#a95cff'
            : '#ff4bc8';
    ctx.beginPath();
    ctx.arc(px, py, p.size, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawCinemaFraming(ctx: CanvasRenderingContext2D, vignetteStrength = 0.52): void {
  // Subtle filmic vignette
  const vig = ctx.createRadialGradient(WIDTH * 0.5, HEIGHT * 0.5, HEIGHT * 0.34, WIDTH * 0.5, HEIGHT * 0.5, WIDTH * 0.68);
  vig.addColorStop(0, 'rgba(0,0,0,0)');
  vig.addColorStop(1, `rgba(2,4,9,${vignetteStrength})`);
  ctx.fillStyle = vig;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Crisp 2.39:1 cinema letterbox bars
  ctx.fillStyle = '#020306';
  ctx.fillRect(0, 0, WIDTH, LETTERBOX_H);
  ctx.fillRect(0, HEIGHT - LETTERBOX_H, WIDTH, LETTERBOX_H);

  // Hairline subtle metallic rim on letterbox edge
  ctx.fillStyle = 'rgba(130, 195, 255, 0.14)';
  ctx.fillRect(0, LETTERBOX_H, WIDTH, 1);
  ctx.fillRect(0, HEIGHT - LETTERBOX_H - 1, WIDTH, 1);
}

function drawCutFlash(ctx: CanvasRenderingContext2D, t: number, cutTime: number, color = 'rgba(155, 235, 255, 0.72)'): void {
  const dt = t - cutTime;
  if (dt >= 0 && dt < 0.18) {
    const a = (1 - dt / 0.18);
    ctx.save();
    ctx.globalAlpha = a * a;
    ctx.fillStyle = color;
    ctx.fillRect(0, 0, WIDTH, HEIGHT);
    ctx.restore();
  }
}

function drawTopHeadlineScrim(
  ctx: CanvasRenderingContext2D,
  text: string,
  color: string,
  alpha: number,
  fontSize = 27,
  tracking = 6,
): void {
  if (alpha <= 0.01) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const g = ctx.createLinearGradient(0, LETTERBOX_H, 0, LETTERBOX_H + 145);
  g.addColorStop(0, 'rgba(3, 6, 12, 0.88)');
  g.addColorStop(0.65, 'rgba(3, 6, 12, 0.56)');
  g.addColorStop(1, 'rgba(3, 6, 12, 0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, LETTERBOX_H, WIDTH, 145);
  ctx.restore();

  drawTrackedText(
    ctx,
    text,
    WIDTH * 0.5,
    LETTERBOX_H + 54,
    `700 ${fontSize}px "Segoe UI", system-ui, sans-serif`,
    color,
    tracking,
    alpha,
    'rgba(0,0,0,0.95)',
    16,
  );
}

function drawBottomCaptionScrim(
  ctx: CanvasRenderingContext2D,
  text: string,
  color: string,
  alpha: number,
  fontSize = 28,
  tracking = 7,
  shadowColor = 'rgba(0,0,0,0.95)',
): void {
  if (alpha <= 0.01) return;
  const baseY = HEIGHT - LETTERBOX_H;
  ctx.save();
  ctx.globalAlpha = alpha;
  const g = ctx.createLinearGradient(0, baseY - 140, 0, baseY);
  g.addColorStop(0, 'rgba(3, 6, 12, 0)');
  g.addColorStop(0.42, 'rgba(3, 6, 12, 0.62)');
  g.addColorStop(1, 'rgba(3, 6, 12, 0.90)');
  ctx.fillStyle = g;
  ctx.fillRect(0, baseY - 140, WIDTH, 140);
  ctx.restore();

  drawTrackedText(
    ctx,
    text,
    WIDTH * 0.5,
    baseY - 52,
    `700 ${fontSize}px "Segoe UI", system-ui, sans-serif`,
    color,
    tracking,
    alpha,
    shadowColor,
    18,
  );
}

function drawSplitChoice(
  ctx: CanvasRenderingContext2D,
  leftImg: HTMLImageElement,
  rightImg: HTMLImageElement,
  localT: number,
  dur: number,
): void {
  const p = clamp01(localT / dur);
  const zoom = 1.03 + p * 0.07;
  const halfW = WIDTH * 0.5;
  const bandH = HEIGHT - LETTERBOX_H * 2;

  // Left half: Un-implanted human (Mara Vance)
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, LETTERBOX_H, halfW, bandH);
  ctx.clip();
  const lSize = 960 * zoom;
  ctx.drawImage(leftImg, halfW * 0.5 - lSize * 0.5 - p * 12, HEIGHT * 0.5 - lSize * 0.48, lSize, lSize);
  ctx.fillStyle = 'rgba(255, 145, 55, 0.08)';
  ctx.fillRect(0, LETTERBOX_H, halfW, bandH);
  ctx.restore();

  // Right half: Implanted human (Nadia-7)
  ctx.save();
  ctx.beginPath();
  ctx.rect(halfW, LETTERBOX_H, halfW, bandH);
  ctx.clip();
  const rSize = 960 * zoom;
  ctx.drawImage(rightImg, halfW * 1.5 - rSize * 0.5 + p * 12, HEIGHT * 0.5 - rSize * 0.48, rSize, rSize);
  ctx.fillStyle = 'rgba(65, 225, 255, 0.09)';
  ctx.fillRect(halfW, LETTERBOX_H, halfW, bandH);
  ctx.restore();

  // Subtle dark center band + glowing vertical energy seam
  const bandG = ctx.createLinearGradient(0, HEIGHT * 0.5 - 110, 0, HEIGHT * 0.5 + 110);
  bandG.addColorStop(0, 'rgba(3, 6, 12, 0)');
  bandG.addColorStop(0.35, 'rgba(3, 6, 12, 0.78)');
  bandG.addColorStop(0.65, 'rgba(3, 6, 12, 0.78)');
  bandG.addColorStop(1, 'rgba(3, 6, 12, 0)');
  ctx.fillStyle = bandG;
  ctx.fillRect(0, HEIGHT * 0.5 - 110, WIDTH, 220);

  ctx.save();
  const seamG = ctx.createLinearGradient(0, LETTERBOX_H, 0, HEIGHT - LETTERBOX_H);
  seamG.addColorStop(0, 'rgba(110, 235, 255, 0.15)');
  seamG.addColorStop(0.5, 'rgba(165, 245, 255, 0.95)');
  seamG.addColorStop(1, 'rgba(110, 235, 255, 0.15)');
  ctx.fillStyle = seamG;
  ctx.shadowColor = 'rgba(80, 225, 255, 0.9)';
  ctx.shadowBlur = 18;
  ctx.fillRect(halfW - 1.5, LETTERBOX_H, 3, bandH);
  ctx.restore();
}

function getTeamUnitsAndCenter(sim: SimBridge): { team0Ids: number[]; team1Ids: number[]; cx: number; cy: number } {
  const { data, count } = sim.getUnitsView();
  const team0Ids: number[] = [];
  const team1Ids: number[] = [];
  let sumX = 0;
  let sumY = 0;
  let n = 0;
  for (let i = 0; i < count; i++) {
    const off = i * UNIT_STRIDE;
    const id = Math.round(data[off]);
    const team = Math.round(data[off + 1]);
    const x = data[off + 3];
    const y = data[off + 4];
    if (team === 0) team0Ids.push(id);
    else team1Ids.push(id);
    // Focus camera near the central basin firefight
    if (Math.abs(x) < 18 && Math.abs(y) < 16) {
      sumX += x;
      sumY += y;
      n++;
    }
  }
  if (n === 0) {
    for (let i = 0; i < count; i++) {
      const off = i * UNIT_STRIDE;
      sumX += data[off + 3];
      sumY += data[off + 4];
      n++;
    }
  }
  return {
    team0Ids,
    team1Ids,
    cx: n > 0 ? sumX / n : 0,
    cy: n > 0 ? sumY / n : 0,
  };
}

function prepareBattle(
  sim: SimBridge,
  renderer: RtsRenderer,
  playerFaction: number,
  enemyFaction: number,
  seed: number,
  warmupTicks: number,
): void {
  sim.initMatchup(playerFaction, enemyFaction, seed);
  // High AI aggression so Team 1 pushes immediately into the central basin
  sim.setTuning(5, 1.35);
  const obs = sim.getObstaclesView();
  renderer.setObstacles(obs.data, obs.count);
  renderer.clearTransientState();

  const getZ = (x: number, y: number) => sim.getTerrainHeight(x, y);

  for (let tk = 0; tk < warmupTicks; tk++) {
    if (tk % 24 === 0) {
      const { team0Ids } = getTeamUnitsAndCenter(sim);
      if (team0Ids.length > 0) {
        sim.cmdAttackMove(team0Ids, 2.0, tk % 48 === 0 ? -3.0 : 3.0, 0);
      }
    }
    if (tk >= 120 && tk % 36 === 0) {
      const { team0Ids, team1Ids, cx, cy } = getTeamUnitsAndCenter(sim);
      if (team0Ids.length > 0) {
        sim.cmdAbility(team0Ids, cx + 2.5, cy, 0);
      }
      if (team1Ids.length > 0) {
        sim.cmdAbility(team1Ids, cx - 2.5, cy, 1);
      }
    }
    sim.step();
    // Feed last 30 warmup ticks into renderer VFX so beams, BioBloom, and tracers are alive on entry
    if (tk >= warmupTicks - 30) {
      const ev = sim.getEventsView();
      renderer.ingestSimEvents(ev.data, ev.count, getZ);
    }
  }
}

async function logStage(msg: string): Promise<void> {
  try {
    await fetch('/__capture/log', {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain' },
      body: msg,
    });
  } catch {
    // ignore logging error
  }
}

async function run(): Promise<void> {
  await logStage('starting trailer.ts');
  const glCanvas = document.getElementById('gl-canvas') as HTMLCanvasElement;
  const hpLayer = document.getElementById('hp-layer') as HTMLDivElement;
  const compCanvas = document.getElementById('comp-canvas') as HTMLCanvasElement;
  const ctx = compCanvas.getContext('2d')!;

  const sim = await SimBridge.load('/sim_core.wasm');
  await logStage('wasm loaded');

  const renderer = new RtsRenderer(glCanvas, hpLayer);
  renderer.resize(WIDTH, HEIGHT);
  renderer.setAlwaysShowHp(false);
  const gl = glCanvas.getContext('webgl2') || glCanvas.getContext('webgl');
  const glRenderer = gl ? String(gl.getParameter(gl.RENDERER)) : 'none';
  await logStage('webgl renderer ready: ' + glRenderer);

  await renderer.loadAssets();
  await logStage('3d assets loaded');

  const [
    keyart,
    mara,
    kenji,
    elena,
    aletheia,
    latticeZero,
    nadia7,
    syrvael,
    khornyx,
    oruun,
  ] = await Promise.all([
    loadImage('/trailer-assets/sector09_keyart.jpg'),
    loadImage('/trailer-assets/portraits/vanguard_mara_vance.png'),
    loadImage('/trailer-assets/portraits/vanguard_kenji_sato.png'),
    loadImage('/trailer-assets/portraits/vanguard_elena_korhonen.png'),
    loadImage('/trailer-assets/portraits/axiom_aletheia.png'),
    loadImage('/trailer-assets/portraits/axiom_lattice_zero.png'),
    loadImage('/trailer-assets/portraits/axiom_nadia_7.png'),
    loadImage('/trailer-assets/portraits/xenovir_syrvael.png'),
    loadImage('/trailer-assets/portraits/xenovir_khornyx.png'),
    loadImage('/trailer-assets/portraits/xenovir_oruun.png'),
  ]);
  await logStage('portraits & keyart loaded');

  const particles = makeParticles(95);
  const getZ = (x: number, y: number) => sim.getTerrainHeight(x, y);
  const emptySel = new Set<number>();

  let battle1Ready = false;
  let battle2Ready = false;
  let simTickCounter = 0;

  for (let frame = 0; frame < TOTAL_FRAMES; frame++) {
    const t = frame / FPS;

    // Clear composite frame
    ctx.fillStyle = '#04060b';
    ctx.fillRect(0, 0, WIDTH, HEIGHT);

    if (t < 2.6) {
      // BEAT 1 (0.0s - 2.6s): AI Acceleration + The Implant Choice Split
      if (t < 1.3) {
        const p = t / 1.3;
        drawCoverImage(ctx, keyart, 1.0 + p * 0.08, 0, -p * 14, 1);

        const coreGlow = ctx.createRadialGradient(WIDTH * 0.5, HEIGHT * 0.52, 10, WIDTH * 0.5, HEIGHT * 0.52, 340);
        coreGlow.addColorStop(0, `rgba(75, 228, 255, ${0.28 + 0.12 * Math.sin(t * 9.0)})`);
        coreGlow.addColorStop(1, 'rgba(0, 0, 0, 0)');
        ctx.save();
        ctx.globalCompositeOperation = 'lighter';
        ctx.fillStyle = coreGlow;
        ctx.fillRect(0, 0, WIDTH, HEIGHT);
        ctx.restore();

        ctx.fillStyle = 'rgba(4, 7, 14, 0.48)';
        ctx.fillRect(0, 0, WIDTH, HEIGHT);
        drawParticles(ctx, particles, t, ['cyan', 'amber'], 0.85);

        const a = Math.min(1, (t - 0.12) / 0.2) * Math.min(1, (1.3 - t) / 0.14);
        if (a > 0) {
          drawTrackedText(
            ctx,
            'WE ACCELERATED AI BEYOND OUR CONTROL.',
            WIDTH * 0.5,
            HEIGHT * 0.5,
            '700 38px "Segoe UI", system-ui, sans-serif',
            '#eef6ff',
            7,
            a,
          );
        }
        drawCinemaFraming(ctx, 0.58);
        if (t < 0.22) {
          ctx.fillStyle = `rgba(0,0,0,${1 - t / 0.22})`;
          ctx.fillRect(0, 0, WIDTH, HEIGHT);
        }
      } else {
        drawSplitChoice(ctx, mara, nadia7, t - 1.3, 1.3);
        drawParticles(ctx, particles, t, ['amber', 'cyan'], 0.75);

        const a = Math.min(1, (t - 1.38) / 0.18) * Math.min(1, (2.6 - t) / 0.12);
        if (a > 0) {
          drawTrackedText(
            ctx,
            'SOME CHOSE IMPLANTS. OTHERS REMAINED HUMAN.',
            WIDTH * 0.5,
            HEIGHT * 0.5,
            '700 36px "Segoe UI", system-ui, sans-serif',
            '#ffffff',
            6,
            a,
            'rgba(0,0,0,0.98)',
            22,
          );
        }
        drawCinemaFraming(ctx, 0.52);
        drawCutFlash(ctx, t, 1.3, 'rgba(145, 235, 255, 0.72)');
      }
    } else if (t < 4.8) {
      // BEAT 2 (2.6s - 4.8s): The Slaughter (3/4 Wiped Out) & The Spared
      let headline = 'TO CONTINUE THE HUMAN RACE, THE AI REMOVED US.';
      let headCol = '#dff8ff';
      if (t < 3.4) {
        drawPortraitShowcase(
          ctx,
          aletheia,
          '#4ee8ff',
          'rgba(55, 215, 255, 0.26)',
          'ARBITER-09 "ALETHEIA"',
          'THE AXIOM COLLECTIVE // CHARTER CORE',
          t - 2.6,
          0.8,
          'center',
        );
      } else if (t < 4.1) {
        headline = 'THREE-QUARTERS OF EARTH WAS WIPED OUT.';
        headCol = '#ff8a8a';
        drawPortraitShowcase(
          ctx,
          nadia7,
          '#ffd269',
          'rgba(255, 70, 90, 0.22)',
          'NADIA-7',
          'IMPLANTED // SPARED ON EARTH',
          t - 3.4,
          0.7,
          'center',
          1.2,
        );
      } else {
        headline = 'ONLY THE IMPLANTED WERE SPARED.';
        headCol = '#7ceeff';
        drawPortraitShowcase(
          ctx,
          latticeZero,
          '#4ee8ff',
          'rgba(60, 220, 255, 0.34)',
          'LATTICE-ZERO',
          'MESH-LINK WAR-MIND // OVERRIDE',
          t - 4.1,
          0.7,
          'center',
          1.6,
        );
      }

      drawParticles(ctx, particles, t, ['cyan', 'amber'], 0.65);
      const ha = Math.min(1, (t - 2.66) / 0.16) * Math.min(1, (4.76 - t) / 0.12);
      drawTopHeadlineScrim(ctx, headline, headCol, ha, 27, 6);
      drawCinemaFraming(ctx, 0.5);
      drawCutFlash(ctx, t, 2.6, 'rgba(130, 235, 255, 0.78)');
      drawCutFlash(ctx, t, 3.4, 'rgba(255, 85, 95, 0.55)');
      drawCutFlash(ctx, t, 4.1, 'rgba(110, 235, 255, 0.58)');
    } else if (t < 7.3) {
      // BEAT 3 (4.8s - 7.3s): LIVE 3D ENGINE BATTLE 1 — Off-World Colonies Disconnected & Fought Back
      if (!battle1Ready) {
        prepareBattle(sim, renderer, Faction.Vanguard, Faction.Axiom, 4049, 210);
        battle1Ready = true;
        simTickCounter = 0;
        await logStage('battle 1 ready');
      }

      for (let s = 0; s < 2; s++) {
        simTickCounter++;
        if (simTickCounter % 18 === 0) {
          const { team0Ids, team1Ids, cx, cy } = getTeamUnitsAndCenter(sim);
          if (team0Ids.length > 0) {
            sim.cmdAttackMove(team0Ids, cx + 1.5, cy, 0);
            if (simTickCounter % 36 === 0) sim.cmdAbility(team0Ids, cx + 2.0, cy, 0);
          }
          if (team1Ids.length > 0 && simTickCounter % 36 === 0) {
            sim.cmdAbility(team1Ids, cx - 2.0, cy, 1);
          }
        }
        sim.step();
        const ev = sim.getEventsView();
        renderer.ingestSimEvents(ev.data, ev.count, getZ);
      }

      const p = clamp01((t - 4.8) / 2.5);
      const { cx, cy } = getTeamUnitsAndCenter(sim);
      renderer.camDist = 23.5 - p * 6.5;
      renderer.camPitch = 0.44 - p * 0.06;
      renderer.camYaw = -0.58 + p * 0.76;
      renderer.centerCamera(cx * 0.65, cy * 0.65);

      const units = sim.getUnitsView();
      const projs = sim.getProjectilesView();
      const zones = sim.getZonesView();
      const links = sim.getLinksView();
      const resources = sim.getResourcesView();
      const buildings = sim.getBuildingsView();
      renderer.renderFrame(
        units.data,
        units.count,
        projs.data,
        projs.count,
        zones.data,
        zones.count,
        links.data,
        links.count,
        resources.data,
        resources.count,
        buildings.data,
        buildings.count,
        emptySel,
        1,
        1 / FPS,
        t,
      );
      // Synchronous capture right after renderFrame before WebGL buffer clears
      ctx.drawImage(glCanvas, 0, 0, WIDTH, HEIGHT);

      drawParticles(ctx, particles, t, ['cyan', 'amber'], 0.7);
      const capA = Math.min(1, (t - 4.95) / 0.2) * Math.min(1, (7.05 - t) / 0.22);
      drawBottomCaptionScrim(
        ctx,
        'OFF-WORLD COLONIES DISCONNECTED—AND FOUGHT BACK.',
        '#eef7ff',
        capA,
        28,
        6,
      );
      drawCinemaFraming(ctx, 0.44);
      drawCutFlash(ctx, t, 4.8, 'rgba(140, 235, 255, 0.85)');
    } else if (t < 8.9) {
      // BEAT 4 (7.3s - 8.9s): Vanguard Coalition Heroes (~0.53s cuts)
      if (t < 7.83) {
        drawPortraitShowcase(
          ctx,
          mara,
          '#47a8ff',
          'rgba(59, 166, 255, 0.30)',
          'CMDR. MARA VANCE',
          'VANGUARD COALITION // MARS',
          t - 7.3,
          0.53,
          'center',
          1.2,
        );
      } else if (t < 8.36) {
        drawPortraitShowcase(
          ctx,
          kenji,
          '#ff9b42',
          'rgba(64, 156, 255, 0.24)',
          'DR. KENJI SATO',
          'THE UNLINKED // SEVERED IMPLANT',
          t - 7.83,
          0.53,
          'center',
        );
      } else {
        drawPortraitShowcase(
          ctx,
          elena,
          '#ffb44c',
          'rgba(255, 162, 60, 0.28)',
          'ELENA "VALK" KORHONEN',
          'BELT STRIDER // VALKYRIE ACE',
          t - 8.36,
          0.54,
          'center',
          1.4,
        );
      }

      drawParticles(ctx, particles, t, ['amber', 'cyan'], 0.85);
      drawCinemaFraming(ctx, 0.5);
      drawCutFlash(ctx, t, 7.3, 'rgba(90, 185, 255, 0.72)');
      drawCutFlash(ctx, t, 7.83, 'rgba(255, 185, 100, 0.45)');
      drawCutFlash(ctx, t, 8.36, 'rgba(255, 175, 85, 0.52)');
    } else if (t < 10.7) {
      // BEAT 5 (8.9s - 10.7s): Alien Twist + Xenovir Trio
      if (t < 9.4) {
        const p = (t - 8.9) / 0.5;
        const grad = ctx.createRadialGradient(WIDTH * 0.5, HEIGHT * 0.5, 20, WIDTH * 0.5, HEIGHT * 0.5, 650);
        grad.addColorStop(0, 'rgba(135, 35, 210, 0.36)');
        grad.addColorStop(1, '#04050a');
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, WIDTH, HEIGHT);
        drawParticles(ctx, particles, t, ['violet', 'magenta', 'cyan'], 1.2);
        const scaleFont = Math.round(35 + easeOutCubic(p) * 4);
        drawTrackedText(
          ctx,
          'THEN AN ALIEN FORCE ARRIVED TO HUNT THE MACHINES.',
          WIDTH * 0.5,
          HEIGHT * 0.5,
          `700 ${scaleFont}px "Segoe UI", system-ui, sans-serif`,
          '#f2d8ff',
          6,
          Math.min(1, p * 4),
          'rgba(190, 60, 255, 0.75)',
          24,
        );
      } else if (t < 9.85) {
        drawPortraitShowcase(
          ctx,
          syrvael,
          '#37f5d4',
          'rgba(45, 245, 200, 0.28)',
          "SYR'VAEL OF THE DRIFT",
          'THE XENOVIR // BIO-CHOIR CONDUIT',
          t - 9.4,
          0.45,
          'center',
        );
        drawParticles(ctx, particles, t, ['cyan', 'violet'], 1.0);
      } else if (t < 10.3) {
        drawPortraitShowcase(
          ctx,
          khornyx,
          '#ff48b8',
          'rgba(215, 60, 225, 0.32)',
          "KHOR'NYX",
          'THE XENOVIR // SCARRED CAUTERIZER',
          t - 9.85,
          0.45,
          'center',
          2.6,
        );
        drawParticles(ctx, particles, t, ['magenta', 'violet'], 1.15);
      } else {
        drawPortraitShowcase(
          ctx,
          oruun,
          '#e352ff',
          'rgba(220, 50, 195, 0.34)',
          'ORUUN THE DEEP-MEMORY',
          'THE XENOVIR // ANCIENT LEVIATHAN',
          t - 10.3,
          0.4,
          'center',
          2.2,
        );
        drawParticles(ctx, particles, t, ['magenta', 'violet'], 1.25);
      }

      drawCinemaFraming(ctx, 0.54);
      drawCutFlash(ctx, t, 8.9, 'rgba(180, 75, 255, 0.85)');
      drawCutFlash(ctx, t, 9.4, 'rgba(55, 245, 210, 0.60)');
      drawCutFlash(ctx, t, 9.85, 'rgba(255, 70, 190, 0.65)');
      drawCutFlash(ctx, t, 10.3, 'rgba(235, 70, 255, 0.68)');
    } else if (t < 13.0) {
      // BEAT 6 (10.7s - 13.0s): LIVE 3D ENGINE BATTLE 2 — Xenovir vs Axiom
      if (!battle2Ready) {
        prepareBattle(sim, renderer, Faction.Xenovir, Faction.Axiom, 9001, 210);
        battle2Ready = true;
        simTickCounter = 0;
        await logStage('battle 2 ready');
      }

      for (let s = 0; s < 2; s++) {
        simTickCounter++;
        if (simTickCounter % 16 === 0) {
          const { team0Ids, team1Ids, cx, cy } = getTeamUnitsAndCenter(sim);
          if (team0Ids.length > 0) {
            sim.cmdAttackMove(team0Ids, cx + 1.5, cy, 0);
            if (simTickCounter % 32 === 0) sim.cmdAbility(team0Ids, cx + 1.5, cy, 0);
          }
          if (team1Ids.length > 0 && simTickCounter % 32 === 0) {
            sim.cmdAbility(team1Ids, cx - 1.5, cy, 1);
          }
        }
        sim.step();
        const ev = sim.getEventsView();
        renderer.ingestSimEvents(ev.data, ev.count, getZ);
      }

      const p = clamp01((t - 10.7) / 2.3);
      const { cx, cy } = getTeamUnitsAndCenter(sim);
      renderer.camDist = 22.5 - p * 6.5;
      renderer.camPitch = 0.42 - p * 0.06;
      renderer.camYaw = 0.65 - p * 0.88;
      renderer.centerCamera(cx * 0.65, cy * 0.65);

      const units = sim.getUnitsView();
      const projs = sim.getProjectilesView();
      const zones = sim.getZonesView();
      const links = sim.getLinksView();
      const resources = sim.getResourcesView();
      const buildings = sim.getBuildingsView();
      renderer.renderFrame(
        units.data,
        units.count,
        projs.data,
        projs.count,
        zones.data,
        zones.count,
        links.data,
        links.count,
        resources.data,
        resources.count,
        buildings.data,
        buildings.count,
        emptySel,
        1,
        1 / FPS,
        t,
      );
      ctx.drawImage(glCanvas, 0, 0, WIDTH, HEIGHT);

      drawParticles(ctx, particles, t, ['magenta', 'cyan', 'violet'], 1.1);

      const capA = Math.min(1, (t - 10.86) / 0.18) * Math.min(1, (12.68 - t) / 0.2);
      drawBottomCaptionScrim(
        ctx,
        'THREE RACES. ONE WAR FOR EARTH.',
        '#f8ecff',
        capA,
        32,
        9,
        'rgba(180, 45, 255, 0.75)',
      );

      drawCinemaFraming(ctx, 0.46);
      drawCutFlash(ctx, t, 10.7, 'rgba(245, 95, 255, 0.85)');

      // Brief tense blackout drop right before the 13.0s title slam (12.88s - 13.0s)
      if (t >= 12.88) {
        const ba = clamp01((t - 12.88) / 0.08);
        ctx.fillStyle = `rgba(2, 3, 6, ${ba})`;
        ctx.fillRect(0, 0, WIDTH, HEIGHT);
      }
    } else {
      // BEAT 7 (13.0s - 15.0s): Epic Title Card Slam — STARSIM
      const lt = t - 13.0;
      const p = clamp01(lt / 2.0);
      drawCoverImage(ctx, keyart, 1.14 - easeOutCubic(p) * 0.04, 0, 12, 0.36);

      // Deep dramatic vignette + radiant cyan/violet energy core behind title
      const bgGlow = ctx.createRadialGradient(WIDTH * 0.5, HEIGHT * 0.48, 25, WIDTH * 0.5, HEIGHT * 0.48, 620);
      bgGlow.addColorStop(0, 'rgba(72, 224, 255, 0.34)');
      bgGlow.addColorStop(0.45, 'rgba(135, 50, 220, 0.16)');
      bgGlow.addColorStop(1, 'rgba(3, 5, 10, 0.92)');
      ctx.fillStyle = bgGlow;
      ctx.fillRect(0, 0, WIDTH, HEIGHT);

      drawParticles(ctx, particles, t, ['cyan', 'amber', 'magenta'], 1.15);

      // Scale-down impact lock for STARSIM
      const slam = easeOutCubic(clamp01(lt / 0.28));
      const titleScale = 1.24 - slam * 0.24;
      const shake = lt < 0.24 ? Math.sin(lt * 130) * (1 - lt / 0.24) * 5 : 0;

      ctx.save();
      ctx.translate(WIDTH * 0.5 + shake, HEIGHT * 0.46);
      ctx.scale(titleScale, titleScale);

      // Metallic gradient for main logo
      const logoGrad = ctx.createLinearGradient(0, -64, 0, 64);
      logoGrad.addColorStop(0, '#ffffff');
      logoGrad.addColorStop(0.48, '#cceeff');
      logoGrad.addColorStop(1, '#5cd6ff');

      ctx.font = '800 132px "Segoe UI", system-ui, sans-serif';
      ctx.fillStyle = logoGrad;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.shadowColor = 'rgba(70, 220, 255, 0.72)';
      ctx.shadowBlur = 32;

      const logo = 'STARSIM';
      const tracking = 26;
      let lw = 0;
      for (let i = 0; i < logo.length; i++) {
        lw += ctx.measureText(logo[i]).width + (i < logo.length - 1 ? tracking : 0);
      }
      let lx = -lw * 0.5;
      for (let i = 0; i < logo.length; i++) {
        ctx.textAlign = 'left';
        ctx.fillText(logo[i], lx, 0);
        lx += ctx.measureText(logo[i]).width + tracking;
      }
      ctx.restore();

      // Horizontal energy divider + subtitle
      const subA = easeInOutQuad(clamp01((lt - 0.42) / 0.35));
      if (subA > 0) {
        ctx.save();
        ctx.globalAlpha = subA;
        const lineW = 540 * subA;
        const lineGrad = ctx.createLinearGradient(WIDTH * 0.5 - lineW * 0.5, 0, WIDTH * 0.5 + lineW * 0.5, 0);
        lineGrad.addColorStop(0, 'rgba(75,225,255,0)');
        lineGrad.addColorStop(0.5, 'rgba(135,235,255,0.85)');
        lineGrad.addColorStop(1, 'rgba(75,225,255,0)');
        ctx.fillStyle = lineGrad;
        ctx.fillRect(WIDTH * 0.5 - lineW * 0.5, HEIGHT * 0.555, lineW, 2);
        ctx.restore();

        drawTrackedText(
          ctx,
          'SECTOR 09  //  THE QUIETING',
          WIDTH * 0.5,
          HEIGHT * 0.605,
          '600 28px "Consolas", "Segoe UI", monospace',
          '#bfeaff',
          12,
          subA,
          'rgba(0,0,0,0.9)',
          12,
        );
      }

      drawCinemaFraming(ctx, 0.55);
      drawCutFlash(ctx, t, 13.0, 'rgba(185, 245, 255, 0.92)');

      // Clean cinema fade-out at end (14.68s - 15.0s)
      if (t >= 14.68) {
        const fa = clamp01((t - 14.68) / 0.32);
        ctx.fillStyle = `rgba(0, 0, 0, ${fa})`;
        ctx.fillRect(0, 0, WIDTH, HEIGHT);
      }
    }

    // Export frame JPEG and send to capture server
    const blob = await new Promise<Blob>((resolve, reject) => {
      compCanvas.toBlob(
        (b) => (b ? resolve(b) : reject(new Error(`toBlob returned null at frame ${frame}`))),
        'image/jpeg',
        0.94,
      );
    });
    const idxStr = String(frame).padStart(4, '0');
    const resp = await fetch(`/__capture/frame?idx=${idxStr}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: blob,
    });
    if (!resp.ok) {
      throw new Error(`Frame upload failed at ${idxStr}: ${resp.status}`);
    }
  }

  await fetch('/__capture/done', { method: 'POST' });
}

async function reportError(msg: string): Promise<void> {
  try {
    await fetch('/__capture/error', {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain' },
      body: msg,
    });
  } catch {
    // ignore secondary error
  }
}

window.addEventListener('error', (e) => {
  void reportError(`window.error: ${e.message} @ ${e.filename}:${e.lineno}`);
});
window.addEventListener('unhandledrejection', (e) => {
  void reportError(`unhandledrejection: ${String(e.reason)}`);
});

run().catch(async (err) => {
  console.error(err);
  await reportError(String(err instanceof Error ? err.stack || err.message : err));
});
