import {
  RenderedBuildingInfo,
  RenderedObstacleInfo,
  RenderedResourceInfo,
  RenderedUnitInfo,
  RenderedZoneInfo,
} from './renderer';
import { ArenaBounds, BuildingKind, ResourceKind, ZoneKind } from './simBridge';

export interface MinimapCallbacks {
  onCameraPan: (worldX: number, worldY: number) => void;
  onMoveCommand: (worldX: number, worldY: number) => void;
  onAttackMoveCommand: (worldX: number, worldY: number) => void;
  onPatrolCommand: (worldX: number, worldY: number) => void;
  getCursorMode: () => 'normal' | 'attack' | 'patrol';
  clearCursorMode: () => void;
}

interface MinimapPing {
  x: number;
  y: number;
  color: string;
  life: number;
}

export class TacticalMinimap {
  private ctx: CanvasRenderingContext2D;
  private isDraggingCamera = false;
  private pings: MinimapPing[] = [];
  private bounds: ArenaBounds = {
    halfW: 80,
    halfH: 60,
    basinEdgeX: 38,
    plateauEdgeX: 44,
    rampYMin: 18,
    rampYMax: 28,
  };

  constructor(private canvas: HTMLCanvasElement, private cb: MinimapCallbacks) {
    this.ctx = canvas.getContext('2d')!;
    this.bindEvents();
  }

  setBounds(bounds: ArenaBounds): void {
    this.bounds = bounds;
  }

  addPing(worldX: number, worldY: number, color: string): void {
    this.pings.push({ x: worldX, y: worldY, color, life: 0.45 });
  }

  private clientToWorld(clientX: number, clientY: number): { x: number; y: number } {
    const rect = this.canvas.getBoundingClientRect();
    const u = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    const v = Math.max(0, Math.min(1, (clientY - rect.top) / rect.height));
    return {
      x: (u - 0.5) * (this.bounds.halfW * 2),
      y: (v - 0.5) * (this.bounds.halfH * 2),
    };
  }

  private worldToPx(wx: number, wy: number): { px: number; py: number } {
    return {
      px: ((wx / (this.bounds.halfW * 2)) + 0.5) * this.canvas.width,
      py: ((wy / (this.bounds.halfH * 2)) + 0.5) * this.canvas.height,
    };
  }

  private bindEvents(): void {
    this.canvas.addEventListener('contextmenu', (e) => e.preventDefault());

    this.canvas.addEventListener('mousedown', (e) => {
      e.stopPropagation();
      const w = this.clientToWorld(e.clientX, e.clientY);
      if (e.button === 0) {
        const mode = this.cb.getCursorMode();
        if (mode === 'attack') {
          this.cb.onAttackMoveCommand(w.x, w.y);
          this.addPing(w.x, w.y, '#ff4f5e');
          this.cb.clearCursorMode();
          return;
        }
        if (mode === 'patrol') {
          this.cb.onPatrolCommand(w.x, w.y);
          this.addPing(w.x, w.y, '#4ca6ff');
          this.cb.clearCursorMode();
          return;
        }
        this.isDraggingCamera = true;
        this.cb.onCameraPan(w.x, w.y);
      } else if (e.button === 2) {
        if (this.cb.getCursorMode() !== 'normal') {
          this.cb.clearCursorMode();
          return;
        }
        this.cb.onMoveCommand(w.x, w.y);
        this.addPing(w.x, w.y, '#3eff8b');
      }
    });

    window.addEventListener('mousemove', (e) => {
      if (!this.isDraggingCamera) return;
      const w = this.clientToWorld(e.clientX, e.clientY);
      this.cb.onCameraPan(w.x, w.y);
    });

    window.addEventListener('mouseup', () => {
      this.isDraggingCamera = false;
    });
  }

