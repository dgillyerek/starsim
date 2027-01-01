export type GameCursorKind = 'select' | 'attack' | 'move' | 'harvest' | 'patrol' | 'forbid';

interface CursorSpec {
  hotspot: [number, number];
  hotspot2x: [number, number];
}

const CURSOR_SPECS: Record<GameCursorKind, CursorSpec> = {
  select: { hotspot: [8, 4], hotspot2x: [17, 8] },
  attack: { hotspot: [32, 32], hotspot2x: [64, 64] },
  move: { hotspot: [31, 32], hotspot2x: [63, 64] },
  harvest: { hotspot: [32, 33], hotspot2x: [63, 66] },
  patrol: { hotspot: [58, 18], hotspot2x: [117, 37] },
  forbid: { hotspot: [31, 32], hotspot2x: [63, 63] },
};

const FALLBACK: Record<GameCursorKind, string> = {
  select: 'default',
  attack: 'crosshair',
  move: 'pointer',
  harvest: 'pointer',
  patrol: 'cell',
  forbid: 'not-allowed',
};

let overrideKind: GameCursorKind | null = null;
let lastApplied = '';

export function cursorCss(kind: GameCursorKind, hidpi = window.devicePixelRatio >= 1.5): string {
  const spec = CURSOR_SPECS[kind];
  const file = hidpi ? `${kind}@2x.png` : `${kind}.png`;
  const [hx, hy] = hidpi ? spec.hotspot2x : spec.hotspot;
  return `url("/assets/ui/cursors/${file}") ${hx} ${hy}, ${FALLBACK[kind]}`;
}

export function applyGameCursor(el: HTMLElement, kind: GameCursorKind): void {
  const resolved = overrideKind ?? kind;
  const css = cursorCss(resolved);
  if (el.style.cursor === css && lastApplied === css) return;
  el.style.cursor = css;
  lastApplied = css;
}

export function setCursorOverride(kind: GameCursorKind | null): void {
  overrideKind = kind;
}

export function cursorAssetUrl(kind: GameCursorKind, hidpi = false): string {
  return `/assets/ui/cursors/${kind}${hidpi ? '@2x' : ''}.png`;
}

export function cursorHotspot(kind: GameCursorKind, hidpi = false): [number, number] {
  return hidpi ? CURSOR_SPECS[kind].hotspot2x : CURSOR_SPECS[kind].hotspot;
}

export const ALL_CURSOR_KINDS: GameCursorKind[] = ['select', 'attack', 'move', 'harvest', 'patrol', 'forbid'];
