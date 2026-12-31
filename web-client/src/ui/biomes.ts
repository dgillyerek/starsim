export type BiomeId = 'sector09' | 'mars' | 'preserve' | 'biobloom';

export interface BiomeDef {
  id: BiomeId;
  label: string;
  kicker: string;
  skyUrl: string;
  plateUrl: string;
  skyYaw: number;
  fogColor: number;
  fogDensity: number;
  sunColor: number;
  sunIntensity: number;
  hemiSky: number;
  hemiGround: number;
  hemiIntensity: number;
  rimColor: number;
  rimIntensity: number;
  dustColor: number;
  mistA: [number, number, number];
  mistB: [number, number, number];
}

export const BIOMES: Record<BiomeId, BiomeDef> = {
  sector09: {
    id: 'sector09',
    label: 'Sector 09',
    kicker: 'Orbital Relay Basin',
    skyUrl: '/assets/textures/sector09/sector09_skybox.png',
    plateUrl: '/assets/textures/sector09/sector09_skybox.png',
    skyYaw: Math.PI * 0.5,
    fogColor: 0x192238,
    fogDensity: 0.0038,
    sunColor: 0xd4e4ff,
    sunIntensity: 1.58,
    hemiSky: 0x7f9ad0,
    hemiGround: 0x10141e,
    hemiIntensity: 0.3,
    rimColor: 0x78a4ee,
    rimIntensity: 0.84,
    dustColor: 0x7acbff,
    mistA: [126, 152, 186],
    mistB: [84, 198, 240],
  },
  mars: {
    id: 'mars',
    label: 'Ares Prime',
    kicker: 'Vanguard · Mars',
    skyUrl: '/assets/textures/biomes/mars_skybox.png',
    plateUrl: '/assets/concept/env/biome_mars_ares_prime_skybox.jpg',
    skyYaw: 0,
    fogColor: 0xc9a090,
    fogDensity: 0.0034,
    sunColor: 0xffc4a0,
    sunIntensity: 1.46,
    hemiSky: 0xd4a090,
    hemiGround: 0x3a241c,
    hemiIntensity: 0.4,
    rimColor: 0xff9a78,
    rimIntensity: 0.58,
    dustColor: 0xe0a888,
    mistA: [176, 122, 98],
    mistB: [214, 150, 112],
  },
  preserve: {
    id: 'preserve',
    label: 'Earth Preserve',
    kicker: 'Axiom · Earth',
    skyUrl: '/assets/textures/biomes/preserve_skybox.png',
    plateUrl: '/assets/concept/env/biome_earth_preserve_skybox.jpg',
    skyYaw: 0,
    fogColor: 0xb7c4c8,
    fogDensity: 0.0032,
    sunColor: 0xffe2b8,
    sunIntensity: 1.52,
    hemiSky: 0x8eb4d4,
    hemiGround: 0x1a2430,
    hemiIntensity: 0.34,
    rimColor: 0x9ec8ee,
    rimIntensity: 0.72,
    dustColor: 0xb8d4ee,
    mistA: [132, 158, 184],
    mistB: [168, 196, 214],
  },
  biobloom: {
    id: 'biobloom',
    label: 'BioBloom Trench',
    kicker: 'Xenovir · Living Chorus',
    skyUrl: '/assets/textures/biomes/biobloom_skybox.png',
    plateUrl: '/assets/concept/env/biome_biobloom_trench_skybox.jpg',
    skyYaw: Math.PI * 0.5,
    fogColor: 0x2a3848,
    fogDensity: 0.0042,
    sunColor: 0x88d0e8,
    sunIntensity: 0.88,
    hemiSky: 0x4a6a88,
    hemiGround: 0x120818,
    hemiIntensity: 0.44,
    rimColor: 0xc060e0,
    rimIntensity: 0.58,
    dustColor: 0x66e0d8,
    mistA: [48, 72, 96],
    mistB: [72, 196, 188],
  },
};

export const BIOME_ORDER: BiomeId[] = ['sector09', 'mars', 'preserve', 'biobloom'];

export function parseBiomeId(raw: string | null | undefined): BiomeId {
  const v = (raw || '').toLowerCase();
  if (v === 'mars' || v === 'ares' || v === 'ares_prime') return 'mars';
  if (v === 'preserve' || v === 'earth' || v === 'earth_preserve') return 'preserve';
  if (v === 'biobloom' || v === 'trench' || v === 'bio') return 'biobloom';
  return 'sector09';
}

export function biomeForFaction(faction: number): BiomeId {
  if (faction === 1) return 'preserve';
  if (faction === 2) return 'biobloom';
  return 'mars';
}
