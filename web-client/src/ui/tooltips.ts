const TIP_ID = 'hud-tooltip';

export function installFactionTooltips(root: HTMLElement): void {
  let tip = document.getElementById(TIP_ID) as HTMLDivElement | null;
  if (!tip) {
    tip = document.createElement('div');
    tip.id = TIP_ID;
    tip.className = 'hud-tooltip';
    tip.hidden = true;
    document.body.appendChild(tip);
  }

  const tooltipEl = tip;
  let active: HTMLElement | null = null;

  const hide = () => {
    tooltipEl.hidden = true;
    tooltipEl.textContent = '';
    active = null;
  };

  const showFor = (el: HTMLElement, x: number, y: number) => {
    const text = el.getAttribute('data-tip') || el.getAttribute('title') || '';
    const img = el.getAttribute('data-tip-img') || '';
    if (!text && !img) {
      hide();
      return;
    }
    if (el.hasAttribute('title')) {
      el.setAttribute('data-tip', text);
      el.removeAttribute('title');
    }
    tooltipEl.classList.toggle('has-art', Boolean(img));
    tooltipEl.innerHTML = `${img ? `<img src="${img}" alt="" />` : ''}<div>${text}</div>`;
    tooltipEl.hidden = false;
    const pad = 14;
    const rect = tooltipEl.getBoundingClientRect();
    let left = x + 14;
    let top = y + 16;
    if (left + rect.width + pad > window.innerWidth) left = x - rect.width - 12;
    if (top + rect.height + pad > window.innerHeight) top = y - rect.height - 12;
    tooltipEl.style.left = `${Math.max(8, left)}px`;
    tooltipEl.style.top = `${Math.max(8, top)}px`;
    active = el;
  };

  root.addEventListener('pointerover', (e) => {
    const target = (e.target as HTMLElement | null)?.closest?.('[title], [data-tip], [data-tip-img]') as HTMLElement | null;
    if (!target || !root.contains(target)) return;
    showFor(target, e.clientX, e.clientY);
  });

  root.addEventListener('pointermove', (e) => {
    if (!active) return;
    showFor(active, e.clientX, e.clientY);
  });

  root.addEventListener('pointerout', (e) => {
    const next = e.relatedTarget as Node | null;
    if (active && next && active.contains(next)) return;
    hide();
  });

  root.addEventListener('pointerdown', hide);
  window.addEventListener('blur', hide);
}
