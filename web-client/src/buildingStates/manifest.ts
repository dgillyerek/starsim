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
  vanguard_armory: {
    construct_early: '/assets/models/vanguard_t12_drop_armory_construct_early.glb',
    construct_mid: '/assets/models/vanguard_t12_drop_armory_construct_mid.glb',
    damaged: '/assets/models/vanguard_t12_drop_armory_damaged.glb',
    ruin: '/assets/models/vanguard_t12_drop_armory_ruin.glb',
  },
  vanguard_gantry: {},
  vanguard_bastion: {},
  vanguard_depot: {},
  axiom_hq: {},
  axiom_compiler: {
    construct_early: '/assets/models/axiom_t12_chassis_compiler_construct_early.glb',
    construct_mid: '/assets/models/axiom_t12_chassis_compiler_construct_mid.glb',
    damaged: '/assets/models/axiom_t12_chassis_compiler_damaged.glb',
    ruin: '/assets/models/axiom_t12_chassis_compiler_ruin.glb',
  },
  axiom_forge: {},
  axiom_pylon: {},
  axiom_sentinel: {},
  axiom_capacitor: {},
  xenovir_hq: {},
  xenovir_polyp: {
    construct_early: '/assets/models/xenovir_t12_gestation_polyp_construct_early.glb',
    construct_mid: '/assets/models/xenovir_t12_gestation_polyp_construct_mid.glb',
    damaged: '/assets/models/xenovir_t12_gestation_polyp_damaged.glb',
    ruin: '/assets/models/xenovir_t12_gestation_polyp_ruin.glb',
  },
  xenovir_pit: {},
  xenovir_tendril: {},
  xenovir_spine: {},
  xenovir_node: {},
};

export function defaultStateMeshPath(buildingKey: string, stage: BuildingStateStage): string | null {
  const intact = BUILDING_MODEL_PATHS[buildingKey];
  if (!intact) return null;
  return intact.replace(/\.glb$/, `_${stage}.glb`);
}

export function stateMeshPath(buildingKey: string, stage: BuildingStateStage): string | null {
  const entry = BUILDING_STATE_MESH_MANIFEST[buildingKey];
  if (!entry) return null;
  const override = entry[stage];
  if (override) return override;
  // An empty entry means this building stays on the procedural fallback.
  if (Object.keys(entry).length === 0) return null;
  return defaultStateMeshPath(buildingKey, stage);
}

export function constructionStageForProgress(progress: number): BuildingStateStage | null {
  if (progress < 0.34) return 'construct_early';
  if (progress < 0.78) return 'construct_mid';
  return null;
}
