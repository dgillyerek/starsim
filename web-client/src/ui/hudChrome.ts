import { factionKey } from './factionAssets';
import { installFactionTooltips } from './tooltips';

const ORNAMENT_CLASS = 'chrome-ornament';

function ornamentsFor(faction: number): string {
  const key = factionKey(faction);
  if (key === 'vanguard') {
    return `
      <span class="${ORNAMENT_CLASS} vg-hazard vg-hazard-l" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} vg-hazard vg-hazard-r" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} vg-rivet vg-rivet-tl" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} vg-rivet vg-rivet-tr" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} vg-rivet vg-rivet-bl" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} vg-rivet vg-rivet-br" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} vg-lamp vg-lamp-l" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} vg-lamp vg-lamp-r" aria-hidden="true"></span>
    `;
  }
  if (key === 'axiom') {
    return `
      <span class="${ORNAMENT_CLASS} ax-corner ax-tl" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} ax-corner ax-tr" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} ax-corner ax-bl" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} ax-corner ax-br" aria-hidden="true"></span>
      <span class="${ORNAMENT_CLASS} ax-trace" aria-hidden="true"></span>
    `;
  }
  return `
    <span class="${ORNAMENT_CLASS} xv-tendril xv-tendril-l" aria-hidden="true"></span>
    <span class="${ORNAMENT_CLASS} xv-tendril xv-tendril-r" aria-hidden="true"></span>
    <span class="${ORNAMENT_CLASS} xv-node xv-node-a" aria-hidden="true"></span>
    <span class="${ORNAMENT_CLASS} xv-node xv-node-b" aria-hidden="true"></span>
    <span class="${ORNAMENT_CLASS} xv-vein" aria-hidden="true"></span>
  `;
}

const FRAME_SRC: Record<string, Record<string, string>> = {
  vanguard: {
    'resource-strip': '/assets/concept/ui/chrome/vg_resource.png',
    'minimap-panel': '/assets/concept/ui/chrome/vg_minimap.png',
    'selection-console': '/assets/concept/ui/chrome/vg_select.png',
    'context-menu-panel': '/assets/concept/ui/chrome/vg_command.png',
  },
  axiom: {
    'resource-strip': '/assets/concept/ui/chrome/ax_resource.png',
    'minimap-panel': '/assets/concept/ui/chrome/ax_minimap.png',
    'selection-console': '/assets/concept/ui/chrome/ax_select.png',
    'context-menu-panel': '/assets/concept/ui/chrome/ax_command.png',
  },
  xenovir: {
    'resource-strip': '/assets/concept/ui/chrome/xv_resource.png',
    'minimap-panel': '/assets/concept/ui/chrome/xv_minimap.png',
    'selection-console': '/assets/concept/ui/chrome/xv_select.png',
    'context-menu-panel': '/assets/concept/ui/chrome/xv_command.png',
  },
};

function decorate(el: HTMLElement | null, faction: number): void {
  if (!el) return;
  el.querySelectorAll(`:scope > .${ORNAMENT_CLASS}`).forEach((n) => n.remove());
  el.insertAdjacentHTML('afterbegin', ornamentsFor(faction));
  const key = factionKey(faction);
  const cls = [...el.classList].find((c) => FRAME_SRC[key]?.[c]);
  const src = cls ? FRAME_SRC[key][cls] : null;
  let frame = el.querySelector(':scope > img.chrome-frame') as HTMLImageElement | null;
  if (src) {
    if (!frame) {
      el.insertAdjacentHTML('afterbegin', '<img class="chrome-frame" alt="" />');
      frame = el.querySelector(':scope > img.chrome-frame');
    }
    if (frame && frame.getAttribute('src') !== src) frame.src = src;
  } else if (frame) {
    frame.remove();
  }
}

export function applyHudChrome(root: HTMLElement, faction: number): void {
  const key = factionKey(faction);
  root.dataset.faction = key;
  document.body.dataset.faction = key;
  document.documentElement.dataset.faction = key;

  decorate(root.querySelector('.resource-strip'), faction);
  decorate(root.querySelector('.minimap-panel'), faction);
  decorate(root.querySelector('.selection-console'), faction);
  decorate(root.querySelector('.context-menu-panel'), faction);
  decorate(root.querySelector('.saved-groups-bar'), faction);
  decorate(root.querySelector('.brand'), faction);
  decorate(root.querySelector('.toolbar-group'), faction);
  decorate(root.querySelector('.telemetry-pill'), faction);
  decorate(root.querySelector('.feel-drawer'), faction);

  const brandDot = root.querySelector('.brand-dot') as HTMLElement | null;
  if (brandDot) brandDot.hidden = true;
  let emblem = root.querySelector('.brand-emblem') as HTMLImageElement | null;
  if (!emblem) {
    const brand = root.querySelector('.brand');
    if (brand) {
      brand.insertAdjacentHTML(
        'afterbegin',
        `<img class="brand-emblem" alt="" />`,
      );
      emblem = brand.querySelector('.brand-emblem');
    }
  }
  if (emblem) {
    emblem.src =
      key === 'axiom'
        ? '/assets/concept/ui/emblem_axiom.png'
        : key === 'xenovir'
          ? '/assets/concept/ui/emblem_xenovir.png'
          : '/assets/concept/ui/emblem_vanguard.png';
  }
}

export function initHudChrome(root: HTMLElement, faction: number): void {
  applyHudChrome(root, faction);
  installFactionTooltips(root);
}
