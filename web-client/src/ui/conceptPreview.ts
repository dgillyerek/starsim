import { Faction } from '../simBridge';
import { BIOMES, parseBiomeId, type BiomeId } from './biomes';
import { CAMPAIGN_PLATE, campaignMapMarkup } from './campaignMap';
import { applyOutcomeScreen, outcomeMarkup, type OutcomeResult } from './outcomeScreen';

export type ConceptPreview =
  | { kind: 'faction'; faction: number }
  | { kind: 'outcome'; faction: number; result: OutcomeResult | 'plate' }
  | { kind: 'campaign' }
  | { kind: 'hud' }
  | { kind: 'sky'; biome: BiomeId };

const FACTION_PLATE: Record<number, string> = {
  [Faction.Vanguard]: '/assets/concept/ui/faction_select_vanguard.jpg',
  [Faction.Axiom]: '/assets/concept/ui/faction_select_axiom.jpg',
  [Faction.Xenovir]: '/assets/concept/ui/faction_select_xenovir.jpg',
};

export function parseConceptPreview(query: URLSearchParams): ConceptPreview | null {
  const factionSelect = (query.get('factionSelectPreview') || '').toLowerCase();
  if (factionSelect === 'vanguard' || factionSelect === '1') return { kind: 'faction', faction: Faction.Vanguard };
  if (factionSelect === 'axiom') return { kind: 'faction', faction: Faction.Axiom };
  if (factionSelect === 'xenovir') return { kind: 'faction', faction: Faction.Xenovir };

  const outcome = (query.get('outcomePreview') || '').toLowerCase();
  if (outcome) {
    const result: OutcomeResult | 'plate' = outcome.includes('defeat')
      ? 'defeat'
      : outcome.includes('victory')
        ? 'victory'
        : 'plate';
    const faction = outcome.includes('axiom')
      ? Faction.Axiom
      : outcome.includes('xenovir')
        ? Faction.Xenovir
        : Faction.Vanguard;
    return { kind: 'outcome', faction, result };
  }

  if ((query.get('campaignPreview') || '').toLowerCase() === '1' || (query.get('campaignPreview') || '').toLowerCase() === 'map') {
    return { kind: 'campaign' };
  }

  if ((query.get('hudPreview') || '').toLowerCase() === 'defenses') return { kind: 'hud' };

  const sky = query.get('skyPreview');
  if (sky) return { kind: 'sky', biome: parseBiomeId(sky) };

  return null;
}

function fitPreviewPlate(): void {
  const scale = Math.min(window.innerWidth / 1344, window.innerHeight / 756);
  document.documentElement.style.setProperty('--plate-scale', String(scale));
  document.body.style.setProperty('--plate-scale', String(scale));
  document.querySelectorAll<HTMLElement>('.concept-preview-root, .outcome-banner').forEach((el) => {
    el.style.setProperty('--plate-scale', String(scale));
  });
}

export function mountConceptPreview(preview: ConceptPreview): void {
  document.body.classList.add('concept-preview');
  fitPreviewPlate();
  window.addEventListener('resize', fitPreviewPlate);
  if (preview.kind === 'sky') {
    document.body.classList.add('sky-preview');
    return;
  }

  const root = document.createElement('div');
  root.className = preview.kind === 'hud' ? 'hud-sheet-preview' : 'concept-preview-root';
  if (preview.kind === 'faction') {
    root.innerHTML = `<img class="plate" src="${FACTION_PLATE[preview.faction]}" alt="" />`;
  } else if (preview.kind === 'outcome') {
    const result: OutcomeResult = preview.result === 'defeat' ? 'defeat' : 'victory';
    root.className = 'concept-preview-root outcome-preview-root';
    root.innerHTML = `<div id="outcome-banner" class="outcome-banner plate-outcome ${result}">${outcomeMarkup()}</div>`;
    const banner = root.querySelector('#outcome-banner') as HTMLElement;
    applyOutcomeScreen(banner, preview.faction, result, {
      durationSec: result === 'victory' ? 184.2 : 96.5,
      survivors: result === 'victory' ? 11 : 0,
      kills: result === 'victory' ? 27 : 9,
    });
  } else if (preview.kind === 'campaign') {
    root.className = 'concept-preview-root campaign-preview-root';
    root.innerHTML = campaignMapMarkup();
    const art = root.querySelector('.campaign-art') as HTMLImageElement | null;
    if (art) art.src = CAMPAIGN_PLATE;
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

export function skyPlate(biome: BiomeId): string {
  return BIOMES[biome].plateUrl;
}