  render(
    units: ReadonlyMap<number, RenderedUnitInfo>,
    obstacles: readonly RenderedObstacleInfo[],
    zones: readonly RenderedZoneInfo[],
    resources: ReadonlyMap<number, RenderedResourceInfo>,
    buildings: ReadonlyMap<number, RenderedBuildingInfo>,
    selectedIds: ReadonlySet<number>,
    viewBounds: { minX: number; maxX: number; minZ: number; maxZ: number } | null,
    dt: number,
  ): void {
    const ctx = this.ctx;
    const W = this.canvas.width;
    const H = this.canvas.height;
    const arenaW = this.bounds.halfW * 2;
    const arenaH = this.bounds.halfH * 2;
    const cliffMid = 0.5 * (this.bounds.basinEdgeX + this.bounds.plateauEdgeX);

    // Sector 09 Basin (darker) vs West & East High-Ground Plateaus (slightly lighter)
    ctx.fillStyle = '#0b1019';
    ctx.fillRect(0, 0, W, H);

    const plateauW = ((this.bounds.halfW - cliffMid) / arenaW) * W;
    ctx.fillStyle = '#182233';
    ctx.fillRect(0, 0, plateauW, H);
    ctx.fillRect(W - plateauW, 0, plateauW, H);

    // 4 Armored Ramps bridging plateaus & basin
    ctx.fillStyle = '#293954';
    const rampX0 = this.worldToPx(-this.bounds.plateauEdgeX, 0).px;
    const rampX1 = this.worldToPx(this.bounds.basinEdgeX, 0).px;
    const rampW = ((this.bounds.plateauEdgeX - this.bounds.basinEdgeX) / arenaW) * W;
    const northY = this.worldToPx(0, -this.bounds.rampYMax).py;
    const southY = this.worldToPx(0, this.bounds.rampYMin).py;
    const rampH = ((this.bounds.rampYMax - this.bounds.rampYMin) / arenaH) * H;
    ctx.fillRect(rampX0, northY, rampW, rampH);
    ctx.fillRect(rampX0, southY, rampW, rampH);
    ctx.fillRect(rampX1, northY, rampW, rampH);
    ctx.fillRect(rampX1, southY, rampW, rampH);

    // Active ground zones (BioBloom, Phalanx, Relay)
    for (const z of zones) {
      const { px, py } = this.worldToPx(z.x, z.y);
      const pr = (z.radius / arenaW) * W;
      ctx.fillStyle =
        z.kind === ZoneKind.BioBloom
          ? 'rgba(184, 51, 255, 0.35)'
          : z.kind === ZoneKind.PhalanxAura
            ? 'rgba(59, 166, 255, 0.30)'
            : 'rgba(71, 245, 255, 0.30)';
      ctx.beginPath();
      ctx.arc(px, py, Math.max(2, pr), 0, Math.PI * 2);
      ctx.fill();
    }

    // Resource Nodes (Alloy amber, Flux cyan, Resonance violet-gold)
    for (const r of resources.values()) {
      if (r.amountRatio <= 0.001) continue;
      const { px, py } = this.worldToPx(r.x, r.y);
      ctx.fillStyle =
        r.kind === ResourceKind.Alloy
          ? '#ffb845'
          : r.kind === ResourceKind.Flux
            ? '#32e6ff'
            : '#d85eff';
      ctx.fillRect(px - 1.5, py - 1.5, 3, 3);
    }

    // Obstacles (Central Relay Core & Flanking Pylons & Cover)
    for (const obs of obstacles) {
      const { px, py } = this.worldToPx(obs.x, obs.y);
      const pr = (obs.radius / arenaW) * W;
      ctx.fillStyle = '#2b3952';
      ctx.strokeStyle = '#53bfff';
      ctx.beginPath();
      ctx.arc(px, py, Math.max(2, pr), 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }

    // Buildings (Command HQs & Extractors)
    for (const b of buildings.values()) {
      const { px, py } = this.worldToPx(b.x, b.y);
      ctx.fillStyle = b.team === 0 ? '#3ba6ff' : '#ff465a';
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 0.8;
      if (b.kind === BuildingKind.CommandHQ) {
        ctx.fillRect(px - 4.5, py - 4.5, 9, 9);
        ctx.strokeRect(px - 4.5, py - 4.5, 9, 9);
      } else {
        ctx.fillRect(px - 2, py - 2, 4, 4);
      }
    }

    // Units
    for (const u of units.values()) {
      const { px, py } = this.worldToPx(u.x, u.y);
      const isSel = selectedIds.has(u.id);
      ctx.fillStyle = u.team === 0 ? (isSel ? '#65ffaa' : '#52b8ff') : '#ff465a';
      const sz = u.radius > 0.7 ? 3.6 : 2.5;
      ctx.fillRect(px - sz * 0.5, py - sz * 0.5, sz, sz);
    }

    // Command pings
    for (let i = this.pings.length - 1; i >= 0; i--) {
      const p = this.pings[i];
      p.life -= dt;
      if (p.life <= 0) {
        this.pings.splice(i, 1);
        continue;
      }
      const { px, py } = this.worldToPx(p.x, p.y);
      const r = (1 - p.life / 0.45) * 12 + 2;
      ctx.strokeStyle = p.color;
      ctx.globalAlpha = p.life / 0.45;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    // Camera frustum box
    if (viewBounds) {
      const tl = this.worldToPx(viewBounds.minX, viewBounds.minZ);
      const br = this.worldToPx(viewBounds.maxX, viewBounds.maxZ);
      const x0 = Math.max(1, tl.px);
      const y0 = Math.max(1, tl.py);
      const x1 = Math.min(W - 1, br.px);
      const y1 = Math.min(H - 1, br.py);
      ctx.strokeStyle = 'rgba(230, 240, 255, 0.85)';
      ctx.lineWidth = 1.25;
      ctx.strokeRect(x0, y0, Math.max(4, x1 - x0), Math.max(4, y1 - y0));
    }
  }
}
