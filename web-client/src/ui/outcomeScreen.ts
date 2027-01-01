import { Faction } from '../simBridge';
import { FACTION_LABELS, factionKey } from './factionAssets';

export type OutcomeResult = 'victory' | 'defeat';

export interface OutcomeStats {
  durationSec: number;
  survivors: number;
  kills: number;
}

const OUTCOME_PLATE: Record<number, Record<OutcomeResult, string>> = {
  [Faction.Vanguard]: {
    victory: '/assets/concept/ui/victory_vanguard.webp',
    defeat: '/assets/concept/ui/defeat_vanguard.webp',
  },
  [Faction.Axiom]: {
    victory: '/assets/concept/ui/victory_axiom.webp',
    defeat: '/assets/concept/ui/defeat_axiom.webp',
  },
  [Faction.Xenovir]: {
    victory: '/assets/concept/ui/victory_xenovir.webp',
    defeat: '/assets/concept/ui/defeat_xenovir.webp',
  },
};

const OUTCOME_COPY: Record<number, Record<OutcomeResult, { kicker: string; title: string; line: string }>> = {
  [Faction.Vanguard]: {
    victory: {
      kicker: 'Vanguard Coalition',
      title: 'VICTORY',
      line: 'Sector secured. The high ground held.',
    },
    defeat: {
      kicker: 'Vanguard Coalition',
      title: 'DEFEAT',
      line: 'Force wiped. Analog steel was not enough.',
    },
  },
  [Faction.Axiom]: {
    victory: {
      kicker: 'Axiom Collective',
      title: 'VICTORY',
      line: 'Consensus held. The lattice stands.',
    },
    defeat: {
      kicker: 'Axiom Collective',
      title: 'DEFEAT',
      line: 'Consensus broken. The crystal is silent.',
    },
  },
  [Faction.Xenovir]: {
    victory: {
      kicker: 'The Xenovir',
      title: 'VICTORY',
      line: 'The Living Chorus holds the basin.',
    },
    defeat: {
      kicker: 'The Xenovir',
      title: 'DEFEAT',
      line: 'The Chorus is silenced. BioBloom recedes.',
    },
  },
};

export function outcomePlate(faction: number, result: OutcomeResult): string {
  const plates = OUTCOME_PLATE[faction] ?? OUTCOME_PLATE[Faction.Vanguard];
  return plates[result];
}

export function outcomeCopy(faction: number, result: OutcomeResult) {
  const copy = OUTCOME_COPY[faction] ?? OUTCOME_COPY[Faction.Vanguard];
  return copy[result];
}

export function outcomeMarkup(): string {
  return `
    <img id="outcome-art" class="outcome-art" alt="" decoding="async" />
    <div class="outcome-ui">
      <div class="outcome-kicker" id="outcome-kicker">Vanguard Coalition</div>
      <div id="banner-title" class="banner-title">VICTORY</div>
      <div id="banner-sub" class="banner-sub"></div>
      <div class="outcome-stats" id="outcome-stats">
        <div class="outcome-stat"><span>Time</span><b data-stat="time">0.0s</b></div>
        <div class="outcome-stat"><span>Survivors</span><b data-stat="survivors">0</b></div>
        <div class="outcome-stat"><span>Kills</span><b data-stat="kills">0</b></div>
      </div>
      <div class="outcome-actions">
        <button type="button" id="banner-restart" class="outcome-btn primary">Play Again</button>
        <button type="button" id="banner-menu" class="outcome-btn">Main Menu</button>
      </div>
    </div>
  `;
}

export function applyOutcomeScreen(
  root: HTMLElement,
  faction: number,
  result: OutcomeResult,
  stats: OutcomeStats,
): void {
  const copy = outcomeCopy(faction, result);
  root.className = `outcome-banner plate-outcome ${result}`;
  root.dataset.faction = factionKey(faction);
  root.style.display = 'flex';
  const art = root.querySelector('#outcome-art') as HTMLImageElement | null;
  if (art) {
    const src = outcomePlate(faction, result);
    if (art.getAttribute('src') !== src) art.src = src;
    art.alt = `${FACTION_LABELS[faction] ?? 'Faction'} ${result}`;
  }
  const kicker = root.querySelector('#outcome-kicker');
  const title = root.querySelector('#banner-title');
  const sub = root.querySelector('#banner-sub');
  if (kicker) kicker.textContent = copy.kicker;
  if (title) title.textContent = copy.title;
  if (sub) sub.textContent = copy.line;
  const time = root.querySelector('[data-stat="time"]');
  const survivors = root.querySelector('[data-stat="survivors"]');
  const kills = root.querySelector('[data-stat="kills"]');
  if (time) time.textContent = `${stats.durationSec.toFixed(1)}s`;
  if (survivors) survivors.textContent = String(stats.survivors);
  if (kills) kills.textContent = String(stats.kills);
}

export function hideOutcomeScreen(root: HTMLElement): void {
  root.style.display = 'none';
}
