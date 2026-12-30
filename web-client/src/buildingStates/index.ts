export type { BuildingRuin, BuildingStatePhase, BuildingStateRig, BuildingStateSnapshot } from './types';
export { attachBuildingStateRig, disposeBuildingStateRig, updateBuildingStateRig } from './rig';
export { BuildingRuinManager, createBuildingRuin } from './ruins';
export { buildFactionKit } from './kits';
export {
  BUILDING_STATE_MESH_MANIFEST,
  constructionStageForProgress,
  defaultStateMeshPath,
  stateMeshPath,
  type BuildingStateMeshEntry,
  type BuildingStateStage,
} from './manifest';
