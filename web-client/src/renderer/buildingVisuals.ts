import * as THREE from 'three';
import {
  BUILDING_STRIDE,
  BuildingKind,
  Faction,
  TRAIN_QUEUE_CAP,
  UnitKind,
  isTurretBuilding,
} from '../simBridge';
import {
  createUnitConstructionRig,
  createVanguardWeldFlashSprite,
  disposeUnitConstructionRig,
  DROP_ARMORY_PIT_ALONG_MAX,
  DROP_ARMORY_PIT_ALONG_MIN,
  DROP_ARMORY_PIT_HALF_W,
  dropArmoryAlongLat,
  dropArmoryStairHeight,
  updateUnitConstructionRig,
  type TrainBayStyle,
} from '../constructionVfx';
import {
  _forgeUp,
  BUILDING_TRAIN_BAYS,
  buildingHpBarWidth,
  buildingHpOffset,
  buildingModelKey,
  isAxiomForgeFxMesh,
  UNIT_TARGET_WIDTH,
} from './config';
import type {
  AxiomForgeRig,
  AxiomForgeRingPivot,
  BuildingTrainPreview,
  BuildingVisual,
  GestationPolypRig,
  RenderedBuildingInfo,
  RenderedUnitInfo,
  TrainBayConfig,
  VanguardGantryArmNode,
  VanguardGantryBuildingRig,
} from './types';
import type { AssetLoader } from './assetLoader';
import type { VfxTextureCache } from './vfxTextures';
import type { VfxSystem } from './vfxSystem';
import type { HpBarManager } from './hpBars';
import {
  applyAxiomCompilerHoloRings,
  createAxiomHqCrystalLayers,
  createAxiomPylonCrystalLayers,
} from './axiomCrystalFx';
import {
  computeGantryTargetLiftLocal,
  createHeroBounceLight,
  updateSingularityForgeRigs as runSingularityForgeRigs,
  updateVanguardGantryRig as runVanguardGantryRig,
} from './buildingRigs';
import {
  attachBuildingStateRig,
  BuildingRuinManager,
  disposeBuildingStateRig,
  updateBuildingStateRig,
} from '../buildingStates';

export class BuildingManager {
  readonly buildingGroup = new THREE.Group();
  readonly buildingVisuals = new Map<number, BuildingVisual>();
  readonly lastBuildings = new Map<number, RenderedBuildingInfo>();
  lastUnits: ReadonlyMap<number, RenderedUnitInfo> = new Map();
  private readonly textures: VfxTextureCache;
  private readonly assets: AssetLoader;
  private readonly vfx: VfxSystem;
  private readonly hpBars: HpBarManager;
  private readonly quadGeo = new THREE.PlaneGeometry(2, 2);
  private readonly worldToScreenFn: (wx: number, wy: number, wz: number) => { x: number; y: number; visible: boolean };
  private readonly ruins: BuildingRuinManager;

  constructor(
    scene: THREE.Scene,
    textures: VfxTextureCache,
    assets: AssetLoader,
    vfx: VfxSystem,
    hpBars: HpBarManager,
    worldToScreen: (wx: number, wy: number, wz: number) => { x: number; y: number; visible: boolean },
  ) {
    this.textures = textures;
    this.assets = assets;
    this.vfx = vfx;
    this.hpBars = hpBars;
    this.worldToScreenFn = worldToScreen;
    scene.add(this.buildingGroup);
    this.ruins = new BuildingRuinManager(scene);
  }

  private get buildingPrefabs(): Map<string, THREE.Group> { return this.assets.buildingPrefabs; }
  private get ruinPrefabs(): Map<string, THREE.Group> { return this.assets.ruinPrefabs; }
  private get modelPrefabs(): Map<number, THREE.Group> { return this.assets.modelPrefabs; }
  private get alwaysShowHp(): boolean { return this.hpBars.getAlwaysShowHp(); }
  private worldToScreen(wx: number, wy: number, wz: number) {
    return this.worldToScreenFn(wx, wy, wz);
  }
  private getVfxGlowTex(): THREE.CanvasTexture { return this.textures.getVfxGlowTex(); }
  private spawnSparkBurst(
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    speed: number,
    gravity: number,
    scale = 1.0,
  ): void {
    this.vfx.spawnSparkBurst(x, y, z, color, count, speed, gravity, scale);
  }
  private getAxiomHqCrystalAuraTex(): THREE.CanvasTexture { return this.textures.getAxiomHqCrystalAuraTex(); }
  private getAxiomPylonCrystalAuraTex(): THREE.CanvasTexture { return this.textures.getAxiomPylonCrystalAuraTex(); }
  private footprintTexForFaction(faction: number): THREE.CanvasTexture { return this.textures.footprintTexForFaction(faction); }
  private selectionTexForFaction(faction: number): THREE.CanvasTexture { return this.textures.selectionTexForFaction(faction); }
  private selectionColorForFaction(faction: number): number { return this.textures.selectionColorForFaction(faction); }

  private disposeTrainPreview(preview: BuildingTrainPreview): void {
    disposeUnitConstructionRig(preview);
  }

  private getTrainBayConfig(faction: number, kind: number): TrainBayConfig {
    const key = buildingModelKey(faction, kind);
    if (key && BUILDING_TRAIN_BAYS[key]) {
      return BUILDING_TRAIN_BAYS[key];
    }
    const style: TrainBayStyle =
      faction === Faction.Axiom ? 'hologram' : faction === Faction.Xenovir ? 'cocoon' : 'gantry';
    return { offset: [0.45, 0.12, 0.0], scaleMul: 0.88, style };
  }

  private createTrainPreview(
    unitKind: number,
    faction: number,
    bldgKind: number,
    team: number,
    bayRadius?: number,
  ): BuildingTrainPreview | null {
    const prefab = this.modelPrefabs.get(unitKind);
    if (!prefab) return null;

    const bay = this.getTrainBayConfig(faction, bldgKind);
    const targetW = (UNIT_TARGET_WIDTH[unitKind] ?? 0.9) * bay.scaleMul;
    return createUnitConstructionRig({
      unitKind,
      style: bay.style,
      prefab,
      targetW,
      team,
      buildingKey: buildingModelKey(faction, bldgKind) ?? undefined,
      embedded: bay.embedded,
      bayRadius,
      animations: this.assets.modelAnimations.get(unitKind),
    });
  }


