import { SoundEngine } from './audio';
import { RtsRenderer } from './renderer';
import { BuildingKind, isHarvesterKind, ResourceKind, SimBridge, UnitKind } from './simBridge';

export type CursorCommandMode = 'normal' | 'attack' | 'patrol';

export class RtsInput {
  readonly selectedIds = new Set<number>();
  private controlGroups = new Map<number, number[]>();
  private lastGroupTap = { group: -1, time: 0 };
  private lastClickUnit = { id: -1, time: 0 };

  cursorMode: CursorCommandMode = 'normal';
  private dragStart: { x: number; y: number } | null = null;
  private isBoxDragging = false;
  private isPanDragging = false;
  private panLast = { x: 0, y: 0 };
  private keysDown = new Set<string>();
  private mouseClient = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };

  private commandTimestamps: number[] = [];
  edgePanEnabled = false;

  constructor(
    private canvas: HTMLCanvasElement,
    private selectionBoxEl: HTMLDivElement,
    private sim: SimBridge,
    private renderer: RtsRenderer,
    private audio: SoundEngine,
    private onRestart: () => void,
    private onTogglePause: () => void,
    private onToggleHp: () => void,
  ) {
    this.bindEvents();
  }

  getApm(): number {
    const now = performance.now();
    while (this.commandTimestamps.length > 0 && now - this.commandTimestamps[0] > 15000) {
      this.commandTimestamps.shift();
    }
    return Math.round(this.commandTimestamps.length * 4);
  }

  private recordAction(): void {
    this.commandTimestamps.push(performance.now());
  }

  selectAllPlayerUnits(): void {
    this.selectedIds.clear();
    for (const u of this.renderer.lastRenderedUnits.values()) {
      if (u.team === 0 && !isHarvesterKind(u.kind)) {
        this.selectedIds.add(u.id);
      }
    }
    if (this.selectedIds.size === 0) {
      for (const u of this.renderer.lastRenderedUnits.values()) {
        if (u.team === 0) {
          this.selectedIds.add(u.id);
        }
      }
    }
  }

  selectHarvesters(centerCam = false): void {
    this.selectedIds.clear();
    let sx = 0;
    let sy = 0;
    let count = 0;
    for (const u of this.renderer.lastRenderedUnits.values()) {
      if (u.team === 0 && isHarvesterKind(u.kind)) {
        this.selectedIds.add(u.id);
        sx += u.x;
        sy += u.y;
        count++;
      }
    }
    if (centerCam && count > 0) {
      this.renderer.centerCamera(sx / count, sy / count);
    }
  }

  centerCameraOnHq(): void {
    for (const b of this.renderer.lastBuildings.values()) {
      if (b.team === 0 && b.kind === BuildingKind.CommandHQ) {
        this.renderer.centerCamera(b.x, b.y);
        return;
      }
    }
    this.renderer.centerCamera(-46, 0);
  }

  pruneDeadSelections(): void {
    for (const id of Array.from(this.selectedIds)) {
      if (!this.renderer.lastRenderedUnits.has(id)) {
        this.selectedIds.delete(id);
      }
    }
  }

  triggerSelectedAbility(): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    const world = this.renderer.screenToGround(this.mouseClient.x, this.mouseClient.y);
    const tx = world ? world.x : 0;
    const ty = world ? world.y : 0;
    this.sim.cmdAbility(ids, tx, ty, 0);
    this.audio.playCommand('ability');
    this.recordAction();
  }

  enterCommandMode(mode: CursorCommandMode): void {
    if (mode !== 'normal' && this.selectedIds.size === 0) return;
    this.setCursorMode(mode);
  }

  issueStop(): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdStop(ids, 0);
    this.audio.playCommand('move');
    this.recordAction();
  }

  issueHold(): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdHold(ids, 0);
    this.audio.playCommand('move');
    this.recordAction();
  }

  issueMoveToWorld(x: number, y: number): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdMove(ids, x, y, 0);
    this.renderer.spawnGroundPing(x, y, 0x3eff8b, this.sim.getTerrainHeight(x, y));
    this.audio.playCommand('move');
    this.recordAction();
  }

  issueAttackMoveToWorld(x: number, y: number): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdAttackMove(ids, x, y, 0);
    this.renderer.spawnGroundPing(x, y, 0xff4655, this.sim.getTerrainHeight(x, y));
    this.audio.playCommand('attack');
    this.recordAction();
  }

  issuePatrolToWorld(x: number, y: number): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdPatrol(ids, x, y, 0);
    this.renderer.spawnGroundPing(x, y, 0x4ca6ff, this.sim.getTerrainHeight(x, y));
    this.audio.playCommand('move');
    this.recordAction();
  }

  private bindEvents(): void {
    this.canvas.addEventListener('contextmenu', (e) => e.preventDefault());

    this.canvas.addEventListener('mousedown', (e) => {
      this.audio.unlock();
      this.mouseClient = { x: e.clientX, y: e.clientY };

      if (e.button === 1) {
        this.isPanDragging = true;
        this.panLast = { x: e.clientX, y: e.clientY };
        return;
      }

      if (e.button === 0) {
        if (this.cursorMode === 'attack' || this.cursorMode === 'patrol') {
          this.executeLeftClickCommand(e.clientX, e.clientY);
          this.setCursorMode('normal');
          return;
        }
        this.dragStart = { x: e.clientX, y: e.clientY };
        this.isBoxDragging = false;
      } else if (e.button === 2) {
        if (this.cursorMode !== 'normal') {
          this.setCursorMode('normal');
          return;
        }
        this.executeRightClick(e.clientX, e.clientY);
      }
    });

    window.addEventListener('mousemove', (e) => {
      this.mouseClient = { x: e.clientX, y: e.clientY };

      if (this.isPanDragging) {
        const dx = (e.clientX - this.panLast.x) * -0.065;
        const dy = (e.clientY - this.panLast.y) * -0.065;
        this.panLast = { x: e.clientX, y: e.clientY };
        this.renderer.panCamera(dx, dy);
        return;
      }

      if (this.dragStart) {
        const dist = Math.hypot(e.clientX - this.dragStart.x, e.clientY - this.dragStart.y);
        if (dist > 6) {
          this.isBoxDragging = true;
          const left = Math.min(this.dragStart.x, e.clientX);
          const top = Math.min(this.dragStart.y, e.clientY);
          const w = Math.abs(e.clientX - this.dragStart.x);
          const h = Math.abs(e.clientY - this.dragStart.y);
          this.selectionBoxEl.style.display = 'block';
          this.selectionBoxEl.style.left = `${left}px`;
          this.selectionBoxEl.style.top = `${top}px`;
          this.selectionBoxEl.style.width = `${w}px`;
          this.selectionBoxEl.style.height = `${h}px`;
        }
      }
    });

    window.addEventListener('mouseup', (e) => {
      if (e.button === 1) {
        this.isPanDragging = false;
        return;
      }
      if (e.button === 0 && this.dragStart) {
        if (this.isBoxDragging) {
          this.finishBoxSelect(this.dragStart.x, this.dragStart.y, e.clientX, e.clientY, e.shiftKey);
        } else {
          this.finishSingleSelect(e.clientX, e.clientY, e.shiftKey);
        }
        this.dragStart = null;
        this.isBoxDragging = false;
        this.selectionBoxEl.style.display = 'none';
      }
    });

    this.canvas.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault();
        this.renderer.zoomCamera(e.deltaY * 0.032);
      },
      { passive: false },
    );

    window.addEventListener('keydown', (e) => {
      this.keysDown.add(e.code);
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) {
        return;
      }

      const key = e.key.toLowerCase();

      if (e.code === 'Space') {
        e.preventDefault();
        this.onRestart();
        return;
      }
      if (key === 'escape') {
        if (this.cursorMode !== 'normal') {
          this.setCursorMode('normal');
        } else {
          this.selectedIds.clear();
        }
        return;
      }
      if (key === 'a' && !e.ctrlKey) {
        if (this.selectedIds.size > 0) this.setCursorMode('attack');
        return;
      }
      if (key === 'p' && !e.ctrlKey) {
        if (this.selectedIds.size > 0) this.setCursorMode('patrol');
        return;
      }
      if (key === 's' && !e.ctrlKey) {
        this.issueStop();
        return;
      }
      if (key === 'h' && !e.ctrlKey) {
        this.issueHold();
        return;
      }
      if ((key === 'e' || key === 't' || key === 'b') && !e.ctrlKey) {
        this.triggerSelectedAbility();
        return;
      }
      if (key === 'q') {
        this.selectAllPlayerUnits();
        return;
      }
      if (key === 'w' && !e.ctrlKey) {
        this.selectHarvesters(true);
        return;
      }
      if (e.code === 'Home' || e.code === 'Backspace') {
        e.preventDefault();
        this.centerCameraOnHq();
        return;
      }
      if (key === 'z') {
        this.toggleShowcaseOnSelection();
        return;
      }
      if (e.code === 'Pause' || (key === 'k' && !e.ctrlKey)) {
        this.onTogglePause();
        return;
      }
      if (e.key === 'Alt') {
        e.preventDefault();
        this.onToggleHp();
        return;
      }

      if (e.key >= '1' && e.key <= '5') {
        const g = Number(e.key);
        if (e.ctrlKey) {
          e.preventDefault();
          this.controlGroups.set(g, Array.from(this.selectedIds));
        } else {
          const grp = this.controlGroups.get(g);
          if (grp && grp.length > 0) {
            this.selectedIds.clear();
            for (const id of grp) {
              if (this.renderer.lastRenderedUnits.has(id)) {
                this.selectedIds.add(id);
              }
            }
            const now = performance.now();
            if (this.lastGroupTap.group === g && now - this.lastGroupTap.time < 320) {
              this.centerCameraOnSelection();
            }
            this.lastGroupTap = { group: g, time: now };
          }
        }
      }
    });

    window.addEventListener('keyup', (e) => {
      this.keysDown.delete(e.code);
    });
  }

  updateCameraPan(dt: number): void {
    const panSpeed = 46 * dt;
    let dx = 0;
    let dz = 0;
    if (this.keysDown.has('ArrowLeft')) dx -= panSpeed;
    if (this.keysDown.has('ArrowRight')) dx += panSpeed;
    if (this.keysDown.has('ArrowUp')) dz -= panSpeed;
    if (this.keysDown.has('ArrowDown')) dz += panSpeed;

    if (this.edgePanEnabled) {
      const m = 18;
      if (this.mouseClient.x < m) dx -= panSpeed;
      if (this.mouseClient.x > window.innerWidth - m) dx += panSpeed;
      if (this.mouseClient.y < m) dz -= panSpeed;
      if (this.mouseClient.y > window.innerHeight - m) dz += panSpeed;
    }

    if (dx !== 0 || dz !== 0) {
      this.renderer.panCamera(dx, dz);
    }
  }

  private setCursorMode(mode: CursorCommandMode): void {
    this.cursorMode = mode;
    this.canvas.style.cursor = mode === 'attack' ? 'crosshair' : mode === 'patrol' ? 'cell' : 'default';
  }

  toggleShowcaseOnSelection(): void {
    let sx = 0;
    let sy = 0;
    let c = 0;
    for (const id of this.selectedIds) {
      const u = this.renderer.lastRenderedUnits.get(id);
      if (u) {
        sx += u.x;
        sy += u.y;
        c++;
      }
    }
    this.renderer.toggleShowcaseAngle(c > 0 ? { x: sx / c, y: sy / c } : undefined);
  }

  private centerCameraOnSelection(): void {
    let sx = 0;
    let sy = 0;
    let c = 0;
    for (const id of this.selectedIds) {
      const u = this.renderer.lastRenderedUnits.get(id);
      if (u) {
        sx += u.x;
        sy += u.y;
        c++;
      }
    }
    if (c > 0) {
      this.renderer.centerCamera(sx / c, sy / c);
    }
  }

  private pickUnitAt(clientX: number, clientY: number, teamFilter?: number): number | null {
    const world = this.renderer.screenToGround(clientX, clientY);
    if (!world) return null;
    let bestId: number | null = null;
    let bestDist = Infinity;
    for (const u of this.renderer.lastRenderedUnits.values()) {
      if (teamFilter !== undefined && u.team !== teamFilter) continue;
      const d = Math.hypot(u.x - world.x, u.y - world.y);
      const hitRadius = Math.max(0.8, u.radius + 0.4);
      if (d <= hitRadius && d < bestDist) {
        bestDist = d;
        bestId = u.id;
      }
    }
    return bestId;
  }

  private pickResourceAt(clientX: number, clientY: number): { id: number; kind: number; x: number; y: number; z: number } | null {
    const world = this.renderer.screenToGround(clientX, clientY);
    if (!world) return null;
    let best: { id: number; kind: number; x: number; y: number; z: number } | null = null;
    let bestDist = Infinity;
    for (const r of this.renderer.lastResources.values()) {
      if (r.amountRatio <= 0.001) continue;
      const d = Math.hypot(r.x - world.x, r.y - world.y);
      const hitRadius = r.radius + 1.1;
      if (d <= hitRadius && d < bestDist) {
        bestDist = d;
        best = { id: r.id, kind: r.kind, x: r.x, y: r.y, z: r.z };
      }
    }
    return best;
  }

  private pickBuildingAt(clientX: number, clientY: number, teamFilter?: number): { id: number; x: number; y: number; z: number } | null {
    const world = this.renderer.screenToGround(clientX, clientY);
    if (!world) return null;
    let best: { id: number; x: number; y: number; z: number } | null = null;
    let bestDist = Infinity;
    for (const b of this.renderer.lastBuildings.values()) {
      if (teamFilter !== undefined && b.team !== teamFilter) continue;
      const d = Math.hypot(b.x - world.x, b.y - world.y);
      const hitRadius = b.radius + 0.8;
      if (d <= hitRadius && d < bestDist) {
        bestDist = d;
        best = { id: b.id, x: b.x, y: b.y, z: b.z };
      }
    }
    return best;
  }

  private finishSingleSelect(clientX: number, clientY: number, shift: boolean): void {
    const picked = this.pickUnitAt(clientX, clientY, 0);
    if (picked === null) {
      if (!shift) this.selectedIds.clear();
      return;
    }

    const now = performance.now();
    const isDoubleClick = this.lastClickUnit.id === picked && now - this.lastClickUnit.time < 340;
    this.lastClickUnit = { id: picked, time: now };

    if (isDoubleClick) {
      const unitInfo = this.renderer.lastRenderedUnits.get(picked);
      if (unitInfo) {
        if (!shift) this.selectedIds.clear();
        for (const u of this.renderer.lastRenderedUnits.values()) {
          if (u.team === 0 && u.kind === unitInfo.kind) {
            const scr = this.renderer.worldToScreen(u.x, u.z + 0.5, u.y);
            if (
              scr.visible &&
              scr.x >= 0 &&
              scr.x <= window.innerWidth &&
              scr.y >= 0 &&
              scr.y <= window.innerHeight
            ) {
              this.selectedIds.add(u.id);
            }
          }
        }
      }
      return;
    }

    if (shift) {
      if (this.selectedIds.has(picked)) this.selectedIds.delete(picked);
      else this.selectedIds.add(picked);
    } else {
      this.selectedIds.clear();
      this.selectedIds.add(picked);
    }
  }

  private finishBoxSelect(x0: number, y0: number, x1: number, y1: number, shift: boolean): void {
    const minX = Math.min(x0, x1);
    const maxX = Math.max(x0, x1);
    const minY = Math.min(y0, y1);
    const maxY = Math.max(y0, y1);

    const rect = this.canvas.getBoundingClientRect();
    const hits: number[] = [];

    for (const u of this.renderer.lastRenderedUnits.values()) {
      if (u.team !== 0) continue;
      const scr = this.renderer.worldToScreen(u.x, u.z + 0.45, u.y);
      const sx = scr.x + rect.left;
      const sy = scr.y + rect.top;
      if (scr.visible && sx >= minX && sx <= maxX && sy >= minY && sy <= maxY) {
        hits.push(u.id);
      }
    }

    if (!shift) {
      this.selectedIds.clear();
    }
    for (const id of hits) {
      this.selectedIds.add(id);
    }
  }

  private executeRightClick(clientX: number, clientY: number): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;

    const enemyId = this.pickUnitAt(clientX, clientY, 1);
    if (enemyId !== null) {
      this.sim.cmdAttackTarget(ids, enemyId, 0);
      const target = this.renderer.lastRenderedUnits.get(enemyId);
      if (target) this.renderer.spawnGroundPing(target.x, target.y, 0xff4655, target.z);
      this.audio.playCommand('attack');
      this.recordAction();
      return;
    }

    const enemyBldg = this.pickBuildingAt(clientX, clientY, 1);
    if (enemyBldg !== null) {
      this.sim.cmdAttackBuilding(ids, enemyBldg.id, 0);
      this.renderer.spawnGroundPing(enemyBldg.x, enemyBldg.y, 0xff4655, enemyBldg.z);
      this.audio.playCommand('attack');
      this.recordAction();
      return;
    }

    const resNode = this.pickResourceAt(clientX, clientY);
    if (resNode !== null) {
      const harvIds: number[] = [];
      const armyIds: number[] = [];
      for (const id of ids) {
        const u = this.renderer.lastRenderedUnits.get(id);
        if (u && isHarvesterKind(u.kind)) harvIds.push(id);
        else armyIds.push(id);
      }
      if (harvIds.length > 0) {
        this.sim.cmdGather(harvIds, resNode.id, 0);
      }
      if (armyIds.length > 0) {
        this.sim.cmdMove(armyIds, resNode.x, resNode.y, 0);
      }
      const pingCol =
        resNode.kind === ResourceKind.Alloy
          ? 0xffb845
          : resNode.kind === ResourceKind.Flux
            ? 0x32e6ff
            : 0xd85eff;
      this.renderer.spawnGroundPing(resNode.x, resNode.y, pingCol, resNode.z);
      this.audio.playCommand('move');
      this.recordAction();
      return;
    }

    const world = this.renderer.screenToGround(clientX, clientY);
    if (!world) return;
    this.issueMoveToWorld(world.x, world.y);
  }

  private executeLeftClickCommand(clientX: number, clientY: number): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;

    if (this.cursorMode === 'attack') {
      const enemyId = this.pickUnitAt(clientX, clientY, 1);
      if (enemyId !== null) {
        this.sim.cmdAttackTarget(ids, enemyId, 0);
        const target = this.renderer.lastRenderedUnits.get(enemyId);
        if (target) this.renderer.spawnGroundPing(target.x, target.y, 0xff4655, target.z);
        this.audio.playCommand('attack');
        this.recordAction();
      } else {
        const world = this.renderer.screenToGround(clientX, clientY);
        if (!world) return;
        this.issueAttackMoveToWorld(world.x, world.y);
      }
    } else if (this.cursorMode === 'patrol') {
      const world = this.renderer.screenToGround(clientX, clientY);
      if (!world) return;
      this.issuePatrolToWorld(world.x, world.y);
    }
  }
}

