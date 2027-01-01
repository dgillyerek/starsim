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
