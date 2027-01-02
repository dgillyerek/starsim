export type GameCursorKind = 'select' | 'attack' | 'move' | 'harvest' | 'patrol' | 'forbid';

interface CursorSpec {
  hotspot: [number, number];
  hotspot2x: [number, number];
}

const CURSOR_SPECS: Record<GameCursorKind, CursorSpec> = {
  select: { hotspot: [4, 2], hotspot2x: [8, 4] },
  attack: { hotspot: [16, 16], hotspot2x: [32, 32] },
  move: { hotspot: [16, 16], hotspot2x: [32, 32] },
  harvest: { hotspot: [16, 16], hotspot2x: [32, 32] },
  patrol: { hotspot: [29, 10], hotspot2x: [58, 18] },
  forbid: { hotspot: [15, 16], hotspot2x: [31, 31] },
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
let cachedImageSetSupport: boolean | null = null;

function supportsCursorImageSet(): boolean {
  if (cachedImageSetSupport !== null) return cachedImageSetSupport;
  cachedImageSetSupport =
    typeof CSS !== 'undefined' &&
    typeof CSS.supports === 'function' &&
    CSS.supports('cursor', 'image-set(url("/a.png") 1x, url("/b.png") 2x) 0 0, default');
  return cachedImageSetSupport;
}

export function cursorCss(kind: GameCursorKind, useImageSet = supportsCursorImageSet()): string {
  const spec = CURSOR_SPECS[kind];
  const [hx, hy] = spec.hotspot;
  if (useImageSet) {
    return `image-set(url("/assets/ui/cursors/${kind}.png") 1x, url("/assets/ui/cursors/${kind}@2x.png") 2x) ${hx} ${hy}, ${FALLBACK[kind]}`;
  }
  return `url("/assets/ui/cursors/${kind}.png") ${hx} ${hy}, ${FALLBACK[kind]}`;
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
