import {
  BuildingKind,
  Faction,
  UnitKind,
  ZoneKind,
  isHarvesterKind,
  isProductionBuilding,
} from '../simBridge';
import type { RtsRenderer } from '../renderer/RtsRenderer';
import type { GameCursorKind } from './cursors';
import {
  AXIOM_CAPACITOR_BUILD_RADIUS,
  AXIOM_HQ_BUILD_RADIUS,
  AXIOM_PYLON_BUILD_RADIUS,
  AXIOM_UNIT_RELAY_BUILD_RADIUS,
  XENOVIR_HQ_BLOOM_RADIUS,
  XENOVIR_SUPPLY_BLOOM_RADIUS,
  XENOVIR_TENDRIL_BLOOM_RADIUS,
  isCliffBlocked,
  unitSightRadius,
} from './placementCheck';

export interface CursorHoverState {
  placingBuildingKind: number | null;
  placementValid: boolean;
  cursorMode: 'normal' | 'attack' | 'patrol';
  selectedUnitCount: number;
  selectedHarvesterCount: number;
  selectedProductionCount: number;
  hoverEnemy: boolean;
  hoverOwn: boolean;
  hoverResource: boolean;
}

export function resolveGameCursor(state: CursorHoverState): GameCursorKind {
  if (state.placingBuildingKind !== null) {
    return state.placementValid ? 'select' : 'forbid';
  }
  if (state.cursorMode === 'attack') return 'attack';
  if (state.cursorMode === 'patrol') return 'patrol';
  if (state.hoverEnemy && state.selectedUnitCount > 0) {
    return 'attack';
  }
  if (state.hoverResource && state.selectedHarvesterCount > 0) return 'harvest';
  if (state.selectedUnitCount > 0 && !state.hoverOwn) return 'move';
  if (state.selectedProductionCount > 0 && !state.hoverOwn && !state.hoverEnemy) return 'move';
  return 'select';
}

export function sampleHoverState(
  renderer: RtsRenderer,
  clientX: number,
  clientY: number,
  opts: {
    placingBuildingKind: number | null;
    placementRadius: number;
    cursorMode: 'normal' | 'attack' | 'patrol';
    selectedIds: ReadonlySet<number>;
    selectedBuildingIds: ReadonlySet<number>;
    terrainHeight: (x: number, y: number) => number;
  },
): CursorHoverState {
  const world = renderer.screenToGround(clientX, clientY);
  let hoverEnemy = false;
  let hoverOwn = false;
  let hoverResource = false;
  let placementValid = true;

  if (world) {
    hoverEnemy = Boolean(pickUnit(renderer, world, 1) || pickBuilding(renderer, world, 1));
    hoverOwn = Boolean(pickUnit(renderer, world, 0) || pickBuilding(renderer, world, 0));
    hoverResource = Boolean(pickResource(renderer, world));
    if (opts.placingBuildingKind !== null) {
      placementValid = isPlacementValid(
        renderer,
        world.x,
        world.y,
        opts.placementRadius,
        opts.terrainHeight,
        0,
        opts.placingBuildingKind,
      );
    }
  } else if (opts.placingBuildingKind !== null) {
    placementValid = false;
  }

  let selectedHarvesterCount = 0;
  for (const id of opts.selectedIds) {
    const u = renderer.lastRenderedUnits.get(id);
    if (u && isHarvesterKind(u.kind)) selectedHarvesterCount++;
  }

  let selectedProductionCount = 0;
  for (const id of opts.selectedBuildingIds) {
    const b = renderer.lastBuildings.get(id);
    if (b && b.team === 0 && isProductionBuilding(b.kind) && b.constructProgress >= 0.999) {
      selectedProductionCount++;
    }
  }

  return {
    placingBuildingKind: opts.placingBuildingKind,
    placementValid,
    cursorMode: opts.cursorMode,
    selectedUnitCount: opts.selectedIds.size,
    selectedHarvesterCount,
    selectedProductionCount,
    hoverEnemy,
    hoverOwn,
    hoverResource,
  };
}

export function isPlacementValid(
  renderer: RtsRenderer,
  x: number,
  y: number,
  radius: number,
  terrainHeight: (x: number, y: number) => number,
  team = 0,
  buildingKind: number | null = null,
): boolean {
  if (isCliffBlocked(x, y)) return false;
  if (terrainHeight(x, y) < -1.4) return false;

  for (const b of renderer.lastBuildings.values()) {
    const minD = radius + b.radius + 0.45;
    if (Math.hypot(b.x - x, b.y - y) < minD) return false;
  }
  for (const r of renderer.lastResources.values()) {
    if (r.amountRatio <= 0.001) continue;
    const minD = radius + r.radius + 0.28;
    if (Math.hypot(r.x - x, r.y - y) < minD) return false;
  }
  for (const o of renderer.lastObstacles) {
    const minD = radius + o.radius + 0.4;
    if (Math.hypot(o.x - x, o.y - y) < minD) return false;
  }
  for (const u of renderer.lastRenderedUnits.values()) {
    const minD = radius + u.radius;
    if (Math.hypot(u.x - x, u.y - y) <= minD && (u.team !== team || u.onHold)) return false;
  }
  if (buildingKind !== null) {
    return isFactionPlacementAllowed(renderer, buildingKind, x, y, team);
  }
  return true;
}