  private parkTrainPreview(vis: {
    trainPreview?: BuildingTrainPreview;
    trainPreviewPool?: Map<number, BuildingTrainPreview>;
  }): void {
    const preview = vis.trainPreview;
    if (!preview) return;
    preview.root.visible = false;
    vis.trainPreview = undefined;
    if (!vis.trainPreviewPool) vis.trainPreviewPool = new Map();
    if (vis.trainPreviewPool.has(preview.kind)) {
      this.disposeTrainPreview(preview);
      return;
    }
    if (vis.trainPreviewPool.size >= 3) {
      const oldestKey = vis.trainPreviewPool.keys().next().value;
      if (oldestKey !== undefined) {
        const oldest = vis.trainPreviewPool.get(oldestKey);
        if (oldest) this.disposeTrainPreview(oldest);
        vis.trainPreviewPool.delete(oldestKey);
      }
    }
    vis.trainPreviewPool.set(preview.kind, preview);
  }

  private acquireTrainPreview(
    vis: {
      root: THREE.Group;
      trainPreview?: BuildingTrainPreview;
      trainPreviewPool?: Map<number, BuildingTrainPreview>;
    },
    trainKind: number,
    faction: number,
    bldgKind: number,
    team: number,
    bldgRadius: number,
  ): BuildingTrainPreview | undefined {
    const pooled = vis.trainPreviewPool?.get(trainKind);
    if (pooled) {
      vis.trainPreviewPool!.delete(trainKind);
      pooled.root.visible = true;
      return pooled;
    }
    const created = this.createTrainPreview(trainKind, faction, bldgKind, team, bldgRadius);
    if (created) {
      vis.root.add(created.root);
    }
    return created ?? undefined;
  }

  private syncBuildingTrainPreview(
    vis: {
      root: THREE.Group;
      trainPreview?: BuildingTrainPreview;
      trainPreviewPool?: Map<number, BuildingTrainPreview>;
      gantryRig?: VanguardGantryBuildingRig;
      forgeRig?: AxiomForgeRig;
      pitBlend?: number;
      pitHoldKind?: number;
      pitHoldProgress?: number;
    },
    faction: number,
    bldgKind: number,
    team: number,
    bldgX: number,
    bldgY: number,
    bldgZ: number,
    bldgRadius: number,
    active: boolean,
    trainKind: number,
    trainProgress: number,
    queueLen: number,
    elapsedSec: number,
    dt: number,
  ): void {
    const isActivelyTraining = active && trainKind >= 0;

    if (vis.gantryRig) {
      let targetLiftLocal = 0;
      if (isActivelyTraining) {
        if (!vis.trainPreview || vis.trainPreview.kind !== trainKind) {
          this.parkTrainPreview(vis);
          vis.trainPreview = this.acquireTrainPreview(vis, trainKind, faction, bldgKind, team, bldgRadius);
        }
        if (vis.trainPreview) {
          targetLiftLocal = computeGantryTargetLiftLocal(vis.trainPreview.modelHeight, bldgRadius);
        }
      }

      let exitingLiftLocal = 0;
      let bayOccupied = false;
      const occupyR = bldgRadius * 0.85;
      const occupyRSq = occupyR * occupyR;
      for (const u of this.lastUnits.values()) {
        if (u.team !== team) continue;
        if (
          u.kind !== UnitKind.Valkyrie &&
          u.kind !== UnitKind.Vulcan &&
          u.kind !== UnitKind.Argus
        ) {
          continue;
        }
        const clearR = bldgRadius + u.radius * 0.45;
        const dx = u.x - bldgX;
        const dy = u.y - bldgY;
        const dSq = dx * dx + dy * dy;
        if (dSq > clearR * clearR) continue;
        if (dSq < occupyRSq) {
          bayOccupied = true;
        }
        const targetW = UNIT_TARGET_WIDTH[u.kind] ?? 0.9;
        const bounds = this.assets.modelBounds.get(u.kind);
        let uHeight = targetW;
        if (bounds) {
          const horiz = Math.max(bounds.size.x, bounds.size.z);
          if (horiz > 0.01 && bounds.size.y > 0.01) {
            uHeight = (targetW / horiz) * bounds.size.y;
          }
        }
        exitingLiftLocal = Math.max(
          exitingLiftLocal,
          computeGantryTargetLiftLocal(uHeight, bldgRadius),
        );
      }

      const gantryState = runVanguardGantryRig(
        vis.gantryRig,
        isActivelyTraining,
        trainKind,
        targetLiftLocal,
        trainProgress,
        elapsedSec,
        dt,
        exitingLiftLocal,
        bayOccupied,
      );

      if (!isActivelyTraining) {
        this.parkTrainPreview(vis);
        return;
      }

      const preview = vis.trainPreview;
      if (!preview) return;
      preview.root.visible = gantryState.platformReady;
      if (!gantryState.platformReady) {
        return;
      }

      const bay = this.getTrainBayConfig(faction, bldgKind);
      const facingDir = team === 0 ? 1 : -1;
      const ox = bay.offset[0] * bldgRadius * facingDir;
      const oy = bay.offset[1] * bldgRadius;
      const oz = bay.offset[2] * bldgRadius * facingDir;
      preview.root.position.set(ox, oy, oz);

      updateUnitConstructionRig(preview, {
        progress: gantryState.effectiveProgress,
        queueLen,
        elapsedSec,
        dt,
        worldBaseY: bldgZ + oy,
        appearT: 1,
        bayRadius: bldgRadius,
        facingDir,
        spawnSpark: (sx, sy, sz, col, count = 3) => {
          this.spawnSparkBurst(sx, sy, sz, col, count, 2.0, 10, 0.45);
        },
        spawnSparkBurst: (sx, sy, sz, col, count, speed, gravity, scale = 1) => {
          this.spawnSparkBurst(sx, sy, sz, col, count, speed, gravity, scale);
        },
        spawnFlash: (sx, sy, sz, col, startScale, endScale, dur) => {
          this.vfx.spawnFlashSprite(sx, sy, sz, col, startScale, endScale, dur);
        },
        spawnSmoke: (sx, sy, sz, col, startScale, endScale, dur, rise) => {
          this.vfx.spawnSmokePuff(sx, sy, sz, col, startScale, endScale, dur, rise);
        },
      });
      return;
    }

    const isPit = bldgKind === BuildingKind.ChrysalisPit;
    if (isPit) {
      const targetBlend = isActivelyTraining ? 1 : 0;
      const current = vis.pitBlend ?? 0;
      const ramp = dt > 0 ? Math.min(1, dt * 2.7) : 1;
      vis.pitBlend = current + (targetBlend - current) * ramp;
      if (Math.abs(targetBlend - vis.pitBlend) < 0.004) vis.pitBlend = targetBlend;
      if (isActivelyTraining) {
        vis.pitHoldKind = trainKind;
        vis.pitHoldProgress = trainProgress;
      }
    }

    const pitFading = isPit && (vis.pitBlend ?? 0) > 0.002;
    if (!isActivelyTraining && !pitFading) {
      this.parkTrainPreview(vis);
      if (isPit) {
        vis.pitHoldKind = undefined;
        vis.pitHoldProgress = undefined;
      }
      return;
    }

    const previewKind = isActivelyTraining ? trainKind : (vis.pitHoldKind ?? trainKind);
    const previewProgress = isActivelyTraining ? trainProgress : (vis.pitHoldProgress ?? trainProgress);
    if (previewKind < 0) {
      this.parkTrainPreview(vis);
      return;
    }

    const bay = this.getTrainBayConfig(faction, bldgKind);
    if (!vis.trainPreview || vis.trainPreview.kind !== previewKind) {
      this.parkTrainPreview(vis);
      const created = this.acquireTrainPreview(vis, previewKind, faction, bldgKind, team, bldgRadius);
      if (!created) return;
      vis.trainPreview = created;
    }

    if (vis.forgeRig) {
      if (!isActivelyTraining || trainKind !== UnitKind.SanctumWarden) {
        vis.forgeRig.wardenReadyUnitKind = -1;
        vis.forgeRig.wardenConstructionStartProgress = -1;
        vis.forgeRig.wardenLastTrainProgress = 0;
      } else {
        if (
          trainKind !== vis.forgeRig.wardenReadyUnitKind ||
          trainProgress < vis.forgeRig.wardenLastTrainProgress - 0.05
        ) {
          vis.forgeRig.wardenReadyUnitKind = trainKind;
          vis.forgeRig.wardenConstructionStartProgress = -1;
        }
        vis.forgeRig.wardenLastTrainProgress = trainProgress;
        const ringsInPosition =
          vis.forgeRig.wardenBlend >= 0.99 && vis.forgeRig.wardenRaiseBlend <= 0.02;
        if (ringsInPosition && vis.forgeRig.wardenConstructionStartProgress < 0) {
          vis.forgeRig.wardenConstructionStartProgress = trainProgress;
        }
        if (vis.forgeRig.wardenConstructionStartProgress < 0) {
          if (vis.trainPreview) {
            vis.trainPreview.root.visible = false;
          }
          return;
        }
      }
    }

    const preview = vis.trainPreview;
    preview.root.visible = true;
    const facingDir = team === 0 ? 1 : -1;
    const dropPod = bay.style === 'drop_pod';
    const ox = dropPod ? 0 : bay.offset[0] * bldgRadius * facingDir;
    const oy = dropPod ? 0 : bay.offset[1] * bldgRadius;
    const oz = dropPod ? 0 : bay.offset[2] * bldgRadius * facingDir;
    preview.root.position.set(ox, oy, oz);

    const effectivePreviewProgress =
      vis.forgeRig &&
      isActivelyTraining &&
      trainKind === UnitKind.SanctumWarden &&
      vis.forgeRig.wardenConstructionStartProgress >= 0
        ? THREE.MathUtils.clamp(
            (previewProgress - vis.forgeRig.wardenConstructionStartProgress) /
              Math.max(0.05, 1.0 - vis.forgeRig.wardenConstructionStartProgress),
            0,
            1,
          )
        : previewProgress;

    updateUnitConstructionRig(preview, {
      progress: effectivePreviewProgress,
      queueLen,
      elapsedSec,
      dt,
      worldBaseY: bldgZ + oy,
      appearT: isPit ? (vis.pitBlend ?? 0) : 1,
      bayRadius: bldgRadius,
      facingDir,
      spawnSpark: (sx, sy, sz, col, count = 3) => {
        this.spawnSparkBurst(sx, sy, sz, col, count, 2.0, 10, 0.45);
      },
      spawnSparkBurst: (sx, sy, sz, col, count, speed, gravity, scale = 1) => {
        this.spawnSparkBurst(sx, sy, sz, col, count, speed, gravity, scale);
      },
      spawnFlash: (sx, sy, sz, col, startScale, endScale, dur) => {
        this.vfx.spawnFlashSprite(sx, sy, sz, col, startScale, endScale, dur);
      },
      spawnSmoke: (sx, sy, sz, col, startScale, endScale, dur, rise) => {
        this.vfx.spawnSmokePuff(sx, sy, sz, col, startScale, endScale, dur, rise);
      },
    });
    void bldgX;
    void bldgY;
  }

