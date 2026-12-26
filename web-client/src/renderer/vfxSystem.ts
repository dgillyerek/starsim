import * as THREE from 'three';
import {
  BuildingKind,
  EVENT_STRIDE,
  Faction,
  ResourceKind,
  SimEventKind,
  UnitKind,
} from '../simBridge';
import { factionForUnitKind } from './config';
import type {
  AxiomForgeRig,
  BuildingVisual,
  FxBeam,
  FxBurst,
  FxDome,
  FxFlash,
  FxLightning,
  FxRing,
  FxSlash,
  FxSmoke,
  FxTracer,
  PooledLight,
  RenderedBuildingInfo,
} from './types';
import type { VfxTextureCache } from './vfxTextures';

export interface VfxCallbacks {
  getFactionForTeam: (team: number) => number;
  addScreenShake: (amount: number) => void;
  triggerAttackFromEvent: (
    team: number,
    ax: number,
    ay: number,
    unitKind: number,
    tx: number,
    ty: number,
  ) => void;
  getLastBuildings?: () => Map<number, RenderedBuildingInfo>;
  getBuildingVisuals?: () => Map<number, BuildingVisual>;
}

export class VfxSystem {
  private readonly scene: THREE.Scene;
  private readonly textures: VfxTextureCache;
  private readonly callbacks: VfxCallbacks;

  private tracers: FxTracer[] = [];
  private lightnings: FxLightning[] = [];
  private beams: FxBeam[] = [];
  private rings: FxRing[] = [];
  private bursts: FxBurst[] = [];
  private flashes: FxFlash[] = [];
  private domes: FxDome[] = [];
  private slashes: FxSlash[] = [];
  private smokes: FxSmoke[] = [];
  private decals: FxRing[] = [];
  private pooledLights: PooledLight[] = [];
  private nextLightIdx = 0;

  private sparkGeo = new THREE.CylinderGeometry(0.012, 0.032, 1.0, 5);
  private boltGeo = new THREE.CylinderGeometry(0.045, 0.022, 1.0, 6);
  private cylGeo = new THREE.CylinderGeometry(0.08, 0.08, 1, 8);
  private ringGeo = new THREE.RingGeometry(0.84, 1.0, 28);
  private quadGeo = new THREE.PlaneGeometry(2, 2);
  private domeGeo = new THREE.SphereGeometry(1, 20, 14);
  private readonly upVec = new THREE.Vector3(0, 1, 0);
  private readonly tmpDir = new THREE.Vector3();

  constructor(scene: THREE.Scene, textures: VfxTextureCache, callbacks: VfxCallbacks) {
    this.scene = scene;
    this.textures = textures;
    this.callbacks = callbacks;
    this.setupPooledLights();
  }

  private getVfxGlowTex(): THREE.CanvasTexture { return this.textures.getVfxGlowTex(); }
  private getVfxRingTex(): THREE.CanvasTexture { return this.textures.getVfxRingTex(); }
  private getVfxScorchTex(): THREE.CanvasTexture { return this.textures.getVfxScorchTex(); }
  private getVfxSlashTex(): THREE.CanvasTexture { return this.textures.getVfxSlashTex(); }
  private getVfxHexTex(): THREE.CanvasTexture { return this.textures.getVfxHexTex(); }
  private getVfxChevronTex(): THREE.CanvasTexture { return this.textures.getVfxChevronTex(); }
  private getVfxMyceliumTex(): THREE.CanvasTexture { return this.textures.getVfxMyceliumTex(); }
  private selectionColorForFaction(faction: number): number { return this.textures.selectionColorForFaction(faction); }
  private factionForTeam(team: number): number { return this.callbacks.getFactionForTeam(team); }
  private get lastBuildings(): Map<number, RenderedBuildingInfo> {
    return this.callbacks.getLastBuildings ? this.callbacks.getLastBuildings() : new Map();
  }
  private get buildingVisuals(): Map<number, BuildingVisual> {
    return this.callbacks.getBuildingVisuals ? this.callbacks.getBuildingVisuals() : new Map();
  }
  private triggerAttackFromEvent(team: number, ax: number, ay: number, unitKind: number, tx: number, ty: number): void {
    this.callbacks.triggerAttackFromEvent(team, ax, ay, unitKind, tx, ty);
  }

  private setupPooledLights(): void {
    for (let i = 0; i < 3; i++) {
      const light = new THREE.PointLight(0xffffff, 0, 14, 2);
      light.position.set(0, -10, 0);
      this.scene.add(light);
      this.pooledLights.push({
        light,
        life: 0,
        maxLife: 0.25,
        baseIntensity: 0,
      });
    }
  }


  triggerLight(
    x: number,
    y: number,
    z: number,
    colorHex: number,
    intensity: number,
    duration: number,
  ): void {
    let slot = this.pooledLights.find((p) => p.life <= 0);
    if (!slot) {
      slot = this.pooledLights[this.nextLightIdx % this.pooledLights.length];
      this.nextLightIdx++;
    }
    slot.light.color.setHex(colorHex);
    slot.light.position.set(x, y, z);
    slot.light.intensity = intensity;
    slot.baseIntensity = intensity;
    slot.life = duration;
    slot.maxLife = duration;
  }


