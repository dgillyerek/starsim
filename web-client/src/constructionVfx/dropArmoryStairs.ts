/** Shared Drop Armory stairwell metrics, in GLB units (building scale = radius). */
export const DROP_ARMORY_DOOR_Z = -0.1;
export const DROP_ARMORY_SPAWN_FRAC = 1.61;
export const DROP_ARMORY_EXIT_START_FRAC = 0.24;
export const DROP_ARMORY_PIT_FLOOR = -0.4;
/** Climb begins only after the unit's whole body is past the lintel. */
export const DROP_ARMORY_DOOR_X = 0.92;
export const DROP_ARMORY_STAIR_END = 1.61;
export const DROP_ARMORY_PIT_ALONG_MIN = 0.12;
export const DROP_ARMORY_PIT_ALONG_MAX = 1.66;
export const DROP_ARMORY_PIT_HALF_W = 0.325;
export const DROP_ARMORY_MAX_PITS = 8;

/** Height of the stair tread under a unit, in GLB units. Negative is below terrain. */
export function dropArmoryStairHeight(alongFrac: number): number {
  if (alongFrac <= DROP_ARMORY_DOOR_X) return DROP_ARMORY_PIT_FLOOR;
  if (alongFrac >= DROP_ARMORY_STAIR_END) return 0;
  const t = (alongFrac - DROP_ARMORY_DOOR_X) / (DROP_ARMORY_STAIR_END - DROP_ARMORY_DOOR_X);
  return DROP_ARMORY_PIT_FLOOR * (1 - t);
}

export function dropArmoryAlongLat(
  unitX: number,
  unitY: number,
  bldgX: number,
  bldgY: number,
  radius: number,
  team: number,
): { along: number; lat: number } {
  const facing = team === 0 ? 1 : -1;
  const along = ((unitX - bldgX) * facing) / Math.max(0.001, radius);
  const lat = ((unitY - bldgY) * facing) / Math.max(0.001, radius) - DROP_ARMORY_DOOR_Z;
  return { along, lat };
}