  private disposeBuildingVisual(vis: {
    root: THREE.Group;
    trainPreview?: BuildingTrainPreview;
    trainPreviewPool?: Map<number, BuildingTrainPreview>;
    gantryRig?: VanguardGantryBuildingRig;
    forgeRig?: AxiomForgeRig;
    damageSmoke?: THREE.Sprite;
    damageEmber?: THREE.Sprite;
    stateRig?: BuildingVisual['stateRig'];
  }): void {
    if (vis.stateRig) {
      disposeBuildingStateRig(vis.stateRig);
      vis.stateRig = undefined;
    }
    if (vis.gantryRig) {
      for (const arm of vis.gantryRig.arms) {
        (arm.flash.material as THREE.SpriteMaterial).dispose();
      }
    }
    if (vis.trainPreview) {
      this.disposeTrainPreview(vis.trainPreview);
      vis.trainPreview = undefined;
    }
    if (vis.trainPreviewPool) {
      for (const pooled of vis.trainPreviewPool.values()) {
        this.disposeTrainPreview(pooled);
      }
      vis.trainPreviewPool.clear();
    }
    if (vis.forgeRig) {
      for (const entry of vis.forgeRig.lightningMaterials) {
        entry.mat.dispose();
      }
      vis.forgeRig = undefined;
    }
    vis.damageSmoke?.material.dispose();
    vis.damageEmber?.material.dispose();
    const disposedGeo = new Set<THREE.BufferGeometry>();
    const disposedMat = new Set<THREE.Material>();
    vis.root.traverse((obj) => {
      const light = obj as THREE.PointLight;
      if (light.isPointLight) light.dispose();
      if (!obj.userData?.axiomHqOwned && !obj.userData?.axiomCompilerOwned && !obj.userData?.axiomPylonOwned) return;
      const mesh = obj as THREE.Mesh;
      const sprite = obj as THREE.Sprite;
      if (mesh.isMesh && mesh.geometry && !disposedGeo.has(mesh.geometry)) {
        mesh.geometry.dispose();
        disposedGeo.add(mesh.geometry);
      }
      if (mesh.isMesh || sprite.isSprite) {
        const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        for (const mat of mats) {
          if (!mat || disposedMat.has(mat)) continue;
          disposedMat.add(mat);
          mat.dispose();
        }
      }
    });
    this.buildingGroup.remove(vis.root);
  }


