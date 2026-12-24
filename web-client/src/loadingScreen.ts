export interface LoadingProgress {
  ratio: number;
  stage: string;
}

export class LoadingScreen {
  private readonly root: HTMLElement;
  private readonly fillEl: HTMLElement;
  private readonly percentEl: HTMLElement;
  private readonly stageEl: HTMLElement;
  private readonly errorEl: HTMLElement;
  private readonly errorMsgEl: HTMLElement;
  private readonly reloadBtn: HTMLButtonElement;
  private readonly panelEl: HTMLElement;
  private visible = true;
  private failed = false;
  private hideTimer: number | undefined;
  private lastRatio = 0;

  constructor() {
    this.root = document.getElementById('boot-screen') as HTMLElement;
    this.fillEl = document.getElementById('boot-bar-fill') as HTMLElement;
    this.percentEl = document.getElementById('boot-percent') as HTMLElement;
    this.stageEl = document.getElementById('boot-stage') as HTMLElement;
    this.errorEl = document.getElementById('boot-error') as HTMLElement;
    this.errorMsgEl = document.getElementById('boot-error-msg') as HTMLElement;
    this.reloadBtn = document.getElementById('boot-reload') as HTMLButtonElement;
    this.panelEl = document.getElementById('boot-panel') as HTMLElement;

    this.reloadBtn.addEventListener('click', () => {
      window.location.reload();
    });
  }

  setProgress(ratio: number, stage: string): void {
    if (this.failed) return;
    const clamped = Math.max(this.lastRatio, Math.min(1, ratio));
    this.lastRatio = clamped;
    const pct = Math.round(clamped * 100);
    this.fillEl.style.width = `${pct}%`;
    this.percentEl.textContent = `${pct}%`;
    this.stageEl.textContent = stage;
    this.root.setAttribute('aria-valuenow', String(pct));
  }

  show(stage = 'Loading…'): void {
    if (this.hideTimer !== undefined) {
      window.clearTimeout(this.hideTimer);
      this.hideTimer = undefined;
    }
    this.failed = false;
    this.visible = true;
    this.lastRatio = 0;
    this.root.classList.remove('is-done', 'is-error', 'is-hidden');
    this.root.setAttribute('aria-hidden', 'false');
    this.panelEl.hidden = false;
    this.errorEl.hidden = true;
    this.setProgress(0.04, stage);
  }

  fail(message: string): void {
    this.failed = true;
    this.visible = true;
    this.root.classList.add('is-error');
    this.root.classList.remove('is-done', 'is-hidden');
    this.root.setAttribute('aria-hidden', 'false');
    this.panelEl.hidden = true;
    this.errorEl.hidden = false;
    this.errorMsgEl.textContent = message;
    this.stageEl.textContent = 'Startup failed';
  }

  async hide(): Promise<void> {
    if (this.failed || !this.visible) return;
    this.setProgress(1, 'Ready');
    this.root.classList.add('is-done');
    await new Promise<void>((resolve) => {
      this.hideTimer = window.setTimeout(() => {
        this.root.classList.add('is-hidden');
        this.root.setAttribute('aria-hidden', 'true');
        this.visible = false;
        this.hideTimer = undefined;
        resolve();
      }, 420);
    });
  }
}

