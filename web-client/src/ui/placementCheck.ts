const INV_SQRT2 = 0.707;
const BASIN_EDGE = 20;
const PLATEAU_EDGE = 32;
const BRIDGE_HALF_W = 4.2;
const OUTER_WALL_X = 56.5;
const OUTER_WALL_Y = 36.5;

function octDist(x: number, y: number): number {
  const ax = Math.abs(x);
  const ay = Math.abs(y);
  return Math.max(ax, ay, (ax + ay) * INV_SQRT2);
}

function inDiagonalBridge(x: number, y: number): boolean {
  const u = (Math.abs(x) + Math.abs(y)) * INV_SQRT2;
  const v = Math.abs(Math.abs(x) - Math.abs(y)) * INV_SQRT2;
  return u >= BASIN_EDGE && u <= PLATEAU_EDGE && v <= BRIDGE_HALF_W;
}

/** Mirrors sim-core `is_cliff_blocked` so the can't-build cursor matches placement. */
export function isCliffBlocked(x: number, y: number): boolean {
  const ax = Math.abs(x);
  const ay = Math.abs(y);
  if (ax > OUTER_WALL_X || ay > OUTER_WALL_Y) return true;
  const od = octDist(x, y);
  if (od > BASIN_EDGE && !inDiagonalBridge(x, y)) {
    if (od < PLATEAU_EDGE || ax < BASIN_EDGE) return true;
  }
  return false;
}

// Axiom Mesh-Link build field radii (mirrors sim-core types.rs)
export const AXIOM_HQ_BUILD_RADIUS = 20;
export const AXIOM_CAPACITOR_BUILD_RADIUS = 13;
export const AXIOM_PYLON_BUILD_RADIUS = 10;
export const AXIOM_UNIT_RELAY_BUILD_RADIUS = 12;

// Xenovir permanent BioBloom aura radii (mirrors sim-core types.rs)
export const XENOVIR_HQ_BLOOM_RADIUS = 20;
export const XENOVIR_SUPPLY_BLOOM_RADIUS = 12;
export const XENOVIR_TENDRIL_BLOOM_RADIUS = 8;

/** Mirrors sim-core `UnitKind::stats().aggro_range + 3` for vision checks. */
export function unitSightRadius(kind: number): number {
  switch (kind) {
    case 0: return 11.8; // Ranger (8.8 + 3)
    case 1: return 11.0; // Aegis (8.0 + 3)
    case 2: return 15.0; // Valkyrie (12 + 3)
    case 13: return 17.5; // Vulcan (14.5 + 3)
    case 14: return 12.5; // Argus (9.5 + 3)
    case 3: return 12.0; // VectorDrone (9.0 + 3)
    case 4: return 13.0; // Tessera (10 + 3)
    case 5: return 13.0; // NaniteWeaver (10 + 3)
    case 15: return 14.8; // PrismObelisk (11.8 + 3)
    case 16: return 13.0; // SanctumWarden (10 + 3)
    case 6: return 14.0; // RazorMite (11 + 3)
    case 7: return 13.0; // NyxLasher (10 + 3)
    case 8: return 13.0; // VesperSlinger (10 + 3)
    case 9: return 13.0; // MawLeviathan (10 + 3)
    case 17: return 12.5; // VeilCantor (9.5 + 3)
    case 18: return 17.0; // UmbraBombard (14 + 3)
    case 10:
    case 11:
    case 12:
      return 7.0; // Harvesters (4 + 3)
    default:
      return 12.0;
  }
}
