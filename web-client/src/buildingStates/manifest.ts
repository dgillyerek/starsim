import { BUILDING_MODEL_PATHS } from '../renderer/config';

export type BuildingStateStage = 'construct_early' | 'construct_mid' | 'damaged' | 'ruin';

export interface BuildingStateMeshEntry {
  construct_early?: string;
  construct_mid?: string;
  damaged?: string;
  ruin?: string;
}

/**
 * Optional per-building overrides. Omit a stage to use the default file name
 * derived from the intact GLB. If the file is missing, the client falls back
 * to the current procedural stand-in for that stage.
 *
 * Default file names, next to the intact model:
 *   <stem>_construct_early.glb
 *   <stem>_construct_mid.glb
 *   <stem>_damaged.glb
 *   <stem>_ruin.glb
 */
export const BUILDING_STATE_MESH_MANIFEST: Record<string, BuildingStateMeshEntry> = {
  vanguard_hq: {},
  vanguard_armory: {},
  vanguard_gantry: {},
  axiom_hq: {},
  axiom_compiler: {},
  axiom_forge: {},
  axiom_pylon: {},
  xenovir_hq: {},
  xenovir_polyp: {},
  xenovir_pit: {},
  xenovir_tendril: {},
};

export function defaultStateMeshPath(buildingKey: string, stage: BuildingStateStage): string | null {
  const intact = BUILDING_MODEL_PATHS[buildingKey];
  if (!intact) return null;
  return intact.replace(/\.glb$/, `_${stage}.glb`);
}

export function stateMeshPath(buildingKey: string, stage: BuildingStateStage): string | null {
  const override = BUILDING_STATE_MESH_MANIFEST[buildingKey]?.[stage];
  if (override) return override;
  return defaultStateMeshPath(buildingKey, stage);
}

export function constructionStageForProgress(progress: number): BuildingStateStage | null {
  if (progress < 0.34) return 'construct_early';
  if (progress < 0.78) return 'construct_mid';
  return null;
}