  private createBuildingVisual(team: number, faction: number, kind: number, radius: number): BuildingVisual {
    const root = new THREE.Group();
    let spin: THREE.Object3D | undefined;
    let orb: THREE.Object3D | undefined;
    let orbBaseY: number | undefined;
    let gimbalOuter: THREE.Object3D | undefined;
    let gimbalInner: THREE.Object3D | undefined;
    let gantryRig: VanguardGantryBuildingRig | undefined;
    let forgeRig: AxiomForgeRig | undefined;
    let polypRig: GestationPolypRig | undefined;

    const modelKey = buildingModelKey(faction, kind);
    const buildingPrefab = modelKey ? this.buildingPrefabs.get(modelKey) : undefined;
    if (buildingPrefab) {
      const model = buildingPrefab.clone(true);
      if (modelKey === 'axiom_forge') {
        model.updateMatrixWorld(true);
        const outerRing = model.getObjectByName('AxiomForge_RingOuter');
        const ringCenter = new THREE.Vector3(0, 1.12, 0);
        if (outerRing) {
          const ringBox = new THREE.Box3().setFromObject(outerRing);
          if (!ringBox.isEmpty() && Number.isFinite(ringBox.min.y)) {
            ringBox.getCenter(ringCenter);
          }
        }
        const specs: Array<{
          bodyName: string;
          cyanName: string;
          restNormal: THREE.Vector3;
          openTiltDeg: number;
          spinSpeed: number;
          orbitSpeed: number;
          obeliskInitVelY: number;
          raiseStackOffsetY: number;
        }> = [
          {
            bodyName: 'AxiomForge_RingOuter',
            cyanName: 'AxiomForge_RingOuterCyan',
            restNormal: new THREE.Vector3(0.74, 0.19, 0.65).normalize(),
            openTiltDeg: 26,
            spinSpeed: 0.42,
            orbitSpeed: 0.58,
            obeliskInitVelY: 0.52,
            raiseStackOffsetY: 0,
          },
          {
            bodyName: 'AxiomForge_RingMid',
            cyanName: 'AxiomForge_RingMidCyan',
            restNormal: new THREE.Vector3(0.50, 0.85, 0.14).normalize(),
            openTiltDeg: 33,
            spinSpeed: -0.58,
            orbitSpeed: -0.76,
            obeliskInitVelY: -0.6,
            raiseStackOffsetY: 0.13,
          },
          {
            bodyName: 'AxiomForge_RingInner',
            cyanName: 'AxiomForge_RingInnerCyan',
            restNormal: new THREE.Vector3(-0.50, 0.85, 0.17).normalize(),
            openTiltDeg: 40,
            spinSpeed: 0.74,
            orbitSpeed: 0.96,
            obeliskInitVelY: 0.48,
            raiseStackOffsetY: 0.26,
          },
        ];
        const rings: AxiomForgeRingPivot[] = [];
        for (const spec of specs) {
          const bodyNode = model.getObjectByName(spec.bodyName);
          const cyanNode = model.getObjectByName(spec.cyanName);
          if (!bodyNode && !cyanNode) continue;
          const pivot = new THREE.Group();
          pivot.position.copy(ringCenter);
          model.add(pivot);
          if (bodyNode) {
            pivot.add(bodyNode);
            bodyNode.position.sub(ringCenter);
          }
          if (cyanNode) {
            pivot.add(cyanNode);
            cyanNode.position.sub(ringCenter);
          }
          rings.push({
            pivot,
            restNormal: spec.restNormal,
            openTiltRad: THREE.MathUtils.degToRad(spec.openTiltDeg),
            spinSpeed: spec.spinSpeed,
            spinAngle: 0,
            orbitSpeed: spec.orbitSpeed,
            orbitAngle: 0,
            baseY: ringCenter.y,
            flatQuat: new THREE.Quaternion().setFromUnitVectors(spec.restNormal, _forgeUp),
            obeliskY: ringCenter.y,
            obeliskVelY: spec.obeliskInitVelY,
            obeliskInitVelY: spec.obeliskInitVelY,
            raiseStackOffsetY: spec.raiseStackOffsetY,
            wardenSpinAngle: 0,
          });
        }
        const lightning = model.getObjectByName('AxiomForge_Lightning') ?? undefined;
        const lightningMaterials: AxiomForgeRig['lightningMaterials'] = [];
        if (lightning) {
          lightning.traverse((obj) => {
            if (!(obj as THREE.Mesh).isMesh) return;
            const mesh = obj as THREE.Mesh;
            if (Array.isArray(mesh.material)) {
              const cloned = mesh.material.map((m) => {
                if (m instanceof THREE.MeshStandardMaterial) {
                  const cm = m.clone();
                  cm.transparent = true;
                  lightningMaterials.push({
                    mat: cm,
                    baseOpacity: cm.opacity,
                    baseEmissiveIntensity: cm.emissiveIntensity,
                  });
                  return cm;
                }
                return m;
              });
              mesh.material = cloned;
            } else if (mesh.material instanceof THREE.MeshStandardMaterial) {
              const cm = mesh.material.clone();
              cm.transparent = true;
              lightningMaterials.push({
                mat: cm,
                baseOpacity: cm.opacity,
                baseEmissiveIntensity: cm.emissiveIntensity,
              });
              mesh.material = cm;
            }
          });
        }
        forgeRig = {
          rings,
          lightning,
          lightningMaterials,
          openBlend: 0,
          lightningBlend: 0,
          exitDirLocal: new THREE.Vector3(1, 0, 0),
          holdTimer: 0,
          obeliskBlend: 0,
          obeliskSimInit: false,
          obeliskRaiseBlend: 0,
          obeliskExitHold: 0,
          obeliskHeightLocal: 1.55,
          wardenBlend: 0,
          wardenRaiseBlend: 0,
          wardenExitHold: 0,
          wardenOrbitYaw: 0,
          wardenPulsePhase: 0,
          wardenReadyUnitKind: -1,
          wardenConstructionStartProgress: -1,
          wardenLastTrainProgress: 0,
        };
      }
      model.scale.setScalar(radius);
      // Normalized GLBs face +X; west team looks toward the basin, east team is mirrored.
      model.rotation.y = team === 0 ? 0 : Math.PI;
      model.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = obj as THREE.Mesh;
          const forgeFx = modelKey === 'axiom_forge' && isAxiomForgeFxMesh(m);
          m.castShadow = !forgeFx;
          m.receiveShadow = !forgeFx;
        }
      });
      if (modelKey === 'axiom_hq') {
        model.updateMatrixWorld(true);
        const hqBox = new THREE.Box3().setFromObject(model);
        if (Number.isFinite(hqBox.min.y) && Math.abs(hqBox.min.y) > 1e-5) {
          model.position.y -= hqBox.min.y;
        }
        const crystalNode = model.getObjectByName('AxiomHQ_Crystal');
        if (crystalNode) {
          createAxiomHqCrystalLayers(crystalNode, this.getAxiomHqCrystalAuraTex());
          orb = crystalNode;
          orbBaseY = crystalNode.position.y;
        }
        gimbalOuter = model.getObjectByName('AxiomHQ_GimbalOuter') ?? undefined;
        gimbalInner = model.getObjectByName('AxiomHQ_GimbalInner') ?? undefined;
      } else if (modelKey === 'axiom_compiler') {
        model.updateMatrixWorld(true);
        const compilerBox = new THREE.Box3().setFromObject(model);
        if (Number.isFinite(compilerBox.min.y) && Math.abs(compilerBox.min.y) > 1e-5) {
          model.position.y -= compilerBox.min.y;
        }
        model.traverse((obj) => {
          if (!(obj as THREE.Mesh).isMesh) return;
          const mesh = obj as THREE.Mesh;
          const name = `${obj.name} ${obj.parent?.name ?? ''}`.toLowerCase();
          if (name.includes('crystal') || name.includes('holo') || name.includes('cyan')) {
            mesh.castShadow = false;
            mesh.receiveShadow = false;
          }
        });
        const holoRings = model.getObjectByName('AxiomCompiler_HoloRings');
        if (holoRings) {
          applyAxiomCompilerHoloRings(holoRings);
          spin = holoRings;
        }
      } else if (modelKey === 'vanguard_gantry') {
        const bridgeLift = model.getObjectByName('GantryBridge_Lift');
        if (bridgeLift) {
          const idlePayload: THREE.Object3D[] = [];
          for (const n of ['Hoist_Rig', 'Suspended_Payload', 'Holo_Calibration_Rings']) {
            const obj = model.getObjectByName(n);
            if (obj) {
              obj.visible = false;
              idlePayload.push(obj);
            }
          }
          const arms: VanguardGantryArmNode[] = [];
          for (let i = 0; i < 4; i++) {
            const shoulder = model.getObjectByName(`GantryArm_${i}_Shoulder`);
            const elbow = model.getObjectByName(`GantryArm_${i}_Elbow`);
            const tip = model.getObjectByName(`GantryArm_${i}_Tip`);
            if (shoulder && elbow && tip) {
              const flash = createVanguardWeldFlashSprite();
              flash.scale.setScalar(0.20);
              tip.add(flash);
              arms.push({
                shoulder,
                elbow,
                tip,
                side: i < 2 ? -1 : 1,
                index: i,
                flash,
              });
            }
          }
          gantryRig = {
            bridgeLift,
            bridgeBaseY: bridgeLift.position.y,
            idlePayload,
            arms,
            liftY: 0,
            workBlend: 0,
            readyUnitKind: -1,
            constructionStartProgress: -1,
            lastTrainProgress: 0,
          };
        }
      } else if (modelKey === 'axiom_pylon') {
        model.updateMatrixWorld(true);
        const pylonBox = new THREE.Box3().setFromObject(model);
        if (Number.isFinite(pylonBox.min.y) && Math.abs(pylonBox.min.y) > 1e-5) {
          model.position.y -= pylonBox.min.y;
        }
        model.traverse((obj) => {
          if (!(obj as THREE.Mesh).isMesh) return;
          const mesh = obj as THREE.Mesh;
          const name = `${obj.name} ${obj.parent?.name ?? ''}`.toLowerCase();
          if (name.includes('crystal') || name.includes('cyan') || name.includes('arc')) {
            mesh.castShadow = false;
            mesh.receiveShadow = false;
          }
        });
        const crystalNode = model.getObjectByName('AxiomPylon_Crystal');
        if (crystalNode) {
          createAxiomPylonCrystalLayers(crystalNode, this.getAxiomPylonCrystalAuraTex());
          orb = crystalNode;
          orbBaseY = crystalNode.position.y;
        }
      } else if (modelKey === 'xenovir_polyp') {
        const mawPivot = new THREE.Group();
        mawPivot.name = 'PolypMaw_Pivot';
        mawPivot.position.set(0.36, 0.28, 0.44);
        const mawNodeNames = [
          'maw_ribbed_throat',
          'maw_fangs',
          'maw_saliva_strands',
          'maw_chitin_brow',
          'maw_chin_tusks',
        ];
        const mawNodes: THREE.Object3D[] = [];
        for (const n of mawNodeNames) {
          const obj = model.getObjectByName(n);
          if (obj) mawNodes.push(obj);
        }
        if (mawNodes.length > 0) {
          model.add(mawPivot);
          for (const obj of mawNodes) {
            obj.position.set(
              obj.position.x - 0.36,
              obj.position.y - 0.28,
              obj.position.z - 0.44,
            );
            mawPivot.add(obj);
          }
          polypRig = { mawPivot, dilateBlend: 0 };
        }
      }
      model.name = 'buildingModel';
      root.add(model);
    }

    let turretYaw: THREE.Object3D | undefined;
    let turretPitch: THREE.Object3D | undefined;
    let mixer: THREE.AnimationMixer | undefined;
    let idleAction: THREE.AnimationAction | undefined;
    let attackAction: THREE.AnimationAction | undefined;
    let beacon: THREE.Object3D | undefined;
    const cyanSlits: THREE.Mesh[] = [];
    const glowMats: THREE.MeshStandardMaterial[] = [];
    if (buildingPrefab && isTurretBuilding(kind)) {
      const model = root.children[root.children.length - 1];
      turretYaw = model.getObjectByName('TurretYaw') ?? undefined;
      turretPitch = model.getObjectByName('TurretPitch') ?? undefined;
      beacon = model.getObjectByName('AntennaBeacon') ?? undefined;
      for (let s = 0; s < 5; s++) {
        const slit = model.getObjectByName(`CyanSlit_${s}`);
        if (slit && (slit as THREE.Mesh).isMesh) cyanSlits.push(slit as THREE.Mesh);
      }
      const glowNodes = [beacon, ...cyanSlits].filter(Boolean) as THREE.Object3D[];
      for (const node of glowNodes) {
        node.traverse((obj) => {
          const mesh = obj as THREE.Mesh;
          if (!mesh.isMesh) return;
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          const cloned = mats.map((mat) => {
            if (mat instanceof THREE.MeshStandardMaterial) {
              const cm = mat.clone();
              glowMats.push(cm);
              return cm;
            }
            return mat;
          });
          mesh.material = cloned.length === 1 ? cloned[0] : cloned;
        });
      }
      const clips = modelKey ? this.assets.buildingAnimations.get(modelKey) : undefined;
      if (clips && clips.length > 0) {
        mixer = new THREE.AnimationMixer(model);
        const idleClip = clips.find((c) => c.name.toLowerCase().includes('idle')) ?? clips[0];
        const attackClip = clips.find((c) => c.name.toLowerCase().includes('attack'));
        idleAction = idleClip ? mixer.clipAction(idleClip) : undefined;
        attackAction = attackClip ? mixer.clipAction(attackClip) : undefined;
        if (attackAction) {
          attackAction.setLoop(THREE.LoopOnce, 1);
          attackAction.clampWhenFinished = true;
        }
        idleAction?.play();
      }
    }

    if (!root.getObjectByName('heroBounceLight')) {
      const bounce = createHeroBounceLight(faction, kind, radius);
      if (bounce) root.add(bounce);
    }
    const footprint = new THREE.Mesh(
      this.quadGeo,
      new THREE.MeshBasicMaterial({
        map: this.footprintTexForFaction(faction),
        color: 0xffffff,
        transparent: true,
        opacity: faction === Faction.Xenovir ? 0.78 : 0.88,
        depthWrite: false,
        side: THREE.DoubleSide,
      }),
    );
    footprint.rotation.x = -Math.PI / 2;
    footprint.scale.setScalar(radius * (faction === Faction.Xenovir ? 1.28 : 1.12));
    footprint.position.y = 0.03;
    // Chrysalis Pit already has a detailed GLB crater; the mycelium disc reads as a flat pink ground splash.
    footprint.visible = kind !== BuildingKind.ChrysalisPit;
    // Decals sit on a wider radius than the stairwell, so they need a larger cut than terrain.
    if (kind === BuildingKind.DropArmory) this.assets.applyArmoryPitCutout(footprint.material, 1.25);
    root.add(footprint);

    const baseRing = new THREE.Mesh(
      this.quadGeo,
      new THREE.MeshBasicMaterial({
        color: this.selectionColorForFaction(faction),
        map: this.selectionTexForFaction(faction),
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.9,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    baseRing.rotation.x = -Math.PI / 2;
    baseRing.scale.setScalar(radius * 1.22);
    baseRing.position.y = 0.055;
    baseRing.visible = false;
    if (kind === BuildingKind.DropArmory) this.assets.applyArmoryPitCutout(baseRing.material, 1.25);
    root.add(baseRing);

    const scaffoldCol =
      faction === Faction.Axiom ? 0x46eeff : faction === Faction.Xenovir ? 0xd45aff : 0xffc14a;
    const scaffold = new THREE.Mesh(
      new THREE.CylinderGeometry(1, 1.08, 1, faction === Faction.Axiom ? 6 : 8, 1, true),
      new THREE.MeshBasicMaterial({
        color: scaffoldCol,
        transparent: true,
        opacity: 0.32,
        side: THREE.DoubleSide,
        depthWrite: false,
        wireframe: true,
      }),
    );
    scaffold.position.y = 0.7;
    scaffold.visible = false;
    root.add(scaffold);

    const damageSmoke = new THREE.Sprite(
      new THREE.SpriteMaterial({
        color: faction === Faction.Axiom ? 0x6ad8ff : faction === Faction.Xenovir ? 0x7a2cff : 0x2c2824,
        map: this.getVfxGlowTex(),
        transparent: true,
        opacity: 0,
        depthWrite: false,
      }),
    );
    damageSmoke.position.set(0.15, radius * 0.55, 0.1);
    damageSmoke.scale.setScalar(radius * 0.7);
    damageSmoke.visible = false;
    root.add(damageSmoke);

    const damageEmber = new THREE.Sprite(
      new THREE.SpriteMaterial({
        color: faction === Faction.Axiom ? 0xffd15c : faction === Faction.Xenovir ? 0x2df5c8 : 0xff9a32,
        map: this.getVfxGlowTex(),
        transparent: true,
        opacity: 0,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    damageEmber.position.set(-0.12, radius * 0.42, -0.08);
    damageEmber.scale.setScalar(radius * 0.38);
    damageEmber.visible = false;
    root.add(damageEmber);

    const modelRoot = root.getObjectByName('buildingModel') ?? null;
    const stageKey = buildingModelKey(faction, kind);
    const stateRig = attachBuildingStateRig(
      root,
      modelRoot,
      faction,
      kind,
      radius,
      stageKey ? this.assets.stagePrefabs.get(stageKey) : undefined,
    );
    // State-rig material cloning replaces turret glow clones; rebind so attack pulses still hit live mats.
    if (isTurretBuilding(kind)) {
      glowMats.length = 0;
      for (const node of [beacon, ...cyanSlits].filter(Boolean) as THREE.Object3D[]) {
        node.traverse((obj) => {
          const mesh = obj as THREE.Mesh;
          if (!mesh.isMesh) return;
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          for (const mat of mats) {
            if (mat instanceof THREE.MeshStandardMaterial) glowMats.push(mat);
          }
        });
      }
    }

    this.buildingGroup.add(root);
    return {
      root,
      spin,
      orb,
      orbBaseY,
      gimbalOuter,
      gimbalInner,
      gantryRig,
      forgeRig,
      polypRig,
      baseRing,
      footprint,
      scaffold,
      damageSmoke,
      damageEmber,
      team,
      kind,
      faction,
      pitBlend: kind === BuildingKind.ChrysalisPit ? 0 : undefined,
      stateRig,
      turretYaw,
      turretPitch,
      mixer,
      idleAction,
      attackAction,
      attackPlaying: false,
      beacon,
      cyanSlits,
      glowMats,
    };
  }

  updateSingularityForgeRigs(unitData: Float32Array, unitCount: number, dt: number): void {
    runSingularityForgeRigs(this.buildingVisuals, this.lastBuildings, unitData, unitCount, dt);
    this.updateGestationPolypRigs(unitData, unitCount, dt);
  }

  private updateGestationPolypRigs(unitData: Float32Array, unitCount: number, dt: number): void {
    const stride = 22; // matches UNIT_STRIDE
    for (const b of this.lastBuildings.values()) {
      if (b.kind !== BuildingKind.GestationPolyp) continue;
      const vis = this.buildingVisuals.get(b.id);
      const rig = vis?.polypRig;
      if (!rig) continue;

      const constructing = b.constructProgress < 0.999;
      let wantOpen = !constructing && b.queueLen > 0 && b.trainProgress > 0.84;
      if (!wantOpen && !constructing) {
        const sign = b.team === 0 ? 1 : -1;
        const r = b.radius;
        const mx = b.x + 0.45 * r * sign;
        const my = b.y + 0.67 * r * sign;
        const dirX = 0.364 * sign;
        const dirZ = 0.931 * sign;
        for (let i = 0; i < unitCount; i++) {
          const off = i * stride;
          const uTeam = Math.round(unitData[off + 1]);
          if (uTeam !== b.team) continue;
          const uKind = Math.round(unitData[off + 2]);
          if (uKind !== UnitKind.NyxLasher && uKind !== UnitKind.VesperSlinger) continue;
          const dx = unitData[off + 3] - mx;
          const dy = unitData[off + 4] - my;
          const axial = dx * dirX + dy * dirZ;
          const lateral = Math.abs(-dx * dirZ + dy * dirX);
          if (lateral < r * 0.55 && axial > -r * 0.30 && axial < r * 0.70) {
            wantOpen = true;
            break;
          }
        }
      }

      const target = wantOpen ? 1 : 0;
      const rate = wantOpen ? 3.2 : 1.8;
      if (rig.dilateBlend < target) {
        rig.dilateBlend = Math.min(target, rig.dilateBlend + dt * rate);
      } else {
        rig.dilateBlend = Math.max(target, rig.dilateBlend - dt * rate);
      }
      const d = rig.dilateBlend * rig.dilateBlend * (3 - 2 * rig.dilateBlend);
      rig.mawPivot.scale.set(1 + 0.14 * d, 1 + 0.16 * d, 1 + 0.08 * d);
    }
  }

  getPolypMawSqueeze(
    x: number,
    y: number,
    team: number,
    kind: number,
  ): { sx: number; sy: number; sz: number; liftY: number } | null {
    if (kind !== UnitKind.NyxLasher && kind !== UnitKind.VesperSlinger) return null;
    for (const b of this.lastBuildings.values()) {
      if (b.kind !== BuildingKind.GestationPolyp || b.team !== team || b.constructProgress < 0.999) continue;
      const r = b.radius;
      const maxDist = r * 1.65;
      const bdx = x - b.x;
      const bdy = y - b.y;
      if (bdx * bdx + bdy * bdy > maxDist * maxDist) continue;
      const sign = team === 0 ? 1 : -1;
      const mx = b.x + 0.45 * r * sign;
      const my = b.y + 0.67 * r * sign;
      const dirX = 0.364 * sign;
      const dirZ = 0.931 * sign;
      const dx = x - mx;
      const dy = y - my;
      const axial = dx * dirX + dy * dirZ;
      const lateral = Math.abs(-dx * dirZ + dy * dirX);
      if (lateral < r * 0.55 && axial > -r * 0.30 && axial < r * 0.70) {
        const u = THREE.MathUtils.clamp(axial / (r * 0.70), 0, 1);
        const ease = u * u * (3 - 2 * u);
        const pop = Math.sin(u * Math.PI) * 0.10 * u;
        return {
          sx: THREE.MathUtils.lerp(0.62, 1.0, ease) + pop * 0.4,
          sy: THREE.MathUtils.lerp(0.58, 1.0, ease) + pop * 0.8,
          sz: THREE.MathUtils.lerp(0.58, 1.0, ease) + pop * 0.8,
          liftY: 0.09 * r * (1 - ease),
        };
      }
    }
    return null;
  }

  /** Units emerging from a bay sit on the ramp/pad until they clear the footprint. */
  buildingExitRampLift(x: number, y: number, team: number): number {
    let lift = 0;
    let pitLift = 0;
    for (const b of this.lastBuildings.values()) {
      if (b.constructProgress < 0.999) continue;
      if (b.kind === BuildingKind.GestationPolyp) continue;
      const key = buildingModelKey(b.faction, b.kind);
      if (!key) continue;
      const bay = BUILDING_TRAIN_BAYS[key];
      if (!bay) continue;
      if (bay.style === 'drop_pod') {
        const { along, lat } = dropArmoryAlongLat(x, y, b.x, b.y, b.radius, b.team);
        if (
          along >= DROP_ARMORY_PIT_ALONG_MIN &&
          along <= DROP_ARMORY_PIT_ALONG_MAX &&
          Math.abs(lat) <= DROP_ARMORY_PIT_HALF_W
        ) {
          pitLift = Math.min(pitLift, dropArmoryStairHeight(along) * b.radius);
        }
        continue;
      }
      if (b.team !== team) continue;
      const d = Math.hypot(x - b.x, y - b.y);
      if (d >= b.radius) continue;
      const t = d / Math.max(0.001, b.radius);
      const rampT = b.kind === BuildingKind.StriderGantry
        ? THREE.MathUtils.clamp((t - 0.35) / 0.65, 0, 1)
        : t;
      lift = Math.max(lift, bay.offset[1] * b.radius * (1 - rampT));
    }
    return pitLift < 0 ? pitLift : lift;
  }

  syncBuildings(bldgData: Float32Array, bldgCount: number, elapsedSec: number, dt: number, selectedBuildingId: number | null): void {
    this.lastBuildings.clear();
    const alive = new Set<number>();

    for (let i = 0; i < bldgCount; i++) {
      const off = i * BUILDING_STRIDE;
      const id = Math.round(bldgData[off]);
      const team = Math.round(bldgData[off + 1]);
      const faction = Math.round(bldgData[off + 2]);
      const kind = Math.round(bldgData[off + 3]);
      const x = bldgData[off + 4];
      const y = bldgData[off + 5];
      const z = bldgData[off + 6];
      const radius = bldgData[off + 7];
      const hpRatio = bldgData[off + 8];
      const shieldRatio = bldgData[off + 9];
      const targetNodeId = Math.round(bldgData[off + 10]);
      const trainProgress = bldgData[off + 11];
      const queueLen = Math.round(bldgData[off + 12]);
      const activeTrainKind = Math.round(bldgData[off + 13]);
      const queue: number[] = [];
      for (let s = 0; s < TRAIN_QUEUE_CAP; s++) {
        const qk = Math.round(bldgData[off + 14 + s]);
        if (qk >= 0) queue.push(qk);
      }
      const constructProgress = bldgData[off + 20] ?? 1;
      const rallySet = (bldgData[off + 21] ?? 0) >= 0.5;
      const rallyX = bldgData[off + 22] ?? x;
      const rallyY = bldgData[off + 23] ?? y;
      const rallyNodeId = Math.round(bldgData[off + 24] ?? 0);
      const builderId = Math.round(bldgData[off + 25] ?? 0);
      const turretTargetId = Math.round(bldgData[off + 26] ?? 0);
      const attackFlashTicks = Math.round(bldgData[off + 27] ?? 0);

      alive.add(id);
      this.lastBuildings.set(id, {
        id,
        team,
        faction,
        kind,
        x,
        y,
        z,
        radius,
        hpRatio,
        shieldRatio,
        targetNodeId,
        trainProgress,
        queueLen,
        activeTrainKind,
        queue,
        constructProgress,
        rallySet,
        rallyX,
        rallyY,
        rallyNodeId,
        builderId,
        turretTargetId,
        attackFlashTicks,
      });

      let vis = this.buildingVisuals.get(id);
      if (vis && (vis.team !== team || vis.kind !== kind || vis.faction !== faction)) {
        this.disposeBuildingVisual(vis);
        this.buildingVisuals.delete(id);
        vis = undefined;
      }
      if (!vis) {
        vis = this.createBuildingVisual(team, faction, kind, radius);
        this.buildingVisuals.set(id, vis);
      }
      vis.root.position.set(x, z, y);
      vis.root.scale.set(1, 1, 1);
      vis.baseRing.visible = selectedBuildingId === id;
      const constructing = constructProgress < 0.999;
      vis.scaffold.visible = false;
      vis.damageSmoke.visible = false;
      vis.damageEmber.visible = false;
      if (vis.footprint.visible) {
        (vis.footprint.material as THREE.MeshBasicMaterial).opacity = constructing
          ? 0.55 + 0.3 * constructProgress
          : faction === Faction.Xenovir
            ? 0.72 + Math.sin(elapsedSec * 2.4 + id) * 0.08
            : 0.88;
      }
      vis.lastSnapshot = {
        id,
        team,
        faction,
        kind,
        x,
        y,
        z,
        radius,
        constructProgress,
        hpRatio,
      };
      if (vis.stateRig) {
        updateBuildingStateRig(vis.stateRig, constructProgress, hpRatio, elapsedSec, z);
      }
      this.syncBuildingTrainPreview(
        vis,
        faction,
        kind,
        team,
        x,
        y,
        z,
        radius,
        !constructing && queueLen > 0,
        activeTrainKind,
        trainProgress,
        queueLen,
        elapsedSec,
        dt,
      );
      if (vis.gimbalOuter) {
        vis.gimbalOuter.rotation.y += dt * 0.55;
      }
      if (vis.gimbalInner) {
        vis.gimbalInner.rotation.y -= dt * 0.72;
      }
      if (vis.spin) {
        if (faction === Faction.Axiom && kind === BuildingKind.ChassisCompiler) {
          vis.spin.rotateY(dt * 1.15);
        } else {
          vis.spin.rotation.y += dt * 1.4;
          if (faction === Faction.Axiom && kind === BuildingKind.CommandHQ && !vis.gimbalOuter) {
            vis.spin.rotation.x += dt * 0.9;
          }
        }
      }
      if (vis.orb) {
        if (kind === BuildingKind.BloomTendril || faction === Faction.Xenovir) {
          const p = 1.0 + Math.sin(elapsedSec * 4.5 + id) * 0.10;
          vis.orb.scale.setScalar(p);
        } else if (faction === Faction.Axiom && kind === BuildingKind.CommandHQ && vis.orbBaseY !== undefined) {
          vis.orb.position.y = vis.orbBaseY + Math.sin(elapsedSec * 2.2 + id) * 0.035;
          vis.orb.rotation.y -= dt * 0.65;
        } else {
          vis.orb.rotation.y -= dt * 2.0;
        }
      }

      const hasShield = faction === Faction.Axiom;
      const showHp =
        this.alwaysShowHp ||
        constructing ||
        hpRatio < 0.99 ||
        (hasShield && shieldRatio < 0.99) ||
        kind === BuildingKind.CommandHQ ||
        kind === BuildingKind.DropArmory ||
        kind === BuildingKind.StriderGantry ||
        kind === BuildingKind.ChassisCompiler ||
        kind === BuildingKind.SingularityForge ||
        kind === BuildingKind.GestationPolyp ||
        kind === BuildingKind.ChrysalisPit ||
        isTurretBuilding(kind) ||
        kind === BuildingKind.VanguardSupplyDepot ||
        kind === BuildingKind.AxiomSupplyCapacitor ||
        kind === BuildingKind.XenovirSupplyNode;
      this.updateTurretVisual(vis, turretTargetId, attackFlashTicks, constructing, elapsedSec, dt);
      if (showHp) {
        const hOffset = buildingHpOffset(kind, faction, radius);
        const scr = this.worldToScreen(x, z + hOffset, y);
        const barW = buildingHpBarWidth(kind);
        this.hpBars.updateBar(
          -id,
          team,
          hasShield,
          scr.visible,
          scr.x,
          scr.y - 14,
          barW,
          constructing ? constructProgress : hpRatio,
          shieldRatio,
        );
      } else {
        this.hpBars.updateBar(-id, team, hasShield, false, 0, 0, 0, 0, 0);
      }
    }

    for (const [id, vis] of this.buildingVisuals.entries()) {
      if (!alive.has(id)) {
        const snap = vis.lastSnapshot;
        if (snap) {
          const key = buildingModelKey(snap.faction, snap.kind);
          const prefab = key ? this.buildingPrefabs.get(key) : undefined;
          const ruinPrefab = key ? this.ruinPrefabs.get(key) : undefined;
          this.ruins.spawn(snap, prefab, ruinPrefab);
        }
        this.disposeBuildingVisual(vis);
        this.buildingVisuals.delete(id);
      }
    }
    this.ruins.update(dt, elapsedSec);
  }


  private updateTurretVisual(
    vis: BuildingVisual,
    targetId: number,
    attackFlashTicks: number,
    constructing: boolean,
    elapsedSec: number,
    dt: number,
  ): void {
    if (!isTurretBuilding(vis.kind)) return;
    vis.mixer?.update(dt);
    const attacking = !constructing && attackFlashTicks > 0;
    if (attacking && vis.attackAction && !vis.attackPlaying) {
      vis.idleAction?.fadeOut(0.08);
      vis.attackAction.reset().fadeIn(0.06).play();
      vis.attackPlaying = true;
    } else if (!attacking && vis.attackPlaying) {
      vis.attackAction?.fadeOut(0.1);
      vis.idleAction?.reset().fadeIn(0.12).play();
      vis.attackPlaying = false;
    }
    const target = targetId > 0 ? this.lastUnits.get(targetId) : undefined;
    if (target && vis.turretYaw) {
      vis.root.updateMatrixWorld(true);
      const worldTarget = new THREE.Vector3(target.x, target.z + 0.45, target.y);
      const local = vis.turretYaw.parent
        ? vis.turretYaw.parent.worldToLocal(worldTarget.clone())
        : worldTarget;
      vis.turretYaw.rotation.y = -Math.atan2(local.z, local.x);
      if (vis.turretPitch) {
        const dist = Math.max(0.2, Math.hypot(local.x, local.z));
        const pitch = Math.atan2(local.y - vis.turretPitch.position.y, dist);
        vis.turretPitch.rotation.z = THREE.MathUtils.clamp(pitch, -0.55, 0.7);
      }
    }
    if (vis.beacon) {
      const blink = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(elapsedSec * 7.5));
      vis.beacon.scale.setScalar(0.92 + blink * 0.16);
    }
    for (const mat of vis.glowMats) {
      const pulse = attacking ? 1.55 : 0.85 + 0.35 * Math.sin(elapsedSec * 4.2);
      mat.emissiveIntensity = pulse;
      if (mat.emissive.getHex() === 0) mat.emissive.setHex(0x3beeff);
    }
  }

  clear(): void {
    for (const bv of this.buildingVisuals.values()) {
      this.disposeBuildingVisual(bv);
      this.buildingGroup.remove(bv.root);
    }
    this.buildingVisuals.clear();
    this.lastBuildings.clear();
    this.ruins.clear();
  }
}
