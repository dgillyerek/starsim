import * as THREE from 'three';
import {
  BUILDING_STRIDE,
  BuildingKind,
  Faction,
  TRAIN_QUEUE_CAP,
  UNIT_STRIDE,
  UnitKind,
} from '../simBridge';
import {
  createUnitConstructionRig,
  createVanguardWeldFlashSprite,
  disposeUnitConstructionRig,
  updateUnitConstructionRig,
} from '../unitConstructionVfx';
import {
  _forgeCurNormal,
  _forgeOpenNormal,
  _forgeQActive,
  _forgeQAlign,
  _forgeQIdentity,
  _forgeQOpen,
  _forgeQOrbit,
  _forgeQSpin,
  _forgeTargetDir,
  _forgeUp,
  BUILDING_TRAIN_BAYS,
  buildingHpBarWidth,
  buildingHpOffset,
  buildingModelKey,
  isAxiomForgeFxMesh,
  UNIT_TARGET_WIDTH,
} from './config';
import type { TrainBayStyle } from '../unitConstructionVfx';
import type {
  AxiomForgeRig,
  AxiomForgeRingPivot,
  BuildingTrainPreview,
  BuildingVisual,
  RenderedBuildingInfo,
  TrainBayConfig,
  VanguardGantryArmNode,
  VanguardGantryBuildingRig,
} from './types';
import type { AssetLoader } from './assetLoader';
import type { VfxTextureCache } from './vfxTextures';
import type { VfxSystem } from './vfxSystem';
import {
  applyAxiomCompilerHoloRings,
  createAxiomHqCrystalLayers,
  createAxiomPylonCrystalLayers,
} from './axiomCrystalFx';

export class BuildingManager {
  readonly buildingGroup = new THREE.Group();
  readonly buildingVisuals = new Map<number, BuildingVisual>();
  readonly lastBuildings = new Map<number, RenderedBuildingInfo>();
  private readonly textures: VfxTextureCache;
  private readonly assets: AssetLoader;
  private readonly vfx: VfxSystem;
  private readonly quadGeo = new THREE.PlaneGeometry(2, 2);
  private readonly getHpBar: (id: number, team: number, hasShield: boolean) => import('./types').HpBarDom;
  private readonly getAlwaysShowHp: () => boolean;
  private readonly worldToScreenFn: (wx: number, wy: number, wz: number) => { x: number; y: number; visible: boolean };

  constructor(
    scene: THREE.Scene,
    textures: VfxTextureCache,
    assets: AssetLoader,
    vfx: VfxSystem,
    hooks: {
      getHpBar: (id: number, team: number, hasShield: boolean) => import('./types').HpBarDom;
      getAlwaysShowHp: () => boolean;
      worldToScreen: (wx: number, wy: number, wz: number) => { x: number; y: number; visible: boolean };
    },
  ) {
    this.textures = textures;
    this.assets = assets;
    this.vfx = vfx;
    this.getHpBar = hooks.getHpBar;
    this.getAlwaysShowHp = hooks.getAlwaysShowHp;
    this.worldToScreenFn = hooks.worldToScreen;
    scene.add(this.buildingGroup);
  }

  private get buildingPrefabs(): Map<string, THREE.Group> { return this.assets.buildingPrefabs; }
  private get modelPrefabs(): Map<number, THREE.Group> { return this.assets.modelPrefabs; }
  private get alwaysShowHp(): boolean { return this.getAlwaysShowHp(); }
  private getOrCreateHpBar(id: number, team: number, hasShield: boolean): import('./types').HpBarDom {
    return this.getHpBar(id, team, hasShield);
  }
  private worldToScreen(wx: number, wy: number, wz: number): { x: number; y: number; visible: boolean } {
    return this.worldToScreenFn(wx, wy, wz);
  }
  private getVfxGlowTex(): THREE.CanvasTexture { return this.textures.getVfxGlowTex(); }
  private getAxiomHqCrystalAuraTex(): THREE.CanvasTexture { return this.textures.getAxiomHqCrystalAuraTex(); }
  private getAxiomPylonCrystalAuraTex(): THREE.CanvasTexture { return this.textures.getAxiomPylonCrystalAuraTex(); }
  private footprintTexForFaction(faction: number): THREE.CanvasTexture { return this.textures.footprintTexForFaction(faction); }
  private selectionTexForFaction(faction: number): THREE.CanvasTexture { return this.textures.selectionTexForFaction(faction); }
  private selectionColorForFaction(faction: number): number { return this.textures.selectionColorForFaction(faction); }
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

