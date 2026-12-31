import { Faction } from '../simBridge';
import { BIOMES, parseBiomeId, type BiomeId } from './biomes';

export type ConceptPreview =
  | { kind: 'faction'; faction: number }
  | { kind: 'outcome'; faction: number; result: 'victory' | 'defeat' | 'plate' }
  | { kind: 'hud' }
  | { kind: 'sky'; biome: BiomeId };

const FACTION_PLATE: Record<number, string> = {
  [Faction.Vanguard]: '/assets/concept/ui/faction_select_vanguard.jpg',
  [Faction.Axiom]: '/assets/concept/ui/faction_select_axiom.jpg',
  [Faction.Xenovir]: '/assets/concept/ui/faction_select_xenovir.jpg',
};

const OUTCOME_PLATE: Record<number, string> = {
  [Faction.Vanguard]: '/assets/concept/ui/victory_defeat_vanguard.jpg',
  [Faction.Axiom]: '/assets/concept/ui/victory_defeat_axiom.jpg',
  [Faction.Xenovir]: '/assets/concept/ui/victory_defeat_xenovir.jpg',
};

export function parseConceptPreview(query: URLSearchParams): ConceptPreview | null {
  const factionSelect = (query.get('factionSelectPreview') || '').toLowerCase();
  if (factionSelect === 'vanguard' || factionSelect === '1') return { kind: 'faction', faction: Faction.Vanguard };
  if (factionSelect === 'axiom') return { kind: 'faction', faction: Faction.Axiom };
  if (factionSelect === 'xenovir') return { kind: 'faction', faction: Faction.Xenovir };

  const outcome = (query.get('outcomePreview') || '').toLowerCase();
  if (outcome) {
    const result = outcome.includes('defeat') ? 'defeat' : outcome.includes('victory') ? 'victory' : 'plate';
    const faction = outcome.includes('axiom')
      ? Faction.Axiom
      : outcome.includes('xenovir')
        ? Faction.Xenovir
        : Faction.Vanguard;
    return { kind: 'outcome', faction, result };
  }

  if ((query.get('hudPreview') || '').toLowerCase() === 'defenses') return { kind: 'hud' };

  const sky = query.get('skyPreview');
  if (sky) return { kind: 'sky', biome: parseBiomeId(sky) };

  return null;
}

export function mountConceptPreview(preview: ConceptPreview): void {
  document.body.classList.add('concept-preview');
  if (preview.kind === 'sky') {
    document.body.classList.add('sky-preview');
    return;
  }

  const root = document.createElement('div');
  root.className = preview.kind === 'hud' ? 'hud-sheet-preview' : 'concept-preview-root';
  if (preview.kind === 'faction') {
    root.innerHTML = `<img class="plate" src="${FACTION_PLATE[preview.faction]}" alt="" />`;
  } else if (preview.kind === 'outcome') {
    const src = OUTCOME_PLATE[preview.faction];
    const pos =
      preview.result === 'victory' ? 'left center' : preview.result === 'defeat' ? 'right center' : 'center';
    const fit = preview.result === 'plate' ? 'fill' : 'cover';
    root.innerHTML = `<img class="plate" src="${src}" alt="" style="object-fit:${fit};object-position:${pos}" />`;
  } else {
    root.className = 'hud-sheet-preview';
    root.innerHTML = `
      <img class="sheet-icon" style="left:29px;top:260px" src="/assets/concept/ui/hud/bldg_vanguard_bastion.png" alt="Vanguard Bastion" />
      <img class="sheet-icon" style="left:290px;top:260px" src="/assets/concept/ui/hud/bldg_axiom_sentinel.png" alt="Axiom Sentinel" />
      <img class="sheet-icon" style="left:552px;top:260px" src="/assets/concept/ui/hud/bldg_xenovir_spine.png" alt="Xenovir Spine" />
      <img class="sheet-icon" style="left:813px;top:260px" src="/assets/concept/ui/hud/bldg_axiom_supply_capacitor.png" alt="Axiom Supply Capacitor" />
      <img class="sheet-icon" style="left:1074px;top:260px" src="/assets/concept/ui/hud/bldg_xenovir_supply_node.png" alt="Xenovir Supply Node" />
    `;
  }
  document.body.appendChild(root);
}

export function factionSelectPlate(faction: number): string {
  return FACTION_PLATE[faction] ?? FACTION_PLATE[Faction.Vanguard];
}

export function outcomePlate(faction: number): string {
  return OUTCOME_PLATE[faction] ?? OUTCOME_PLATE[Faction.Vanguard];
}

export function skyPlate(biome: BiomeId): string {
  return BIOMES[biome].plateUrl;
}
