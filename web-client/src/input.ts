import { SoundEngine } from './audio';
import { RtsRenderer } from './renderer/RtsRenderer';
import { applyGameCursor } from './ui/cursors';
import { isPlacementValid, resolveGameCursor, sampleHoverState } from './ui/cursorContext';
import {
  BuildingKind,
  buildingTrainsUnit,
  isHarvesterKind,
  isProductionBuilding,
  producerKindForUnit,
  turretKindForFaction,
  turretTechRequirement,
  SimBridge,
  UnitKind,
} from './simBridge';

export type CursorCommandMode = 'normal' | 'attack' | 'patrol';

export type ControlGroupEntry =
  | { kind: 'units'; ids: number[] }
  | { kind: 'buildings'; ids: number[] };

export class RtsInput {
  readonly selectedIds = new Set<number>();
  readonly selectedBuildingIds = new Set<number>();
  activeSubgroupKind: number | null = null;
  placingBuildingKind: number | null = null;
  private controlGroups = new Map<number, ControlGroupEntry>();
  private lastGroupTap = { group: -1, time: 0 };
  private lastClickUnit = { id: -1, time: 0 };
  private lastClickBuilding = { id: -1, time: 0 };

  cursorMode: CursorCommandMode = 'normal';
  private dragStart: { x: number; y: number } | null = null;
  private isBoxDragging = false;
  private isPanDragging = false;
  private panLast = { x: 0, y: 0 };
  private keysDown = new Set<string>();
  private mouseClient = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };

  private commandTimestamps: number[] = [];
  edgePanEnabled = false;
  editorCaptureLeftClick = false;

  get selectedBuildingId(): number | null {
    if (this.selectedBuildingIds.size === 0) return null;
    if (this.activeSubgroupKind !== null) {
      for (const id of this.selectedBuildingIds) {
        const b = this.renderer.lastBuildings.get(id);
        if (b && b.kind === this.activeSubgroupKind) return id;
      }
    }
    return this.selectedBuildingIds.values().next().value ?? null;
  }

  set selectedBuildingId(id: number | null) {
    this.selectedBuildingIds.clear();
    if (id !== null) {
      this.selectedBuildingIds.add(id);
      const b = this.renderer.lastBuildings.get(id);
      if (b && this.selectedIds.size === 0) {
        this.activeSubgroupKind = b.kind;
      }
    } else if (this.selectedIds.size === 0) {
      this.activeSubgroupKind = null;
    }
  }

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
    applyGameCursor(this.canvas, 'select');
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

  clearBuildingSelection(): void {
    this.selectedBuildingIds.clear();
    if (this.selectedIds.size === 0) this.activeSubgroupKind = null;
  }

  selectBuilding(id: number, additive = false): void {
    const b = this.renderer.lastBuildings.get(id);
    if (!b || b.team !== 0) return;
    if (additive) {
      this.selectedIds.clear();
      if (this.selectedBuildingIds.has(id)) {
        this.selectedBuildingIds.delete(id);
      } else {
        this.selectedBuildingIds.add(id);
        if (this.activeSubgroupKind === null) this.activeSubgroupKind = b.kind;
      }
    } else {
      this.selectedIds.clear();
      this.selectedBuildingIds.clear();
      this.selectedBuildingIds.add(id);
      this.activeSubgroupKind = b.kind;
    }
    this.syncActiveSubgroup();
  }

  selectBuildingsByKind(kind: number): void {
    this.selectedIds.clear();
    this.selectedBuildingIds.clear();
    for (const b of this.renderer.lastBuildings.values()) {
      if (b.team === 0 && b.kind === kind) {
        this.selectedBuildingIds.add(b.id);
      }
    }
    this.activeSubgroupKind = this.selectedBuildingIds.size > 0 ? kind : null;
  }

  getControlGroups(): ReadonlyMap<number, ControlGroupEntry> {
    return this.controlGroups;
  }

  saveControlGroup(slot: number): boolean {
    if (slot < 1 || slot > 5) return false;
    if (this.selectedIds.size > 0) {
      this.controlGroups.set(slot, { kind: 'units', ids: Array.from(this.selectedIds) });
      return true;
    }
    if (this.selectedBuildingIds.size > 0) {
      this.controlGroups.set(slot, { kind: 'buildings', ids: Array.from(this.selectedBuildingIds) });
      return true;
    }
    return false;
  }

  clearControlGroup(slot: number): void {
    this.controlGroups.delete(slot);
  }

  recallControlGroup(slot: number, centerIfRepeat = true, forceCenter = false): boolean {
    const grp = this.controlGroups.get(slot);
    if (!grp || grp.ids.length === 0) return false;

    if (grp.kind === 'units') {
      const alive = grp.ids.filter((id) => this.renderer.lastRenderedUnits.has(id));
      if (alive.length === 0) {
        this.controlGroups.delete(slot);
        return false;
      }
      this.selectedBuildingIds.clear();
      this.selectedIds.clear();
      for (const id of alive) this.selectedIds.add(id);
      this.activeSubgroupKind = this.getOrderedUnitKinds()[0] ?? null;
    } else {
      const alive = grp.ids.filter((id) => {
        const b = this.renderer.lastBuildings.get(id);
        return Boolean(b && b.team === 0);
      });
      if (alive.length === 0) {
        this.controlGroups.delete(slot);
        return false;
      }
      this.selectedIds.clear();
      this.selectedBuildingIds.clear();
      for (const id of alive) this.selectedBuildingIds.add(id);
      this.activeSubgroupKind = this.getOrderedBuildingKinds()[0] ?? null;
    }

    const now = performance.now();
    const isRepeat = centerIfRepeat && this.lastGroupTap.group === slot && now - this.lastGroupTap.time < 340;
    if (forceCenter || isRepeat) {
      this.centerCameraOnSelection();
    }
    this.lastGroupTap = { group: slot, time: now };
    return true;
  }

  private getOrderedUnitKinds(): number[] {
    const kinds: number[] = [];
    const seen = new Set<number>();
    for (const id of this.selectedIds) {
      const u = this.renderer.lastRenderedUnits.get(id);
      if (u && !seen.has(u.kind)) {
        seen.add(u.kind);
        kinds.push(u.kind);
      }
    }
    return kinds;
  }

  private getOrderedBuildingKinds(): number[] {
    const kinds: number[] = [];
    const seen = new Set<number>();
    for (const id of this.selectedBuildingIds) {
      const b = this.renderer.lastBuildings.get(id);
      if (b && !seen.has(b.kind)) {
        seen.add(b.kind);
        kinds.push(b.kind);
      }
    }
    return kinds;
  }

  private syncActiveSubgroup(): void {
    if (this.selectedIds.size > 0) {
      const kinds = this.getOrderedUnitKinds();
      if (this.activeSubgroupKind === null || !kinds.includes(this.activeSubgroupKind)) {
        this.activeSubgroupKind = kinds[0] ?? null;
      }
    } else if (this.selectedBuildingIds.size > 0) {
      const kinds = this.getOrderedBuildingKinds();
      if (this.activeSubgroupKind === null || !kinds.includes(this.activeSubgroupKind)) {
        this.activeSubgroupKind = kinds[0] ?? null;
      }
    } else {
      this.activeSubgroupKind = null;
    }
  }

  cycleActiveSubgroup(): void {
    const kinds = this.selectedIds.size > 0 ? this.getOrderedUnitKinds() : this.getOrderedBuildingKinds();
    if (kinds.length === 0) return;
    const idx = this.activeSubgroupKind !== null ? kinds.indexOf(this.activeSubgroupKind) : -1;
    this.activeSubgroupKind = kinds[(idx + 1) % kinds.length];
  }

  setActiveSubgroupKind(kind: number): void {
    const kinds = this.selectedIds.size > 0 ? this.getOrderedUnitKinds() : this.getOrderedBuildingKinds();
    if (kinds.includes(kind)) {
      this.activeSubgroupKind = kind;
    }
  }

  isolateSubgroupKind(kind: number): void {
    if (this.selectedIds.size > 0) {
      const keep = Array.from(this.selectedIds).filter((id) => this.renderer.lastRenderedUnits.get(id)?.kind === kind);
      if (keep.length > 0) {
        this.selectedIds.clear();
        for (const id of keep) this.selectedIds.add(id);
        this.activeSubgroupKind = kind;
      }
    } else if (this.selectedBuildingIds.size > 0) {
      const keep = Array.from(this.selectedBuildingIds).filter(
        (id) => this.renderer.lastBuildings.get(id)?.kind === kind,
      );
      if (keep.length > 0) {
        this.selectedBuildingIds.clear();
        for (const id of keep) this.selectedBuildingIds.add(id);
        this.activeSubgroupKind = kind;
      }
    }
  }

  getPrimaryUnitKind(): number | null {
    if (this.selectedIds.size === 0) return null;
    const kinds = this.getOrderedUnitKinds();
    if (this.activeSubgroupKind !== null && kinds.includes(this.activeSubgroupKind)) {
      return this.activeSubgroupKind;
    }
    return kinds[0] ?? null;
  }

  getPrimaryBuilding() {
    if (this.selectedBuildingIds.size === 0) return undefined;
    if (this.activeSubgroupKind !== null) {
      for (const id of this.selectedBuildingIds) {
        const b = this.renderer.lastBuildings.get(id);
        if (b && b.kind === this.activeSubgroupKind) return b;
      }
    }
    for (const id of this.selectedBuildingIds) {
      const b = this.renderer.lastBuildings.get(id);
      if (b) return b;
    }
    return undefined;
  }

  findBestSelectedProducerFor(unitKind: number, faction: number): number | null {
    const prodAlive = this.producerAliveFor(unitKind, faction);
    const candidates = [];
    for (const id of this.selectedBuildingIds) {
      const b = this.renderer.lastBuildings.get(id);
      if (!b || b.team !== 0 || b.constructProgress < 0.999) continue;
      if (buildingTrainsUnit(b.kind, faction, unitKind, prodAlive) && b.queueLen < 6) {
        candidates.push(b);
      }
    }
    if (candidates.length === 0) return null;
    candidates.sort((a, b) => a.queueLen - b.queueLen || a.id - b.id);
    return candidates[0].id;
  }

  beginPlacement(kind: number): void {
    this.placingBuildingKind = kind;
    this.refreshCursor();
  }

  cancelPlacement(): void {
    this.placingBuildingKind = null;
    this.renderer.clearPlacementGhost();
    this.refreshCursor();
  }

  selectAllPlayerUnits(): void {
    this.selectedBuildingId = null;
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
    this.selectedBuildingId = null;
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
    let changed = false;
    for (const id of this.selectedIds) {
      if (!this.renderer.lastRenderedUnits.has(id)) {
        this.selectedIds.delete(id);
        changed = true;
      }
    }
    for (const id of this.selectedBuildingIds) {
      if (!this.renderer.lastBuildings.has(id)) {
        this.selectedBuildingIds.delete(id);
        changed = true;
      }
    }
    for (const [slot, grp] of this.controlGroups) {
      const alive = grp.ids.filter((id) =>
        grp.kind === 'units'
          ? this.renderer.lastRenderedUnits.has(id)
          : Boolean(this.renderer.lastBuildings.get(id)?.team === 0),
      );
      if (alive.length === 0) {
        this.controlGroups.delete(slot);
      } else if (alive.length !== grp.ids.length) {
        this.controlGroups.set(slot, { kind: grp.kind, ids: alive });
      }
    }
    if (changed) {
      this.syncActiveSubgroup();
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

  issueMoveToWorld(x: number, y: number, queued = false): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdMove(ids, x, y, 0, queued);
    this.renderer.spawnOrderPing('move', x, y, this.sim.getTerrainHeight(x, y));
    this.audio.playCommand('move');
    this.recordAction();
  }

  issueAttackMoveToWorld(x: number, y: number, queued = false): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdAttackMove(ids, x, y, 0, queued);
    this.renderer.spawnOrderPing('attack', x, y, this.sim.getTerrainHeight(x, y));
    this.audio.playCommand('attack');
    this.recordAction();
  }

  issuePatrolToWorld(x: number, y: number): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;
    this.sim.cmdPatrol(ids, x, y, 0);
    this.renderer.spawnOrderPing('move', x, y, this.sim.getTerrainHeight(x, y));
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
        if (this.editorCaptureLeftClick) {
          return;
        }
        if (this.placingBuildingKind !== null) {
          this.finishPlacement(e.clientX, e.clientY);
          return;
        }
        if (this.cursorMode === 'attack' || this.cursorMode === 'patrol') {
          this.executeLeftClickCommand(e.clientX, e.clientY, e.shiftKey);
          this.setCursorMode('normal');
          return;
        }
        this.dragStart = { x: e.clientX, y: e.clientY };
        this.isBoxDragging = false;
      } else if (e.button === 2) {
        if (this.placingBuildingKind !== null) {
          this.cancelPlacement();
          return;
        }
        if (this.cursorMode !== 'normal') {
          this.setCursorMode('normal');
          return;
        }
        this.executeRightClick(e.clientX, e.clientY, e.shiftKey);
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

      if (this.placingBuildingKind !== null) {
      }
      this.refreshCursor();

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
        if (this.placingBuildingKind !== null) {
          this.cancelPlacement();
        } else if (this.cursorMode !== 'normal') {
          this.setCursorMode('normal');
        } else {
          this.selectedIds.clear();
          this.selectedBuildingId = null;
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
      if (key === 'd' && !e.ctrlKey) {
        this.tryBeginTurretPlacement();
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

      if (key === 'tab') {
        e.preventDefault();
        this.cycleActiveSubgroup();
        return;
      }

      if (e.key >= '1' && e.key <= '5') {
        const g = Number(e.key);
        if (e.ctrlKey) {
          e.preventDefault();
          this.saveControlGroup(g);
        } else {
          this.recallControlGroup(g, true, false);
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
    if (this.placingBuildingKind !== null) {
      this.updatePlacementGhost(this.mouseClient.x, this.mouseClient.y);
    }
  }

  private setCursorMode(mode: CursorCommandMode): void {
    this.cursorMode = mode;
    this.refreshCursor();
  }

  refreshCursor(): void {
    if (this.editorCaptureLeftClick) return;
    const hover = sampleHoverState(this.renderer, this.mouseClient.x, this.mouseClient.y, {
      placingBuildingKind: this.placingBuildingKind,
      placementRadius: this.placingBuildingKind !== null ? this.placementRadiusFor(this.placingBuildingKind) : 1.5,
      cursorMode: this.cursorMode,
      selectedIds: this.selectedIds,
      selectedBuildingIds: this.selectedBuildingIds,
      terrainHeight: (x, y) => this.sim.getTerrainHeight(x, y),
    });
    applyGameCursor(this.canvas, resolveGameCursor(hover));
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
    if (this.selectedIds.size > 0) {
      for (const id of this.selectedIds) {
        const u = this.renderer.lastRenderedUnits.get(id);
        if (u) {
          sx += u.x;
          sy += u.y;
          c++;
        }
      }
    } else if (this.selectedBuildingIds.size > 0) {
      for (const id of this.selectedBuildingIds) {
        const b = this.renderer.lastBuildings.get(id);
        if (b) {
          sx += b.x;
          sy += b.y;
          c++;
        }
      }
    }
    if (c > 0) {
      this.renderer.centerCamera(sx / c, sy / c);
    }
  }

  private pickUnitAtWorld(world: { x: number; y: number }, teamFilter?: number): number | null {
    let bestId: number | null = null;
    let bestDist = Infinity;
    for (const u of this.renderer.lastRenderedUnits.values()) {
      if (teamFilter !== undefined && u.team !== teamFilter) continue;
      const d = Math.hypot(u.x - world.x, u.y - world.y);
      const hitRadius = Math.max(u.radius + 0.22, u.radius * 1.25);
      if (d <= hitRadius && d < bestDist) {
        bestDist = d;
        bestId = u.id;
      }
    }
    return bestId;
  }

  private pickUnitAt(clientX: number, clientY: number, teamFilter?: number): number | null {
    const world = this.renderer.screenToGround(clientX, clientY);
    return world ? this.pickUnitAtWorld(world, teamFilter) : null;
  }

  private pickResourceAtWorld(world: { x: number; y: number }): { id: number; kind: number; x: number; y: number; z: number } | null {
    let best: { id: number; kind: number; x: number; y: number; z: number } | null = null;
    let bestDist = Infinity;
    for (const r of this.renderer.lastResources.values()) {
      if (r.amountRatio <= 0.001) continue;
      const d = Math.hypot(r.x - world.x, r.y - world.y);
      const hitRadius = r.radius + 0.35;
      if (d <= hitRadius && d < bestDist) {
        bestDist = d;
        best = { id: r.id, kind: r.kind, x: r.x, y: r.y, z: r.z };
      }
    }
    return best;
  }

  private pickBuildingAtWorld(world: { x: number; y: number }, teamFilter?: number): { id: number; x: number; y: number; z: number } | null {
    let best: { id: number; x: number; y: number; z: number } | null = null;
    let bestDist = Infinity;
    for (const b of this.renderer.lastBuildings.values()) {
      if (teamFilter !== undefined && b.team !== teamFilter) continue;
      const d = Math.hypot(b.x - world.x, b.y - world.y);
      const hitRadius = b.radius + 0.35;
      if (d <= hitRadius && d < bestDist) {
        bestDist = d;
        best = { id: b.id, x: b.x, y: b.y, z: b.z };
      }
    }
    return best;
  }

  private pickBuildingAt(clientX: number, clientY: number, teamFilter?: number): { id: number; x: number; y: number; z: number } | null {
    const world = this.renderer.screenToGround(clientX, clientY);
    return world ? this.pickBuildingAtWorld(world, teamFilter) : null;
  }

  private placementRadiusFor(kind: number): number {
    if (
      kind === BuildingKind.DropArmory ||
      kind === BuildingKind.StriderGantry ||
      kind === BuildingKind.ChrysalisPit
    ) {
      return 2.10;
    }
    if (kind === BuildingKind.SingularityForge) return 1.68;
    if (kind === BuildingKind.VanguardBastion) return 1.32;
    if (kind === BuildingKind.XenovirSpine) return 1.14;
    if (kind === BuildingKind.AxiomSentinel) return 1.08;
    if (
      kind === BuildingKind.VanguardSupplyDepot ||
      kind === BuildingKind.AxiomSupplyCapacitor ||
      kind === BuildingKind.XenovirSupplyNode
    ) {
      return 1.20;
    }
    return 1.52;
  }

  private playerFaction(): number {
    for (const b of this.renderer.lastBuildings.values()) {
      if (b.team === 0 && b.kind === BuildingKind.CommandHQ) return b.faction;
    }
    return 0;
  }

  private tryBeginTurretPlacement(): void {
    const faction = this.playerFaction();
    const turret = turretKindForFaction(faction);
    const req = turretTechRequirement(turret);
    let hasHarvester = false;
    for (const id of this.selectedIds) {
      const u = this.renderer.lastRenderedUnits.get(id);
      if (u && isHarvesterKind(u.kind)) {
        hasHarvester = true;
        break;
      }
    }
    let hqSelected = false;
    for (const id of this.selectedBuildingIds) {
      const b = this.renderer.lastBuildings.get(id);
      if (b && b.team === 0 && b.kind === BuildingKind.CommandHQ) hqSelected = true;
    }
    if (!hasHarvester && !hqSelected) return;
    if (req !== null) {
      let hasTech = false;
      for (const b of this.renderer.lastBuildings.values()) {
        if (b.team === 0 && b.kind === req && b.constructProgress >= 0.999) {
          hasTech = true;
          break;
        }
      }
      if (!hasTech) return;
    }
    this.beginPlacement(turret);
  }

  private producerAliveFor(unitKind: number, faction: number): boolean {
    const want = producerKindForUnit(faction, unitKind);
    for (const b of this.renderer.lastBuildings.values()) {
      if (b.team === 0 && b.kind === want) return true;
    }
    return false;
  }

  private updatePlacementGhost(clientX: number, clientY: number): void {
    if (this.placingBuildingKind === null) return;
    const world = this.renderer.screenToGround(clientX, clientY);
    if (!world) return;
    const kind = this.placingBuildingKind;
    const radius = this.placementRadiusFor(kind);
    const valid = isPlacementValid(
      this.renderer,
      world.x,
      world.y,
      radius,
      (x, y) => this.sim.getTerrainHeight(x, y),
      0,
      kind,
    );
    this.renderer.setPlacementGhost(world.x, world.y, this.sim.getTerrainHeight(world.x, world.y), radius, valid, kind);
    this.refreshCursor();
  }

  private finishPlacement(clientX: number, clientY: number): void {
    if (this.placingBuildingKind === null) return;
    const world = this.renderer.screenToGround(clientX, clientY);
    if (!world) return;
    const kind = this.placingBuildingKind;
    const radius = this.placementRadiusFor(kind);
    if (
      !isPlacementValid(
        this.renderer,
        world.x,
        world.y,
        radius,
        (x, y) => this.sim.getTerrainHeight(x, y),
        0,
        kind,
      )
    ) {
      this.refreshCursor();
      return;
    }
    if (this.sim.cmdBuild(kind, world.x, world.y, 0, Array.from(this.selectedIds))) {
      this.audio.playCommand('move');
      this.recordAction();
      this.cancelPlacement();
    }
  }

  private finishSingleSelect(clientX: number, clientY: number, shift: boolean): void {
    const world = this.renderer.screenToGround(clientX, clientY);
    const picked = world ? this.pickUnitAtWorld(world, 0) : null;
    if (picked === null) {
      const bldg = world ? this.pickBuildingAtWorld(world, 0) : null;
      if (bldg) {
        const info = this.renderer.lastBuildings.get(bldg.id);
        const now = performance.now();
        const isDoubleClick = this.lastClickBuilding.id === bldg.id && now - this.lastClickBuilding.time < 340;
        this.lastClickBuilding = { id: bldg.id, time: now };

        if (isDoubleClick && info) {
          if (!shift) {
            this.selectedIds.clear();
            this.selectedBuildingIds.clear();
          }
          for (const b of this.renderer.lastBuildings.values()) {
            if (b.team === 0 && b.kind === info.kind) {
              const scr = this.renderer.worldToScreen(b.x, b.z + 0.5, b.y);
              if (
                scr.visible &&
                scr.x >= 0 &&
                scr.x <= window.innerWidth &&
                scr.y >= 0 &&
                scr.y <= window.innerHeight
              ) {
                this.selectedBuildingIds.add(b.id);
              }
            }
          }
          this.activeSubgroupKind = info.kind;
          return;
        }

        if (shift) {
          this.selectedIds.clear();
          if (this.selectedBuildingIds.has(bldg.id)) {
            this.selectedBuildingIds.delete(bldg.id);
          } else {
            this.selectedBuildingIds.add(bldg.id);
          }
          this.syncActiveSubgroup();
        } else {
          this.selectedIds.clear();
          this.selectedBuildingIds.clear();
          this.selectedBuildingIds.add(bldg.id);
          this.activeSubgroupKind = info?.kind ?? null;
        }
        return;
      }
      if (!shift) {
        this.selectedIds.clear();
        this.selectedBuildingIds.clear();
        this.activeSubgroupKind = null;
      }
      return;
    }
    this.selectedBuildingIds.clear();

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
        this.activeSubgroupKind = unitInfo.kind;
      }
      return;
    }

    if (shift) {
      if (this.selectedIds.has(picked)) this.selectedIds.delete(picked);
      else this.selectedIds.add(picked);
      this.syncActiveSubgroup();
    } else {
      this.selectedIds.clear();
      this.selectedIds.add(picked);
      this.activeSubgroupKind = this.renderer.lastRenderedUnits.get(picked)?.kind ?? null;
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
      this.selectedBuildingIds.clear();
    }
    for (const id of hits) {
      this.selectedIds.add(id);
    }
    if (hits.length === 0 && !shift) {
      const cx = (x0 + x1) * 0.5;
      const cy = (y0 + y1) * 0.5;
      const bldg = this.pickBuildingAt(cx, cy, 0);
      if (bldg) this.selectedBuildingId = bldg.id;
    }
    this.syncActiveSubgroup();
  }

  private executeRightClick(clientX: number, clientY: number, queued: boolean): void {
    const ids = Array.from(this.selectedIds);
    const world = this.renderer.screenToGround(clientX, clientY);
    if (!world) return;

    if (ids.length === 0 && this.selectedBuildingIds.size > 0) {
      const readyProducers = Array.from(this.selectedBuildingIds)
        .map((id) => this.renderer.lastBuildings.get(id))
        .filter((b): b is NonNullable<typeof b> => Boolean(b && b.team === 0 && b.constructProgress >= 0.999 && isProductionBuilding(b.kind)));
      if (readyProducers.length > 0) {
        const resNode = this.pickResourceAtWorld(world);
        if (resNode) {
          let anyOk = false;
          for (const b of readyProducers) {
            if (this.sim.cmdSetRally(b.id, resNode.x, resNode.y, resNode.id, 0)) anyOk = true;
          }
          if (anyOk) {
            this.renderer.spawnOrderPing('rally', resNode.x, resNode.y, resNode.z);
            this.audio.playCommand('move');
            this.recordAction();
          }
          return;
        }
        let anyOk = false;
        for (const b of readyProducers) {
          if (this.sim.cmdSetRally(b.id, world.x, world.y, 0, 0)) anyOk = true;
        }
        if (anyOk) {
          this.renderer.spawnOrderPing('rally', world.x, world.y, this.sim.getTerrainHeight(world.x, world.y));
          this.audio.playCommand('move');
          this.recordAction();
        }
        return;
      }
    }

    if (ids.length === 0) return;

    const friendlyBldg = this.pickBuildingAtWorld(world, 0);
    if (friendlyBldg !== null) {
      const info = this.renderer.lastBuildings.get(friendlyBldg.id);
      if (info && info.constructProgress < 0.999) {
        const harvIds = ids.filter((id) => {
          const u = this.renderer.lastRenderedUnits.get(id);
          return u && isHarvesterKind(u.kind);
        });
        if (harvIds.length > 0 && this.sim.cmdResumeBuild(harvIds, friendlyBldg.id, 0, queued)) {
          this.renderer.spawnOrderPing('move', friendlyBldg.x, friendlyBldg.y, friendlyBldg.z);
          this.audio.playCommand('move');
          this.recordAction();
          return;
        }
      }
    }

    const enemyId = this.pickUnitAtWorld(world, 1);
    if (enemyId !== null) {
      this.sim.cmdAttackTarget(ids, enemyId, 0, queued);
      const target = this.renderer.lastRenderedUnits.get(enemyId);
      if (target) this.renderer.spawnOrderPing('attack', target.x, target.y, target.z);
      this.audio.playCommand('attack');
      this.recordAction();
      return;
    }

    const enemyBldg = this.pickBuildingAtWorld(world, 1);
    if (enemyBldg !== null) {
      this.sim.cmdAttackBuilding(ids, enemyBldg.id, 0, queued);
      this.renderer.spawnOrderPing('attack', enemyBldg.x, enemyBldg.y, enemyBldg.z);
      this.audio.playCommand('attack');
      this.recordAction();
      return;
    }

    const resNode = this.pickResourceAtWorld(world);
    if (resNode !== null) {
      const harvIds: number[] = [];
      const armyIds: number[] = [];
      for (const id of ids) {
        const u = this.renderer.lastRenderedUnits.get(id);
        if (u && isHarvesterKind(u.kind)) harvIds.push(id);
        else armyIds.push(id);
      }
      if (harvIds.length > 0) {
        this.sim.cmdGather(harvIds, resNode.id, 0, queued);
      }
      if (armyIds.length > 0) {
        this.sim.cmdMove(armyIds, resNode.x, resNode.y, 0, queued);
      }
      this.renderer.spawnOrderPing('move', resNode.x, resNode.y, resNode.z);
      this.audio.playCommand('move');
      this.recordAction();
      return;
    }

    this.issueMoveToWorld(world.x, world.y, queued);
  }

  private executeLeftClickCommand(clientX: number, clientY: number, queued: boolean): void {
    const ids = Array.from(this.selectedIds);
    if (ids.length === 0) return;

    if (this.cursorMode === 'attack') {
      const enemyId = this.pickUnitAt(clientX, clientY, 1);
      if (enemyId !== null) {
        this.sim.cmdAttackTarget(ids, enemyId, 0, queued);
        const target = this.renderer.lastRenderedUnits.get(enemyId);
        if (target) this.renderer.spawnOrderPing('attack', target.x, target.y, target.z);
        this.audio.playCommand('attack');
        this.recordAction();
      } else {
        const world = this.renderer.screenToGround(clientX, clientY);
        if (!world) return;
        this.issueAttackMoveToWorld(world.x, world.y, queued);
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
  [UnitKind.Vulcan]: 'Anchor Barrage',
  [UnitKind.Argus]: 'Faraday Overdrive',
  [UnitKind.VectorDrone]: 'Overclock Sync',
  [UnitKind.Tessera]: 'Form Shift',
  [UnitKind.NaniteWeaver]: 'EMP Pulse',
  [UnitKind.PrismObelisk]: 'Refraction Beam',
  [UnitKind.SanctumWarden]: 'Harmonic Sanctuary',
  [UnitKind.NyxLasher]: 'Shadow Pounce',
  [UnitKind.VesperSlinger]: 'Spore Surge',
  [UnitKind.MawLeviathan]: 'Bio-Nova',
  [UnitKind.VeilCantor]: 'Choir Resonance',
  [UnitKind.UmbraBombard]: 'Cauterize Volley',
};

export function getAbilityLabel(kind: number): string | null {
  return ABILITY_LABELS[kind] ?? null;
}
