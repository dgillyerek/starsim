import * as THREE from 'three';
import { getPlateAtlases } from './plateAtlases';

export const PLATE_TEXTURE_PATHS = {
  muzzleWarm: '/assets/vfx/plates/muzzle_warm.png',
  muzzleAegis: '/assets/vfx/plates/muzzle_aegis.png',
  muzzleCyan: '/assets/vfx/plates/muzzle_cyan.png',
  shotgunSpread: '/assets/vfx/plates/shotgun_spread.png',
  railBolt: '/assets/vfx/plates/rail_bolt.png',
  thrusterBlue: '/assets/vfx/plates/thruster_blue.png',
  smokePuff: '/assets/vfx/plates/smoke_puff.png',
  hexShield: '/assets/vfx/plates/hex_shield.png',
  clawTrail: '/assets/vfx/plates/claw_trail.png',
  plasmaCyan: '/assets/vfx/plates/plasma_cyan.png',
  plasmaCyanB: '/assets/vfx/plates/plasma_cyan_b.png',
  impactCyan: '/assets/vfx/plates/impact_cyan.png',
  impactCyanB: '/assets/vfx/plates/impact_cyan_b.png',
  mawRing: '/assets/vfx/plates/maw_ring.png',
  mawBeam: '/assets/vfx/plates/maw_beam.png',
  goldOrbit: '/assets/vfx/plates/gold_orbit.png',
  lightningBolt: '/assets/vfx/plates/lightning_bolt.png',
  crackAxiom: '/assets/vfx/plates/crack_axiom.png',
  crackTessera: '/assets/vfx/plates/crack_tessera.png',
  bastionMuzzle: '/assets/vfx/plates/bastion_muzzle.png',
  bastionBeam: '/assets/vfx/plates/bastion_beam.png',
  bastionImpact: '/assets/vfx/plates/bastion_impact.png',
  sentinelBeam: '/assets/vfx/plates/sentinel_beam.png',
  sentinelImpact: '/assets/vfx/plates/sentinel_impact.png',
  spinePlasma: '/assets/vfx/plates/spine_plasma.png',
  spineImpact: '/assets/vfx/plates/spine_impact.png',
  statusArc: '/assets/vfx/plates/status_arc.png',
  statusSlow: '/assets/vfx/plates/status_slow.png',
  statusHex: '/assets/vfx/plates/status_hex.png',
  statusGold: '/assets/vfx/plates/status_gold.png',
  obeliskBeam: '/assets/vfx/plates/obelisk_beam.png',
  obeliskImpact: '/assets/vfx/plates/obelisk_impact.png',
  sanctuaryDome: '/assets/vfx/plates/sanctuary_dome.png',
  weaverBlade: '/assets/vfx/plates/weaver_blade.png',
  weaverRings: '/assets/vfx/plates/weaver_rings.png',
  vulcanMuzzle: '/assets/vfx/plates/vulcan_muzzle.png',
  vulcanSmoke: '/assets/vfx/plates/vulcan_smoke.png',
  vulcanFire: '/assets/vfx/plates/vulcan_fire.png',
  vulcanImpact: '/assets/vfx/plates/vulcan_impact.png',
  argusDome: '/assets/vfx/plates/argus_dome.png',
  argusMuzzle: '/assets/vfx/plates/argus_muzzle.png',
  bombardPlasma: '/assets/vfx/plates/bombard_plasma.png',
  bombardImpact: '/assets/vfx/plates/bombard_impact.png',
  cantorRings: '/assets/vfx/plates/cantor_rings.png',
  cantorBeam: '/assets/vfx/plates/cantor_beam.png',
  starburstCyan: '/assets/vfx/plates/starburst_cyan.png',
  fireBurst: '/assets/vfx/plates/fire_burst.png',
} as const;

export type PlateTextureKey = keyof typeof PLATE_TEXTURE_PATHS;

export class PlateTextureCache {
  private readonly loader = new THREE.TextureLoader();
  private readonly textures = new Map<PlateTextureKey, THREE.Texture>();
  private ready = false;
  private pending: Promise<void> | null = null;

  load(): Promise<void> {
    if (this.pending) return this.pending;
    const entries = Object.entries(PLATE_TEXTURE_PATHS) as [PlateTextureKey, string][];
    this.pending = Promise.all(
      entries.map(
        ([key, path]) =>
          new Promise<void>((resolve) => {
            this.loader.load(
              path,
              (tex) => {
                tex.colorSpace = THREE.SRGBColorSpace;
                tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
                tex.needsUpdate = true;
                this.textures.set(key, tex);
                resolve();
              },
              undefined,
              () => resolve(),
            );
          }),
      ),
    )
      .then(() => getPlateAtlases().load())
      .then(() => {
        this.ready = true;
      });
    return this.pending;
  }

  get(key: PlateTextureKey): THREE.Texture | undefined {
    return this.textures.get(key);
  }

  isReady(): boolean {
    return this.ready;
  }
}

let shared: PlateTextureCache | null = null;

export function getPlateTextures(): PlateTextureCache {
  if (!shared) {
    shared = new PlateTextureCache();
    void shared.load();
  }
  return shared;
}