  private isHeroBuildingKind(kind: number): boolean {
    return (
      kind === BuildingKind.CommandHQ ||
      kind === BuildingKind.DropArmory ||
      kind === BuildingKind.StriderGantry ||
      kind === BuildingKind.ChassisCompiler ||
      kind === BuildingKind.SingularityForge ||
      kind === BuildingKind.GestationPolyp ||
      kind === BuildingKind.ChrysalisPit
    );
  }

  private createHeroBounceLight(faction: number, kind: number, radius: number): THREE.PointLight | null {
    if (!this.isHeroBuildingKind(kind)) return null;

    let color = 0x38e8ff;
    if (faction === Faction.Vanguard) {
      color = 0xffaa44;
    } else if (faction === Faction.Xenovir) {
      color = kind === BuildingKind.CommandHQ ? 0x66d8ff : 0xe855ff;
    }

    const isHq = kind === BuildingKind.CommandHQ;
    const isT3 =
      kind === BuildingKind.StriderGantry ||
      kind === BuildingKind.SingularityForge ||
      kind === BuildingKind.ChrysalisPit;
    const isAxiomHq = faction === Faction.Axiom && kind === BuildingKind.CommandHQ;
    const isPit = kind === BuildingKind.ChrysalisPit;
    const height = radius * (isAxiomHq ? 0.93 : isHq ? 0.92 : isPit ? 0.22 : isT3 ? 0.78 : 0.64);
    // Viewer crystal bounce is 0.78 / 1.05 / decay 2.3 at GLB scale 1; HQ radius scales those units.
    const intensity = isAxiomHq ? 0.78 * radius * radius : isHq ? 3.6 : isPit ? 1.55 : isT3 ? 2.9 : 2.5;
    if (isAxiomHq) color = 0x24dcff;
    if (isPit) color = 0xc45cff;
    const distance = isAxiomHq
      ? Math.max(2.4, 1.05 * radius)
      : isPit
        ? Math.max(1.8, radius * 0.92)
        : Math.max(6.5, radius * 2.55);
    const decay = isAxiomHq ? 2.3 : 2;
    const light = new THREE.PointLight(color, intensity, distance, decay);
    light.position.set(0, height, 0);
    light.castShadow = false;
    light.name = 'heroBounceLight';
    return light;
  }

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
    });
  }

  private updateVanguardGantryRig(
    rig: VanguardGantryBuildingRig,
    active: boolean,
    progress: number,
    elapsedSec: number,
    dt: number,
  ): void {
    const targetLift = active ? 1.0 : 0.0;
    const ramp = dt > 0 ? Math.min(1.0, dt * 2.6) : 1.0;
    rig.liftT += (targetLift - rig.liftT) * ramp;
    if (Math.abs(targetLift - rig.liftT) < 0.002) rig.liftT = targetLift;

    const e = rig.liftT * rig.liftT * (3.0 - 2.0 * rig.liftT);
    // Raise overhead bridge + telescoping hydraulic/steel struts cleanly above Valkyrie, Vulcan, and Argus
    rig.bridgeLift.position.y = rig.bridgeBaseY + e * 0.62;

    // Clear idle suspended railgun payload & calibration rings while bay is occupied by unit construction
    const showIdle = rig.liftT < 0.14;
    for (const obj of rig.idlePayload) {
      obj.visible = showIdle;
    }

    // Articulate the 4 concept-art side-mounted robotic welding arms from their idle pose
    const p = Math.max(0.0, Math.min(1.0, progress));
    const weldingActive = active && rig.liftT > 0.35 && p > 0.04 && p < 0.93;
    const retractOut = p >= 0.91 ? Math.min(1.0, (p - 0.91) / 0.06) : 0.0;
    const armBlend = active ? e * (1.0 - retractOut) : e;

    for (const arm of rig.arms) {
      const pitchSign = -arm.side; // +1 for left (-1), -1 for right (+1): rotates arm upward around Z
      const phase = elapsedSec * 2.1 + arm.index * 1.55;
      const sweepYaw = Math.sin(phase) * 0.26;
      const sweepPitch = Math.cos(phase * 1.35) * 0.08;
      // Track rising construction seam from lower chassis (-0.28 rad) up to upper hull (+0.48 rad)
      const seamPitch = (-0.28 + p * 0.76 + sweepPitch) * pitchSign;
      // Pull arms slightly outward around the strider hull so torch tips ride the outer weld seam cleanly
      const elbowFlex = (0.22 + 0.18 * Math.sin(phase * 0.9) - p * 0.12) * pitchSign;

      arm.shoulder.rotation.set(0, sweepYaw * armBlend, seamPitch * armBlend);
      arm.elbow.rotation.set(0, -sweepYaw * 0.45 * armBlend, elbowFlex * armBlend);

      const flicker = 0.78 + 0.22 * Math.sin(elapsedSec * 33.0 + arm.index * 4.7);
      arm.flash.visible = weldingActive;
      arm.flash.scale.setScalar(0.22 * flicker);
    }
  }

  private syncBuildingTrainPreview(
    vis: {
      root: THREE.Group;
      trainPreview?: BuildingTrainPreview;
      gantryRig?: VanguardGantryBuildingRig;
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
      this.updateVanguardGantryRig(vis.gantryRig, isActivelyTraining, trainProgress, elapsedSec, dt);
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
      if (vis.trainPreview) {
        this.disposeTrainPreview(vis.trainPreview);
        vis.trainPreview = undefined;
      }
      if (isPit) {
        vis.pitHoldKind = undefined;
        vis.pitHoldProgress = undefined;
      }
      return;
    }

    const previewKind = isActivelyTraining ? trainKind : (vis.pitHoldKind ?? trainKind);
    const previewProgress = isActivelyTraining ? trainProgress : (vis.pitHoldProgress ?? trainProgress);
    if (previewKind < 0) {
      if (vis.trainPreview) {
        this.disposeTrainPreview(vis.trainPreview);
        vis.trainPreview = undefined;
      }
      return;
    }

    const bay = this.getTrainBayConfig(faction, bldgKind);
    if (!vis.trainPreview || vis.trainPreview.kind !== previewKind) {
      if (vis.trainPreview) {
        this.disposeTrainPreview(vis.trainPreview);
        vis.trainPreview = undefined;
      }
      const created = this.createTrainPreview(previewKind, faction, bldgKind, team, bldgRadius);
      if (!created) return;
      vis.trainPreview = created;
      vis.root.add(created.root);
    }

    const preview = vis.trainPreview;
    const facingDir = team === 0 ? 1 : -1;
    const ox = bay.offset[0] * bldgRadius * facingDir;
    const oy = bay.offset[1] * bldgRadius;
    const oz = bay.offset[2] * bldgRadius * facingDir;
    preview.root.position.set(ox, oy, oz);

    updateUnitConstructionRig(preview, {
      progress: previewProgress,
      queueLen,
      elapsedSec,
      dt,
      worldBaseY: bldgZ + oy,
      appearT: isPit ? (vis.pitBlend ?? 0) : 1,
      spawnSpark: (sx, sy, sz, col, count = 3) => {
        this.spawnSparkBurst(sx, sy, sz, col, count, 2.0, 10, 0.45);
      },
    });
    void bldgX;
    void bldgY;
  }

  private disposeBuildingVisual(vis: {
    root: THREE.Group;
    trainPreview?: BuildingTrainPreview;
    gantryRig?: VanguardGantryBuildingRig;
    forgeRig?: AxiomForgeRig;
    damageSmoke?: THREE.Sprite;
    damageEmber?: THREE.Sprite;
  }): void {
    if (vis.gantryRig) {
      for (const arm of vis.gantryRig.arms) {
        (arm.flash.material as THREE.SpriteMaterial).dispose();
      }
    }
    if (vis.trainPreview) {
      this.disposeTrainPreview(vis.trainPreview);
      vis.trainPreview = undefined;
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


  private createBuildingVisual(team: number, faction: number, kind: number, radius: number): { root: THREE.Group; spin?: THREE.Object3D; orb?: THREE.Object3D; orbBaseY?: number; gimbalOuter?: THREE.Object3D; gimbalInner?: THREE.Object3D; gantryRig?: VanguardGantryBuildingRig; forgeRig?: AxiomForgeRig; baseRing: THREE.Mesh; footprint: THREE.Mesh; scaffold: THREE.Mesh; damageSmoke: THREE.Sprite; damageEmber: THREE.Sprite; team: number; kind: number; faction: number; pitBlend?: number } {
    const root = new THREE.Group();
    const teamCol = team === 0 ? 0x3ba6ff : 0xff465a;
    const matTrim = new THREE.MeshStandardMaterial({ color: teamCol, emissive: teamCol, emissiveIntensity: 0.45, roughness: 0.35, metalness: 0.65 });
    let spin: THREE.Object3D | undefined;
    let orb: THREE.Object3D | undefined;
    let orbBaseY: number | undefined;
    let gimbalOuter: THREE.Object3D | undefined;
    let gimbalInner: THREE.Object3D | undefined;
    let gantryRig: VanguardGantryBuildingRig | undefined;
    let forgeRig: AxiomForgeRig | undefined;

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
        }> = [
          {
            bodyName: 'AxiomForge_RingOuter',
            cyanName: 'AxiomForge_RingOuterCyan',
            restNormal: new THREE.Vector3(0.74, 0.19, 0.65).normalize(),
            openTiltDeg: 26,
            spinSpeed: 0.42,
            orbitSpeed: 0.58,
          },
          {
            bodyName: 'AxiomForge_RingMid',
            cyanName: 'AxiomForge_RingMidCyan',
            restNormal: new THREE.Vector3(0.50, 0.85, 0.14).normalize(),
            openTiltDeg: 33,
            spinSpeed: -0.58,
            orbitSpeed: -0.76,
          },
          {
            bodyName: 'AxiomForge_RingInner',
            cyanName: 'AxiomForge_RingInnerCyan',
            restNormal: new THREE.Vector3(-0.50, 0.85, 0.17).normalize(),
            openTiltDeg: 40,
            spinSpeed: 0.74,
            orbitSpeed: 0.96,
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
          openBlend: 1,
          exitDirLocal: new THREE.Vector3(1, 0, 0),
          holdTimer: 0,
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
            if (obj) idlePayload.push(obj);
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
            liftT: 0,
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
      }
      root.add(model);
    } else if (kind === BuildingKind.CommandHQ) {
      if (faction === Faction.Vanguard) {
        const matHull = new THREE.MeshStandardMaterial({ color: 0x2c3645, roughness: 0.5, metalness: 0.68 });
        const matDark = new THREE.MeshStandardMaterial({ color: 0x161c24, roughness: 0.6, metalness: 0.72 });
        const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.92, radius * 1.04, 1.0, 8), matDark);
        base.position.y = 0.5;
        base.castShadow = true;
        base.receiveShadow = true;
        root.add(base);
        const upper = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.1, 1.35, radius * 1.1), matHull);
        upper.position.y = 1.45;
        upper.castShadow = true;
        root.add(upper);
        const pad = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.45, radius * 0.52, 0.25, 8), matTrim);
        pad.position.y = 2.22;
        root.add(pad);
        const radarSpin = new THREE.Group();
        radarSpin.position.set(0, 2.6, 0);
        const dish = new THREE.Mesh(new THREE.BoxGeometry(radius * 0.75, 0.22, 0.16), matTrim);
        radarSpin.add(dish);
        root.add(radarSpin);
        spin = radarSpin;
      } else if (faction === Faction.Axiom) {
        const matObs = new THREE.MeshStandardMaterial({ color: 0x10131c, roughness: 0.24, metalness: 0.85 });
        const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.28, metalness: 0.88 });
        const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.8, radius * 1.0, 0.5, 6), matObs);
        base.position.y = 0.25;
        root.add(base);
        for (let k = 0; k < 4; k++) {
          const ang = (k * Math.PI) / 2 + Math.PI / 4;
          const pylon = new THREE.Mesh(new THREE.ConeGeometry(0.45, 2.4, 4), matObs);
          pylon.position.set(Math.cos(ang) * radius * 0.65, 1.2, Math.sin(ang) * radius * 0.65);
          pylon.rotation.set(Math.sin(ang) * 0.25, ang, -Math.cos(ang) * 0.25);
          pylon.castShadow = true;
          root.add(pylon);
        }
        const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.82, 0), matTrim);
        core.position.y = 2.25;
        orb = core;
        root.add(core);
        const gyro = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.55, 0.10, 8, 24), matGold);
        gyro.position.y = 2.25;
        spin = gyro;
        root.add(gyro);
      } else {
        // Xenovir Brood Hive
        const matChitin = new THREE.MeshStandardMaterial({ color: 0x2a123a, roughness: 0.42, metalness: 0.22 });
        const matSac = new THREE.MeshStandardMaterial({ color: 0x24f0c2, emissive: 0x16c89e, emissiveIntensity: 1.4, roughness: 0.25 });
        const dome = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.86, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.55), matChitin);
        dome.scale.y = 0.9;
        dome.castShadow = true;
        root.add(dome);
        const crown = new THREE.Mesh(new THREE.SphereGeometry(0.75, 12, 8), matSac);
        crown.position.y = 2.05;
        orb = crown;
        root.add(crown);
        for (let k = 0; k < 6; k++) {
          const ang = (k * Math.PI * 2) / 6;
          const rib = new THREE.Mesh(new THREE.ConeGeometry(0.32, 1.85, 5), matChitin);
          rib.position.set(Math.cos(ang) * radius * 0.72, 0.85, Math.sin(ang) * radius * 0.72);
          rib.rotation.set(Math.sin(ang) * 0.45, ang, -Math.cos(ang) * 0.45);
          root.add(rib);
        }
      }
    } else if (kind === BuildingKind.DropArmory) {
      const matHull = new THREE.MeshStandardMaterial({ color: 0x2a3340, roughness: 0.48, metalness: 0.7 });
      const matDark = new THREE.MeshStandardMaterial({ color: 0x141a22, roughness: 0.58, metalness: 0.74 });
      const base = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.7, 0.55, radius * 1.35), matDark);
      base.position.y = 0.28;
      base.castShadow = true;
      base.receiveShadow = true;
      root.add(base);
      const bay = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.35, 1.15, radius * 1.15), matHull);
      bay.position.y = 1.05;
      bay.castShadow = true;
      root.add(bay);
      const ramp = new THREE.Mesh(new THREE.BoxGeometry(radius * 0.7, 0.12, radius * 0.55), matTrim);
      ramp.position.set(radius * 0.85, 0.12, 0);
      ramp.rotation.z = -0.18;
      root.add(ramp);
    } else if (kind === BuildingKind.StriderGantry) {
      const matHull = new THREE.MeshStandardMaterial({ color: 0x313b48, roughness: 0.46, metalness: 0.72 });
      const matDark = new THREE.MeshStandardMaterial({ color: 0x151b24, roughness: 0.55, metalness: 0.76 });
      const deck = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.85, 0.28, radius * 1.7), matDark);
      deck.position.y = 0.14;
      deck.receiveShadow = true;
      root.add(deck);
      for (const sx of [-1, 1]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(0.28, 2.4, 0.28), matHull);
        leg.position.set(sx * radius * 0.72, 1.2, 0);
        leg.castShadow = true;
        root.add(leg);
      }
      const beam = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.7, 0.22, 0.32), matTrim);
      beam.position.y = 2.45;
      root.add(beam);
    } else if (kind === BuildingKind.ChassisCompiler) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x121722, roughness: 0.28, metalness: 0.84 });
      const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.3, metalness: 0.86 });
      const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.92, radius * 1.05, 0.42, 6), matObs);
      base.position.y = 0.21;
      base.castShadow = true;
      root.add(base);
      const bay = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.25, 1.05, radius * 1.15), matObs);
      bay.position.y = 0.95;
      bay.castShadow = true;
      root.add(bay);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.48, 0.08, 8, 20), matGold);
      ring.position.y = 1.55;
      spin = ring;
      root.add(ring);
    } else if (kind === BuildingKind.SingularityForge) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x10141e, roughness: 0.26, metalness: 0.86 });
      const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.28, metalness: 0.88 });
      const deck = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.05, radius * 1.12, 0.28, 8), matObs);
      deck.position.y = 0.14;
      deck.receiveShadow = true;
      root.add(deck);
      for (let k = 0; k < 3; k++) {
        const ang = (k * Math.PI * 2) / 3;
        const pylon = new THREE.Mesh(new THREE.ConeGeometry(0.28, 2.2, 4), matObs);
        pylon.position.set(Math.cos(ang) * radius * 0.62, 1.2, Math.sin(ang) * radius * 0.62);
        pylon.castShadow = true;
        root.add(pylon);
      }
      const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.55, 0), matTrim);
      core.position.y = 1.85;
      orb = core;
      root.add(core);
      const gyro = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.5, 0.07, 8, 22), matGold);
      gyro.position.y = 1.85;
      spin = gyro;
      root.add(gyro);
    } else if (kind === BuildingKind.GestationPolyp) {
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x2a123a, roughness: 0.42, metalness: 0.22 });
      const matSac = new THREE.MeshStandardMaterial({ color: 0x24f0c2, emissive: 0x16c89e, emissiveIntensity: 1.3, roughness: 0.25 });
      const mound = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.78, 12, 8), matChitin);
      mound.scale.y = 0.72;
      mound.position.y = 0.35;
      mound.castShadow = true;
      root.add(mound);
      const sac = new THREE.Mesh(new THREE.SphereGeometry(0.42, 10, 8), matSac);
      sac.position.set(radius * 0.35, 0.85, 0);
      orb = sac;
      root.add(sac);
    } else if (kind === BuildingKind.ChrysalisPit) {
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x241033, roughness: 0.44, metalness: 0.2 });
      const matSac = new THREE.MeshStandardMaterial({ color: 0x2df5c8, emissive: 0x1dd8ae, emissiveIntensity: 1.35, roughness: 0.25 });
      const pit = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.95, radius * 1.08, 0.38, 10), matChitin);
      pit.position.y = 0.12;
      pit.receiveShadow = true;
      root.add(pit);
      const jaws = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.55, 0.12, 6, 16, Math.PI), matChitin);
      jaws.rotation.x = Math.PI / 2;
      jaws.position.set(radius * 0.15, 0.42, 0);
      root.add(jaws);
      const glow = new THREE.Mesh(new THREE.SphereGeometry(0.38, 10, 8), matSac);
      glow.position.y = 0.55;
      orb = glow;
      root.add(glow);
    } else if (kind === BuildingKind.SiphonPylon) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x141923, roughness: 0.26, metalness: 0.84 });
      const matCyan = new THREE.MeshStandardMaterial({ color: 0x3ef2ff, emissive: 0x20d6ff, emissiveIntensity: 1.9, roughness: 0.15 });
      const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.62, 0.5, 6), matObs);
      ped.position.y = 0.25;
      root.add(ped);
      const spire = new THREE.Mesh(new THREE.ConeGeometry(0.30, 1.45, 4), matObs);
      spire.position.y = 1.1;
      spire.castShadow = true;
      root.add(spire);
      const crystal = new THREE.Mesh(new THREE.OctahedronGeometry(0.26, 0), matCyan);
      crystal.position.y = 2.05;
      orb = crystal;
      root.add(crystal);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.04, 6, 16), matTrim);
      ring.rotation.x = Math.PI / 2;
      ring.position.y = 1.5;
      spin = ring;
      root.add(ring);
    } else {
      // Xenovir BloomTendril
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x2b123e, roughness: 0.42, metalness: 0.2 });
      const matBulb = new THREE.MeshStandardMaterial({ color: 0x2df5c8, emissive: 0x1dd8ae, emissiveIntensity: 1.5, roughness: 0.25 });
      const mound = new THREE.Mesh(new THREE.SphereGeometry(0.65, 10, 8), matChitin);
      mound.scale.set(1.1, 0.55, 1.1);
      mound.position.y = 0.15;
      root.add(mound);
      const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.30, 1.25, 7), matChitin);
      stalk.position.y = 0.8;
      stalk.castShadow = true;
      root.add(stalk);
      const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.34, 12, 10), matBulb);
      bulb.position.y = 1.52;
      orb = bulb;
      root.add(bulb);
    }

    if (!root.getObjectByName('heroBounceLight')) {
      const bounce = this.createHeroBounceLight(faction, kind, radius);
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
      baseRing,
      footprint,
      scaffold,
      damageSmoke,
      damageEmber,
      team,
      kind,
      faction,
      pitBlend: kind === BuildingKind.ChrysalisPit ? 0 : undefined,
    };
  }

  updateSingularityForgeRigs(unitData: Float32Array, unitCount: number, dt: number): void {
    for (const b of this.lastBuildings.values()) {
      if (b.kind !== BuildingKind.SingularityForge) continue;
      const rig = this.buildingVisuals.get(b.id)?.forgeRig;
      if (!rig) continue;

      const constructing = b.constructProgress < 0.999;
      const training = !constructing && b.queueLen > 0;

      if (rig.holdTimer > 0) {
        rig.holdTimer = Math.max(0, rig.holdTimer - dt);
      }

      let foundForgeUnit = false;
      let bestDistSq = Infinity;
      let exitUx = 0;
      let exitUy = 0;
      let hasExitUnit = false;
      for (let i = 0; i < unitCount; i++) {
        const off = i * UNIT_STRIDE;
        const team = Math.round(unitData[off + 1]);
        if (team !== b.team) continue;
        const ukind = Math.round(unitData[off + 2]);
        const ux = unitData[off + 3];
        const uy = unitData[off + 4];
        const urad = unitData[off + 12];
        const dx = ux - b.x;
        const dy = uy - b.y;
        const maxR = b.radius + urad + 0.55;
        const d2 = dx * dx + dy * dy;
        if (d2 > maxR * maxR) continue;
        const isForgeUnit = ukind === UnitKind.NaniteWeaver || ukind === UnitKind.SanctumWarden;
        if ((isForgeUnit && !foundForgeUnit) || (isForgeUnit === foundForgeUnit && d2 < bestDistSq)) {
          foundForgeUnit = isForgeUnit;
          bestDistSq = d2;
          exitUx = dx;
          exitUy = dy;
          hasExitUnit = true;
        }
      }

      if (hasExitUnit) {
        if (Math.hypot(exitUx, exitUy) > 0.08) {
          const sign = b.team === 0 ? 1 : -1;
          _forgeTargetDir.set(exitUx * sign, 0, exitUy * sign).normalize();
          rig.exitDirLocal.lerp(_forgeTargetDir, Math.min(1, dt * 8.0)).normalize();
        }
      } else if (rig.openBlend > 0.95) {
        _forgeTargetDir.set(1, 0, 0);
        rig.exitDirLocal.lerp(_forgeTargetDir, Math.min(1, dt * 2.5)).normalize();
      }

      const forging = training && b.trainProgress < 0.82 && rig.holdTimer <= 0 && !hasExitUnit;
      const wantOpen = !forging;

      const openRate = 2.4;
      const closeRate = 1.6;
      if (wantOpen) {
        rig.openBlend = Math.min(1, rig.openBlend + dt * openRate);
      } else {
        rig.openBlend = Math.max(0, rig.openBlend - dt * closeRate);
      }

      const t = rig.openBlend * rig.openBlend * (3 - 2 * rig.openBlend);
      const active = 1 - t;

      for (const ring of rig.rings) {
        ring.orbitAngle += dt * ring.orbitSpeed * active;
        ring.spinAngle += dt * ring.spinSpeed * active;
        _forgeQOrbit.setFromAxisAngle(_forgeUp, ring.orbitAngle);
        _forgeQSpin.setFromAxisAngle(ring.restNormal, ring.spinAngle);
        _forgeQActive.copy(_forgeQOrbit).multiply(_forgeQSpin);
        _forgeCurNormal.copy(ring.restNormal).applyQuaternion(_forgeQOrbit);
        const s = Math.sin(ring.openTiltRad);
        const c = Math.cos(ring.openTiltRad);
        _forgeOpenNormal.set(-rig.exitDirLocal.x * s, c, -rig.exitDirLocal.z * s).normalize();
        _forgeQOpen.setFromUnitVectors(_forgeCurNormal, _forgeOpenNormal);
        _forgeQAlign.copy(_forgeQIdentity).slerp(_forgeQOpen, t);
        ring.pivot.quaternion.copy(_forgeQAlign).multiply(_forgeQActive);
      }

      if (rig.lightning) {
        rig.lightning.visible = t < 0.96;
        const fade = Math.max(0, 1 - t * 1.15);
        for (const entry of rig.lightningMaterials) {
          entry.mat.opacity = entry.baseOpacity * fade;
          entry.mat.emissiveIntensity = entry.baseEmissiveIntensity * fade;
        }
      }
    }
  }


  /** Units emerging from a bay sit on the ramp/pad until they clear the footprint. */
  buildingExitRampLift(x: number, y: number, team: number): number {
    let lift = 0;
    for (const b of this.lastBuildings.values()) {
      if (b.team !== team || b.constructProgress < 0.999) continue;
      const key = buildingModelKey(b.faction, b.kind);
      if (!key) continue;
      const bay = BUILDING_TRAIN_BAYS[key];
      if (!bay) continue;
      const d = Math.hypot(x - b.x, y - b.y);
      if (d >= b.radius) continue;
      const t = d / Math.max(0.001, b.radius);
      lift = Math.max(lift, bay.offset[1] * (1 - t));
    }
    return lift;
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
      vis.baseRing.visible = selectedBuildingId === id;
      const constructing = constructProgress < 0.999;
      vis.scaffold.visible = constructing;
      const rise = constructing ? 0.28 + 0.72 * constructProgress : 1;
      vis.root.scale.set(1, rise, 1);
      vis.scaffold.scale.set(radius * 1.15, Math.max(0.35, rise * 1.6), radius * 1.15);
      (vis.scaffold.material as THREE.MeshBasicMaterial).opacity = constructing ? 0.28 + 0.2 * (1 - constructProgress) : 0;
      if (vis.footprint.visible) {
        (vis.footprint.material as THREE.MeshBasicMaterial).opacity = constructing
          ? 0.55 + 0.3 * constructProgress
          : faction === Faction.Xenovir
            ? 0.72 + Math.sin(elapsedSec * 2.4 + id) * 0.08
            : 0.88;
      }
      const damaged = !constructing && hpRatio < 0.72;
      vis.damageSmoke.visible = damaged;
      vis.damageEmber.visible = damaged;
      if (damaged) {
        const severity = 1 - hpRatio / 0.72;
        const pulse = 0.55 + Math.sin(elapsedSec * 7.5 + id) * 0.18;
        vis.damageSmoke.material.opacity = 0.22 + severity * 0.38;
        vis.damageEmber.material.opacity = (0.28 + severity * 0.5) * pulse;
        vis.damageSmoke.position.y = radius * 0.5 + Math.sin(elapsedSec * 1.8 + id) * 0.08;
        vis.damageSmoke.scale.setScalar(radius * (0.62 + severity * 0.28));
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
        kind === BuildingKind.ChrysalisPit;
      const hpDom = this.getOrCreateHpBar(-id, team, hasShield);
      if (showHp) {
        const hOffset = buildingHpOffset(kind, faction, radius);
        const scr = this.worldToScreen(x, z + hOffset, y);
        if (scr.visible) {
          hpDom.root.style.display = 'block';
          const barW = buildingHpBarWidth(kind);
          hpDom.root.style.width = `${barW}px`;
          hpDom.root.style.transform = `translate(${Math.round(scr.x - barW * 0.5)}px, ${Math.round(scr.y - 14)}px)`;
          hpDom.hpFill.style.width = `${Math.round((constructing ? constructProgress : hpRatio) * 100)}%`;
          if (hasShield) {
            hpDom.shieldFill.style.width = `${Math.round(shieldRatio * 100)}%`;
          }
        } else {
          hpDom.root.style.display = 'none';
        }
      } else {
        hpDom.root.style.display = 'none';
      }
    }

    for (const [id, vis] of this.buildingVisuals.entries()) {
      if (!alive.has(id)) {
        this.disposeBuildingVisual(vis);
        this.buildingVisuals.delete(id);
      }
    }
  }


  clear(): void {
    for (const bv of this.buildingVisuals.values()) {
      this.disposeBuildingVisual(bv);
      this.buildingGroup.remove(bv.root);
    }
    this.buildingVisuals.clear();
    this.lastBuildings.clear();
  }
}