  spawnGroundPing(x: number, y: number, colorHex: number, z = 0.05): void {
    const mat = new THREE.MeshBasicMaterial({
      color: colorHex,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.94,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.ringGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, z + 0.08, y);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: 0.36,
      maxLife: 0.36,
      startScale: 0.85,
      endScale: 0.1,
    });
  }


  ingestSimEvents(data: Float32Array, count: number, getTerrainZ: (x: number, y: number) => number): void {
    for (let i = 0; i < count; i++) {
      const off = i * EVENT_STRIDE;
      const kind = Math.round(data[off]);
      const team = Math.round(data[off + 1]);
      const x = data[off + 2];
      const y = data[off + 3];
      const tx = data[off + 4];
      const ty = data[off + 5];
      const rad = data[off + 6];
      const z0 = getTerrainZ(x, y);
      const z1 = getTerrainZ(tx, ty);

      if (kind === SimEventKind.ShotFired) {
        const uk = Math.round(rad);
        const faction = factionForUnitKind(uk);
        if (uk === UnitKind.Ranger) {
          this.spawnFlashSprite(x, z0 + 0.68, y, 0xfff1c8, 0.22, 0.95, 0.08);
          this.spawnTracer(x, z0 + 0.65, y, tx, z1 + 0.55, ty, 0xffc45a, 0.11, 1.0);
          this.triggerLight(x, z0 + 0.8, y, 0xffc45a, 2.2, 0.07);
        } else if (uk === UnitKind.Aegis) {
          this.spawnFlashSprite(x, z0 + 0.72, y, 0xffe2a0, 0.32, 1.35, 0.10);
          const dx = tx - x;
          const dz = ty - y;
          const len = Math.max(0.01, Math.hypot(dx, dz));
          const px = (-dz / len) * 0.42;
          const pz = (dx / len) * 0.42;
          for (const s of [-1, 0, 1]) {
            this.spawnTracer(x, z0 + 0.66, y, tx + px * s, z1 + 0.52, ty + pz * s, s === 0 ? 0xfff0c0 : 0xffb24a, 0.12, 1.25);
          }
          this.triggerLight(x, z0 + 0.85, y, 0xffcc66, 2.8, 0.09);
        } else if (uk === UnitKind.NyxLasher) {
          this.spawnSlashArc(x, z0 + 0.62, y, tx, z1 + 0.55, ty, 0xe84aff, 1.25, 0.19);
          this.spawnSparkBurst(tx, z1 + 0.5, ty, 0x2df5c8, 5, 3.6, 10, 0.9);
          this.spawnSmokePuff(tx, z1 + 0.42, ty, 0x7a2cff, 0.28, 0.72, 0.28, 0.35);
        } else if (uk === UnitKind.MawLeviathan) {
          this.spawnSlashArc(x, z0 + 0.82, y, tx, z1 + 0.6, ty, 0xff3ab8, 1.95, 0.24);
          this.spawnRing(tx, z1, ty, 1.65, 0xff42b8, 0.28);
          this.spawnSparkBurst(tx, z1 + 0.55, ty, 0xd45aff, 10, 5.2, 12, 1.2);
          this.spawnSmokePuff(tx, z1 + 0.5, ty, 0x8a2cff, 0.4, 1.15, 0.34, 0.28);
          this.triggerLight(tx, z1 + 0.9, ty, 0xff3ab8, 3.4, 0.16);
          this.callbacks.addScreenShake(0.045);
        } else if (uk === UnitKind.RazorMite) {
          this.spawnLightningArc(x, z0 + 0.35, y, tx, z1 + 0.45, ty, 0x4ef6ff, 0.10);
          this.spawnSparkBurst(tx, z1 + 0.42, ty, 0x72ffff, 3, 2.8, 12, 0.65);
        } else if (uk === UnitKind.VesperSlinger) {
          this.spawnFlashSprite(x, z0 + 0.78, y, 0xd45aff, 0.28, 1.15, 0.14);
          this.spawnSmokePuff(x, z0 + 0.7, y, 0x2df5c8, 0.22, 0.7, 0.22, 0.4);
          this.triggerLight(x, z0 + 0.85, y, 0xd45aff, 2.2, 0.12);
        } else if (uk === UnitKind.Vulcan) {
          this.spawnFlashSprite(x, z0 + 1.05, y, 0xffe2a0, 0.42, 1.55, 0.14);
          this.spawnSmokePuff(x, z0 + 0.95, y, 0x8a8478, 0.28, 0.9, 0.28, 0.4);
          this.triggerLight(x, z0 + 1.15, y, 0xffb24a, 3.4, 0.14);
          this.callbacks.addScreenShake(0.035);
        } else if (uk === UnitKind.Argus) {
          this.spawnFlashSprite(x, z0 + 0.78, y, 0xffe2a0, 0.22, 0.95, 0.07);
          this.spawnTracer(x - 0.12, z0 + 0.7, y, tx, z1 + 0.5, ty, 0xffc45a, 0.08, 0.85);
          this.spawnTracer(x + 0.12, z0 + 0.7, y, tx, z1 + 0.5, ty, 0xffd27a, 0.08, 0.85);
          this.triggerLight(x, z0 + 0.85, y, 0xffc45a, 2.4, 0.07);
        } else if (uk === UnitKind.PrismObelisk) {
          this.spawnFlashSprite(x, z0 + 1.35, y, 0xdffaff, 0.32, 1.25, 0.12);
          this.spawnTracer(x, z0 + 1.28, y, tx, z1 + 0.55, ty, 0x62f4ff, 0.16, 1.35);
          this.spawnLightningArc(x, z0 + 1.22, y, tx, z1 + 0.5, ty, 0x9af8ff, 0.16);
          this.spawnHexRipple(tx, z1 + 0.2, ty, 0.72, 0x52f4ff, 0.2);
          this.triggerLight(x, z0 + 1.4, y, 0x52f4ff, 3.2, 0.12);
        } else if (uk === UnitKind.SanctumWarden) {
          this.spawnFlashSprite(x, z0 + 0.62, y, 0xdffaff, 0.28, 1.15, 0.11);
          this.spawnHexRipple(x, z0 + 0.18, y, 0.92, 0x52f4ff, 0.22);
          this.spawnLightningArc(x, z0 + 0.48, y, tx, z1 + 0.5, ty, 0x9af8ff, 0.14);
          this.spawnHexRipple(tx, z1 + 0.16, ty, 0.64, 0x62f4ff, 0.18);
          this.triggerLight(x, z0 + 0.7, y, 0x52f4ff, 2.8, 0.11);
        } else if (uk === UnitKind.VeilCantor) {
          this.spawnFlashSprite(x, z0 + 1.15, y, 0x2df5c8, 0.30, 1.2, 0.12);
          this.spawnRing(x, z0 + 0.08, y, 0.95, 0xd45aff, 0.22);
          this.spawnTracer(x, z0 + 1.05, y, tx, z1 + 0.5, ty, 0x2df5c8, 0.12, 1.15);
          this.spawnSparkBurst(tx, z1 + 0.48, ty, 0xd45aff, 6, 3.4, 10, 0.85);
          this.triggerLight(x, z0 + 1.2, y, 0x2df5c8, 2.8, 0.12);
        } else if (faction === Faction.Axiom) {
          this.spawnFlashSprite(x, z0 + 0.72, y, 0x9af8ff, 0.24, 1.05, 0.11);
          this.spawnHexRipple(x, z0 + 0.45, y, 0.68, 0x52f4ff, 0.18);
          this.triggerLight(x, z0 + 0.85, y, 0x52f4ff, 2.0, 0.09);
        } else if (faction === Faction.Vanguard) {
          this.spawnFlashSprite(x, z0 + 0.62, y, 0xffe2a0, 0.2, 0.85, 0.08);
          this.spawnTracer(x, z0 + 0.58, y, tx, z1 + 0.5, ty, 0xffc45a, 0.10, 0.9);
        } else {
          this.spawnFlashSprite(x, z0 + 0.58, y, 0x2df5c8, 0.2, 0.8, 0.1);
          this.spawnTracer(x, z0 + 0.55, y, tx, z1 + 0.5, ty, 0x2df5c8, 0.10, 0.9);
        }
        this.triggerAttackFromEvent(team, x, y, uk, tx, ty);
      } else if (kind === SimEventKind.RailBeam) {
        this.spawnRailBeam(x, rad, y, tx, z1 + 0.6, ty, 0xffc45a);
        this.spawnSmokeTrail(x, rad, y, tx, z1 + 0.55, ty, 0x8a8478, 5);
        this.triggerLight(x, rad + 0.6, y, 0xffc45a, 5.2, 0.26);
        this.callbacks.addScreenShake(0.10);
        this.triggerAttackFromEvent(team, x, y, UnitKind.Valkyrie, tx, ty);
      } else if (kind === SimEventKind.HitImpact) {
        this.spawnFactionHitImpact(this.factionForTeam(team), x, z0, y);
      } else if (kind === SimEventKind.SplashExplosion) {
        const faction = this.factionForTeam(team);
        if (faction === Faction.Vanguard) {
          this.spawnFlashSprite(x, z0 + 0.45, y, 0xfff1c8, 0.45, rad * 1.45, 0.18);
          this.spawnFlashSprite(x, z0 + 0.55, y, 0xff9a32, 0.6, rad * 2.1, 0.30);
          this.spawnChevronPulse(x, z0, y, rad * 1.25, 0xffb24a, 0.38);
          this.spawnScorchDecal(x, z0, y, rad * 0.85, 0x3a2414);
          this.spawnSparkBurst(x, z0 + 0.42, y, 0xffc45a, 14, 5.8, 12, 1.25);
          this.spawnSmokePuff(x, z0 + 0.55, y, 0x3a342c, 0.5, 1.4, 0.55, 0.45);
          this.triggerLight(x, z0 + 1.0, y, 0xff9a32, 4.8, 0.28);
        } else if (faction === Faction.Axiom) {
          this.spawnFlashSprite(x, z0 + 0.45, y, 0xffffff, 0.4, rad * 1.3, 0.16);
          this.spawnFlashSprite(x, z0 + 0.55, y, 0x52f4ff, 0.55, rad * 1.9, 0.26);
          this.spawnHexRipple(x, z0, y, rad * 1.25, 0x52f4ff, 0.4);
          this.spawnHexRipple(x, z0 + 0.12, y, rad * 0.82, 0xffd15c, 0.3);
          this.spawnSparkBurst(x, z0 + 0.42, y, 0x7dffe8, 12, 5.2, 12, 1.1);
          this.triggerLight(x, z0 + 1.0, y, 0x52f4ff, 4.8, 0.28);
        } else {
          const col = 0x2df5c8;
          this.spawnFlashSprite(x, z0 + 0.45, y, 0xffffff, 0.45, rad * 1.45, 0.18);
          this.spawnFlashSprite(x, z0 + 0.55, y, col, 0.6, rad * 2.1, 0.30);
          this.spawnRing(x, z0, y, rad * 1.25, col, 0.38);
          this.spawnRing(x, z0 + 0.12, y, rad * 0.85, 0xd44aff, 0.28);
          this.spawnScorchDecal(x, z0, y, rad * 0.85, 0x243b2f);
          this.spawnSparkBurst(x, z0 + 0.42, y, col, 14, 5.8, 12, 1.25);
          this.spawnSmokePuff(x, z0 + 0.5, y, 0x7a2cff, 0.42, 1.25, 0.42, 0.32);
          this.triggerLight(x, z0 + 1.0, y, col, 4.8, 0.28);
        }
      } else if (kind === SimEventKind.EmpPulse) {
        this.spawnEnergyDome(x, z0 + 0.15, y, rad * 1.05, 0x4ce8ff, 0.42);
        this.spawnFlashSprite(x, z0 + 0.9, y, 0xdffaff, 0.6, rad * 2.0, 0.24);
        this.spawnHexRipple(x, z0, y, rad * 1.25, 0x4ce8ff, 0.46);
        this.spawnHexRipple(x, z0 + 0.28, y, rad * 0.78, 0xffd15c, 0.34);
        for (let k = 0; k < 6; k++) {
          const ang = (k / 6) * Math.PI * 2 + Math.random() * 0.4;
          this.spawnLightningArc(
            x,
            z0 + 0.85,
            y,
            x + Math.cos(ang) * rad * 0.92,
            z0 + 0.25 + Math.random() * 0.9,
            y + Math.sin(ang) * rad * 0.92,
            k % 2 === 0 ? 0x62f2ff : 0xffe072,
            0.22,
          );
        }
        this.triggerLight(x, z0 + 1.2, y, 0x4ce8ff, 6.2, 0.36);
        this.callbacks.addScreenShake(0.11);
      } else if (kind === SimEventKind.BioNova) {
        this.spawnEnergyDome(x, z0 + 0.15, y, rad * 1.02, 0xff3ab8, 0.44);
        this.spawnFlashSprite(x, z0 + 0.8, y, 0x2df5c8, 0.6, rad * 2.2, 0.28);
        this.spawnRing(x, z0, y, rad * 1.28, 0xff3ab8, 0.48);
        this.spawnRing(x, z0 + 0.2, y, rad * 0.82, 0x2df5c8, 0.36);
        this.spawnScorchDecal(x, z0, y, rad * 0.92, 0x35144a);
        this.spawnSparkBurst(x, z0 + 0.5, y, 0xff3ab8, 22, 6.8, 12, 1.35);
        this.spawnSparkBurst(x, z0 + 0.4, y, 0x2df5c8, 12, 5.0, 9, 1.1);
        this.spawnSmokePuff(x, z0 + 0.55, y, 0x8a2cff, 0.55, 1.6, 0.5, 0.3);
        this.triggerLight(x, z0 + 1.2, y, 0xff3ab8, 6.4, 0.38);
        this.callbacks.addScreenShake(0.13);
      } else if (kind === SimEventKind.UnitDied) {
        const diedKind = Math.round(data[off + 7] ?? -1);
        const faction =
          diedKind >= UnitKind.Ranger && diedKind <= UnitKind.VeilCantor
            ? factionForUnitKind(diedKind)
            : this.factionForTeam(team);
        this.spawnFactionDeath(faction, x, tx, y, rad);
      } else if (kind === SimEventKind.DashOrBuff) {
        this.spawnRing(x, z0, y, rad * 1.15, 0x5be3ff, 0.32);
        this.spawnFlashSprite(x, z0 + 0.5, y, 0x5be3ff, 0.28, 1.25, 0.18);
        if (x !== tx || y !== ty) {
          this.spawnTracer(x, z0 + 0.5, y, tx, z1 + 0.5, ty, 0x5be3ff, 0.20, 1.9);
        }
      } else if (kind === SimEventKind.PounceOrShift) {
        this.spawnRing(x, z0, y, 1.15, 0xd45aff, 0.32);
        this.spawnRing(tx, z1, ty, 1.25, 0x2df5c8, 0.32);
        this.spawnFlashSprite(tx, z1 + 0.45, ty, 0xd45aff, 0.28, 1.4, 0.18);
      } else if (kind === SimEventKind.HarvestPulse) {
        const val = data[off + 7];
        const encoded = Math.round(rad);
        // Sim encodes faction*10 + resourceKind. Vanguard is faction 0, so Alloy/Flux/Resonance
        // arrive as 0/1/2 and must still decode as Vanguard rather than an unknown faction.
        const faction = Math.floor(encoded / 10);
        const resKind = encoded % 10;
        const isDropoff = val > 1.5;
        const col =
          resKind === ResourceKind.Alloy
            ? 0xffb845
            : resKind === ResourceKind.Flux
              ? 0x32e6ff
              : 0xd85eff;

        if (isDropoff) {
          this.spawnTracer(x, z0 + 0.55, y, tx, z1 + 0.65, ty, col, 0.22);
          this.spawnSparkBurst(tx, z1 + 0.55, ty, col, 3, 2.2, 10);
        } else if (faction === Faction.Vanguard) {
          // Vanguard Scavenger Rig: mechanical drill / siphon bell / Faraday pincer
          if (resKind === ResourceKind.Alloy) {
            this.spawnSparkBurst(tx, z1 + 0.48, ty, 0xffa834, 7, 3.8, 12);
            this.triggerLight(tx, z1 + 0.55, ty, 0x32e6ff, 2.2, 0.14);
          } else if (resKind === ResourceKind.Flux) {
            this.spawnRing(tx, z1 + 0.28, ty, 0.85, 0x4ceeff, 0.42);
            this.spawnSparkBurst(tx, z1 + 0.55, ty, 0x32e6ff, 4, 1.8, 9);
          } else {
            this.triggerLight(tx, z1 + 0.75, ty, 0x32e6ff, 2.0, 0.12);
            this.spawnSparkBurst(tx, z1 + 0.72, ty, 0xe04dff, 5, 2.6, 11);
          }
        } else if (faction === Faction.Axiom) {
          // Axiom Fabricator Drone: laser lattice / induction vortex / harmonic resonance
          if (resKind === ResourceKind.Alloy) {
            this.spawnSparkBurst(tx, z1 + 0.48, ty, 0xffc44d, 4, 1.5, 9);
            this.triggerLight(tx, z1 + 0.48, ty, 0x32e6ff, 1.4, 0.12);
          } else if (resKind === ResourceKind.Flux) {
            this.spawnRing(tx, z1 + 0.22, ty, 0.75, 0x32e6ff, 0.38);
            this.spawnRing(tx, z1 + 0.55, ty, 0.52, 0x72f2ff, 0.34);
            this.spawnTracer(tx, z1 + 0.22, ty, tx, z1 + 1.42, ty, 0x32e6ff, 0.32);
          } else {
            this.spawnSparkBurst(tx, z1 + 1.10, ty, 0xe04dff, 3, 1.4, 8);
            this.spawnSparkBurst(tx, z1 + 0.85, ty, 0x42ecff, 2, 1.2, 8);
          }
        } else if (faction === Faction.Xenovir) {
          // Xenovir Spore Forager: corrosive acid / gill-vent siphon / bio-harmonic tendrils
          if (resKind === ResourceKind.Alloy) {
            this.spawnRing(tx, z1 + 0.18, ty, 0.62, 0x28f0c8, 0.40);
            this.spawnSparkBurst(tx, z1 + 0.42, ty, 0xffaa2b, 5, 2.1, 11);
          } else if (resKind === ResourceKind.Flux) {
            this.spawnTracer(tx, z1 + 0.22, ty, tx, z1 + 0.92, ty, 0x30e8ff, 0.30);
            this.spawnSparkBurst(tx, z1 + 0.88, ty, 0xd85eff, 3, 1.8, 10);
            this.spawnSparkBurst(tx, z1 + 0.80, ty, 0x32e6ff, 3, 1.8, 9);
          } else {
            this.spawnTracer(x, z0 + 0.52, y + 0.12, tx, z1 + 0.85, ty, 0xe04dff, 0.32);
            this.spawnTracer(x, z0 + 0.52, y - 0.12, tx, z1 + 0.68, ty, 0xaa44ff, 0.28);
            this.spawnRing(x, z0 + 0.22, y, 0.85, 0xe04dff, 0.36);
          }
        }
      } else if (kind === SimEventKind.BuildingPlaced) {
        const faction = this.factionForTeam(team);
        const col = this.selectionColorForFaction(faction);
        if (faction === Faction.Axiom) this.spawnHexRipple(x, z0, y, rad * 1.4, col, 0.42);
        else if (faction === Faction.Vanguard) this.spawnChevronPulse(x, z0, y, rad * 1.4, col, 0.42);
        else this.spawnMappedPulse(x, z0, y, rad * 1.45, col, 0.42, this.getVfxMyceliumTex());
        this.triggerLight(x, z0 + 1.0, y, col, 4.0, 0.25);
      } else if (kind === SimEventKind.UnitTrained) {
        const faction = this.factionForTeam(team);
        const col = this.selectionColorForFaction(faction);
        if (faction === Faction.Axiom) {
          this.spawnHexRipple(x, z0 + 0.08, y, rad * 1.85, 0x42eeff, 0.45);
          this.spawnRing(x, z0 + 0.45, y, rad * 1.35, 0xffd875, 0.42);
          this.spawnSparkBurst(x, z0 + 0.55, y, 0xffd875, 10, 2.4, 12, 0.65);
          this.triggerLight(x, z0 + 1.0, y, 0x42eeff, 4.5, 0.28);
          let bestForge: AxiomForgeRig | undefined;
          let bestDist = Infinity;
          for (const b of this.lastBuildings.values()) {
            if (b.team !== team || b.kind !== BuildingKind.SingularityForge) continue;
            const d = Math.hypot(x - b.x, y - b.y);
            if (d <= b.radius * 1.25 && d < bestDist) {
              const rig = this.buildingVisuals.get(b.id)?.forgeRig;
              if (rig) {
                bestDist = d;
                bestForge = rig;
              }
            }
          }
          if (bestForge) {
            bestForge.holdTimer = Math.max(bestForge.holdTimer, 0.65);
          }
        } else if (faction === Faction.Vanguard) {
          this.spawnChevronPulse(x, z0 + 0.06, y, rad * 1.7, 0xff9d2e, 0.42);
          this.spawnSmokePuff(x - rad * 0.45, z0 + 0.25, y, 0xdce6f2, 0.22, 0.68, 0.55, 0.45);
          this.spawnSmokePuff(x + rad * 0.45, z0 + 0.25, y, 0xdce6f2, 0.22, 0.68, 0.55, 0.45);
          this.triggerLight(x, z0 + 0.9, y, 0xff9d2e, 3.8, 0.24);
        } else {
          this.spawnMappedPulse(x, z0 + 0.06, y, rad * 1.8, 0xe84aff, 0.48, this.getVfxMyceliumTex());
          this.spawnSmokePuff(x, z0 + 0.45, y, 0x4cf2ff, 0.26, 0.85, 0.58, 0.42);
          this.spawnSparkBurst(x, z0 + 0.55, y, 0xe84aff, 12, 2.2, 10, 0.72);
          this.triggerLight(x, z0 + 0.9, y, 0xe84aff, 4.2, 0.30);
        }
        void col;
      }
    }
  }

  spawnRailBeam(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    const dir = end.clone().sub(start);
    const len = Math.max(0.1, dir.length());
    dir.normalize();
    const quat = new THREE.Quaternion().setFromUnitVectors(this.upVec, dir);
    const mid = start.clone().lerp(end, 0.5);

    // Outer plasma glow sheath
    const outerMat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.68,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const outerMesh = new THREE.Mesh(this.cylGeo, outerMat);
    outerMesh.scale.set(2.8, len, 2.8);
    outerMesh.position.copy(mid);
    outerMesh.quaternion.copy(quat);
    this.scene.add(outerMesh);
    this.beams.push({ mesh: outerMesh, life: 0.34, maxLife: 0.34, baseScale: 2.8 });

    // Inner blinding white-hot rail core
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 1.0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const coreMesh = new THREE.Mesh(this.cylGeo, coreMat);
    coreMesh.scale.set(0.95, len, 0.95);
    coreMesh.position.copy(mid);
    coreMesh.quaternion.copy(quat);
    this.scene.add(coreMesh);
    this.beams.push({ mesh: coreMesh, life: 0.24, maxLife: 0.24, baseScale: 0.95 });

    // Muzzle blast flare + 4 sonic shockwave rings along the rail path
    this.spawnFlashSprite(x0, y0, z0, 0xffffff, 0.55, 2.4, 0.16);
    this.spawnFlashSprite(x0, y0, z0, color, 0.85, 3.2, 0.24);
    for (let k = 1; k <= 4; k++) {
      const t = k * 0.2;
      const p = start.clone().lerp(end, t);
      this.spawnRing(p.x, p.y - 0.5, p.z, 1.1 + k * 0.18, color, 0.22 + k * 0.03);
    }
    this.spawnSparkBurst(x0, y0, z0, color, 8, 5.5, 11, 1.15);
  }

  spawnTracer(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    dur: number,
    widthScale = 1.0,
  ): void {
    const start = new THREE.Vector3(x0, y0, z0);
    const end = new THREE.Vector3(x1, y1, z1);
    const dir = end.clone().sub(start);
    const len = Math.max(0.05, dir.length());
    dir.normalize();

    const group = new THREE.Group();
    group.position.copy(start).lerp(end, 0.5);
    group.quaternion.setFromUnitVectors(this.upVec, dir);

    const outer = new THREE.Mesh(
      this.boltGeo,
      new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.72,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    outer.scale.set(1.65 * widthScale, len, 1.65 * widthScale);
    group.add(outer);

    const core = new THREE.Mesh(
      this.boltGeo,
      new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.96,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    core.scale.set(0.62 * widthScale, len * 0.96, 0.62 * widthScale);
    group.add(core);

    this.scene.add(group);
    this.tracers.push({ group, life: dur, maxLife: dur, baseScale: 1.0 });
  }

  spawnLightningArc(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    dur: number,
  ): void {
    const segs = 6;
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const j = i === 0 || i === segs ? 0 : 0.28;
      pts.push(
        new THREE.Vector3(
          x0 + (x1 - x0) * t + (Math.random() - 0.5) * j,
          y0 + (y1 - y0) * t + (Math.random() - 0.5) * j,
          z0 + (z1 - z0) * t + (Math.random() - 0.5) * j,
        ),
      );
    }
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    const mat = new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity: 0.98,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const line = new THREE.Line(geo, mat);
    this.scene.add(line);
    this.lightnings.push({ line, life: dur, maxLife: dur });
  }

  spawnRing(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxRingTex(),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.09, z);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: dur,
      maxLife: dur,
      startScale: 0.2,
      endScale: radius,
    });
  }

  spawnFlashSprite(
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
  ): void {
    if (this.flashes.length > 140) return;
    const mat = new THREE.SpriteMaterial({
      color,
      map: this.getVfxGlowTex(),
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const sprite = new THREE.Sprite(mat);
    sprite.position.set(x, y, z);
    sprite.scale.setScalar(startScale);
    this.scene.add(sprite);
    this.flashes.push({ sprite, life: dur, maxLife: dur, startScale, endScale });
  }

  spawnEnergyDome(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.36,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.domeGeo, mat);
    mesh.position.set(x, y, z);
    mesh.scale.setScalar(0.2);
    this.scene.add(mesh);
    this.domes.push({ mesh, life: dur, maxLife: dur, startScale: 0.2, endScale: radius });
  }

  spawnSlashArc(
    x: number,
    y: number,
    z: number,
    tx: number,
    ty: number,
    tz: number,
    color: number,
    radius: number,
    dur: number,
  ): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxSlashTex(),
      transparent: true,
      opacity: 0.95,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.position.set((x + tx) * 0.5, (y + ty) * 0.5, (z + tz) * 0.5);
    const yaw = Math.atan2(tz - z, tx - x);
    mesh.rotation.set(-Math.PI * 0.42, 0, -yaw);
    mesh.scale.setScalar(radius * 0.65);
    this.scene.add(mesh);
    this.slashes.push({
      mesh,
      life: dur,
      maxLife: dur,
      spin: Math.random() < 0.5 ? 2.6 : -2.6,
      startScale: radius * 0.65,
      endScale: radius * 1.15,
    });
  }

  spawnScorchDecal(x: number, y: number, z: number, radius: number, color: number): void {
    if (this.decals.length > 48) {
      const old = this.decals.shift()!;
      this.scene.remove(old.mesh);
      (old.mesh.material as THREE.Material).dispose();
    }
    const mat = new THREE.MeshBasicMaterial({
      color,
      map: this.getVfxScorchTex(),
      transparent: true,
      opacity: 0.58,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.rotation.z = Math.random() * Math.PI * 2;
    mesh.position.set(x, y + 0.04, z);
    mesh.scale.setScalar(radius);
    this.scene.add(mesh);
    this.decals.push({ mesh, life: 5.5, maxLife: 5.5, startScale: radius, endScale: radius });
  }

  spawnSmokePuff(
    x: number,
    y: number,
    z: number,
    color: number,
    startScale: number,
    endScale: number,
    dur: number,
    rise: number,
  ): void {
    if (this.smokes.length > 48) return;
    const mat = new THREE.SpriteMaterial({
      color,
      map: this.getVfxGlowTex(),
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
    });
    const sprite = new THREE.Sprite(mat);
    sprite.position.set(x, y, z);
    sprite.scale.setScalar(startScale);
    this.scene.add(sprite);
    this.smokes.push({ sprite, life: dur, maxLife: dur, startScale, endScale, rise });
  }

  spawnSmokeTrail(
    x0: number,
    y0: number,
    z0: number,
    x1: number,
    y1: number,
    z1: number,
    color: number,
    count: number,
  ): void {
    for (let i = 1; i <= count; i++) {
      const t = i / (count + 1);
      this.spawnSmokePuff(
        x0 + (x1 - x0) * t,
        y0 + (y1 - y0) * t,
        z0 + (z1 - z0) * t,
        color,
        0.28,
        0.85,
        0.38 + i * 0.03,
        0.55,
      );
    }
  }

  private spawnMappedPulse(
    x: number,
    y: number,
    z: number,
    radius: number,
    color: number,
    dur: number,
    map: THREE.CanvasTexture,
  ): void {
    const mat = new THREE.MeshBasicMaterial({
      color,
      map,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(this.quadGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, y + 0.09, z);
    this.scene.add(mesh);
    this.rings.push({
      mesh,
      life: dur,
      maxLife: dur,
      startScale: 0.2,
      endScale: radius,
    });
  }

  private spawnHexRipple(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    this.spawnMappedPulse(x, y, z, radius, color, dur, this.getVfxHexTex());
  }

  private spawnChevronPulse(x: number, y: number, z: number, radius: number, color: number, dur: number): void {
    this.spawnMappedPulse(x, y, z, radius, color, dur, this.getVfxChevronTex());
  }

  spawnFactionHitImpact(faction: number, x: number, z: number, y: number): void {
    if (faction === Faction.Vanguard) {
      this.spawnFlashSprite(x, z + 0.55, y, 0xfff1c8, 0.16, 0.72, 0.09);
      this.spawnFlashSprite(x, z + 0.55, y, 0xff9a32, 0.26, 1.05, 0.14);
      this.spawnSparkBurst(x, z + 0.52, y, 0xffc45a, 7, 4.8, 16, 0.95);
      this.spawnSparkBurst(x, z + 0.48, y, 0x8a8478, 3, 3.2, 18, 0.7);
    } else if (faction === Faction.Axiom) {
      this.spawnFlashSprite(x, z + 0.55, y, 0xffffff, 0.14, 0.62, 0.08);
      this.spawnFlashSprite(x, z + 0.55, y, 0x52f4ff, 0.24, 0.95, 0.13);
      this.spawnHexRipple(x, z + 0.08, y, 0.72, 0x62f4ff, 0.2);
      this.spawnSparkBurst(x, z + 0.52, y, 0xffd15c, 4, 3.6, 12, 0.75);
    } else {
      this.spawnFlashSprite(x, z + 0.55, y, 0x2df5c8, 0.18, 0.78, 0.1);
      this.spawnFlashSprite(x, z + 0.52, y, 0xd45aff, 0.22, 0.9, 0.13);
      this.spawnSparkBurst(x, z + 0.5, y, 0x2df5c8, 6, 4.0, 12, 0.9);
      this.spawnSmokePuff(x, z + 0.42, y, 0x7a2cff, 0.22, 0.7, 0.28, 0.25);
    }
  }

  spawnFactionDeath(faction: number, x: number, z: number, y: number, radius: number): void {
    const deathR = Math.max(0.85, radius * 1.6);
    if (faction === Faction.Vanguard) {
      this.spawnFlashSprite(x, z + 0.5, y, 0xfff1c8, 0.45, 2.2, 0.20);
      this.spawnFlashSprite(x, z + 0.55, y, 0xff9a32, 0.35, 1.8, 0.26);
      this.spawnChevronPulse(x, z, y, deathR, 0xffb24a, 0.30);
      this.spawnScorchDecal(x, z, y, 0.85, 0x2a1c12);
      this.spawnSparkBurst(x, z + 0.45, y, 0xffb852, 10, 5.2, 14, 1.2);
      this.spawnSparkBurst(x, z + 0.45, y, 0x8a8478, 6, 4.0, 16, 0.9);
      this.spawnSmokePuff(x, z + 0.55, y, 0x2c2824, 0.45, 1.45, 0.7, 0.55);
      this.spawnSmokePuff(x, z + 0.7, y, 0xff8a32, 0.22, 0.7, 0.4, 0.35);
      this.triggerLight(x, z + 0.9, y, 0xffae4a, 3.6, 0.18);
    } else if (faction === Faction.Axiom) {
      this.spawnFlashSprite(x, z + 0.5, y, 0xdffaff, 0.4, 1.9, 0.18);
      this.spawnFlashSprite(x, z + 0.55, y, 0x52f4ff, 0.32, 1.6, 0.24);
      this.spawnHexRipple(x, z, y, deathR, 0x62f4ff, 0.32);
      this.spawnHexRipple(x, z + 0.08, y, deathR * 0.7, 0xffd15c, 0.24);
      this.spawnSparkBurst(x, z + 0.45, y, 0x7dffe8, 10, 4.8, 11, 1.05);
      this.spawnSparkBurst(x, z + 0.5, y, 0xffd15c, 6, 3.8, 10, 0.85);
      this.triggerLight(x, z + 0.9, y, 0x52f4ff, 3.4, 0.18);
    } else {
      this.spawnFlashSprite(x, z + 0.5, y, 0x2df5c8, 0.42, 2.0, 0.20);
      this.spawnFlashSprite(x, z + 0.55, y, 0xd45aff, 0.35, 1.8, 0.26);
      this.spawnRing(x, z, y, deathR, 0xd45aff, 0.30);
      this.spawnScorchDecal(x, z, y, 0.9, 0x2a1438);
      this.spawnSparkBurst(x, z + 0.45, y, 0xd45aff, 10, 5.0, 11, 1.15);
      this.spawnSparkBurst(x, z + 0.4, y, 0x2df5c8, 8, 4.2, 9, 1.0);
      this.spawnSmokePuff(x, z + 0.5, y, 0x6a28c8, 0.42, 1.35, 0.55, 0.32);
      this.triggerLight(x, z + 0.9, y, 0xd45aff, 3.6, 0.18);
    }
  }

  spawnSparkBurst(
    x: number,
    y: number,
    z: number,
    color: number,
    count: number,
    speed: number,
    gravity: number,
    scale = 1.0,
  ): void {
    if (this.bursts.length > 260) return;
    for (let i = 0; i < count; i++) {
      const mat = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 1,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const mesh = new THREE.Mesh(this.sparkGeo, mat);
      const ang = Math.random() * Math.PI * 2;
      const spd = (0.4 + Math.random() * 0.85) * speed;
      const vx = Math.cos(ang) * spd;
      const vy = 1.6 + Math.random() * speed * 0.7;
      const vz = Math.sin(ang) * spd;
      mesh.position.set(x, y, z);
      mesh.scale.set(scale, 0.25 * scale, scale);
      this.scene.add(mesh);
      this.bursts.push({
        mesh,
        vx,
        vy,
        vz,
        gravity,
        life: 0.22 + Math.random() * 0.18,
        maxLife: 0.4,
        baseScale: scale,
      });
    }
  }


  stepVfx(dt: number): void {
    for (const pl of this.pooledLights) {
      if (pl.life > 0) {
        pl.life -= dt;
        pl.light.intensity = pl.life <= 0 ? 0 : pl.baseIntensity * (pl.life / pl.maxLife);
      }
    }

    for (let i = this.beams.length - 1; i >= 0; i--) {
      const b = this.beams[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.scene.remove(b.mesh);
        (b.mesh.material as THREE.Material).dispose();
        this.beams.splice(i, 1);
      } else {
        const p = b.life / b.maxLife;
        (b.mesh.material as THREE.MeshBasicMaterial).opacity = p;
        b.mesh.scale.x = b.baseScale * (0.25 + 0.75 * p);
        b.mesh.scale.z = b.baseScale * (0.25 + 0.75 * p);
      }
    }

    for (let i = this.tracers.length - 1; i >= 0; i--) {
      const tr = this.tracers[i];
      tr.life -= dt;
      if (tr.life <= 0) {
        this.scene.remove(tr.group);
        tr.group.traverse((o) => {
          const mat = (o as THREE.Mesh).material;
          if (mat && !Array.isArray(mat)) mat.dispose();
        });
        this.tracers.splice(i, 1);
      } else {
        const p = tr.life / tr.maxLife;
        tr.group.children.forEach((child, idx) => {
          const m = child as THREE.Mesh;
          (m.material as THREE.MeshBasicMaterial).opacity = p * (idx === 0 ? 0.72 : 0.98);
        });
        tr.group.scale.set(0.35 + 0.65 * p, 1, 0.35 + 0.65 * p);
      }
    }

    for (let i = this.lightnings.length - 1; i >= 0; i--) {
      const ln = this.lightnings[i];
      ln.life -= dt;
      if (ln.life <= 0) {
        this.scene.remove(ln.line);
        ln.line.geometry.dispose();
        (ln.line.material as THREE.Material).dispose();
        this.lightnings.splice(i, 1);
      } else {
        (ln.line.material as THREE.LineBasicMaterial).opacity = ln.life / ln.maxLife;
      }
    }

    for (let i = this.rings.length - 1; i >= 0; i--) {
      const r = this.rings[i];
      r.life -= dt;
      if (r.life <= 0) {
        this.scene.remove(r.mesh);
        (r.mesh.material as THREE.Material).dispose();
        this.rings.splice(i, 1);
      } else {
        const p = 1 - r.life / r.maxLife;
        const ease = 1 - (1 - p) * (1 - p);
        const s = r.startScale + (r.endScale - r.startScale) * ease;
        r.mesh.scale.setScalar(s);
        (r.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.92;
      }
    }

    for (let i = this.flashes.length - 1; i >= 0; i--) {
      const f = this.flashes[i];
      f.life -= dt;
      if (f.life <= 0) {
        this.scene.remove(f.sprite);
        f.sprite.material.dispose();
        this.flashes.splice(i, 1);
      } else {
        const p = 1 - f.life / f.maxLife;
        const s = f.startScale + (f.endScale - f.startScale) * (1 - (1 - p) * (1 - p));
        f.sprite.scale.setScalar(s);
        f.sprite.material.opacity = (1 - p) * 0.95;
      }
    }

    for (let i = this.domes.length - 1; i >= 0; i--) {
      const d = this.domes[i];
      d.life -= dt;
      if (d.life <= 0) {
        this.scene.remove(d.mesh);
        (d.mesh.material as THREE.Material).dispose();
        this.domes.splice(i, 1);
      } else {
        const p = 1 - d.life / d.maxLife;
        const ease = 1 - (1 - p) * (1 - p);
        d.mesh.scale.setScalar(d.startScale + (d.endScale - d.startScale) * ease);
        (d.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.36;
      }
    }

    for (let i = this.slashes.length - 1; i >= 0; i--) {
      const sl = this.slashes[i];
      sl.life -= dt;
      if (sl.life <= 0) {
        this.scene.remove(sl.mesh);
        (sl.mesh.material as THREE.Material).dispose();
        this.slashes.splice(i, 1);
      } else {
        const p = 1 - sl.life / sl.maxLife;
        sl.mesh.scale.setScalar(sl.startScale + (sl.endScale - sl.startScale) * p);
        sl.mesh.rotation.z += sl.spin * dt;
        (sl.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - p) * 0.95;
      }
    }

    for (let i = this.bursts.length - 1; i >= 0; i--) {
      const b = this.bursts[i];
      b.life -= dt;
      if (b.life <= 0) {
        this.scene.remove(b.mesh);
        (b.mesh.material as THREE.Material).dispose();
        this.bursts.splice(i, 1);
      } else {
        b.vy -= b.gravity * dt;
        b.mesh.position.x += b.vx * dt;
        b.mesh.position.y = Math.max(0.05, b.mesh.position.y + b.vy * dt);
        b.mesh.position.z += b.vz * dt;
        this.tmpDir.set(b.vx, b.vy, b.vz);
        const spd = this.tmpDir.length();
        if (spd > 0.05) {
          this.tmpDir.divideScalar(spd);
          b.mesh.quaternion.setFromUnitVectors(this.upVec, this.tmpDir);
        }
        const fade = b.life / b.maxLife;
        b.mesh.scale.set(b.baseScale * (0.5 + 0.5 * fade), Math.max(0.14, spd * 0.095 * b.baseScale), b.baseScale * (0.5 + 0.5 * fade));
        (b.mesh.material as THREE.MeshBasicMaterial).opacity = fade;
      }
    }

    for (let i = this.decals.length - 1; i >= 0; i--) {
      const d = this.decals[i];
      d.life -= dt;
      if (d.life <= 0) {
        this.scene.remove(d.mesh);
        (d.mesh.material as THREE.Material).dispose();
        this.decals.splice(i, 1);
      } else if (d.life < 1.2) {
        (d.mesh.material as THREE.MeshBasicMaterial).opacity = (d.life / 1.2) * 0.58;
      }
    }

    for (let i = this.smokes.length - 1; i >= 0; i--) {
      const s = this.smokes[i];
      s.life -= dt;
      if (s.life <= 0) {
        this.scene.remove(s.sprite);
        s.sprite.material.dispose();
        this.smokes.splice(i, 1);
      } else {
        const p = 1 - s.life / s.maxLife;
        s.sprite.position.y += s.rise * dt;
        s.sprite.scale.setScalar(s.startScale + (s.endScale - s.startScale) * p);
        s.sprite.material.opacity = (1 - p) * 0.55;
      }
    }
  }


  clear(): void {
    for (const t of this.tracers) {
      this.scene.remove(t.group);
      t.group.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mat = (obj as THREE.Mesh).material;
          if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
          else (mat as THREE.Material).dispose();
        }
      });
    }
    this.tracers = [];
    for (const l of this.lightnings) {
      this.scene.remove(l.line);
      l.line.geometry.dispose();
      (l.line.material as THREE.Material).dispose();
    }
    this.lightnings = [];
    for (const b of this.beams) {
      this.scene.remove(b.mesh);
      b.mesh.geometry.dispose();
      (b.mesh.material as THREE.Material).dispose();
    }
    this.beams = [];
    for (const r of this.rings) {
      this.scene.remove(r.mesh);
      (r.mesh.material as THREE.Material).dispose();
    }
    this.rings = [];
    for (const d of this.decals) {
      this.scene.remove(d.mesh);
      (d.mesh.material as THREE.Material).dispose();
    }
    this.decals = [];
    for (const b of this.bursts) {
      this.scene.remove(b.mesh);
      (b.mesh.material as THREE.Material).dispose();
    }
    this.bursts = [];
    for (const f of this.flashes) {
      this.scene.remove(f.sprite);
      f.sprite.material.dispose();
    }
    this.flashes = [];
    for (const dm of this.domes) {
      this.scene.remove(dm.mesh);
      (dm.mesh.material as THREE.Material).dispose();
    }
    this.domes = [];
    for (const sl of this.slashes) {
      this.scene.remove(sl.mesh);
      (sl.mesh.material as THREE.Material).dispose();
    }
    this.slashes = [];
    for (const sm of this.smokes) {
      this.scene.remove(sm.sprite);
      sm.sprite.material.dispose();
    }
    this.smokes = [];
  }
}