const ABILITY_LABELS: Record<number, string> = {
  [UnitKind.Ranger]: 'Thruster Dash',
  [UnitKind.Aegis]: 'Lock Phalanx',
  [UnitKind.Valkyrie]: 'Overcharge Rail',
  [UnitKind.VectorDrone]: 'Overclock Sync',
  [UnitKind.Tessera]: 'Form Shift',
  [UnitKind.NaniteWeaver]: 'EMP Pulse',
  [UnitKind.NyxLasher]: 'Shadow Pounce',
  [UnitKind.VesperSlinger]: 'Spore Surge',
  [UnitKind.MawLeviathan]: 'Bio-Nova',
};

export function describeSelection(
  selectedIds: ReadonlySet<number>,
  units: ReadonlyMap<
    number,
    { kind: number; hpRatio: number; shieldRatio: number; buffActive: boolean; abilityCdRatio: number; formMode: number; meshLinks: number }
  >,
): {
  total: number;
  counts: Record<number, number>;
  abilityLabel: string | null;
  avgHp: number;
  abilityReady: boolean;
  buffActive: boolean;
} {
  const counts: Record<number, number> = {};
  let hpSum = 0;
  let matched = 0;
  let buffActive = false;
  let bestKind: number | null = null;
  let bestCount = 0;
  let readyCount = 0;

  for (const id of selectedIds) {
    const u = units.get(id);
    if (!u) continue;
    matched++;
    hpSum += u.hpRatio;
    counts[u.kind] = (counts[u.kind] ?? 0) + 1;
    if (u.buffActive || (!isHarvesterKind(u.kind) && u.formMode === 1)) buffActive = true;
    if (u.abilityCdRatio <= 0.02 && ABILITY_LABELS[u.kind]) readyCount++;
    if (ABILITY_LABELS[u.kind] && counts[u.kind] > bestCount) {
      bestCount = counts[u.kind];
      bestKind = u.kind;
    }
  }

  return {
    total: selectedIds.size,
    counts,
    abilityLabel: bestKind !== null ? ABILITY_LABELS[bestKind] : null,
    avgHp: matched > 0 ? hpSum / matched : 0,
    abilityReady: readyCount > 0,
    buffActive,
  };
}
