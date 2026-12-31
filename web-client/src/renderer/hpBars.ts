import type { HpBarDom } from './types';

interface CachedHpBar extends HpBarDom {
  lastVisible: boolean;
  lastTransform: string;
  lastWidth: string;
  lastHp: string;
  lastShield: string;
}

export class HpBarManager {
  private readonly hpLayer: HTMLElement;
  private readonly hpBars = new Map<number, CachedHpBar>();
  private alwaysShowHp = false;

  constructor(hpLayer: HTMLElement) {
    this.hpLayer = hpLayer;
  }

  setAlwaysShowHp(v: boolean): void {
    this.alwaysShowHp = v;
  }

  getAlwaysShowHp(): boolean {
    return this.alwaysShowHp;
  }

  getOrCreateHpBar(id: number, team: number, hasShield: boolean): CachedHpBar {
    let dom = this.hpBars.get(id);
    if (dom) return dom;

    const root = document.createElement('div');
    root.className = `hp-bar ${team === 0 ? 'team0' : 'team1'}`;
    root.style.display = 'none';

    const shieldFill = document.createElement('div');
    shieldFill.className = 'shield-fill';
    if (!hasShield) shieldFill.style.display = 'none';

    const hpFill = document.createElement('div');
    hpFill.className = 'hp-fill';

    root.appendChild(shieldFill);
    root.appendChild(hpFill);
    this.hpLayer.appendChild(root);

    dom = {
      root,
      shieldFill,
      hpFill,
      lastVisible: false,
      lastTransform: '',
      lastWidth: '',
      lastHp: '',
      lastShield: '',
    };
    this.hpBars.set(id, dom);
    return dom;
  }

  updateBar(
    id: number,
    team: number,
    hasShield: boolean,
    visible: boolean,
    sx: number,
    sy: number,
    widthPx: number,
    hpRatio: number,
    shieldRatio: number,
  ): void {
    if (!visible) {
      const existing = this.hpBars.get(id);
      if (existing && existing.lastVisible) {
        existing.root.style.display = 'none';
        existing.lastVisible = false;
      }
      return;
    }
    const dom = this.getOrCreateHpBar(id, team, hasShield);
    if (!dom.lastVisible) {
      dom.root.style.display = 'block';
      dom.lastVisible = true;
    }
    const wStr = `${Math.round(widthPx)}px`;
    if (dom.lastWidth !== wStr) {
      dom.root.style.width = wStr;
      dom.lastWidth = wStr;
    }
    const tx = Math.round(sx);
    const ty = Math.round(sy);
    const tfStr = `translate3d(${tx}px, ${ty}px, 0) translate(-50%, -100%)`;
    if (dom.lastTransform !== tfStr) {
      dom.root.style.transform = tfStr;
      dom.lastTransform = tfStr;
    }
    const hpScale = Math.max(0, Math.min(1, hpRatio)).toFixed(3);
    if (dom.lastHp !== hpScale) {
      dom.hpFill.style.transform = `scaleX(${hpScale})`;
      dom.lastHp = hpScale;
    }
    if (hasShield) {
      const shScale = Math.max(0, Math.min(1, shieldRatio)).toFixed(3);
      if (dom.lastShield !== shScale) {
        dom.shieldFill.style.transform = `scaleX(${shScale})`;
        dom.lastShield = shScale;
      }
    }
  }

  get(id: number): HpBarDom | undefined {
    return this.hpBars.get(id);
  }

  remove(id: number): void {
    const dom = this.hpBars.get(id);
    if (dom) {
      dom.root.remove();
      this.hpBars.delete(id);
    }
  }

  pruneDead(aliveIds: ReadonlySet<number>, aliveBuildings: ReadonlyMap<number, unknown>): void {
    for (const [key, dom] of this.hpBars.entries()) {
      if (key > 0 && !aliveIds.has(key)) {
        dom.root.remove();
        this.hpBars.delete(key);
      } else if (key < 0 && !aliveBuildings.has(-key)) {
        dom.root.remove();
        this.hpBars.delete(key);
      }
    }
  }

  clear(): void {
    for (const bar of this.hpBars.values()) {
      bar.root.remove();
    }
    this.hpBars.clear();
  }
}
