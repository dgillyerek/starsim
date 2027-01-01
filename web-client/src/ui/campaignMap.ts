import { Faction } from '../simBridge';
import { type BiomeId } from './biomes';
import { emblemImg } from './factionAssets';

export const CAMPAIGN_PLATE = '/assets/concept/ui/campaign_star_map.webp';

export type CampaignNodeStatus = 'open' | 'locked' | 'soon';

export interface CampaignLaunch {
  biome: BiomeId;
  label: string;
}

export interface CampaignNode {
  id: string;
  label: string;
  kicker: string;
  x: number;
  y: number;
  status: CampaignNodeStatus;
  blurb: string;
  launches?: CampaignLaunch[];
}

export const CAMPAIGN_NODES: CampaignNode[] = [
  {
    id: 'sol',
    label: 'Sol',
    kicker: 'Inner Star',
    x: 2.6,
    y: 50.0,
    status: 'locked',
    blurb: 'The inner star floods the ecliptic. No drop window is plotted this close to the corona.',
  },
  {
    id: 'inner',
    label: 'Inner Vigil',
    kicker: 'Sunward Relay',
    x: 13.1,
    y: 49.7,
    status: 'soon',
    blurb: 'A sunward watch-post on the inner orbit. Campaign routing here is still being plotted.',
  },
  {
    id: 'earth',
    label: 'Earth',
    kicker: 'Preserves · Sector 09',
    x: 27.4,
    y: 49.7,
    status: 'open',
    blurb:
      'Earth sits inside Axiom’s geodesic Mesh-Link shell. Sector 09 is the equatorial flashpoint; the Preserves still hold the Linked.',
    launches: [
      { biome: 'sector09', label: 'Sector 09' },
      { biome: 'preserve', label: 'Earth Preserve' },
    ],
  },
  {
    id: 'luna',
    label: 'Luna',
    kicker: 'Shackleton Vaults',
    x: 30.7,
    y: 39.4,
    status: 'soon',
    blurb: 'Lunar shipwrights and cryogenic vaults kept Vanguard culture alive. A Luna drop is coming soon.',
  },
  {
    id: 'relay',
    label: 'Relay Corridor',
    kicker: 'Earth–Mars Lane',
    x: 47.0,
    y: 27.2,
    status: 'soon',
    blurb: 'The contested lane Axiom meant to flood with Mesh-Link. Transit battles here are coming soon.',
  },
  {
    id: 'cislunar',
    label: 'Cislunar Gate',
    kicker: 'Transfer Node',
    x: 54.7,
    y: 51.1,
    status: 'soon',
    blurb: 'A cyan transfer node between Earth and Mars. No playable biome is mapped to this gate yet.',
  },
  {
    id: 'mars',
    label: 'Ares Prime',
    kicker: 'Vanguard · Mars',
    x: 62.4,
    y: 36.9,
    status: 'open',
    blurb: 'Mars is Vanguard’s war capital. Ares Prime still runs on air-gapped steel and rationed oxygen.',
    launches: [{ biome: 'mars', label: 'Ares Prime' }],
  },
  {
    id: 'south-gate',
    label: 'Southern Gate',
    kicker: 'Outer Transfer',
    x: 52.1,
    y: 66.1,
    status: 'soon',
    blurb: 'A ringed transfer node south of the ecliptic. Campaign missions here are coming soon.',
  },
  {
    id: 'belt',
    label: 'The Belt',
    kicker: 'Free Tether Syndicates',
    x: 84.5,
    y: 42.0,
    status: 'soon',
    blurb: 'Belt miners held the outer yards after the Quieting. Asteroid-trench missions are coming soon.',
  },
  {
    id: 'oort',
    label: 'Oort Approach',
    kicker: 'Xenovir · Living Chorus',
    x: 73.6,
    y: 21.8,
    status: 'open',
    blurb:
      'The Xenovir emerged from the Oort Cloud in living bio-arks. BioBloom trench fighting is the closest playable analog.',
    launches: [{ biome: 'biobloom', label: 'BioBloom Trench' }],
  },
  {
    id: 'high-watch',
    label: 'High Watch',
    kicker: 'Northern Relay',
    x: 36.3,
    y: 18.0,
    status: 'soon',
    blurb: 'A cyan watch-node above the Earth–Mars lane. Campaign routing here is still being plotted.',
  },
  {
    id: 'deep-belt',
    label: 'Deep Belt',
    kicker: 'Outer Yards',
    x: 87.2,
    y: 72.5,
    status: 'soon',
    blurb: 'A lower Belt anchorage among the free tether yards. Asteroid missions here are coming soon.',
  },
];

const FACTION_ORDER = [Faction.Vanguard, Faction.Axiom, Faction.Xenovir];

export function campaignMapMarkup(): string {
  return `
    <div class="campaign-stage">
      <img class="campaign-art" alt="" decoding="async" />
      <div class="campaign-ui">
        <button type="button" class="campaign-back" data-menu="home">Back</button>
        <div class="campaign-nodes">
          ${CAMPAIGN_NODES.map(
            (node) => `
            <button type="button" class="campaign-node is-${node.status}" data-node="${node.id}"
              style="left:${node.x}%;top:${node.y}%" aria-label="${node.label}">
              <span class="campaign-node-pulse"></span>
              <span class="campaign-node-label">${node.label}</span>
            </button>`,
          ).join('')}
        </div>
        <aside class="campaign-panel" hidden>
          <div class="campaign-panel-kicker" id="campaign-panel-kicker"></div>
          <h3 id="campaign-panel-title"></h3>
          <p id="campaign-panel-blurb"></p>
          <div class="campaign-status" id="campaign-panel-status"></div>
          <div class="campaign-launch" id="campaign-launch" hidden>
            <div class="campaign-panel-kicker">You</div>
            <div class="campaign-faction-row" id="campaign-player">
              ${FACTION_ORDER.map(
                (id) => `
                <button type="button" class="campaign-faction" data-side="player" data-faction="${id}">
                  ${emblemImg(id)}
                  <span>${id === Faction.Vanguard ? 'Vanguard' : id === Faction.Axiom ? 'Axiom' : 'Xenovir'}</span>
                </button>`,
              ).join('')}
            </div>
            <div class="campaign-panel-kicker">Opponent</div>
            <div class="campaign-faction-row" id="campaign-enemy">
              ${FACTION_ORDER.map(
                (id) => `
                <button type="button" class="campaign-faction" data-side="enemy" data-faction="${id}">
                  ${emblemImg(id)}
                  <span>${id === Faction.Vanguard ? 'Vanguard' : id === Faction.Axiom ? 'Axiom' : 'Xenovir'}</span>
                </button>`,
              ).join('')}
            </div>
            <div class="campaign-biome-row" id="campaign-biomes"></div>
            <button type="button" class="campaign-deploy" id="campaign-deploy">Deploy</button>
          </div>
        </aside>
      </div>
    </div>
  `;
}

