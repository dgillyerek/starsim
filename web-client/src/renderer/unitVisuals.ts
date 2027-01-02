import * as THREE from 'three';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import {
  isHarvesterKind,
  UNIT_STRIDE,
  UnitKind,
} from '../simBridge';
import {
  attackHoldDuration,
  attackStyleForKind,
  factionForUnitKind,
  lerpAngle,
  muzzleColorForKind,
  sampleAttackPose,
  UNIT_TARGET_WIDTH,
} from './config';
import type {
  RenderedResourceInfo,
  RenderedUnitInfo,
  UnitVisual,
} from './types';
import type { AssetLoader } from './assetLoader';
import type { VfxTextureCache } from './vfxTextures';
import type { BuildingManager } from './buildingVisuals';
import type { CameraController } from './camera';
import type { HpBarManager } from './hpBars';
import { attachHarvesterFx, updateHarvesterFx } from './harvesters/index';

export class UnitManager {
  private readonly scene: THREE.Scene;
  private readonly textures: VfxTextureCache;
  private readonly assets: AssetLoader;
  private readonly buildings: BuildingManager;
  private readonly cameraCtrl: CameraController;
  private readonly hpBars: HpBarManager;
  private readonly lastResources: Map<number, RenderedResourceInfo>;

  readonly unitVisuals = new Map<number, UnitVisual>();
  readonly lastRenderedUnits = new Map<number, RenderedUnitInfo>();
  /** Last known pose, retained after dead IDs are pruned so UnitDied can recover facing. */
  readonly lastPoseByUnitId = new Map<number, { kind: number; x: number; y: number; yaw: number; consumed: boolean }>();

