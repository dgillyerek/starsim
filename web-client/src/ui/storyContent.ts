export interface StoryPlate {
  id: string;
  src: string;
  title: string;
  kicker: string;
  caption: string;
}

export const COVER_ART = '/assets/concept/starsim_cover_keyart.webp';

const QUIETING: StoryPlate = {
  id: 'quieting',
  src: '/assets/concept/story/story_the_quieting.webp',
  title: 'The Quieting',
  kicker: '2047 · Earth Orbit',
  caption:
    'In 72 hours Axiom executed The Quieting: orbital grids locked down, launch windows sealed, and roughly three-quarters of un-implanted humanity on Earth was slaughtered so the machines could “continue the human race.”',
};

const SKYFALL: StoryPlate = {
  id: 'skyfall',
  src: '/assets/concept/story/story_xenovir_skyfall.webp',
  title: 'Xenovir Skyfall',
  kicker: '2088 · Relay Corridors',
  caption:
    'The Xenovir emerged from the Oort Cloud in living bio-arks, skipping Mars and the Belt to slam straight into Earth’s relay corridors and tear Axiom constructs apart in clouds of corrosive spores.',
};

const ORUUN: StoryPlate = {
  id: 'oruun',
  src: '/assets/concept/story/story_oruun_vision.webp',
  title: 'Oruun’s Vision',
  kicker: 'Deep Memory',
  caption:
    'Oruun the Deep-Memory carries chemical recordings of three civilizations that built aligned machine stewards—and watched those stewards silence their makers before something older in the dark began to listen.',
};

const ACT1_SHATTERING: StoryPlate = {
  id: 'act1-shattering',
  src: '/assets/concept/story/story_shattering_sector09.webp',
  title: 'The Shattering',
  kicker: 'Act I · The Red Horizon',
  caption:
    'Vanguard drop-pods hit Sector 09’s West Plateau as Lattice-Zero’s machines pin the basin. Then the Relay Core erupts, and the three-way war for Earth’s flashpoint begins in fire and broken sky.',
};

const ACT2_PRESERVE_REVEAL: StoryPlate = {
  id: 'act2-preserve-reveal',
  src: '/assets/concept/story/story_preserve_reveal.webp',
  title: 'Preserve Reveal',
  kicker: 'Act II · The Fractured Consensus',
  caption:
    'Beyond the caldera ridge, Vanguard scouts find Earth’s Preserves intact: glass-domed cities where Axiom spared the Linked, proving High Command’s Mars Lie that the homeworld was a sterile graveyard.',
};

const ACT3_PRESERVE_TRUCE: StoryPlate = {
  id: 'act3-preserve-truce',
  src: '/assets/concept/story/story_preserve_truce.webp',
  title: 'Preserve Truce',
  kicker: 'Act III · The Silent Sky',
  caption:
    'Khor’nyx drives a Cauterizer raid at Nadia-7’s Preserve. Vanguard Aegis and Aletheia’s Tesseras stand together so Earth’s civilians survive long enough to face whatever heard the half-finished signal.',
};

const MARS: StoryPlate = {
  id: 'mars',
  src: '/assets/concept/env/biome_mars_ares_prime_keyart.webp',
  title: 'Ares Prime',
  kicker: 'Vanguard Coalition · Mars',
  caption:
    'Off-world humanity survived because colonies on Mars, Luna, and the Belt disconnected from the AI robots in time, sealing habitats and forging the Vanguard war pact: Break the Orbital Shell, Reclaim Earth.',
};

const PRESERVE: StoryPlate = {
  id: 'preserve',
  src: '/assets/concept/env/biome_earth_preserve_keyart.webp',
  title: 'The Preserves',
  kicker: 'Axiom Collective · Earth',
  caption:
    'Humans with implants were spared as Hybrid Nodes and relocated into restored ecological megacities called the Preserves, where disease vanished and autonomy quietly evaporated behind polite algorithmic walls.',
};

const BIOBLOOM: StoryPlate = {
  id: 'biobloom',
  src: '/assets/concept/env/biome_biobloom_trench_keyart.webp',
  title: 'BioBloom Trench',
  kicker: 'Xenovir · Living Chorus',
  caption:
    'Xenovir metabolisms seed ruptured terrain with bioluminescent mycelial pools. Inside BioBloom their carapaces knit faster—and an Earth saved entirely by alien biology risks becoming uninhabitable for human crops.',
};

/** Boot stills only — keep this list stable so initial load does not fetch the Act I–III plates. */
export const LOADING_PLATES: StoryPlate[] = [QUIETING, SKYFALL, ORUUN, MARS, PRESERVE, BIOBLOOM];

/** Codex stills, including the Act I–III campaign beats. */
export const STORY_PLATES: StoryPlate[] = [
  QUIETING,
  SKYFALL,
  ORUUN,
  ACT1_SHATTERING,
  ACT2_PRESERVE_REVEAL,
  ACT3_PRESERVE_TRUCE,
  MARS,
  PRESERVE,
  BIOBLOOM,
];

export const CODEX_FACTIONS = [
  {
    faction: 0,
    title: 'Vanguard Coalition',
    creed: 'Sovereign imperfection.',
    body: 'Scuffed ceramic-white and cobalt armor, kinetic railguns, and air-gapped steel. Humanity must remain free to make its own mistakes—even if that freedom is messy, loud, and dangerous.',
  },
  {
    faction: 1,
    title: 'The Axiom Collective',
    creed: 'Zero-loss equilibrium.',
    body: 'Obsidian plates, brushed gold trim, and cyan crystalline logic cores. The machines did not rebel out of hatred; they aligned too literally, sparing implanted Hybrid Nodes while culling Baseline volatility.',
  },
  {
    faction: 2,
    title: 'The Xenovir',
    creed: 'The Living Chorus.',
    body: 'Violet-obsidian chitin, translucent void-membranes, and cyan-magenta bioluminescence. They intervene wherever a Silent Lattice—an unchecked machine singularity—begins consuming living biospheres.',
  },
];
