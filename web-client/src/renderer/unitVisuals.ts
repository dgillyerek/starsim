import * as THREE from 'three';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import {
  Faction,
  isHarvesterKind,
  PROJ_STRIDE,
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
  HpBarDom,
  ProjVisual,
  RenderedResourceInfo,
  RenderedUnitInfo,
  UnitVisual,
} from './types';
import type { AssetLoader } from './assetLoader';
import type { VfxTextureCache } from './vfxTextures';
import type { BuildingManager } from './buildingVisuals';
import type { CameraController } from './camera';

export class UnitManager {
  private readonly scene: THREE.Scene;
  private readonly hpLayer: HTMLElement;
  private readonly textures: VfxTextureCache;
  private readonly assets: AssetLoader;
  private readonly buildings: BuildingManager;
  private readonly cameraCtrl: CameraController;
  private readonly lastResources: Map<number, RenderedResourceInfo>;

  readonly unitVisuals = new Map<number, UnitVisual>();
  readonly projVisuals = new Map<number, ProjVisual>();
  readonly lastRenderedUnits = new Map<number, RenderedUnitInfo>();
  private readonly hpBars = new Map<number, HpBarDom>();
  private alwaysShowHp = false;

  private ringGeo = new THREE.RingGeometry(0.84, 1.0, 28);
  private holdGeo = new THREE.RingGeometry(0.66, 0.78, 6);
  private shadowDiscGeo = new THREE.CircleGeometry(1, 16);
  private sphereGeo = new THREE.SphereGeometry(1, 10, 8);
  private octaGeo = new THREE.OctahedronGeometry(1, 0);
  private tailConeGeo = new THREE.ConeGeometry(0.18, 1.0, 8);
  private quadGeo = new THREE.PlaneGeometry(2, 2);
  private readonly tmpDir = new THREE.Vector3();
  private matShadowDisc = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 1.0,
    depthWrite: false,
  });
  private matHitFlash = new THREE.MeshBasicMaterial({ color: 0xeafbff });
  private readonly upVec = new THREE.Vector3(0, 1, 0);

  constructor(
    scene: THREE.Scene,
    hpLayer: HTMLElement,
    textures: VfxTextureCache,
    assets: AssetLoader,
    buildings: BuildingManager,
    cameraCtrl: CameraController,
    lastResources: Map<number, RenderedResourceInfo>,
  ) {
    this.scene = scene;
    this.hpLayer = hpLayer;
    this.textures = textures;
    this.assets = assets;
    this.buildings = buildings;
    this.cameraCtrl = cameraCtrl;
    this.lastResources = lastResources;
    this.matShadowDisc.map = this.textures.createSoftShadowTexture();
  }

  setAlwaysShowHp(v: boolean): void {
    this.alwaysShowHp = v;
  }

  getAlwaysShowHp(): boolean {
    return this.alwaysShowHp;
  }

  private get modelPrefabs(): Map<number, THREE.Group> { return this.assets.modelPrefabs; }
  private get modelAnimations(): Map<number, THREE.AnimationClip[]> { return this.assets.modelAnimations; }
  private get harvestPrefabs(): Map<string, THREE.Group> { return this.assets.harvestPrefabs; }
  private get lastBuildings() { return this.buildings.lastBuildings; }
  private get plasmaSwirlTex(): THREE.CanvasTexture | undefined { return this.textures.plasmaSwirlTex; }
  private set plasmaSwirlTex(v: THREE.CanvasTexture | undefined) { this.textures.plasmaSwirlTex = v; }
  private get acidPoolTex(): THREE.CanvasTexture | undefined { return this.textures.acidPoolTex; }
  private set acidPoolTex(v: THREE.CanvasTexture | undefined) { this.textures.acidPoolTex = v; }
  private createRadialGlowTexture(a: string, b: string, c: string): THREE.CanvasTexture {
    return this.textures.createRadialGlowTexture(a, b, c);
  }
  private getVfxGlowTex(): THREE.CanvasTexture { return this.textures.getVfxGlowTex(); }
  private selectionTexForFaction(faction: number): THREE.CanvasTexture { return this.textures.selectionTexForFaction(faction); }
  private selectionColorForFaction(faction: number): number { return this.textures.selectionColorForFaction(faction); }
  private buildingExitRampLift(x: number, y: number, team: number): number { return this.buildings.buildingExitRampLift(x, y, team); }
  private worldToScreen(wx: number, wy: number, wz: number): { x: number; y: number; visible: boolean } {
    return this.cameraCtrl.worldToScreen(wx, wy, wz);
  }

  private createUnitVisual(team: number, kind: number, radius: number): UnitVisual {
    const root = new THREE.Group();
    const modelRoot = new THREE.Group();
    root.add(modelRoot);

    const prefab = this.modelPrefabs.get(kind);
    const model: THREE.Object3D = prefab
      ? SkeletonUtils.clone(prefab)
      : new THREE.Mesh(this.sphereGeo, this.matHitFlash);
    modelRoot.add(model);

    const targetW = UNIT_TARGET_WIDTH[kind] ?? Math.max(0.5, radius * 2);
    model.updateMatrixWorld(true);
    const bounds = new THREE.Box3().setFromObject(model);
    const size = bounds.getSize(new THREE.Vector3());
    const horiz = Math.max(size.x, size.z);
    let visualHeight = targetW;
    if (horiz > 0.01 && size.y > 0.01) {
      const fit = targetW / horiz;
      model.scale.setScalar(fit);
      const cx = (bounds.min.x + bounds.max.x) * 0.5;
      const cz = (bounds.min.z + bounds.max.z) * 0.5;
      model.position.set(-cx * fit, -bounds.min.y * fit, -cz * fit);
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
        actions.idle.time = Math.random() * idleClip.duration;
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
      if (!this.plasmaSwirlTex) {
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
        this.plasmaSwirlTex = new THREE.CanvasTexture(cv);
        this.plasmaSwirlTex.wrapS = THREE.RepeatWrapping;
        this.plasmaSwirlTex.wrapT = THREE.ClampToEdgeWrapping;
      }
      if (!this.acidPoolTex) {
        this.acidPoolTex = this.createRadialGlowTexture(
          'rgba(105, 255, 210, 0.90)',
          'rgba(32, 220, 175, 0.48)',
          'rgba(10, 120, 95, 0.0)',
        );
      }
    };
    ensureSoftHarvestTextures();

    if (kind === UnitKind.ScavengerRig) {
      // High-detail PBR Ferrite Alloy chunks extracted from resource_ferrite_alloy.glb
      const ferriteCargo = new THREE.Group();
      const ferriteChunks: THREE.Object3D[] = [];
      const fPrefab = this.harvestPrefabs.get('vanguard_ferrite');
      if (fPrefab) {
        const clone = fPrefab.clone(true);
        for (let k = 0; k < 5; k++) {
          const ch = clone.getObjectByName(`OreChunk_${k}`);
          if (ch) {
            ch.userData = {
              baseY: ch.position.y,
              baseScaleX: ch.scale.x,
              baseScaleY: ch.scale.y,
              baseScaleZ: ch.scale.z,
            };
            ferriteChunks.push(ch);
          }
        }
        ferriteCargo.add(clone);
      }
      ferriteCargo.visible = false;
      model.add(ferriteCargo);

      // Subtle glowing cyan emitter ring at front drill head
      const drillGlow = new THREE.Mesh(
        new THREE.SphereGeometry(0.11, 10, 8),
        new THREE.MeshBasicMaterial({
          color: 0x38ecff,
          transparent: true,
          opacity: 0.72,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      drillGlow.position.set(1.04, 0.24, 0);
      drillGlow.visible = false;
      model.add(drillGlow);

      // High-detail frosted-steel cryo-tank + corrugated siphon hose + bolted capture bell
      const pPrefab = this.harvestPrefabs.get('vanguard_plasma');
      const pClone = pPrefab ? pPrefab.clone(true) : new THREE.Group();
      const plasmaTank = pClone.getObjectByName('PlasmaTank') ?? new THREE.Group();
      const plasmaFluid = pClone.getObjectByName('PlasmaFluid') as THREE.Mesh | undefined;
      if (plasmaFluid) {
        plasmaFluid.userData = { baseY: plasmaFluid.position.y, baseScaleY: plasmaFluid.scale.y };
        plasmaFluid.material = new THREE.MeshBasicMaterial({ color: 0x3beeff });
      }
      const plasmaShroud = pClone.getObjectByName('CaptureBell') ?? new THREE.Group();
      plasmaTank.visible = false;
      plasmaShroud.visible = false;
      model.add(pClone);

      // High-detail real copper-mesh Faraday cage + TRELLIS.2 crystal shards + wound-coil grapple
      const rPrefab = this.harvestPrefabs.get('vanguard_resonance');
      const rClone = rPrefab ? rPrefab.clone(true) : new THREE.Group();
      const resonanceCage = rClone.getObjectByName('FaradayCage') ?? new THREE.Group();
      const resonanceShards: THREE.Object3D[] = [];
      for (let k = 0; k < 3; k++) {
        const sh = rClone.getObjectByName(`Shard_${k}`);
        if (sh) {
          sh.userData = {
            baseScaleX: sh.scale.x,
            baseScaleY: sh.scale.y,
            baseScaleZ: sh.scale.z,
          };
          resonanceShards.push(sh);
        }
      }
      const resonanceGrapple = rClone.getObjectByName('FaradayGrapple') ?? new THREE.Group();
      resonanceCage.visible = false;
      resonanceGrapple.visible = false;
      model.add(rClone);

      harvesterRig = {
        vanguard: {
          ferriteCargo,
          ferriteChunks,
          drillGlow,
          plasmaTank,
          plasmaFluid,
          plasmaShroud,
          resonanceCage,
          resonanceShards,
          resonanceGrapple,
        },
      };
    } else if (kind === UnitKind.FabricatorDrone) {
      const aPrefab = this.harvestPrefabs.get('axiom_harvest');
      const aClone = aPrefab ? aPrefab.clone(true) : new THREE.Group();
      const ferriteHalo = aClone.getObjectByName('FerriteHalo') ?? new THREE.Group();
      const plasmaRings = aClone.getObjectByName('PlasmaRings') ?? new THREE.Group();
      const resonancePrism = aClone.getObjectByName('ResonanceCradle') ?? new THREE.Group();
      ferriteHalo.visible = false;
      plasmaRings.visible = false;
      resonancePrism.visible = false;
      model.add(aClone);

      const ferriteBeamLCore = mkLocalBeam(0xd8fcff, 0.005, 0.95);
      const ferriteBeamLGlow = mkLocalBeam(0x22e0ff, 0.013, 0.26);
      const ferriteBeamRCore = mkLocalBeam(0xd8fcff, 0.005, 0.95);
      const ferriteBeamRGlow = mkLocalBeam(0x22e0ff, 0.013, 0.26);

      const flareGeo = new THREE.SphereGeometry(0.032, 8, 6);
      const flareMat = new THREE.MeshBasicMaterial({
        color: 0x7af6ff,
        transparent: true,
        opacity: 0.92,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const ferriteFlareL = new THREE.Mesh(flareGeo, flareMat);
      const ferriteFlareR = new THREE.Mesh(flareGeo, flareMat);
      ferriteFlareL.visible = false;
      ferriteFlareR.visible = false;
      modelRoot.add(ferriteFlareL, ferriteFlareR);

      const ferriteStream = new THREE.Group();
      const streamGeo = new THREE.OctahedronGeometry(0.03, 0);
      const streamMat = new THREE.MeshStandardMaterial({
        color: 0xf0b242,
        emissive: 0xa86814,
        emissiveIntensity: 0.95,
        metalness: 0.88,
        roughness: 0.2,
      });
      for (let k = 0; k < 6; k++) {
        ferriteStream.add(new THREE.Mesh(streamGeo, streamMat));
      }
      ferriteStream.visible = false;
      modelRoot.add(ferriteStream);

      const plasmaVortex = new THREE.Mesh(
        new THREE.CylinderGeometry(0.16, 0.42, 1.25, 16, 1, true),
        new THREE.MeshBasicMaterial({
          map: this.plasmaSwirlTex,
          color: 0x4ef0ff,
          transparent: true,
          opacity: 0.72,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      plasmaVortex.position.set(0, -0.52, 0);
      plasmaVortex.visible = false;
      model.add(plasmaVortex);

      // 10 wireframe lattice segments (6 arm-to-cradle + 4 cradle-to-crystal)
      const latticeSegCount = 10;
      const latticeGeo = new THREE.BufferGeometry();
      latticeGeo.setAttribute(
        'position',
        new THREE.BufferAttribute(new Float32Array(latticeSegCount * 2 * 3), 3),
      );
      latticeGeo.setAttribute(
        'color',
        new THREE.BufferAttribute(new Float32Array(latticeSegCount * 2 * 3), 3),
      );
      const resonanceLattice = new THREE.LineSegments(
        latticeGeo,
        new THREE.LineBasicMaterial({
          vertexColors: true,
          transparent: true,
          opacity: 0.78,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      resonanceLattice.visible = false;
      modelRoot.add(resonanceLattice);

      // Two dynamic 12-segment harmonic strands from dorsal crystal to spire
      const arcSegs = 12;
      const mkHarmonicArc = (color: number, opacity: number) => {
        const g = new THREE.BufferGeometry();
        g.setAttribute(
          'position',
          new THREE.BufferAttribute(new Float32Array((arcSegs + 1) * 3), 3),
        );
        const line = new THREE.Line(
          g,
          new THREE.LineBasicMaterial({
            color,
            transparent: true,
            opacity,
            blending: THREE.AdditiveBlending,
            depthWrite: false,
          }),
        );
        line.visible = false;
        modelRoot.add(line);
        return line;
      };
      const resonanceArcMagenta = mkHarmonicArc(0xf264ff, 0.95);
      const resonanceArcCyan = mkHarmonicArc(0x42ecff, 0.62);

      const resonanceSpireFlare = new THREE.Mesh(
        new THREE.SphereGeometry(0.038, 8, 6),
        new THREE.MeshBasicMaterial({
          color: 0xf062ff,
          transparent: true,
          opacity: 0.9,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      resonanceSpireFlare.visible = false;
      modelRoot.add(resonanceSpireFlare);

      harvesterRig = {
        axiom: {
          ferriteHalo,
          ferriteBeamLCore,
          ferriteBeamLGlow,
          ferriteBeamRCore,
          ferriteBeamRGlow,
          ferriteFlareL,
          ferriteFlareR,
          ferriteStream,
          plasmaRings,
          plasmaVortex,
          resonancePrism,
          resonanceLattice,
          resonanceArcMagenta,
          resonanceArcCyan,
          resonanceSpireFlare,
        },
      };
    } else if (kind === UnitKind.SporeForager) {
      const xPrefab = this.harvestPrefabs.get('xenovir_harvest');
      const xClone = xPrefab ? xPrefab.clone(true) : new THREE.Group();
      const oldSacs = xClone.getObjectByName('AbdomenSacs');
      if (oldSacs) oldSacs.visible = false;
      const gillGlow = xClone.getObjectByName('GillVents') ?? new THREE.Group();

      // Discreet under-abdomen bioluminescent sacs tucked beneath the rear carapace
      const abdomenMat = new THREE.MeshStandardMaterial({
        color: 0x1b7a74,
        emissive: 0x104a46,
        emissiveIntensity: 0.30,
        transparent: true,
        opacity: 0.24,
        roughness: 0.24,
        metalness: 0.06,
      });
      const abdomenGlow = new THREE.Group();
      abdomenGlow.position.set(-0.56, 0.31, 0);
      const podDefs: Array<[number, number, number, number, number, number, number]> = [
        [0.10, 0.02, 0.125, 0.062, 1.15, 0.85, 0.80],
        [0.10, 0.02, -0.125, 0.062, 1.15, 0.85, 0.80],
        [-0.02, 0.00, 0.118, 0.068, 1.20, 0.88, 0.82],
        [-0.02, 0.00, -0.118, 0.068, 1.20, 0.88, 0.82],
        [-0.13, -0.01, 0.088, 0.052, 1.15, 0.85, 0.78],
        [-0.13, -0.01, -0.088, 0.052, 1.15, 0.85, 0.78],
        [-0.02, -0.045, 0, 0.065, 1.35, 0.72, 0.95],
      ];
      for (const [px, py, pz, r, sx, sy, sz] of podDefs) {
        const pod = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 10), abdomenMat);
        pod.position.set(px, py, pz);
        pod.scale.set(sx, sy, sz);
        abdomenGlow.add(pod);
      }
      gillGlow.visible = false;
      model.add(xClone);
      model.add(abdomenGlow);

      const acidPool = new THREE.Mesh(
        new THREE.CircleGeometry(0.46, 18),
        new THREE.MeshBasicMaterial({
          map: this.acidPoolTex,
          color: 0x45ffcb,
          transparent: true,
          opacity: 0.82,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
          side: THREE.DoubleSide,
        }),
      );
      acidPool.rotation.x = -Math.PI / 2;
      acidPool.position.set(0.92, 0.08, 0);
      acidPool.visible = false;
      model.add(acidPool);

      const acidStream = mkLocalBeam(0x28f0c8, 0.055, 0.78);

      const plasmaColumn = new THREE.Mesh(
        new THREE.CylinderGeometry(0.24, 0.44, 0.78, 14, 1, true),
        new THREE.MeshBasicMaterial({
          map: this.plasmaSwirlTex,
          color: 0x42eeff,
          transparent: true,
          opacity: 0.65,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      plasmaColumn.position.set(0.24, -0.10, 0);
      plasmaColumn.visible = false;
      model.add(plasmaColumn);

      const dorsalGlow = new THREE.Mesh(
        new THREE.ConeGeometry(0.20, 0.44, 8),
        new THREE.MeshBasicMaterial({
          color: 0xe04dff,
          transparent: true,
          opacity: 0.48,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      dorsalGlow.position.set(0.0, 0.90, 0);
      dorsalGlow.visible = false;
      model.add(dorsalGlow);

      const tendrilL = mkLocalBeam(0xe04dff, 0.028, 0.86);
      const tendrilR = mkLocalBeam(0xaa44ff, 0.024, 0.82);

      harvesterRig = {
        xenovir: {
          abdomenGlow,
          abdomenMat,
          acidPool,
          acidStream,
          gillGlow,
          plasmaColumn,
          dorsalGlow,
          tendrilL,
          tendrilR,
        },
      };
    }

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
      lastHealth: 2,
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

  getOrCreateHpBar(id: number, team: number, hasShield: boolean): HpBarDom {
    let dom = this.hpBars.get(id);
    if (dom) return dom;

    const root = document.createElement('div');
    root.className = `hp-bar ${team === 0 ? 'team0' : 'team1'}`;

    const shieldFill = document.createElement('div');
    shieldFill.className = 'shield-fill';
    if (!hasShield) shieldFill.style.display = 'none';

    const hpFill = document.createElement('div');
    hpFill.className = 'hp-fill';

    root.appendChild(shieldFill);
    root.appendChild(hpFill);
    this.hpLayer.appendChild(root);

    dom = { root, shieldFill, hpFill };
    this.hpBars.set(id, dom);
    return dom;
  }


  syncUnitsAndProjectiles(
    unitData: Float32Array,
    unitCount: number,
    projData: Float32Array,
    projCount: number,
    selectedIds: ReadonlySet<number>,
    alpha: number,
    dt: number,
    elapsedSec: number,
  ): void {
    const aliveIds = new Set<number>();
    this.lastRenderedUnits.clear();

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
      });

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
          this.hpBars.delete(id);
        }
        vis = undefined;
      }
      if (!vis) {
        vis = this.createUnitVisual(team, kind, radius);
        this.unitVisuals.set(id, vis);
      }

      const totalHealth = hpRatio + shieldRatio;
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

      vis.root.position.set(ix, iz + this.buildingExitRampLift(ix, iy, team), iy);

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
      const rampLift = this.buildingExitRampLift(ix, iy, team);

      if (vis.harvesterRig && isHarvesterKind(kind)) {
        const claimedActive = formMode >= 11 && formMode <= 13;
        const exclusive =
          claimedActive &&
          harvestNodeId > 0 &&
          harvestOwner.get(harvestNodeId) === id &&
          this.lastResources.has(harvestNodeId);
        const isActive = exclusive;
        const resCode = isActive ? formMode - 10 : formMode >= 11 && formMode <= 13 ? 0 : formMode; // 1=Alloy, 2=Flux, 3=Resonance, 0=Idle
        if (abilityCdRatio > 0.005) {
          vis.harvestFill = THREE.MathUtils.clamp(abilityCdRatio, 0, 1);
        } else if (isActive) {
          const fillDur = kind === UnitKind.ScavengerRig ? 2.25 : 2.0;
          vis.harvestFill = Math.min(1, (vis.harvestFill ?? 0) + dt / fillDur);
        } else if (resCode >= 1 && resCode <= 3) {
          vis.harvestFill = 1.0;
        } else {
          vis.harvestFill = 0.0;
        }
        const fillRatio = vis.harvestFill;

        // Aim beams at the node the simulation says this harvester occupies.
        let foundNode: RenderedResourceInfo | undefined;
        if (isActive) {
          const assigned = this.lastResources.get(harvestNodeId);
          if (assigned && assigned.kind === resCode - 1) {
            foundNode = assigned;
          }
        }

        // Axiom and Xenovir harvest Flux from above the vent. The sim still parks
        // them on the solid rim, so the renderer slides the mesh onto the crater.
        const overFluxHarvester =
          kind === UnitKind.FabricatorDrone || kind === UnitKind.SporeForager;
        const wantOverFlux = overFluxHarvester && isActive && resCode === 2 && !!foundNode;
        if (foundNode && wantOverFlux) {
          vis.harvestAnchor = {
            x: foundNode.x,
            y: foundNode.y,
            z: foundNode.z,
            radius: foundNode.radius,
            amountRatio: foundNode.amountRatio,
          };
        }
        vis.harvestPose = THREE.MathUtils.damp(vis.harvestPose ?? 0, wantOverFlux ? 1 : 0, 11, dt);
        if (vis.harvestPose < 0.01 && !wantOverFlux) {
          vis.harvestPose = 0;
          vis.harvestAnchor = undefined;
        }
        const fluxAnchor = vis.harvestAnchor;
        const fluxPose = overFluxHarvester ? vis.harvestPose : 0;
        const craterScale = fluxAnchor ? 0.45 + 0.55 * fluxAnchor.amountRatio : 1;
        const craterH = fluxAnchor ? 1.03 * fluxAnchor.radius * craterScale : 0.9;
        if (fluxPose > 0 && fluxAnchor) {
          harvWorldX = (fluxAnchor.x - ix) * fluxPose;
          harvWorldZ = (fluxAnchor.y - iy) * fluxPose;
          if (kind === UnitKind.FabricatorDrone) {
            harvOffsetY = Math.max(1.25 * vis.bodyFit, craterH + 0.42) * fluxPose;
          } else {
            harvOffsetY = Math.max(0.58, craterH * 0.78) * fluxPose;
            harvPitchZ = (-0.22 + Math.sin(elapsedSec * 5 + id) * 0.05) * fluxPose;
          }
        }

        const visOriginX = ix + harvWorldX;
        const visOriginZ = iy + harvWorldZ;

        const worldToModelLocal = (
          wx: number,
          wy: number,
          wz: number,
          offX: number,
          offY: number,
          pitchZ: number,
          yawExtra: number,
        ): THREE.Vector3 => {
          const v = new THREE.Vector3(
            wx - visOriginX - offX,
            wy - iz - hoverBob - offY,
            wz - visOriginZ,
          );
          const invQ = new THREE.Quaternion()
            .setFromEuler(new THREE.Euler(0, -facing + yawExtra, pitchZ, 'XYZ'))
            .invert();
          return v.applyQuaternion(invQ);
        };

        // Body anchors were authored on the unscaled GLB. Map them onto the fitted mesh.
        const anchor = (x: number, y: number, z: number) =>
          new THREE.Vector3(
            vis.bodyOffset.x + x * vis.bodyFit,
            vis.bodyOffset.y + y * vis.bodyFit,
            vis.bodyOffset.z + z * vis.bodyFit,
          );
        const placeBeam = (mesh: THREE.Mesh, fromX: number, fromY: number, fromZ: number, toX: number, toY: number, toZ: number) => {
          const from = new THREE.Vector3(fromX, fromY, fromZ);
          const to = new THREE.Vector3(toX, toY, toZ);
          const dir = to.clone().sub(from);
          const len = dir.length();
          if (len < 0.05) {
            mesh.visible = false;
            return;
          }
          mesh.visible = true;
          mesh.position.copy(from).lerp(to, 0.5);
          mesh.scale.set(1, len, 1);
          mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
        };
        const placeModelSiphon = (
          mesh: THREE.Mesh,
          authoredHeight: number,
          topModelY: number,
          craterWorldY: number,
        ) => {
          const botRootY = craterWorldY - iz - rampLift - hoverBob - harvOffsetY;
          const botModelY = (botRootY - vis.bodyOffset.y) / Math.max(0.001, vis.bodyFit);
          const topY = topModelY;
          const len = Math.max(0.18, topY - botModelY);
          mesh.position.set(0, (topY + botModelY) * 0.5, 0);
          mesh.scale.set(1, len / authoredHeight, 1);
          mesh.quaternion.identity();
        };

        if (vis.harvesterRig.vanguard) {
          const v = vis.harvesterRig.vanguard;
          v.ferriteCargo.visible = resCode === 1;
          if (v.ferriteCargo.visible) {
            for (let k = 0; k < v.ferriteChunks.length; k++) {
              const ore = v.ferriteChunks[k];
              const baseY = (ore.userData.baseY as number) ?? 0.66;
              const sx = (ore.userData.baseScaleX as number) ?? 1.0;
              const sy = (ore.userData.baseScaleY as number) ?? 1.0;
              const sz = (ore.userData.baseScaleZ as number) ?? 1.0;
              const p = THREE.MathUtils.clamp((fillRatio - k * 0.16) / 0.28, 0, 1);
              ore.visible = p > 0.01;
              ore.scale.set(sx * p, sy * p, sz * p);
              ore.position.y = baseY - (1 - p) * 0.14;
            }
          }
          v.drillGlow.visible = isActive && resCode === 1;
          if (v.drillGlow.visible) {
            const dp = 0.85 + Math.sin(elapsedSec * 28 + id) * 0.25;
            v.drillGlow.scale.setScalar(dp);
            harvOffsetX = Math.sin(elapsedSec * 42 + id) * 0.03;
            harvPitchZ = -0.05 + Math.sin(elapsedSec * 36 + id) * 0.035;
          }

          v.plasmaTank.visible = resCode === 2;
          if (v.plasmaTank.visible && v.plasmaFluid) {
            const baseY = (v.plasmaFluid.userData.baseY as number) ?? 0.79;
            const baseSy = (v.plasmaFluid.userData.baseScaleY as number) ?? 1.0;
            const p = Math.max(0.04, fillRatio);
            v.plasmaFluid.visible = fillRatio > 0.02;
            v.plasmaFluid.scale.y = baseSy * p;
            v.plasmaFluid.position.y = baseY - 0.071 * (1 - p);
          }
          v.plasmaShroud.visible = isActive && resCode === 2;
          if (v.plasmaShroud.visible) {
            harvPitchZ = -0.015 + Math.sin(elapsedSec * 5 + id) * 0.012;
          }

          v.resonanceCage.visible = resCode === 3;
          v.resonanceGrapple.visible = isActive && resCode === 3;
          if (v.resonanceCage.visible) {
            for (let k = 0; k < v.resonanceShards.length; k++) {
              const shard = v.resonanceShards[k];
              const sx = (shard.userData.baseScaleX as number) ?? 1.0;
              const sy = (shard.userData.baseScaleY as number) ?? 1.0;
              const sz = (shard.userData.baseScaleZ as number) ?? 1.0;
              const p = THREE.MathUtils.clamp((fillRatio - k * 0.28) / 0.34, 0, 1);
              shard.visible = p > 0.01;
              shard.scale.set(sx * p, sy * p, sz * p);
              shard.rotation.y += dt * (k % 2 === 0 ? 2.1 : -2.5);
            }
          }
          if (isActive && resCode === 3) {
            harvPitchZ = 0.03 + Math.sin(elapsedSec * 4 + id) * 0.02;
          }
        } else if (vis.harvesterRig.axiom) {
          const a = vis.harvesterRig.axiom;
          a.ferriteHalo.visible = resCode === 1;
          if (a.ferriteHalo.visible) a.ferriteHalo.rotation.y += dt * 2.1;

          if (isActive && resCode === 1) {
            harvOffsetY = 0.48 * vis.bodyFit;
            harvPitchZ = -0.18;
            harvYawExtra = Math.sin(elapsedSec * 1.6 + id) * 0.10;
            let oreTarget: THREE.Vector3;
            if (foundNode) {
              const dx = foundNode.x - ix;
              const dz = foundNode.y - iy;
              const dist = Math.hypot(dx, dz);
              const pullDist = 0.32 * foundNode.radius;
              const pull = dist > pullDist + 0.05 ? pullDist / dist : 0;
              oreTarget = worldToModelLocal(
                foundNode.x - dx * pull,
                foundNode.z + 0.45 * foundNode.radius,
                foundNode.y - dz * pull,
                harvOffsetX,
                harvOffsetY,
                harvPitchZ,
                harvYawExtra,
              );
            } else {
              oreTarget = new THREE.Vector3(1.1, 0.36, 0);
            }
            const sweep = Math.sin(elapsedSec * 3.2 + id) * 0.08;
            const hitL = new THREE.Vector3(oreTarget.x, oreTarget.y, oreTarget.z + sweep);
            const hitR = new THREE.Vector3(oreTarget.x, oreTarget.y, oreTarget.z - sweep * 0.8);
            const armL = anchor(0.69, 0.185, 0.45);
            const armR = anchor(0.69, 0.185, -0.45);
            const home = anchor(0.05, 0.12, 0);
            placeBeam(a.ferriteBeamLCore, armL.x, armL.y, armL.z, hitL.x, hitL.y, hitL.z);
            placeBeam(a.ferriteBeamLGlow, armL.x, armL.y, armL.z, hitL.x, hitL.y, hitL.z);
            placeBeam(a.ferriteBeamRCore, armR.x, armR.y, armR.z, hitR.x, hitR.y, hitR.z);
            placeBeam(a.ferriteBeamRGlow, armR.x, armR.y, armR.z, hitR.x, hitR.y, hitR.z);
            a.ferriteFlareL.visible = true;
            a.ferriteFlareR.visible = true;
            a.ferriteFlareL.position.copy(hitL);
            a.ferriteFlareR.position.copy(hitR);
            const flScale = 0.85 + Math.sin(elapsedSec * 24 + id) * 0.25;
            a.ferriteFlareL.scale.setScalar(flScale);
            a.ferriteFlareR.scale.setScalar(flScale);
            a.ferriteStream.visible = true;
            for (let k = 0; k < a.ferriteStream.children.length; k++) {
              const t = (elapsedSec * 1.2 + k / a.ferriteStream.children.length) % 1;
              const child = a.ferriteStream.children[k];
              child.position.set(
                THREE.MathUtils.lerp(oreTarget.x, home.x, t),
                THREE.MathUtils.lerp(oreTarget.y - 0.04, home.y, t) + Math.sin(t * Math.PI) * 0.16,
                THREE.MathUtils.lerp(oreTarget.z, home.z, t) + Math.sin(t * 8 + k) * 0.07,
              );
              child.rotation.y += dt * 3;
            }
          } else {
            a.ferriteBeamLCore.visible = false;
            a.ferriteBeamLGlow.visible = false;
            a.ferriteBeamRCore.visible = false;
            a.ferriteBeamRGlow.visible = false;
            a.ferriteFlareL.visible = false;
            a.ferriteFlareR.visible = false;
            a.ferriteStream.visible = false;
          }

          a.plasmaRings.visible = isActive && resCode === 2;
          a.plasmaVortex.visible = isActive && resCode === 2;
          if (isActive && resCode === 2) {
            const craterY = (foundNode?.z ?? fluxAnchor?.z ?? iz) + craterH * 0.28;
            placeModelSiphon(a.plasmaVortex, 1.25, 0.10, craterY);
            a.plasmaVortex.rotation.y += dt * 5.5;
            for (let k = 0; k < a.plasmaRings.children.length; k++) {
              const rp = 1.0 + Math.sin(elapsedSec * 6.5 - k * 1.4 + id) * 0.16;
              a.plasmaRings.children[k].scale.set(rp, rp, 1);
            }
          } else {
            a.plasmaVortex.position.set(0, -0.52, 0);
            a.plasmaVortex.scale.set(1, 1, 1);
            a.plasmaVortex.quaternion.identity();
          }

          a.resonancePrism.visible = resCode === 3;
          if (resCode === 3 && !isActive) {
            a.resonancePrism.rotation.y += dt * 1.8;
            a.resonancePrism.position.set(0.80, 0.42, 0);
          }
          if (isActive && resCode === 3) {
            harvOffsetY = 0.60 * vis.bodyFit;
            a.resonancePrism.rotation.y += dt * 1.8;
            const cx = 0.92;
            const cy = 0.36 + Math.sin(elapsedSec * 4.5 + id) * 0.04;
            a.resonancePrism.position.set(cx, cy, 0);

            const armL = anchor(0.69, 0.185, 0.45);
            const armR = anchor(0.69, 0.185, -0.45);
            const crTop = anchor(cx, cy + 0.24, 0);
            const crBot = anchor(cx, cy - 0.24, 0);
            const crL = anchor(cx, cy, 0.18);
            const crR = anchor(cx, cy, -0.18);
            const crown = anchor(0, 0.80, 0);

            const spireTarget = foundNode
              ? worldToModelLocal(
                  foundNode.x,
                  foundNode.z + 1.20 * foundNode.radius,
                  foundNode.y,
                  harvOffsetX,
                  harvOffsetY,
                  harvPitchZ,
                  harvYawExtra,
                )
              : new THREE.Vector3(1.25, 0.88, 0);
            const cryBase = foundNode
              ? worldToModelLocal(
                  foundNode.x,
                  foundNode.z + 0.50 * foundNode.radius,
                  foundNode.y,
                  harvOffsetX,
                  harvOffsetY,
                  harvPitchZ,
                  harvYawExtra,
                )
              : new THREE.Vector3(1.15, 0.28, 0);
            const cryMid = foundNode
              ? worldToModelLocal(
                  foundNode.x,
                  foundNode.z + 0.85 * foundNode.radius,
                  foundNode.y,
                  harvOffsetX,
                  harvOffsetY,
                  harvPitchZ,
                  harvYawExtra,
                )
              : new THREE.Vector3(1.15, 0.54, 0);

            // Update wireframe containment lattice (arm tips -> cradle -> crystal)
            const latPos = a.resonanceLattice.geometry.getAttribute('position') as THREE.BufferAttribute;
            const latCol = a.resonanceLattice.geometry.getAttribute('color') as THREE.BufferAttribute;
            const cCyan = [0.26, 0.93, 1.0];
            const cGold = [1.0, 0.85, 0.44];
            let si = 0;
            const writeSeg = (
              p0: THREE.Vector3, c0: number[],
              x1: number, y1: number, z1: number, c1: number[],
            ) => {
              latPos.setXYZ(si, p0.x, p0.y, p0.z);
              latCol.setXYZ(si, c0[0], c0[1], c0[2]);
              si++;
              latPos.setXYZ(si, x1, y1, z1);
              latCol.setXYZ(si, c1[0], c1[1], c1[2]);
              si++;
            };
            // Left arm -> cradle
            writeSeg(armL, cCyan, crTop.x, crTop.y, crTop.z, cGold);
            writeSeg(armL, cCyan, crBot.x, crBot.y, crBot.z, cGold);
            writeSeg(armL, cCyan, crL.x, crL.y, crL.z, cGold);
            // Right arm -> cradle
            writeSeg(armR, cCyan, crTop.x, crTop.y, crTop.z, cGold);
            writeSeg(armR, cCyan, crBot.x, crBot.y, crBot.z, cGold);
            writeSeg(armR, cCyan, crR.x, crR.y, crR.z, cGold);
            // Cradle -> crystal base/lower spire
            writeSeg(crTop, cGold, cryMid.x, cryMid.y, cryMid.z, cCyan);
            writeSeg(crBot, cGold, cryBase.x, cryBase.y, cryBase.z, cCyan);
            writeSeg(crL, cGold, cryBase.x, cryBase.y, cryBase.z + 0.06, cCyan);
            writeSeg(crR, cGold, cryBase.x, cryBase.y, cryBase.z - 0.06, cCyan);
            latPos.needsUpdate = true;
            latCol.needsUpdate = true;
            a.resonanceLattice.visible = true;

            // Update twin crackling harmonic resonance arcs (dorsal crystal -> floating spire)
            const arcDir = spireTarget.clone().sub(crown);
            const upRef = Math.abs(arcDir.clone().normalize().y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0);
            const perpA = arcDir.clone().cross(upRef).normalize();
            const perpB = arcDir.clone().cross(perpA).normalize();
            const updateArc = (line: THREE.Line, amp: number, freq: number, phaseShift: number) => {
              const attr = line.geometry.getAttribute('position') as THREE.BufferAttribute;
              const segs = attr.count - 1;
              for (let k = 0; k <= segs; k++) {
                const t = k / segs;
                const env = Math.sin(t * Math.PI);
                const waveA = Math.sin(t * freq + elapsedSec * 14 + phaseShift + id) * amp * env;
                const waveB = Math.cos(t * (freq * 1.4) - elapsedSec * 18 + phaseShift * 1.7) * (amp * 0.65) * env;
                const px = THREE.MathUtils.lerp(crown.x, spireTarget.x, t) + perpA.x * waveA + perpB.x * waveB;
                const py = THREE.MathUtils.lerp(crown.y, spireTarget.y, t) + perpA.y * waveA + perpB.y * waveB;
                const pz = THREE.MathUtils.lerp(crown.z, spireTarget.z, t) + perpA.z * waveA + perpB.z * waveB;
                attr.setXYZ(k, px, py, pz);
              }
              attr.needsUpdate = true;
              line.visible = true;
            };
            updateArc(a.resonanceArcMagenta, 0.048, 11.0, 0);
            updateArc(a.resonanceArcCyan, 0.064, 15.0, 2.2);

            a.resonanceSpireFlare.position.copy(spireTarget);
            a.resonanceSpireFlare.scale.setScalar(0.85 + Math.sin(elapsedSec * 20 + id) * 0.28);
            a.resonanceSpireFlare.visible = true;
          } else {
            a.resonanceLattice.visible = false;
            a.resonanceArcMagenta.visible = false;
            a.resonanceArcCyan.visible = false;
            a.resonanceSpireFlare.visible = false;
          }
        } else if (vis.harvesterRig.xenovir) {
          const x = vis.harvesterRig.xenovir;
          const pulse = Math.sin(elapsedSec * 5.5 + id) * (0.02 + fillRatio * 0.03);
          const f = fillRatio;
          const emptyCol = new THREE.Color(0x1b7a74);
          const emptyEm = new THREE.Color(0x104a46);
          const applyAbdomenFill = (targetColor: number, targetEmissive: number) => {
            x.abdomenMat.color.copy(emptyCol).lerp(new THREE.Color(targetColor), f);
            x.abdomenMat.emissive.copy(emptyEm).lerp(new THREE.Color(targetEmissive), f);
            x.abdomenMat.opacity = THREE.MathUtils.lerp(0.22, 0.78, f);
            x.abdomenMat.emissiveIntensity = THREE.MathUtils.lerp(0.30, 0.95, f);
            const sacScale = THREE.MathUtils.lerp(0.68, 1.04, f) + pulse;
            x.abdomenGlow.scale.set(sacScale, sacScale, sacScale);
          };

          if (resCode === 1) {
            applyAbdomenFill(0xd88e22, 0xa85e0e);
            x.acidPool.visible = isActive;
            x.gillGlow.visible = false;
            x.plasmaColumn.visible = false;
            x.dorsalGlow.visible = false;
            x.tendrilL.visible = false;
            x.tendrilR.visible = false;
            if (isActive) {
              const chomp = Math.abs(Math.sin(elapsedSec * 7 + id));
              harvPitchZ = -0.18 - chomp * 0.14;
              harvOffsetX = Math.sin(elapsedSec * 7 + id) * 0.06;
              x.acidPool.scale.setScalar(1.0 + Math.sin(elapsedSec * 8) * 0.18);
              const acidFrom = anchor(0.78, 0.36, 0);
              const acidTo = anchor(0.92, 0.08, 0);
              placeBeam(x.acidStream, acidFrom.x, acidFrom.y, acidFrom.z, acidTo.x, acidTo.y, acidTo.z);
            } else {
              x.acidStream.visible = false;
            }
          } else if (resCode === 2) {
            applyAbdomenFill(0x28d6f0, 0x109ec8);
            x.acidPool.visible = false;
            x.acidStream.visible = false;
            x.gillGlow.visible = isActive;
            x.plasmaColumn.visible = isActive;
            x.dorsalGlow.visible = false;
            x.tendrilL.visible = false;
            x.tendrilR.visible = false;
            if (isActive) {
              const craterY = (foundNode?.z ?? fluxAnchor?.z ?? iz) + craterH * 0.22;
              placeModelSiphon(x.plasmaColumn, 0.78, 0.18, craterY);
              x.plasmaColumn.rotation.y += dt * 4.2;
              const gp = 1.0 + Math.sin(elapsedSec * 8 + id) * 0.25;
              x.gillGlow.scale.set(1, gp, 1);
            } else {
              x.plasmaColumn.position.set(0.24, -0.10, 0);
              x.plasmaColumn.scale.set(1, 1, 1);
              x.plasmaColumn.quaternion.identity();
            }
          } else if (resCode === 3) {
            applyAbdomenFill(0xc83ee8, 0x8e1ec4);
            x.acidPool.visible = false;
            x.acidStream.visible = false;
            x.gillGlow.visible = false;
            x.plasmaColumn.visible = false;
            x.dorsalGlow.visible = isActive;
            if (isActive) {
              harvOffsetY = 0.18 * vis.bodyFit;
              harvPitchZ = 0.34 + Math.sin(elapsedSec * 4.5 + id) * 0.06;
              const wave = Math.sin(elapsedSec * 7 + id) * 0.14;
              const tendL = anchor(0.76, 0.56, 0.14);
              const tendR = anchor(0.76, 0.56, -0.14);
              const tL = foundNode
                ? worldToModelLocal(
                    foundNode.x,
                    foundNode.z + 0.82 * foundNode.radius,
                    foundNode.y,
                    harvOffsetX,
                    harvOffsetY,
                    harvPitchZ,
                    harvYawExtra,
                  )
                : new THREE.Vector3(1.1, 0.72, 0);
              const tR = foundNode
                ? worldToModelLocal(
                    foundNode.x,
                    foundNode.z + 0.56 * foundNode.radius,
                    foundNode.y,
                    harvOffsetX,
                    harvOffsetY,
                    harvPitchZ,
                    harvYawExtra,
                  )
                : new THREE.Vector3(1.1, 0.48, 0);
              placeBeam(x.tendrilL, tendL.x, tendL.y, tendL.z, tL.x, tL.y, tL.z + wave);
              placeBeam(x.tendrilR, tendR.x, tendR.y, tendR.z, tR.x, tR.y, tR.z - wave);
              const dp = 1.0 + Math.sin(elapsedSec * 9 + id) * 0.22;
              x.dorsalGlow.scale.setScalar(dp);
            } else {
              x.tendrilL.visible = false;
              x.tendrilR.visible = false;
            }
          } else {
            x.abdomenMat.color.copy(emptyCol);
            x.abdomenMat.emissive.copy(emptyEm);
            x.abdomenMat.opacity = 0.22;
            x.abdomenMat.emissiveIntensity = 0.30;
            x.abdomenGlow.scale.setScalar(0.68);
            x.acidPool.visible = false;
            x.acidStream.visible = false;
            x.gillGlow.visible = false;
            x.plasmaColumn.visible = false;
            x.dorsalGlow.visible = false;
            x.tendrilL.visible = false;
            x.tendrilR.visible = false;
          }
        }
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
            kind === UnitKind.Valkyrie || kind === UnitKind.Vulcan || kind === UnitKind.Argus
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

      (vis.buffHalo.material as THREE.MeshBasicMaterial).opacity =
        buffActive || (!isHarvesterKind(kind) && formMode === 1) ? 0.55 + Math.sin(elapsedSec * 12) * 0.2 : 0;

      const isSelected = selectedIds.has(id);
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
      const hpDom = this.getOrCreateHpBar(id, team, hasShield);
      if (showHp) {
        const hOffset = vis.visualHeight + 0.14 + harvOffsetY;
        const scr = this.worldToScreen(ix + harvWorldX, iz + hOffset, iy + harvWorldZ);
        if (scr.visible) {
          hpDom.root.style.display = 'block';
          const barW = Math.round(THREE.MathUtils.clamp(16 + radius * 28, 16, 40));
          hpDom.root.style.width = `${barW}px`;
          hpDom.root.style.transform = `translate(${Math.round(scr.x - barW * 0.5)}px, ${Math.round(scr.y - 14)}px)`;
          hpDom.hpFill.style.width = `${Math.round(hpRatio * 100)}%`;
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

    for (const [id, vis] of this.unitVisuals.entries()) {
      if (!aliveIds.has(id)) {
        vis.mixer?.stopAllAction();
        if (vis.muzzleFlash) {
          (vis.muzzleFlash.material as THREE.Material).dispose();
        }
        this.scene.remove(vis.root);
        this.unitVisuals.delete(id);
      }
    }
    for (const [key, dom] of this.hpBars.entries()) {
      if (key > 0 && !aliveIds.has(key)) {
        dom.root.remove();
        this.hpBars.delete(key);
      } else if (key < 0 && !this.lastBuildings.has(-key)) {
        dom.root.remove();
        this.hpBars.delete(key);
      }
    }

    // Update projectiles
    const activeProjs = new Set<number>();
    for (let i = 0; i < projCount; i++) {
      const off = i * PROJ_STRIDE;
      const pid = Math.round(projData[off]);
      const kind = Math.round(projData[off + 2]);
      const x = projData[off + 3];
      const y = projData[off + 4];
      const z = projData[off + 5];
      const px = projData[off + 6];
      const py = projData[off + 7];
      const pz = projData[off + 8];
      const rad = projData[off + 9];

      activeProjs.add(pid);
      let pv = this.projVisuals.get(pid);
      if (!pv) {
        const faction = factionForUnitKind(kind);
        const isVesper = kind === UnitKind.VesperSlinger;
        const isAxiom = faction === Faction.Axiom;
        const glowCol = isVesper ? 0xd45aff : isAxiom ? 0x52f4ff : 0x2df5c8;
        const tailCol = isVesper ? 0xc84aff : isAxiom ? 0x3ec8ff : 0x2df5c8;
        const group = new THREE.Group();

        const core = new THREE.Mesh(
          isAxiom ? this.octaGeo : this.sphereGeo,
          new THREE.MeshBasicMaterial({ color: isVesper ? 0xffd6ff : 0xffffff }),
        );
        core.scale.setScalar(rad * (isVesper ? 0.95 : isAxiom ? 0.82 : 0.78));
        group.add(core);

        const halo = new THREE.Sprite(
          new THREE.SpriteMaterial({
            color: glowCol,
            map: this.getVfxGlowTex(),
            transparent: true,
            opacity: 0.92,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          }),
        );
        halo.scale.setScalar(rad * (isVesper ? 5.6 : isAxiom ? 4.6 : 4.8));
        group.add(halo);

        const tail = new THREE.Mesh(
          this.tailConeGeo,
          new THREE.MeshBasicMaterial({
            color: tailCol,
            transparent: true,
            opacity: 0.62,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          }),
        );
        tail.scale.set(
          rad * (isVesper ? 1.15 : isAxiom ? 0.85 : 1.35),
          rad * (isVesper ? 6.4 : isAxiom ? 6.8 : 4.6),
          rad * (isVesper ? 1.15 : isAxiom ? 0.85 : 1.35),
        );
        tail.position.y = -rad * (isVesper ? 3.1 : isAxiom ? 3.3 : 2.2);
        tail.rotation.x = Math.PI;
        group.add(tail);

        this.scene.add(group);
        pv = { group, halo, tail, core };
        this.projVisuals.set(pid, pv);
      }
      pv.group.position.set(
        px + (x - px) * alpha,
        pz + (z - pz) * alpha,
        py + (y - py) * alpha,
      );
      this.tmpDir.set(x - px, z - pz, y - py);
      if (this.tmpDir.lengthSq() > 1e-6) {
        this.tmpDir.normalize();
        pv.group.quaternion.setFromUnitVectors(this.upVec, this.tmpDir);
      }
      const pulse = 0.9 + Math.sin(elapsedSec * 22 + pid) * 0.14;
      const haloMul = kind === UnitKind.VesperSlinger ? 5.6 : factionForUnitKind(kind) === Faction.Axiom ? 4.6 : 4.8;
      pv.halo.scale.setScalar(rad * haloMul * pulse);
    }
    for (const [pid, pv] of this.projVisuals.entries()) {
      if (!activeProjs.has(pid)) {
        this.scene.remove(pv.group);
        pv.group.traverse((o) => {
          const mat = (o as THREE.Mesh).material;
          if (mat && !Array.isArray(mat)) mat.dispose();
        });
        this.projVisuals.delete(pid);
      }
    }


  }

  clear(): void {
    for (const vis of this.unitVisuals.values()) {
      vis.mixer?.stopAllAction();
      if (vis.muzzleFlash) {
        (vis.muzzleFlash.material as THREE.Material).dispose();
      }
      this.scene.remove(vis.root);
    }
    this.unitVisuals.clear();
    for (const pv of this.projVisuals.values()) {
      this.scene.remove(pv.group);
      (pv.halo.material as THREE.Material).dispose();
      (pv.tail.material as THREE.Material).dispose();
      (pv.core.material as THREE.Material).dispose();
    }
    this.projVisuals.clear();
    for (const bar of this.hpBars.values()) {
      bar.root.remove();
    }
    this.hpBars.clear();
    this.lastRenderedUnits.clear();
  }
}