  private mitePool: {
    meshes: Array<{ im: THREE.InstancedMesh; localMatrix: THREE.Matrix4 }>;
    shadows: THREE.InstancedMesh;
    selRings: THREE.InstancedMesh;
    fit: number;
    offset: THREE.Vector3;
    visualHeight: number;
    capacity: number;
    activeIds: Set<number>;
  } | null | undefined = undefined;
  private readonly _miteTmpMat = new THREE.Matrix4();
  private readonly _miteUnitMat = new THREE.Matrix4();
  private readonly _miteFitMat = new THREE.Matrix4();
  private readonly _mitePos = new THREE.Vector3();
  private readonly _miteQuat = new THREE.Quaternion();
  private readonly _miteScale = new THREE.Vector3();
  private readonly _miteEuler = new THREE.Euler(0, 0, 0, 'YXZ');
  private readonly _flatQuat = new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, 0));

  private ringGeo = new THREE.RingGeometry(0.84, 1.0, 28);
  private holdGeo = new THREE.RingGeometry(0.66, 0.78, 6);
  private shadowDiscGeo = new THREE.CircleGeometry(1, 16);
  private sphereGeo = new THREE.SphereGeometry(1, 10, 8);
  private quadGeo = new THREE.PlaneGeometry(2, 2);
  private matShadowDisc = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 1.0,
    depthWrite: false,
  });
  private matHitFlash = new THREE.MeshBasicMaterial({ color: 0xeafbff });

  constructor(
    scene: THREE.Scene,
    textures: VfxTextureCache,
    assets: AssetLoader,
    buildings: BuildingManager,
    cameraCtrl: CameraController,
    hpBars: HpBarManager,
    lastResources: Map<number, RenderedResourceInfo>,
  ) {
    this.scene = scene;
    this.textures = textures;
    this.assets = assets;
    this.buildings = buildings;
    this.cameraCtrl = cameraCtrl;
    this.hpBars = hpBars;
    this.lastResources = lastResources;
    this.matShadowDisc.map = this.textures.createSoftShadowTexture();
  }

  private get modelPrefabs(): Map<number, THREE.Group> { return this.assets.modelPrefabs; }
  private get modelAnimations(): Map<number, THREE.AnimationClip[]> { return this.assets.modelAnimations; }
  private get harvestPrefabs(): Map<string, THREE.Group> { return this.assets.harvestPrefabs; }
  private get lastBuildings() { return this.buildings.lastBuildings; }
  private get alwaysShowHp(): boolean { return this.hpBars.getAlwaysShowHp(); }
  private selectionTexForFaction(faction: number): THREE.CanvasTexture { return this.textures.selectionTexForFaction(faction); }
  private selectionColorForFaction(faction: number): number { return this.textures.selectionColorForFaction(faction); }
  private buildingExitRampLift(x: number, y: number, team: number): number { return this.buildings.buildingExitRampLift(x, y, team); }
  private worldToScreen(wx: number, wy: number, wz: number): { x: number; y: number; visible: boolean } {
    return this.cameraCtrl.worldToScreen(wx, wy, wz);
  }

  private ensureMitePool(): typeof this.mitePool {
    if (this.mitePool !== undefined) return this.mitePool;
    const prefab = this.modelPrefabs.get(UnitKind.RazorMite);
    if (!prefab) return undefined;

    let hasSkinned = false;
    const parts: Array<{ mesh: THREE.Mesh; localMatrix: THREE.Matrix4 }> = [];
    prefab.updateMatrixWorld(true);
    prefab.traverse((obj) => {
      if ((obj as THREE.SkinnedMesh).isSkinnedMesh) {
        hasSkinned = true;
      } else if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        parts.push({ mesh: m, localMatrix: m.matrixWorld.clone() });
      }
    });
    if (hasSkinned || parts.length === 0) {
      this.mitePool = null;
      return null;
    }

    const capacity = 96;
    const targetW = UNIT_TARGET_WIDTH[UnitKind.RazorMite] ?? 0.42;
    let cachedBounds = this.assets.modelBounds.get(UnitKind.RazorMite);
    if (!cachedBounds) {
      const b = new THREE.Box3().setFromObject(prefab);
      cachedBounds = {
        min: b.min.clone(),
        size: b.getSize(new THREE.Vector3()),
        center: b.getCenter(new THREE.Vector3()),
      };
    }
    const horiz = Math.max(cachedBounds.size.x, cachedBounds.size.z);
    const fit = horiz > 0.01 && cachedBounds.size.y > 0.01 ? targetW / horiz : targetW;
    const offset = new THREE.Vector3(
      -cachedBounds.center.x * fit,
      -cachedBounds.min.y * fit,
      -cachedBounds.center.z * fit,
    );
    const visualHeight = Math.max(0.25, cachedBounds.size.y * fit);

    const meshes = parts.map(({ mesh, localMatrix }) => {
      const mat = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
      const im = new THREE.InstancedMesh(mesh.geometry, mat, capacity);
      im.count = 0;
      im.castShadow = false;
      im.receiveShadow = true;
      im.frustumCulled = false;
      im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      this.scene.add(im);
      return { im, localMatrix };
    });

    const shadows = new THREE.InstancedMesh(this.shadowDiscGeo, this.matShadowDisc, capacity);
    shadows.count = 0;
    shadows.frustumCulled = false;
    shadows.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.scene.add(shadows);

    const selMat = new THREE.MeshBasicMaterial({
      color: this.selectionColorForFaction(factionForUnitKind(UnitKind.RazorMite)),
      map: this.selectionTexForFaction(factionForUnitKind(UnitKind.RazorMite)),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const selRings = new THREE.InstancedMesh(this.quadGeo, selMat, capacity);
    selRings.count = 0;
    selRings.frustumCulled = false;
    selRings.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.scene.add(selRings);

    this.mitePool = {
      meshes,
      shadows,
      selRings,
      fit,
      offset,
      visualHeight,
      capacity,
      activeIds: new Set(),
    };
    return this.mitePool;
  }

  private createUnitVisual(team: number, kind: number, radius: number, initialHealth: number): UnitVisual {
    const root = new THREE.Group();
    const modelRoot = new THREE.Group();
    root.add(modelRoot);

    const prefab = this.modelPrefabs.get(kind);
    const model: THREE.Object3D = prefab
      ? SkeletonUtils.clone(prefab)
      : new THREE.Mesh(this.sphereGeo, this.matHitFlash);
    modelRoot.add(model);

    const targetW = UNIT_TARGET_WIDTH[kind] ?? Math.max(0.5, radius * 2);
    let cachedBounds = this.assets.modelBounds.get(kind);
    if (!cachedBounds) {
      model.updateMatrixWorld(true);
      const b = new THREE.Box3().setFromObject(model);
      cachedBounds = {
        min: b.min.clone(),
        size: b.getSize(new THREE.Vector3()),
        center: b.getCenter(new THREE.Vector3()),
      };
    }
    const size = cachedBounds.size;
    const horiz = Math.max(size.x, size.z);
    let visualHeight = targetW;
    if (horiz > 0.01 && size.y > 0.01) {
      const fit = targetW / horiz;
      model.scale.setScalar(fit);
      const cx = cachedBounds.center.x;
      const cz = cachedBounds.center.z;
      model.position.set(-cx * fit, -cachedBounds.min.y * fit, -cz * fit);
      visualHeight = Math.max(0.3, size.y * fit);
    } else {
      model.scale.setScalar(targetW);
      visualHeight = targetW;
    }
    const bodyFit = model.scale.x || 1;
    const bodyOffset = model.position.clone();

    // Subtle grounding shadow disc
    const shadowDisc = new THREE.Mesh(this.shadowDiscGeo, this.matShadowDisc);
    shadowDisc.rotation.x = -Math.PI / 2;
    shadowDisc.scale.setScalar(radius * 1.15);
    shadowDisc.position.y = 0.025;
    root.add(shadowDisc);

    const unitFaction = factionForUnitKind(kind);
    const selMat = new THREE.MeshBasicMaterial({
      color: this.selectionColorForFaction(unitFaction),
      map: this.selectionTexForFaction(unitFaction),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const selRing = new THREE.Mesh(this.quadGeo, selMat);
    selRing.rotation.x = -Math.PI / 2;
    selRing.scale.setScalar(radius * 1.42);
    selRing.position.y = 0.04;
    selRing.visible = false;
    root.add(selRing);

    const holdMat = new THREE.MeshBasicMaterial({
      color: 0xffd24c,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.82,
      depthWrite: false,
    });
    const holdRing = new THREE.Mesh(this.holdGeo, holdMat);
    holdRing.rotation.x = -Math.PI / 2;
    holdRing.scale.setScalar(radius * 1.24);
    holdRing.position.y = 0.038;
    holdRing.visible = false;
    root.add(holdRing);

    const buffMat = new THREE.MeshBasicMaterial({
      color: 0x4de8ff,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    const buffHalo = new THREE.Mesh(this.ringGeo, buffMat);
    buffHalo.rotation.x = -Math.PI / 2;
    buffHalo.scale.setScalar(radius * 1.52);
    buffHalo.position.y = 0.045;
    root.add(buffHalo);

    // Find named sub-nodes from the Blender GLB for crisp procedural animation
    const flashTargets: THREE.Mesh[] = [];
    const flashRestoreMats: (THREE.Material | THREE.Material[])[] = [];
    modelRoot.traverse((obj) => {
      if ((obj as THREE.SkinnedMesh).isSkinnedMesh) {
        obj.frustumCulled = false;
      }
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        if (!m.name.includes('ShieldPane')) {
          flashTargets.push(m);
          flashRestoreMats.push(m.material);
        }
      }
    });

    let mixer: THREE.AnimationMixer | undefined;
    let actions: UnitVisual['actions'] | undefined;
    let activeActionName: string | undefined;
    const clips = this.modelAnimations.get(kind);
    if (clips && clips.length > 0) {
      mixer = new THREE.AnimationMixer(model);
      const findClip = (needle: string) =>
        clips.find((c) => c.name.toLowerCase().includes(needle));
      const idleClip = findClip('idle') ?? clips[0];
      const walkClip = findClip('walk');
      const attackClip = findClip('attack');
      actions = {
        idle: idleClip ? mixer.clipAction(idleClip) : undefined,
        walk: walkClip ? mixer.clipAction(walkClip) : undefined,
        attack: attackClip ? mixer.clipAction(attackClip) : undefined,
      };
      if (actions.attack) {
        actions.attack.setLoop(THREE.LoopOnce, 1);
        actions.attack.clampWhenFinished = true;
      }
      if (actions.idle) {
        actions.idle.play();
        actions.idle.time = 0;
        activeActionName = 'idle';
      }
    }

    const muzzleFlash = new THREE.Mesh(
      this.sphereGeo,
      new THREE.MeshBasicMaterial({
        color: muzzleColorForKind(kind),
        transparent: true,
        opacity: 0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    muzzleFlash.scale.setScalar(0.08);
    muzzleFlash.position.set(0.46, Math.max(0.28, visualHeight * 0.52), 0);
    muzzleFlash.visible = false;
    modelRoot.add(muzzleFlash);

    let cargoMesh: THREE.Mesh | undefined;
    let harvesterRig: UnitVisual['harvesterRig'];
    const mkLocalBeam = (color: number, radius = 0.03, opacity = 0.85) => {
      const m = new THREE.Mesh(
        new THREE.CylinderGeometry(radius, radius, 1, 6),
        new THREE.MeshBasicMaterial({
          color,
          transparent: true,
          opacity,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      m.visible = false;
      modelRoot.add(m);
      return m;
    };

    const ensureSoftHarvestTextures = () => {
      if (!this.textures.plasmaSwirlTex) {
        const cv = document.createElement('canvas');
        cv.width = 128;
        cv.height = 128;
        const ctx = cv.getContext('2d')!;
        const img = ctx.createImageData(128, 128);
        for (let y = 0; y < 128; y++) {
          const v = y / 127;
          const vFade = Math.sin(v * Math.PI);
          for (let x = 0; x < 128; x++) {
            const u = x / 127;
            const strand1 = Math.pow(0.5 + 0.5 * Math.sin((u * 3 + v * 2.5) * Math.PI * 2), 3.0);
            const strand2 = Math.pow(0.5 + 0.5 * Math.sin((u * 2 - v * 3.0) * Math.PI * 2), 4.0);
            const a = Math.min(1, (strand1 * 0.75 + strand2 * 0.55) * vFade);
            const i = (y * 128 + x) * 4;
            img.data[i] = 100;
            img.data[i + 1] = 240;
            img.data[i + 2] = 255;
            img.data[i + 3] = Math.round(a * 210);
          }
        }
        ctx.putImageData(img, 0, 0);
        this.textures.plasmaSwirlTex = new THREE.CanvasTexture(cv);
        this.textures.plasmaSwirlTex.wrapS = THREE.RepeatWrapping;
        this.textures.plasmaSwirlTex.wrapT = THREE.ClampToEdgeWrapping;
      }
      if (!this.textures.acidPoolTex) {
        this.textures.acidPoolTex = this.textures.createRadialGlowTexture(
          'rgba(105, 255, 210, 0.90)',
          'rgba(32, 220, 175, 0.48)',
          'rgba(10, 120, 95, 0.0)',
        );
      }
    };
    ensureSoftHarvestTextures();


    harvesterRig = attachHarvesterFx(kind, model, modelRoot, mkLocalBeam, this.harvestPrefabs, this.textures);

    this.scene.add(root);
    return {
      root,
      modelRoot,
      legL: modelRoot.getObjectByName('LegL'),
      legR: modelRoot.getObjectByName('LegR'),
      weapon: modelRoot.getObjectByName('Weapon'),
      turret: modelRoot.getObjectByName('Turret'),
      shieldNode: modelRoot.getObjectByName('Shield'),
      coreNode: modelRoot.getObjectByName('Core'),
      ringNode: modelRoot.getObjectByName('Ring'),
      platesNode: modelRoot.getObjectByName('Plates'),
      clawL: modelRoot.getObjectByName('ClawL'),
      clawR: modelRoot.getObjectByName('ClawR'),
      sacNode: modelRoot.getObjectByName('Sac'),
      ventsNode: modelRoot.getObjectByName('Vents'),
      cargoMesh,
      harvesterRig,
      harvestFill: 0,
      harvestPose: 0,
      selRing,
      holdRing,
      buffHalo,
      flashTargets,
      flashRestoreMats,
      flashTimer: 0,
      lastHealth: initialHealth,
      team,
      kind,
      recoil: 0,
      mixer,
      actions,
      activeActionName,
      visualHeight,
      bodyFit,
      bodyOffset,
      visualFacing: 0,
      facingReady: false,
      prevAnimState: 0,
      brace: 0,
      shotAge: -1,
      attackHold: 0,
      aimYaw: 0,
      hasAim: false,
      muzzleFlash,
    };
  }

  triggerAttackFromEvent(
    team: number,
    x: number,
    y: number,
    kind: number,
    tx: number,
    ty: number,
  ): void {
    let best: UnitVisual | undefined;
    let bestDist = 1.75;
    for (const vis of this.unitVisuals.values()) {
      if (vis.team !== team || vis.kind !== kind) continue;
      const dist = Math.hypot(vis.root.position.x - x, vis.root.position.z - y);
      if (dist < bestDist) {
        bestDist = dist;
        best = vis;
      }
    }
    if (best) this.beginUnitShot(best, tx, ty);
  }

  private beginUnitShot(vis: UnitVisual, tx: number, ty: number): void {
    vis.shotAge = 0;
    vis.attackHold = attackHoldDuration(vis.kind);
    vis.brace = 1;
    const dx = tx - vis.root.position.x;
    const dy = ty - vis.root.position.z;
    if (dx * dx + dy * dy > 0.0004) {
      vis.aimYaw = Math.atan2(dy, dx);
      vis.hasAim = true;
    }
    if (vis.actions?.attack) {
      vis.actions.attack.reset().setLoop(THREE.LoopOnce, 1).play();
      if (vis.activeActionName && vis.activeActionName !== 'attack') {
        const prev = vis.actions[vis.activeActionName as 'idle' | 'walk' | 'attack'];
        if (prev && prev !== vis.actions.attack) {
          prev.crossFadeTo(vis.actions.attack, 0.08, false);
        }
      }
      vis.activeActionName = 'attack';
    }
    if (vis.muzzleFlash) {
      vis.muzzleFlash.visible = true;
      (vis.muzzleFlash.material as THREE.MeshBasicMaterial).opacity = 0.95;
    }
  }


  syncUnits(
    unitData: Float32Array,
    unitCount: number,
    selectedIds: ReadonlySet<number>,
    alpha: number,
    dt: number,
    elapsedSec: number,
  ): void {
    const aliveIds = new Set<number>();
    this.lastRenderedUnits.clear();
    const mitePool = this.ensureMitePool();
    let miteCount = 0;
    let miteSelCount = 0;
    if (mitePool) mitePool.activeIds.clear();

    // Lowest unit id owns the siphon visual if two snapshots ever name the same node.
    const harvestOwner = new Map<number, number>();
    for (let i = 0; i < unitCount; i++) {
      const off = i * UNIT_STRIDE;
      const id = Math.round(unitData[off]);
      const kind = Math.round(unitData[off + 2]);
      const formMode = Math.round(unitData[off + 18]);
      const harvestNodeId = Math.round(unitData[off + 20] ?? 0);
      if (!isHarvesterKind(kind) || formMode < 11 || formMode > 13 || harvestNodeId <= 0) continue;
      const prev = harvestOwner.get(harvestNodeId);
      if (prev === undefined || id < prev) harvestOwner.set(harvestNodeId, id);
    }

    for (let i = 0; i < unitCount; i++) {
      const off = i * UNIT_STRIDE;
      const id = Math.round(unitData[off]);
      const team = Math.round(unitData[off + 1]);
      const kind = Math.round(unitData[off + 2]);
      const x = unitData[off + 3];
      const y = unitData[off + 4];
      const z = unitData[off + 5];
      const px = unitData[off + 6];
      const py = unitData[off + 7];
      const pz = unitData[off + 8];
      const facing = unitData[off + 9];
      const hpRatio = unitData[off + 10];
      const shieldRatio = unitData[off + 11];
      const radius = unitData[off + 12];
      const animState = Math.round(unitData[off + 13]);
      const animPhase = unitData[off + 14];
      const buffActive = unitData[off + 15] > 0.5;
      const abilityCdRatio = unitData[off + 16];
      const orderFlag = Math.round(unitData[off + 17]);
      const formMode = Math.round(unitData[off + 18]);
      const meshLinks = Math.round(unitData[off + 19]);
      const harvestNodeId = Math.round(unitData[off + 20] ?? 0);

      aliveIds.add(id);

      const ix = px + (x - px) * alpha;
      const iy = py + (y - py) * alpha;
      const iz = pz + (z - pz) * alpha;

      this.lastRenderedUnits.set(id, {
        id,
        team,
        kind,
        x: ix,
        y: iy,
        z: iz,
        radius,
        hpRatio,
        shieldRatio,
        buffActive,
        abilityCdRatio,
        formMode,
        meshLinks,
        onHold: orderFlag === 1,
      });

      if (kind === UnitKind.RazorMite && mitePool && miteCount < mitePool.capacity) {
        mitePool.activeIds.add(id);
        const isSelected = selectedIds.has(id);
        const inView = this.cameraCtrl.isSphereVisible(
          ix,
          iz + mitePool.visualHeight * 0.5,
          iy,
          Math.max(radius, mitePool.visualHeight) * 1.4,
        );
        if (inView) {
          const bob = Math.sin(animPhase * 2.5 + id) * 0.02;
          this._mitePos.set(ix, iz + bob, iy);
          this._miteEuler.set(0, -facing, 0);
          this._miteQuat.setFromEuler(this._miteEuler);
          this._miteScale.setScalar(1);
          this._miteUnitMat.compose(this._mitePos, this._miteQuat, this._miteScale);

          for (const part of mitePool.meshes) {
            this._miteTmpMat.copy(this._miteUnitMat);
            // Apply cached fit + offset inside unit local space
            this._mitePos.copy(mitePool.offset);
            this._miteQuat.identity();
            this._miteScale.setScalar(mitePool.fit);
            this._miteFitMat.compose(this._mitePos, this._miteQuat, this._miteScale);
            this._miteTmpMat.multiply(this._miteFitMat).multiply(part.localMatrix);
            part.im.setMatrixAt(miteCount, this._miteTmpMat);
          }

          this._mitePos.set(ix, iz + 0.025, iy);
          this._miteScale.setScalar(radius * 1.15);
          this._miteTmpMat.compose(this._mitePos, this._flatQuat, this._miteScale);
          mitePool.shadows.setMatrixAt(miteCount, this._miteTmpMat);
          miteCount++;

          if (isSelected) {
            this._mitePos.set(ix, iz + 0.04, iy);
            this._miteScale.setScalar(radius * 1.42);
            this._miteTmpMat.compose(this._mitePos, this._flatQuat, this._miteScale);
            mitePool.selRings.setMatrixAt(miteSelCount++, this._miteTmpMat);
          }

          const showHp = this.alwaysShowHp || isSelected || hpRatio < 0.99 || shieldRatio < 0.99;
          if (showHp) {
            const scr = this.worldToScreen(ix, iz + mitePool.visualHeight + 0.14, iy);
            const barW = THREE.MathUtils.clamp(16 + radius * 28, 16, 40);
            this.hpBars.updateBar(id, team, true, scr.visible, scr.x, scr.y - 14, barW, hpRatio, shieldRatio);
          } else {
            this.hpBars.updateBar(id, team, true, false, 0, 0, 0, 0, 0);
          }
        } else {
          this.hpBars.updateBar(id, team, false, false, 0, 0, 0, 0, 0);
        }
        this.lastPoseByUnitId.set(id, { kind, x: ix, y: iy, yaw: facing, consumed: false });
        continue;
      }

      let vis = this.unitVisuals.get(id);
      if (vis && (vis.kind !== kind || vis.team !== team)) {
        vis.mixer?.stopAllAction();
        if (vis.muzzleFlash) {
          (vis.muzzleFlash.material as THREE.Material).dispose();
        }
        this.scene.remove(vis.root);
        this.unitVisuals.delete(id);
        const oldHp = this.hpBars.get(id);
        if (oldHp) {
          oldHp.root.remove();
          this.hpBars.remove(id);
        }
        vis = undefined;
      }
      const totalHealth = hpRatio + shieldRatio;
      if (!vis) {
        vis = this.createUnitVisual(team, kind, radius, totalHealth);
        this.unitVisuals.set(id, vis);
      }

      if (totalHealth < vis.lastHealth - 0.002) {
        vis.flashTimer = 0.075;
        for (const m of vis.flashTargets) {
          m.material = this.matHitFlash;
        }
      }
      vis.lastHealth = totalHealth;

      if (vis.flashTimer > 0) {
        vis.flashTimer -= dt;
        if (vis.flashTimer <= 0) {
          for (let k = 0; k < vis.flashTargets.length; k++) {
            vis.flashTargets[k].material = vis.flashRestoreMats[k];
          }
        }
      }

      const hoverLiftSkip =
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver ||
        kind === UnitKind.PrismObelisk ||
        kind === UnitKind.SanctumWarden ||
        kind === UnitKind.VesperSlinger ||
        kind === UnitKind.FabricatorDrone;
      const polypSqueeze = this.buildings.getPolypMawSqueeze(ix, iy, team, kind);
      const exitLift = polypSqueeze
        ? polypSqueeze.liftY
        : hoverLiftSkip
          ? 0
          : this.buildingExitRampLift(ix, iy, team);
      vis.root.position.set(ix, iz + exitLift, iy);

      const isMoving = animState === 1;
      const isWindup = animState === 2;
      const isBackswing = animState === 3;
      const isPouncing = animState === 4;

      if (isWindup) {
        vis.brace = Math.min(1, vis.brace + dt * 12);
      } else {
        vis.brace = Math.max(0, vis.brace - dt * 7);
      }

      const shotFromPhase =
        vis.shotAge < 0 &&
        (isBackswing || (vis.prevAnimState === 2 && !isWindup));
      if (shotFromPhase) {
        this.beginUnitShot(vis, ix + Math.cos(facing), iy + Math.sin(facing));
      }
      vis.prevAnimState = animState;

      if (vis.shotAge >= 0) vis.shotAge += dt;
      if (vis.attackHold > 0) vis.attackHold = Math.max(0, vis.attackHold - dt);
      if (isMoving && !isWindup && !isBackswing) {
        vis.attackHold = 0;
        vis.shotAge = -1;
        vis.brace = 0;
        vis.hasAim = false;
      }
      if (vis.shotAge > 0.85) vis.shotAge = -1;
      if (vis.attackHold <= 0 && !isWindup && !isBackswing) vis.hasAim = false;

      const isFiring = isWindup || isBackswing || vis.attackHold > 0;
      const aimFacing = vis.hasAim && isFiring ? vis.aimYaw : facing;
      if (!vis.facingReady) {
        vis.visualFacing = aimFacing;
        vis.facingReady = true;
      } else if (dt > 0) {
        const turnRate = isFiring ? 14 : 26;
        vis.visualFacing = lerpAngle(vis.visualFacing, aimFacing, 1 - Math.exp(-turnRate * dt));
      }
      vis.modelRoot.rotation.y = -vis.visualFacing;
      this.lastPoseByUnitId.set(id, { kind, x: ix, y: iy, yaw: vis.visualFacing, consumed: false });

      const isSelected = selectedIds.has(id);
      const inView = this.cameraCtrl.isSphereVisible(
        ix,
        iz + vis.visualHeight * 0.5,
        iy,
        Math.max(radius, vis.visualHeight) * 1.4,
      );
      if (!inView) {
        vis.root.position.set(ix, iz + exitLift, iy);
        vis.selRing.visible = isSelected;
        vis.holdRing.visible = orderFlag === 1;
        this.hpBars.updateBar(id, team, false, false, 0, 0, 0, 0, 0);
        continue;
      }

      if (vis.legL && vis.legR) {
        const swing = isMoving ? Math.sin(animPhase * 2.1) * 0.42 : 0;
        vis.legL.rotation.z = swing;
        vis.legR.rotation.z = -swing;
      }
      if (vis.coreNode) {
        vis.coreNode.rotation.y += dt * 2.4;
      }
      if (vis.ringNode) {
        vis.ringNode.rotation.z += dt * 1.9;
      }
      if (vis.platesNode) {
        vis.platesNode.rotation.y += dt * (formMode === 1 ? 3.5 : 1.1);
        const s = formMode === 1 ? 1.35 : 1.0;
        vis.platesNode.scale.setScalar(s);
      }
      if (vis.clawL && vis.clawR) {
        const slash = isPouncing || isFiring ? 0.65 : isMoving ? Math.sin(animPhase * 2.4) * 0.25 : 0;
        vis.clawL.rotation.y = slash;
        vis.clawR.rotation.y = -slash;
      }
      if (vis.sacNode) {
        const pulse = 1.0 + Math.sin(elapsedSec * 7 + id) * 0.1;
        vis.sacNode.scale.setScalar(pulse);
      }
      if (vis.shieldNode) {
        vis.shieldNode.scale.setScalar(buffActive ? 1.25 : 1.0);
      }
      if (isFiring) {
        vis.recoil = 0.14;
      } else {
        vis.recoil = Math.max(0, vis.recoil - dt * 0.9);
      }
      if (vis.weapon) {
        vis.weapon.position.x = (kind === UnitKind.Valkyrie ? 0.35 : kind === UnitKind.ScavengerRig ? 0.48 : 0.24) - vis.recoil;
      }
      // Compute hoverBob before harvester targeting so 3D beam endpoints match rendered transforms
      const hoverBob =
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver ||
        kind === UnitKind.PrismObelisk ||
        kind === UnitKind.SanctumWarden ||
        kind === UnitKind.VesperSlinger ||
        kind === UnitKind.FabricatorDrone
          ? Math.sin(elapsedSec * 4.2 + id) * 0.04
          : !vis.mixer && isMoving
            ? Math.abs(Math.sin(animPhase * 1.5)) * 0.028
            : 0;

      // Reset procedural harvester body transforms every frame before applying active animation
      let harvOffsetX = 0;
      let harvOffsetY = 0;
      let harvPitchZ = 0;
      let harvYawExtra = 0;
      let harvWorldX = 0;
      let harvWorldZ = 0;
      const rampLift = exitLift;


      if (vis.harvesterRig && isHarvesterKind(kind)) {
        const transforms = {
          harvOffsetX,
          harvOffsetY,
          harvPitchZ,
          harvYawExtra,
          harvWorldX,
          harvWorldZ,
        };
        updateHarvesterFx({
          vis,
          id,
          kind,
          formMode,
          harvestNodeId,
          abilityCdRatio,
          harvestOwner,
          lastResources: this.lastResources,
          ix,
          iy,
          iz,
          iyaw: facing,
          rampLift,
          hoverBob,
          dt,
          elapsedSec,
          transforms,
        });
        harvOffsetX = transforms.harvOffsetX;
        harvOffsetY = transforms.harvOffsetY;
        harvPitchZ = transforms.harvPitchZ;
        harvYawExtra = transforms.harvYawExtra;
        harvWorldX = transforms.harvWorldX;
        harvWorldZ = transforms.harvWorldZ;
      }

      if (vis.mixer && vis.actions) {
        const nextName: 'attack' | 'walk' | 'idle' =
          isFiring && vis.actions.attack
            ? 'attack'
            : isMoving && vis.actions.walk
              ? 'walk'
              : 'idle';
        if (nextName !== vis.activeActionName) {
          const prevAction = vis.activeActionName
            ? vis.actions[vis.activeActionName as 'idle' | 'walk' | 'attack']
            : undefined;
          const nextAction = vis.actions[nextName];
          if (nextAction) {
            nextAction.reset().play();
            if (nextName === 'attack') {
              nextAction.setLoop(THREE.LoopOnce, 1);
              nextAction.clampWhenFinished = true;
            }
            if (prevAction && prevAction !== nextAction) {
              prevAction.crossFadeTo(nextAction, 0.12, false);
            }
            vis.activeActionName = nextName;
          }
        }
        if (vis.activeActionName === 'walk' && vis.actions.walk) {
          const simSpeed = Math.hypot(x - px, y - py) * 20;
          vis.actions.walk.timeScale =
            kind === UnitKind.Valkyrie || kind === UnitKind.Vulcan || kind === UnitKind.Argus || kind === UnitKind.UmbraBombard
              ? THREE.MathUtils.clamp(simSpeed * 0.28, 1.0, 1.45)
              : THREE.MathUtils.clamp(simSpeed * 0.36, 1.2, 1.75);
        }
        vis.mixer.update(dt);
      }

      const attackPose = isHarvesterKind(kind)
        ? { x: 0, y: 0, pitch: 0, roll: 0 }
        : sampleAttackPose(kind, vis.brace, vis.shotAge);
      vis.root.position.set(ix + harvWorldX, iz + rampLift, iy + harvWorldZ);
      vis.modelRoot.position.set(harvOffsetX + attackPose.x, hoverBob + harvOffsetY + attackPose.y, 0);
      if (polypSqueeze) {
        vis.modelRoot.scale.set(polypSqueeze.sx, polypSqueeze.sy, polypSqueeze.sz);
      } else {
        vis.modelRoot.scale.set(1, 1, 1);
      }
      vis.modelRoot.rotation.x = attackPose.roll;
      vis.modelRoot.rotation.z = harvPitchZ + attackPose.pitch;
      vis.modelRoot.rotation.y = -vis.visualFacing + harvYawExtra;
      const rendered = this.lastRenderedUnits.get(id);
      if (rendered) {
        rendered.x = ix + harvWorldX;
        rendered.y = iy + harvWorldZ;
        rendered.z = iz + harvOffsetY;
      }

      if (vis.muzzleFlash) {
        const flashLife = attackStyleForKind(kind) === 'melee' ? 0.05 : 0.075;
        if (vis.shotAge >= 0 && vis.shotAge < flashLife) {
          const fade = 1 - vis.shotAge / flashLife;
          vis.muzzleFlash.visible = true;
          vis.muzzleFlash.scale.setScalar(0.05 + fade * 0.12);
          (vis.muzzleFlash.material as THREE.MeshBasicMaterial).opacity = 0.2 + fade * 0.8;
        } else {
          vis.muzzleFlash.visible = false;
          (vis.muzzleFlash.material as THREE.MeshBasicMaterial).opacity = 0;
        }
      }

      const buffOn = buffActive || (!isHarvesterKind(kind) && formMode === 1);
      vis.buffHalo.visible = buffOn;
      if (buffOn) {
        (vis.buffHalo.material as THREE.MeshBasicMaterial).opacity = 0.55 + Math.sin(elapsedSec * 12) * 0.2;
      }

      vis.selRing.visible = isSelected;
      vis.holdRing.visible = orderFlag === 1;

      const hasShield =
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver ||
        kind === UnitKind.PrismObelisk ||
        kind === UnitKind.SanctumWarden ||
        kind === UnitKind.RazorMite;
      const showHp = this.alwaysShowHp || isSelected || hpRatio < 0.99 || (hasShield && shieldRatio < 0.99);
      if (showHp) {
        const hOffset = vis.visualHeight + 0.14 + harvOffsetY;
        const scr = this.worldToScreen(ix + harvWorldX, iz + hOffset, iy + harvWorldZ);
        const barW = THREE.MathUtils.clamp(16 + radius * 28, 16, 40);
        this.hpBars.updateBar(id, team, hasShield, scr.visible, scr.x, scr.y - 14, barW, hpRatio, shieldRatio);
      } else {
        this.hpBars.updateBar(id, team, hasShield, false, 0, 0, 0, 0, 0);
      }
    }

    if (mitePool) {
      for (const part of mitePool.meshes) {
        part.im.count = miteCount;
        if (miteCount > 0) part.im.instanceMatrix.needsUpdate = true;
      }
      mitePool.shadows.count = miteCount;
      if (miteCount > 0) mitePool.shadows.instanceMatrix.needsUpdate = true;
      mitePool.selRings.count = miteSelCount;
      if (miteSelCount > 0) mitePool.selRings.instanceMatrix.needsUpdate = true;
    }

    for (const [id, vis] of this.unitVisuals.entries()) {
      if (!aliveIds.has(id) || mitePool?.activeIds.has(id)) {
        vis.mixer?.stopAllAction();
        if (vis.muzzleFlash) {
          (vis.muzzleFlash.material as THREE.Material).dispose();
        }
        this.scene.remove(vis.root);
        this.unitVisuals.delete(id);
      }
    }
    this.hpBars.pruneDead(aliveIds, this.lastBuildings);
  }

  clear(): void {
    if (this.mitePool) {
      for (const part of this.mitePool.meshes) part.im.count = 0;
      this.mitePool.shadows.count = 0;
      this.mitePool.selRings.count = 0;
      this.mitePool.activeIds.clear();
    }
    for (const vis of this.unitVisuals.values()) {
      vis.mixer?.stopAllAction();
      if (vis.muzzleFlash) {
        (vis.muzzleFlash.material as THREE.Material).dispose();
      }
      this.scene.remove(vis.root);
    }
    this.unitVisuals.clear();
    this.lastRenderedUnits.clear();
    this.lastPoseByUnitId.clear();
  }

  /**
   * Recover the last facing for a death at (x, y). Events arrive before dead
   * visuals are pruned, but the pose cache also survives that prune.
   */
  lookupDeathYaw(diedKind: number, x: number, y: number): number {
    let bestId = -1;
    let bestDist = 2.8;
    for (const [id, pose] of this.lastPoseByUnitId) {
      if (pose.consumed || pose.kind !== diedKind) continue;
      const dist = Math.hypot(pose.x - x, pose.y - y);
      if (dist < bestDist) {
        bestDist = dist;
        bestId = id;
      }
    }
    if (bestId >= 0) {
      const pose = this.lastPoseByUnitId.get(bestId)!;
      pose.consumed = true;
      return pose.yaw;
    }
    const hashed = Math.sin(x * 12.9898 + y * 78.233) * 43758.5453;
    return (hashed - Math.floor(hashed)) * Math.PI * 2;
  }
}