function isFactionPlacementAllowed(
  renderer: RtsRenderer,
  buildingKind: number,
  x: number,
  y: number,
  team: number,
): boolean {
  // Vanguard: Orbital Drop-In anywhere in active vision
  if (
    buildingKind === BuildingKind.DropArmory ||
    buildingKind === BuildingKind.StriderGantry ||
    buildingKind === BuildingKind.VanguardSupplyDepot ||
    buildingKind === BuildingKind.VanguardBastion
  ) {
    for (const u of renderer.lastRenderedUnits.values()) {
      if (u.team !== team) continue;
      if (Math.hypot(u.x - x, u.y - y) <= unitSightRadius(u.kind)) return true;
    }
    for (const b of renderer.lastBuildings.values()) {
      if (b.team !== team) continue;
      if (Math.hypot(b.x - x, b.y - y) <= b.radius + 9) return true;
    }
    return false;
  }

  // Axiom: Non-capacitor structures require friendly Mesh-Link build field
  if (
    buildingKind === BuildingKind.ChassisCompiler ||
    buildingKind === BuildingKind.SingularityForge ||
    buildingKind === BuildingKind.AxiomSentinel
  ) {
    for (const b of renderer.lastBuildings.values()) {
      if (b.team !== team || b.constructProgress < 0.999) continue;
      let fieldR = 0;
      if (b.kind === BuildingKind.CommandHQ && b.faction === Faction.Axiom) {
        fieldR = AXIOM_HQ_BUILD_RADIUS;
      } else if (b.kind === BuildingKind.AxiomSupplyCapacitor) {
        fieldR = AXIOM_CAPACITOR_BUILD_RADIUS;
      } else if (b.kind === BuildingKind.SiphonPylon) {
        fieldR = AXIOM_PYLON_BUILD_RADIUS;
      }
      if (fieldR > 0 && Math.hypot(b.x - x, b.y - y) <= fieldR) return true;
    }
    for (const u of renderer.lastRenderedUnits.values()) {
      if (u.team !== team) continue;
      const isRelay =
        (u.kind === UnitKind.Tessera && u.formMode === 1) ||
        u.kind === UnitKind.SanctumWarden;
      if (isRelay && Math.hypot(u.x - x, u.y - y) <= AXIOM_UNIT_RELAY_BUILD_RADIUS) {
        return true;
      }
    }
    return false;
  }

  // Xenovir: All structures must be placed on active friendly BioBloom
  if (
    buildingKind === BuildingKind.GestationPolyp ||
    buildingKind === BuildingKind.ChrysalisPit ||
    buildingKind === BuildingKind.XenovirSupplyNode ||
    buildingKind === BuildingKind.XenovirSpine
  ) {
    for (const b of renderer.lastBuildings.values()) {
      if (b.team !== team || b.constructProgress < 0.999) continue;
      let bloomR = 0;
      if (b.kind === BuildingKind.CommandHQ && b.faction === Faction.Xenovir) {
        bloomR = XENOVIR_HQ_BLOOM_RADIUS;
      } else if (b.kind === BuildingKind.XenovirSupplyNode) {
        bloomR = XENOVIR_SUPPLY_BLOOM_RADIUS;
      } else if (b.kind === BuildingKind.BloomTendril) {
        bloomR = XENOVIR_TENDRIL_BLOOM_RADIUS;
      }
      if (bloomR > 0 && Math.hypot(b.x - x, b.y - y) <= bloomR) return true;
    }
    for (const z of renderer.lastZones) {
      if (z.kind === ZoneKind.BioBloom && z.team === team && Math.hypot(z.x - x, z.y - y) <= z.radius) {
        return true;
      }
    }
    return false;
  }

  return true;
}

function pickUnit(renderer: RtsRenderer, world: { x: number; y: number }, team: number): boolean {
  for (const u of renderer.lastRenderedUnits.values()) {
    if (u.team !== team) continue;
    const hitRadius = Math.max(u.radius + 0.22, u.radius * 1.25);
    if (Math.hypot(u.x - world.x, u.y - world.y) <= hitRadius) return true;
  }
  return false;
}

function pickBuilding(renderer: RtsRenderer, world: { x: number; y: number }, team: number): boolean {
  for (const b of renderer.lastBuildings.values()) {
    if (b.team !== team) continue;
    if (Math.hypot(b.x - world.x, b.y - world.y) <= b.radius + 0.35) return true;
  }
  return false;
}

function pickResource(renderer: RtsRenderer, world: { x: number; y: number }): boolean {
  for (const r of renderer.lastResources.values()) {
    if (r.amountRatio <= 0.001) continue;
    if (Math.hypot(r.x - world.x, r.y - world.y) <= r.radius + 0.35) return true;
  }
  return false;
}
