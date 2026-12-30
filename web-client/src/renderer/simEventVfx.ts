import {
  BuildingKind,
  EVENT_STRIDE,
  Faction,
  ResourceKind,
  SimEventKind,
  UnitKind,
  TURRET_SHOT_BASTION,
  TURRET_SHOT_SENTINEL,
  TURRET_SHOT_SPINE,
} from '../simBridge';
import { factionForUnitKind } from './config';
import type { AxiomForgeRig } from './types';
import type { VfxTextureCache } from './vfxTextures';
import type { VfxCallbacks, VfxSystem } from './vfxSystem';
import { decodeT3Source } from './t3Vfx';

export function ingestSimEvents(
  vfx: VfxSystem,
  textures: VfxTextureCache,
  callbacks: VfxCallbacks,
  data: Float32Array,
  count: number,
  getTerrainZ: (x: number, y: number) => number,
): void {
  const getLastBuildings = () => (callbacks.getLastBuildings ? callbacks.getLastBuildings() : new Map());
  const getBuildingVisuals = () => (callbacks.getBuildingVisuals ? callbacks.getBuildingVisuals() : new Map());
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
        if (uk === TURRET_SHOT_SENTINEL) {
          vfx.t3.spawnObeliskShot(x, y, z0, tx, ty, z1);
          vfx.spawnRailBeam(x, z0 + 1.55, y, tx, z1 + 0.55, ty, 0x62f4ff);
          vfx.triggerLight(x, z0 + 1.6, y, 0x52f4ff, 3.6, 0.16);
          continue;
        }
        if (uk === TURRET_SHOT_BASTION) {
          vfx.spawnFlashSprite(x, z0 + 1.05, y, 0xffe2a0, 0.38, 1.45, 0.12);
          vfx.spawnFlashSprite(x, z0 + 1.12, y, 0xff9a32, 0.22, 0.9, 0.08);
          vfx.triggerLight(x, z0 + 1.15, y, 0xffc45a, 3.2, 0.1);
          callbacks.addScreenShake(0.03);
          continue;
        }
        if (uk === TURRET_SHOT_SPINE) {
          vfx.spawnFlashSprite(x, z0 + 1.35, y, 0xd45aff, 0.32, 1.2, 0.14);
          vfx.spawnSmokePuff(x, z0 + 1.2, y, 0x7a2cff, 0.24, 0.75, 0.22, 0.35);
          vfx.triggerLight(x, z0 + 1.4, y, 0xd45aff, 2.6, 0.12);
          continue;
        }
        const faction = factionForUnitKind(uk);
        if (uk === UnitKind.Ranger) {
          vfx.spawnFlashSprite(x, z0 + 0.68, y, 0xfff1c8, 0.22, 0.95, 0.08);
          vfx.spawnTracer(x, z0 + 0.65, y, tx, z1 + 0.55, ty, 0xffc45a, 0.11, 1.0);
          vfx.triggerLight(x, z0 + 0.8, y, 0xffc45a, 2.2, 0.07);
        } else if (uk === UnitKind.Aegis) {
          vfx.spawnFlashSprite(x, z0 + 0.72, y, 0xffe2a0, 0.32, 1.35, 0.10);
          const dx = tx - x;
          const dz = ty - y;
          const len = Math.max(0.01, Math.hypot(dx, dz));
          const px = (-dz / len) * 0.42;
          const pz = (dx / len) * 0.42;
          for (const s of [-1, 0, 1]) {
            vfx.spawnTracer(x, z0 + 0.66, y, tx + px * s, z1 + 0.52, ty + pz * s, s === 0 ? 0xfff0c0 : 0xffb24a, 0.12, 1.25);
          }
          vfx.triggerLight(x, z0 + 0.85, y, 0xffcc66, 2.8, 0.09);
        } else if (uk === UnitKind.NyxLasher) {
          vfx.spawnSlashArc(x, z0 + 0.62, y, tx, z1 + 0.55, ty, 0xe84aff, 1.25, 0.19);
          vfx.spawnSparkBurst(tx, z1 + 0.5, ty, 0x2df5c8, 5, 3.6, 10, 0.9);
          vfx.spawnSmokePuff(tx, z1 + 0.42, ty, 0x7a2cff, 0.28, 0.72, 0.28, 0.35);
        } else if (uk === UnitKind.MawLeviathan) {
          vfx.spawnSlashArc(x, z0 + 0.82, y, tx, z1 + 0.6, ty, 0xff3ab8, 1.95, 0.24);
          vfx.spawnRing(tx, z1, ty, 1.65, 0xff42b8, 0.28);
          vfx.spawnSparkBurst(tx, z1 + 0.55, ty, 0xd45aff, 10, 5.2, 12, 1.2);
          vfx.spawnSmokePuff(tx, z1 + 0.5, ty, 0x8a2cff, 0.4, 1.15, 0.34, 0.28);
          vfx.triggerLight(tx, z1 + 0.9, ty, 0xff3ab8, 3.4, 0.16);
          callbacks.addScreenShake(0.045);
        } else if (uk === UnitKind.RazorMite) {
          vfx.spawnLightningArc(x, z0 + 0.35, y, tx, z1 + 0.45, ty, 0x4ef6ff, 0.10);
          vfx.spawnSparkBurst(tx, z1 + 0.42, ty, 0x72ffff, 3, 2.8, 12, 0.65);
        } else if (uk === UnitKind.VesperSlinger) {
          vfx.spawnFlashSprite(x, z0 + 0.78, y, 0xd45aff, 0.28, 1.15, 0.14);
          vfx.spawnSmokePuff(x, z0 + 0.7, y, 0x2df5c8, 0.22, 0.7, 0.22, 0.4);
          vfx.triggerLight(x, z0 + 0.85, y, 0xd45aff, 2.2, 0.12);
        } else if (uk === UnitKind.Vulcan) {
          vfx.t3.spawnVulcanShot(x, y, z0, tx, ty);
          vfx.triggerLight(x, z0 + 1.15, y, 0xffb24a, 3.6, 0.16);
          callbacks.addScreenShake(0.04);
        } else if (uk === UnitKind.Argus) {
          vfx.t3.spawnArgusShot(x, y, z0, tx, ty, z1);
          vfx.triggerLight(x, z0 + 0.85, y, 0xffc45a, 2.6, 0.08);
        } else if (uk === UnitKind.NaniteWeaver) {
          vfx.t3.spawnWeaverShot(x, y, z0, tx, ty, z1);
          vfx.triggerLight(x, z0 + 0.85, y, 0x52f4ff, 2.4, 0.12);
        } else if (uk === UnitKind.PrismObelisk) {
          vfx.t3.spawnObeliskShot(x, y, z0, tx, ty, z1);
          vfx.triggerLight(x, z0 + 1.4, y, 0x52f4ff, 3.8, 0.16);
        } else if (uk === UnitKind.SanctumWarden) {
          vfx.spawnFlashSprite(x, z0 + 0.62, y, 0xdffaff, 0.28, 1.15, 0.11);
          vfx.spawnHexRipple(x, z0 + 0.18, y, 0.92, 0x52f4ff, 0.22);
          vfx.spawnLightningArc(x, z0 + 0.48, y, tx, z1 + 0.5, ty, 0x9af8ff, 0.14);
          vfx.spawnHexRipple(tx, z1 + 0.16, ty, 0.64, 0x62f4ff, 0.18);
          vfx.triggerLight(x, z0 + 0.7, y, 0x52f4ff, 2.8, 0.11);
        } else if (uk === UnitKind.VeilCantor) {
          vfx.t3.spawnCantorShot(x, y, z0, tx, ty, z1);
          vfx.triggerLight(x, z0 + 1.2, y, 0x2df5c8, 2.8, 0.12);
        } else if (uk === UnitKind.UmbraBombard) {
          vfx.t3.spawnBombardShot(x, y, z0);
          vfx.triggerLight(x, z0 + 1.05, y, 0xd45aff, 3.6, 0.15);
          callbacks.addScreenShake(0.038);
        } else if (faction === Faction.Axiom) {
          vfx.spawnFlashSprite(x, z0 + 0.72, y, 0x9af8ff, 0.24, 1.05, 0.11);
          vfx.spawnHexRipple(x, z0 + 0.45, y, 0.68, 0x52f4ff, 0.18);
          vfx.triggerLight(x, z0 + 0.85, y, 0x52f4ff, 2.0, 0.09);
        } else if (faction === Faction.Vanguard) {
          vfx.spawnFlashSprite(x, z0 + 0.62, y, 0xffe2a0, 0.2, 0.85, 0.08);
          vfx.spawnTracer(x, z0 + 0.58, y, tx, z1 + 0.5, ty, 0xffc45a, 0.10, 0.9);
        } else {
          vfx.spawnFlashSprite(x, z0 + 0.58, y, 0x2df5c8, 0.2, 0.8, 0.1);
          vfx.spawnTracer(x, z0 + 0.55, y, tx, z1 + 0.5, ty, 0x2df5c8, 0.10, 0.9);
        }
        callbacks.triggerAttackFromEvent(team, x, y, uk, tx, ty);
      } else if (kind === SimEventKind.RailBeam) {
        vfx.spawnRailBeam(x, rad, y, tx, z1 + 0.6, ty, 0xffc45a);
        vfx.spawnSmokeTrail(x, rad, y, tx, z1 + 0.55, ty, 0x8a8478, 5);
        vfx.triggerLight(x, rad + 0.6, y, 0xffc45a, 5.2, 0.26);
        callbacks.addScreenShake(0.10);
        callbacks.triggerAttackFromEvent(team, x, y, UnitKind.Valkyrie, tx, ty);
      } else if (kind === SimEventKind.HitImpact) {
        vfx.spawnFactionHitImpact(callbacks.getFactionForTeam(team), x, z0, y);
      } else if (kind === SimEventKind.SplashExplosion) {
        const srcKind = decodeT3Source(data[off + 7]);
        if (srcKind === UnitKind.Vulcan) {
          vfx.t3.spawnVulcanImpact(x, z0, y, rad);
          vfx.triggerLight(x, z0 + 1.0, y, 0xff9a32, 5.2, 0.3);
          callbacks.addScreenShake(0.07);
        } else if (srcKind === UnitKind.UmbraBombard) {
          vfx.t3.spawnBombardImpact(x, z0, y, rad);
          vfx.triggerLight(x, z0 + 0.9, y, 0xff4ad4, 4.8, 0.28);
          callbacks.addScreenShake(0.055);
        } else if (srcKind === UnitKind.PrismObelisk) {
          vfx.triggerLight(x, z0 + 0.8, y, 0x52f4ff, 3.6, 0.2);
        } else if (srcKind === UnitKind.VeilCantor) {
          vfx.t3.spawnCantorImpact(x, z0, y, rad);
          vfx.triggerLight(x, z0 + 0.7, y, 0x2df5c8, 2.8, 0.18);
        } else {
        const faction = callbacks.getFactionForTeam(team);
        if (faction === Faction.Vanguard) {
          vfx.spawnFlashSprite(x, z0 + 0.45, y, 0xfff1c8, 0.45, rad * 1.45, 0.18);
          vfx.spawnFlashSprite(x, z0 + 0.55, y, 0xff9a32, 0.6, rad * 2.1, 0.30);
          vfx.spawnChevronPulse(x, z0, y, rad * 1.25, 0xffb24a, 0.38);
          vfx.spawnScorchDecal(x, z0, y, rad * 0.85, 0x3a2414);
          vfx.spawnSparkBurst(x, z0 + 0.42, y, 0xffc45a, 14, 5.8, 12, 1.25);
          vfx.spawnSmokePuff(x, z0 + 0.55, y, 0x3a342c, 0.5, 1.4, 0.55, 0.45);
          vfx.triggerLight(x, z0 + 1.0, y, 0xff9a32, 4.8, 0.28);
        } else if (faction === Faction.Axiom) {
          vfx.spawnFlashSprite(x, z0 + 0.45, y, 0xffffff, 0.4, rad * 1.3, 0.16);
          vfx.spawnFlashSprite(x, z0 + 0.55, y, 0x52f4ff, 0.55, rad * 1.9, 0.26);
          vfx.spawnHexRipple(x, z0, y, rad * 1.25, 0x52f4ff, 0.4);
          vfx.spawnHexRipple(x, z0 + 0.12, y, rad * 0.82, 0xffd15c, 0.3);
          vfx.spawnSparkBurst(x, z0 + 0.42, y, 0x7dffe8, 12, 5.2, 12, 1.1);
          vfx.triggerLight(x, z0 + 1.0, y, 0x52f4ff, 4.8, 0.28);
        } else {
          const col = 0x2df5c8;
          vfx.spawnFlashSprite(x, z0 + 0.45, y, 0xffffff, 0.45, rad * 1.45, 0.18);
          vfx.spawnFlashSprite(x, z0 + 0.55, y, col, 0.6, rad * 2.1, 0.30);
          vfx.spawnRing(x, z0, y, rad * 1.25, col, 0.38);
          vfx.spawnRing(x, z0 + 0.12, y, rad * 0.85, 0xd44aff, 0.28);
          vfx.spawnScorchDecal(x, z0, y, rad * 0.85, 0x243b2f);
          vfx.spawnSparkBurst(x, z0 + 0.42, y, col, 14, 5.8, 12, 1.25);
          vfx.spawnSmokePuff(x, z0 + 0.5, y, 0x7a2cff, 0.42, 1.25, 0.42, 0.32);
          vfx.triggerLight(x, z0 + 1.0, y, col, 4.8, 0.28);
        }
        }
      } else if (kind === SimEventKind.EmpPulse) {
        const empVal = data[off + 7];
        if (Math.round(empVal) === 6) {
          vfx.t3.spawnArgusFaraday(x, z0, y, rad);
          vfx.triggerLight(x, z0 + 1.2, y, 0xffb24a, 6.0, 0.38);
          callbacks.addScreenShake(0.08);
        } else {
        vfx.t3.spawnWeaverEmp(x, z0, y, rad);
        vfx.spawnEnergyDome(x, z0 + 0.15, y, rad * 1.05, 0x4ce8ff, 0.42);
        vfx.spawnFlashSprite(x, z0 + 0.9, y, 0xdffaff, 0.6, rad * 2.0, 0.24);
        vfx.triggerLight(x, z0 + 1.2, y, 0x4ce8ff, 6.2, 0.36);
        callbacks.addScreenShake(0.11);
        }
      } else if (kind === SimEventKind.BioNova) {
        vfx.spawnEnergyDome(x, z0 + 0.15, y, rad * 1.02, 0xff3ab8, 0.44);
        vfx.spawnFlashSprite(x, z0 + 0.8, y, 0x2df5c8, 0.6, rad * 2.2, 0.28);
        vfx.spawnRing(x, z0, y, rad * 1.28, 0xff3ab8, 0.48);
        vfx.spawnRing(x, z0 + 0.2, y, rad * 0.82, 0x2df5c8, 0.36);
        vfx.spawnScorchDecal(x, z0, y, rad * 0.92, 0x35144a);
        vfx.spawnSparkBurst(x, z0 + 0.5, y, 0xff3ab8, 22, 6.8, 12, 1.35);
        vfx.spawnSparkBurst(x, z0 + 0.4, y, 0x2df5c8, 12, 5.0, 9, 1.1);
        vfx.spawnSmokePuff(x, z0 + 0.55, y, 0x8a2cff, 0.55, 1.6, 0.5, 0.3);
        vfx.triggerLight(x, z0 + 1.2, y, 0xff3ab8, 6.4, 0.38);
        callbacks.addScreenShake(0.13);
      } else if (kind === SimEventKind.UnitDied) {
        const diedKind = Math.round(data[off + 7] ?? -1);
        const faction =
          diedKind >= UnitKind.Ranger && diedKind <= UnitKind.UmbraBombard
            ? factionForUnitKind(diedKind)
            : callbacks.getFactionForTeam(team);
        vfx.spawnFactionDeath(faction, x, tx, y, rad);
      } else if (kind === SimEventKind.DashOrBuff) {
        const abilityVal = Math.round(data[off + 7] ?? 0);
        if (abilityVal === 5) {
          vfx.t3.spawnVulcanShot(x, y, z0, x, y);
          vfx.spawnChevronPulse(x, z0, y, rad * 1.2, 0xffb24a, 0.4);
        } else if (abilityVal === 7) {
          vfx.t3.spawnObeliskFocus(x, z0, y);
        } else if (abilityVal === 8) {
          vfx.t3.spawnWardenSanctuary(x, z0, y, rad);
          vfx.triggerLight(x, z0 + 1.1, y, 0x52f4ff, 5.4, 0.4);
        } else if (abilityVal === 9) {
          vfx.t3.spawnChoirResonance(x, z0, y, rad);
          vfx.triggerLight(x, z0 + 1.2, y, 0xd45aff, 5.0, 0.4);
        } else if (abilityVal === 10) {
          vfx.t3.spawnBombardShot(x, y, z0);
          vfx.spawnMappedPulse(x, z0, y, rad * 1.15, 0xd45aff, 0.4, textures.getVfxMyceliumTex());
        } else {
        vfx.spawnRing(x, z0, y, rad * 1.15, 0x5be3ff, 0.32);
        vfx.spawnFlashSprite(x, z0 + 0.5, y, 0x5be3ff, 0.28, 1.25, 0.18);
        if (x !== tx || y !== ty) {
          vfx.spawnTracer(x, z0 + 0.5, y, tx, z1 + 0.5, ty, 0x5be3ff, 0.20, 1.9);
        }
        }
      } else if (kind === SimEventKind.PounceOrShift) {
        vfx.spawnRing(x, z0, y, 1.15, 0xd45aff, 0.32);
        vfx.spawnRing(tx, z1, ty, 1.25, 0x2df5c8, 0.32);
        vfx.spawnFlashSprite(tx, z1 + 0.45, ty, 0xd45aff, 0.28, 1.4, 0.18);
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
          vfx.spawnTracer(x, z0 + 0.55, y, tx, z1 + 0.65, ty, col, 0.22);
          vfx.spawnSparkBurst(tx, z1 + 0.55, ty, col, 3, 2.2, 10);
        } else if (faction === Faction.Vanguard) {
          // Vanguard Scavenger Rig: mechanical drill / siphon bell / Faraday pincer
          if (resKind === ResourceKind.Alloy) {
            vfx.spawnSparkBurst(tx, z1 + 0.48, ty, 0xffa834, 7, 3.8, 12);
            vfx.triggerLight(tx, z1 + 0.55, ty, 0x32e6ff, 2.2, 0.14);
          } else if (resKind === ResourceKind.Flux) {
            vfx.spawnRing(tx, z1 + 0.28, ty, 0.85, 0x4ceeff, 0.42);
            vfx.spawnSparkBurst(tx, z1 + 0.55, ty, 0x32e6ff, 4, 1.8, 9);
          } else {
            vfx.triggerLight(tx, z1 + 0.75, ty, 0x32e6ff, 2.0, 0.12);
            vfx.spawnSparkBurst(tx, z1 + 0.72, ty, 0xe04dff, 5, 2.6, 11);
          }
        } else if (faction === Faction.Axiom) {
          // Axiom Fabricator Drone: laser lattice / induction vortex / harmonic resonance
          if (resKind === ResourceKind.Alloy) {
            vfx.spawnSparkBurst(tx, z1 + 0.48, ty, 0xffc44d, 4, 1.5, 9);
            vfx.triggerLight(tx, z1 + 0.48, ty, 0x32e6ff, 1.4, 0.12);
          } else if (resKind === ResourceKind.Flux) {
            vfx.spawnRing(tx, z1 + 0.22, ty, 0.75, 0x32e6ff, 0.38);
            vfx.spawnRing(tx, z1 + 0.55, ty, 0.52, 0x72f2ff, 0.34);
            vfx.spawnTracer(tx, z1 + 0.22, ty, tx, z1 + 1.42, ty, 0x32e6ff, 0.32);
          } else {
            vfx.spawnSparkBurst(tx, z1 + 1.10, ty, 0xe04dff, 3, 1.4, 8);
            vfx.spawnSparkBurst(tx, z1 + 0.85, ty, 0x42ecff, 2, 1.2, 8);
          }
        } else if (faction === Faction.Xenovir) {
          // Xenovir Spore Forager: corrosive acid / gill-vent siphon / bio-harmonic tendrils
          if (resKind === ResourceKind.Alloy) {
            vfx.spawnRing(tx, z1 + 0.18, ty, 0.62, 0x28f0c8, 0.40);
            vfx.spawnSparkBurst(tx, z1 + 0.42, ty, 0xffaa2b, 5, 2.1, 11);
          } else if (resKind === ResourceKind.Flux) {
            vfx.spawnTracer(tx, z1 + 0.22, ty, tx, z1 + 0.92, ty, 0x30e8ff, 0.30);
            vfx.spawnSparkBurst(tx, z1 + 0.88, ty, 0xd85eff, 3, 1.8, 10);
            vfx.spawnSparkBurst(tx, z1 + 0.80, ty, 0x32e6ff, 3, 1.8, 9);
          } else {
            vfx.spawnTracer(x, z0 + 0.52, y + 0.12, tx, z1 + 0.85, ty, 0xe04dff, 0.32);
            vfx.spawnTracer(x, z0 + 0.52, y - 0.12, tx, z1 + 0.68, ty, 0xaa44ff, 0.28);
            vfx.spawnRing(x, z0 + 0.22, y, 0.85, 0xe04dff, 0.36);
          }
        }
      } else if (kind === SimEventKind.BuildingPlaced) {
        const faction = callbacks.getFactionForTeam(team);
        const col = textures.selectionColorForFaction(faction);
        if (faction === Faction.Axiom) vfx.spawnHexRipple(x, z0, y, rad * 1.4, col, 0.42);
        else if (faction === Faction.Vanguard) vfx.spawnChevronPulse(x, z0, y, rad * 1.4, col, 0.42);
        else vfx.spawnMappedPulse(x, z0, y, rad * 1.45, col, 0.42, textures.getVfxMyceliumTex());
        vfx.triggerLight(x, z0 + 1.0, y, col, 4.0, 0.25);
      } else if (kind === SimEventKind.UnitTrained) {
        const faction = callbacks.getFactionForTeam(team);
        const col = textures.selectionColorForFaction(faction);
        if (faction === Faction.Axiom) {
          vfx.spawnHexRipple(x, z0 + 0.08, y, rad * 1.85, 0x42eeff, 0.45);
          vfx.spawnRing(x, z0 + 0.45, y, rad * 1.35, 0xffd875, 0.42);
          vfx.spawnSparkBurst(x, z0 + 0.55, y, 0xffd875, 10, 2.4, 12, 0.65);
          vfx.triggerLight(x, z0 + 1.0, y, 0x42eeff, 4.5, 0.28);
          let bestForge: AxiomForgeRig | undefined;
          let bestDist = Infinity;
          for (const b of getLastBuildings().values()) {
            if (b.team !== team || b.kind !== BuildingKind.SingularityForge) continue;
            const d = Math.hypot(x - b.x, y - b.y);
            if (d <= b.radius * 1.25 && d < bestDist) {
              const rig = getBuildingVisuals().get(b.id)?.forgeRig;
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
          vfx.spawnChevronPulse(x, z0 + 0.06, y, rad * 1.7, 0xff9d2e, 0.42);
          vfx.spawnSmokePuff(x - rad * 0.45, z0 + 0.25, y, 0xdce6f2, 0.22, 0.68, 0.55, 0.45);
          vfx.spawnSmokePuff(x + rad * 0.45, z0 + 0.25, y, 0xdce6f2, 0.22, 0.68, 0.55, 0.45);
          vfx.triggerLight(x, z0 + 0.9, y, 0xff9d2e, 3.8, 0.24);
        } else {
          vfx.spawnMappedPulse(x, z0 + 0.06, y, rad * 1.8, 0xe84aff, 0.48, textures.getVfxMyceliumTex());
          vfx.spawnSmokePuff(x, z0 + 0.45, y, 0x4cf2ff, 0.26, 0.85, 0.58, 0.42);
          vfx.spawnSparkBurst(x, z0 + 0.55, y, 0xe84aff, 12, 2.2, 10, 0.72);
        }
        void col;
      }
    }
}

