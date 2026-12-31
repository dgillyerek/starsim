import type {
  RenderedBuildingInfo,
  RenderedObstacleInfo,
  RenderedResourceInfo,
  RenderedUnitInfo,
  RenderedZoneInfo,
} from './renderer/types';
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
  private bgCanvas: HTMLCanvasElement | null = null;
  private bgDirty = true;
  private isDraggingCamera = false;
  private pings: MinimapPing[] = [];
  private bounds: ArenaBounds = {
    halfW: 60,
    halfH: 42,
    basinEdgeX: 20,
    plateauEdgeX: 32,
    rampYMin: 14,
    rampYMax: 24,
  };

  constructor(private canvas: HTMLCanvasElement, private cb: MinimapCallbacks) {
    this.ctx = canvas.getContext('2d')!;
    this.bindEvents();
  }

  setBounds(bounds: ArenaBounds): void {
    this.bounds = bounds;
    this.bgDirty = true;
  }

  private ensureBg(W: number, H: number): HTMLCanvasElement {
    if (!this.bgCanvas || this.bgCanvas.width !== W || this.bgCanvas.height !== H) {
      this.bgCanvas = document.createElement('canvas');
      this.bgCanvas.width = W;
      this.bgCanvas.height = H;
      this.bgDirty = true;
    }
    if (!this.bgDirty) return this.bgCanvas;
    this.bgDirty = false;
    const ctx = this.bgCanvas.getContext('2d')!;
    const halfW = this.bounds.halfW;
    const halfH = this.bounds.halfH;
    const arenaW = halfW * 2;
    const toPx = (wx: number) => ((wx + halfW) / arenaW) * W;
    const toPy = (wy: number) => ((wy + halfH) / (halfH * 2)) * H;

    ctx.fillStyle = '#090d16';
    ctx.fillRect(0, 0, W, H);

    ctx.fillStyle = '#1b2638';
    const bTop = toPy(-36.5);
    const bBot = toPy(36.5);
    const cTop = toPy(-13.3);
    const cBot = toPy(13.3);
    const wN = toPy(-32);
    const wS = toPy(32);
    for (const side of [-1, 1]) {
      const outX = toPx(side * 56.5);
      const inX = toPx(side * 20);
      const midX = toPx(side * 32);
      ctx.beginPath();
      ctx.moveTo(outX, bTop);
      ctx.lineTo(inX, bTop);
      ctx.lineTo(inX, wN);
      ctx.lineTo(midX, cTop);
      ctx.lineTo(midX, cBot);
      ctx.lineTo(inX, wS);
      ctx.lineTo(inX, bBot);
      ctx.lineTo(outX, bBot);
      ctx.closePath();
      ctx.fill();
    }

    ctx.fillStyle = '#121d2e';
    ctx.strokeStyle = '#2dc4f0';
    ctx.lineWidth = 1.0;
    const rOct = 20.0;
    ctx.beginPath();
    for (let k = 0; k < 8; k++) {
      const a = Math.PI / 8 + (k * Math.PI) / 4;
      const rad = rOct / Math.cos(Math.PI / 8);
      const px = toPx(Math.cos(a) * rad);
      const py = toPy(Math.sin(a) * rad);
      if (k === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    ctx.strokeStyle = '#476288';
    ctx.lineWidth = Math.max(4, (8.4 / arenaW) * W);
    for (const sx of [-1, 1]) {
      for (const sy of [-1, 1]) {
        ctx.beginPath();
        ctx.moveTo(toPx(sx * 14.1), toPy(sy * 14.1));
        ctx.lineTo(toPx(sx * 22.8), toPy(sy * 22.8));
        ctx.stroke();
      }
    }
    return this.bgCanvas;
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
    selectedBuildingId: number | null = null,
  ): void {
    const ctx = this.ctx;
    const W = this.canvas.width;
    const H = this.canvas.height;
    const arenaW = this.bounds.halfW * 2;
    ctx.drawImage(this.ensureBg(W, H), 0, 0);

    // Active ground zones (BioBloom, Phalanx, Relay)
    for (const z of zones) {
      const { px, py } = this.worldToPx(z.x, z.y);
      const pr = (z.radius / arenaW) * W;
      ctx.fillStyle =
        z.kind === ZoneKind.BioBloom
          ? 'rgba(184, 51, 255, 0.35)'
          : z.kind === ZoneKind.PhalanxAura
            ? 'rgba(59, 166, 255, 0.30)'
            : z.kind === ZoneKind.FaradayAura
              ? 'rgba(212, 137, 58, 0.32)'
              : z.kind === ZoneKind.SanctuaryAura
                ? 'rgba(98, 244, 255, 0.34)'
                : 'rgba(71, 245, 255, 0.30)';
      ctx.beginPath();
      ctx.arc(px, py, Math.max(2, pr), 0, Math.PI * 2);
      ctx.fill();
    }

    // Resource Nodes (Ferrite Alloy amber, Plasma Flux cyan, Resonance Crystal violet-gold)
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
      ctx.strokeStyle = selectedBuildingId === b.id ? '#3eff8b' : '#ffffff';
      ctx.lineWidth = 0.8;
      if (b.kind === BuildingKind.CommandHQ) {
        ctx.fillRect(px - 4.5, py - 4.5, 9, 9);
        ctx.strokeRect(px - 4.5, py - 4.5, 9, 9);
      } else if (
        b.kind === BuildingKind.DropArmory ||
        b.kind === BuildingKind.StriderGantry ||
        b.kind === BuildingKind.ChassisCompiler ||
        b.kind === BuildingKind.SingularityForge ||
        b.kind === BuildingKind.GestationPolyp ||
        b.kind === BuildingKind.ChrysalisPit ||
        b.kind === BuildingKind.AxiomSentinel ||
        b.kind === BuildingKind.VanguardBastion ||
        b.kind === BuildingKind.XenovirSpine ||
        b.kind === BuildingKind.VanguardSupplyDepot ||
        b.kind === BuildingKind.AxiomSupplyCapacitor ||
        b.kind === BuildingKind.XenovirSupplyNode
      ) {
        ctx.fillRect(px - 3.4, py - 3.4, 6.8, 6.8);
        ctx.strokeRect(px - 3.4, py - 3.4, 6.8, 6.8);
      } else {
        ctx.fillRect(px - 2, py - 2, 4, 4);
      }
    }

    // Units
    for (const u of units.values()) {
      const { px, py } = this.worldToPx(u.x, u.y);
      const isSel = selectedIds.has(u.id);
      ctx.fillStyle = u.team === 0 ? (isSel ? '#65ffaa' : '#52b8ff') : '#ff465a';
      const sz = 1.4 + u.radius * 3.2;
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
