import type { HpBarDom } from './types';

export class HpBarManager {
  private readonly hpLayer: HTMLElement;
  private readonly hpBars = new Map<number, HpBarDom>();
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

  getOrCreateHpBar(id: number, team: number, hasShield: boolean): HpBarDom {
    let dom = this.hpBars.get(id);
    if (dom) return dom;

    const root = document.createElement('div');
    root.className = `hp-bar ${team === 0 ? 'team0' : 'team1'}`;

    const shieldFill = document.createElement('div');
    shieldFill.className = 'shield-fill';
    if (!hasShield) shieldFill.style.display = 'none';

    const hpFill = document.createElement('div');
    hpFill.className = 'hp-fill';

    root.appendChild(shieldFill);
    root.appendChild(hpFill);
    this.hpLayer.appendChild(root);

    dom = { root, shieldFill, hpFill };
    this.hpBars.set(id, dom);
    return dom;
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
