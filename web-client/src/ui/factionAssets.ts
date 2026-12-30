import { Faction } from '../simBridge';

export type FactionKey = 'vanguard' | 'axiom' | 'xenovir';

export const FACTION_KEYS: Record<number, FactionKey> = {
  [Faction.Vanguard]: 'vanguard',
  [Faction.Axiom]: 'axiom',
  [Faction.Xenovir]: 'xenovir',
};

export const FACTION_LABELS: Record<number, string> = {
  [Faction.Vanguard]: 'Vanguard Coalition',
  [Faction.Axiom]: 'Axiom Collective',
  [Faction.Xenovir]: 'Xenovir',
};

export const FACTION_EMBLEM: Record<number, string> = {
  [Faction.Vanguard]: '/assets/concept/ui/emblem_vanguard.png',
  [Faction.Axiom]: '/assets/concept/ui/emblem_axiom.png',
  [Faction.Xenovir]: '/assets/concept/ui/emblem_xenovir.png',
};

export function factionKey(faction: number): FactionKey {
  return FACTION_KEYS[faction] ?? 'vanguard';
}

export function emblemImg(faction: number, className = 'faction-emblem'): string {
  const src = FACTION_EMBLEM[faction] ?? FACTION_EMBLEM[Faction.Vanguard];
  const label = FACTION_LABELS[faction] ?? 'Faction';
  return `<img class="${className}" src="${src}" alt="${label} emblem" />`;
}
