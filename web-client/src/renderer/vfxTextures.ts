import * as THREE from 'three';
import { Faction, ResourceKind } from '../simBridge';
import {
  createAxiomHqCrystalAuraTexture,
  createAxiomPylonCrystalAuraTexture,
} from './axiomCrystalFx';

export class VfxTextureCache {
  private vfxGlowTex?: THREE.CanvasTexture;
  private vfxRingTex?: THREE.CanvasTexture;
  private vfxStreakTex?: THREE.CanvasTexture;
  private vfxScorchTex?: THREE.CanvasTexture;
  private vfxSlashTex?: THREE.CanvasTexture;
  private vfxHexTex?: THREE.CanvasTexture;
  private vfxChevronTex?: THREE.CanvasTexture;
  private vfxBlastPadTex?: THREE.CanvasTexture;
  private vfxPlinthTex?: THREE.CanvasTexture;
  private vfxMyceliumTex?: THREE.CanvasTexture;
  private axiomHqCrystalAuraTex?: THREE.CanvasTexture;
  private axiomPylonCrystalAuraTex?: THREE.CanvasTexture;
  microWearMap: THREE.CanvasTexture;
  plasmaSwirlTex?: THREE.CanvasTexture;
  acidPoolTex?: THREE.CanvasTexture;
  plasmaVaporTex?: THREE.CanvasTexture;
  resourceGlowTex = new Map<number, THREE.CanvasTexture>();

  constructor() {
    this.microWearMap = this.createMicroWearTexture();
  }

  getAxiomHqCrystalAuraTex(): THREE.CanvasTexture {
    if (!this.axiomHqCrystalAuraTex) {
      this.axiomHqCrystalAuraTex = createAxiomHqCrystalAuraTexture();
    }
    return this.axiomHqCrystalAuraTex;
  }

  getAxiomPylonCrystalAuraTex(): THREE.CanvasTexture {
    if (!this.axiomPylonCrystalAuraTex) {
      this.axiomPylonCrystalAuraTex = createAxiomPylonCrystalAuraTexture();
    }
    return this.axiomPylonCrystalAuraTex;
  }

  createRadialGlowTexture(innerRgba: string, midRgba: string, outerRgba: string): THREE.CanvasTexture {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 128;
    const ctx = cv.getContext('2d')!;
    const g = ctx.createRadialGradient(64, 64, 2, 64, 64, 62);
    g.addColorStop(0.0, innerRgba);
    g.addColorStop(0.35, midRgba);
    g.addColorStop(1.0, outerRgba);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(cv);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }

  createMicroWearTexture(): THREE.CanvasTexture {
    const size = 256;
    const cv = document.createElement('canvas');
    cv.width = cv.height = size;
    const ctx = cv.getContext('2d')!;
    ctx.fillStyle = '#808080';
    ctx.fillRect(0, 0, size, size);
    const img = ctx.getImageData(0, 0, size, size);
    for (let i = 0; i < img.data.length; i += 4) {
      const n = (Math.random() - 0.5) * 44;
      const v = Math.max(0, Math.min(255, Math.round(128 + n)));
      img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
      img.data[i + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    const tex = new THREE.CanvasTexture(cv);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(3, 3);
    return tex;
  }

  createSoftShadowTexture(): THREE.CanvasTexture {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 64;
    const ctx = cv.getContext('2d')!;
    const g = ctx.createRadialGradient(32, 32, 3, 32, 32, 30);
    g.addColorStop(0.0, 'rgba(6, 10, 18, 0.55)');
    g.addColorStop(0.55, 'rgba(6, 10, 18, 0.24)');
    g.addColorStop(1.0, 'rgba(6, 10, 18, 0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 64, 64);
    const t = new THREE.CanvasTexture(cv);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }

  getVfxGlowTex(): THREE.CanvasTexture {
    if (this.vfxGlowTex) return this.vfxGlowTex;
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const ctx = c.getContext('2d')!;
    const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0.0, 'rgba(255,255,255,1.0)');
    g.addColorStop(0.18, 'rgba(255,255,255,0.85)');
    g.addColorStop(0.45, 'rgba(255,255,255,0.28)');
    g.addColorStop(0.75, 'rgba(255,255,255,0.06)');
    g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    this.vfxGlowTex = new THREE.CanvasTexture(c);
    this.vfxGlowTex.colorSpace = THREE.SRGBColorSpace;
    return this.vfxGlowTex;
  }

  getVfxRingTex(): THREE.CanvasTexture {
    if (this.vfxRingTex) return this.vfxRingTex;
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const ctx = c.getContext('2d')!;
    const g = ctx.createRadialGradient(64, 64, 28, 64, 64, 62);
    g.addColorStop(0.0, 'rgba(255,255,255,0.0)');
    g.addColorStop(0.42, 'rgba(255,255,255,0.12)');
    g.addColorStop(0.68, 'rgba(255,255,255,0.95)');
    g.addColorStop(0.84, 'rgba(255,255,255,0.35)');
    g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    this.vfxRingTex = new THREE.CanvasTexture(c);
    this.vfxRingTex.colorSpace = THREE.SRGBColorSpace;
    return this.vfxRingTex;
  }

  getVfxStreakTex(): THREE.CanvasTexture {
    if (this.vfxStreakTex) return this.vfxStreakTex;
    const c = document.createElement('canvas');
    c.width = c.height = 256;
    const ctx = c.getContext('2d')!;
    const g = ctx.createRadialGradient(128, 128, 14, 128, 128, 126);
    g.addColorStop(0.0, 'rgba(255,255,255,1.0)');
    g.addColorStop(0.28, 'rgba(255,255,255,0.55)');
    g.addColorStop(0.62, 'rgba(255,255,255,0.14)');
    g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 256, 256);

    ctx.save();
    ctx.translate(128, 128);
    ctx.strokeStyle = 'rgba(255,255,255,0.85)';
    for (let i = 0; i < 14; i++) {
      const a = (i / 14) * Math.PI * 2 + (i % 3) * 0.19;
      const len = 76 + (i % 4) * 14;
      ctx.lineWidth = i % 2 === 0 ? 4 : 2;
      ctx.beginPath();
      ctx.moveTo(Math.cos(a) * 12, Math.sin(a) * 12);
      ctx.lineTo(Math.cos(a) * len, Math.sin(a) * len);
      ctx.stroke();
    }
    ctx.restore();

    this.vfxStreakTex = new THREE.CanvasTexture(c);
    this.vfxStreakTex.colorSpace = THREE.SRGBColorSpace;
    return this.vfxStreakTex;
  }

  getVfxScorchTex(): THREE.CanvasTexture {
    if (this.vfxScorchTex) return this.vfxScorchTex;
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const ctx = c.getContext('2d')!;
    const g = ctx.createRadialGradient(64, 64, 6, 64, 64, 62);
    g.addColorStop(0.0, 'rgba(10,12,18,0.88)');
    g.addColorStop(0.38, 'rgba(16,18,24,0.62)');
    g.addColorStop(0.68, 'rgba(22,20,26,0.28)');
    g.addColorStop(1.0, 'rgba(0,0,0,0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    ctx.save();
    ctx.translate(64, 64);
    for (let i = 0; i < 10; i++) {
      const a = (i / 10) * Math.PI * 2 + 0.3;
      ctx.strokeStyle = 'rgba(0,0,0,0.35)';
      ctx.lineWidth = 2 + (i % 3);
      ctx.beginPath();
      ctx.moveTo(Math.cos(a) * 10, Math.sin(a) * 10);
      ctx.lineTo(Math.cos(a) * (44 + (i % 3) * 8), Math.sin(a) * (44 + (i % 3) * 8));
      ctx.stroke();
    }
    ctx.restore();
    this.vfxScorchTex = new THREE.CanvasTexture(c);
    this.vfxScorchTex.colorSpace = THREE.SRGBColorSpace;
    return this.vfxScorchTex;
  }

  getVfxSlashTex(): THREE.CanvasTexture {
    if (this.vfxSlashTex) return this.vfxSlashTex;
    const c = document.createElement('canvas');
    c.width = 256;
    c.height = 128;
    const ctx = c.getContext('2d')!;
    ctx.translate(128, 118);
    for (let i = 0; i < 3; i++) {
      ctx.beginPath();
      ctx.arc(0, 0, 74 + i * 8, Math.PI * 1.12, Math.PI * 1.88);
      ctx.strokeStyle = i === 1 ? 'rgba(255,255,255,0.95)' : 'rgba(255,255,255,0.32)';
      ctx.lineWidth = i === 1 ? 10 : 18 - i * 4;
      ctx.lineCap = 'round';
      ctx.stroke();
    }
    this.vfxSlashTex = new THREE.CanvasTexture(c);
    this.vfxSlashTex.colorSpace = THREE.SRGBColorSpace;
    return this.vfxSlashTex;
  }

  private makeCanvasTex(size: number, draw: (ctx: CanvasRenderingContext2D, s: number) => void): THREE.CanvasTexture {
    const c = document.createElement('canvas');
    c.width = c.height = size;
    const ctx = c.getContext('2d')!;
    draw(ctx, size);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 4;
    return t;
  }

  getVfxHexTex(): THREE.CanvasTexture {
    if (this.vfxHexTex) return this.vfxHexTex;
    this.vfxHexTex = this.makeCanvasTex(256, (ctx, s) => {
      const m = s / 2;
      const g = ctx.createRadialGradient(m, m, 36, m, m, 124);
      g.addColorStop(0.0, 'rgba(255,255,255,0.0)');
      g.addColorStop(0.55, 'rgba(255,255,255,0.16)');
      g.addColorStop(0.76, 'rgba(255,255,255,0.55)');
      g.addColorStop(0.92, 'rgba(255,255,255,0.12)');
      g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      ctx.strokeStyle = 'rgba(255,255,255,0.95)';
      for (const [r, lw, rot] of [[106, 7, 0], [82, 3, Math.PI / 6]] as const) {
        ctx.beginPath();
        for (let i = 0; i < 6; i++) {
          const a = rot + (i / 6) * Math.PI * 2;
          const x = m + Math.cos(a) * r;
          const y = m + Math.sin(a) * r;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.lineWidth = lw;
        ctx.stroke();
      }
      ctx.lineWidth = 2.5;
      for (let i = 0; i < 6; i++) {
        const a = (i / 6) * Math.PI * 2;
        ctx.beginPath();
        ctx.moveTo(m + Math.cos(a) * 56, m + Math.sin(a) * 56);
        ctx.lineTo(m + Math.cos(a) * 116, m + Math.sin(a) * 116);
        ctx.stroke();
      }
    });
    return this.vfxHexTex;
  }

  getVfxChevronTex(): THREE.CanvasTexture {
    if (this.vfxChevronTex) return this.vfxChevronTex;
    this.vfxChevronTex = this.makeCanvasTex(256, (ctx, s) => {
      const m = s / 2;
      ctx.strokeStyle = 'rgba(255,255,255,0.95)';
      ctx.lineWidth = 6;
      for (let i = 0; i < 4; i++) {
        const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
        ctx.beginPath();
        ctx.arc(m, m, 96, a - 0.42, a + 0.42);
        ctx.stroke();
      }
      ctx.lineWidth = 9;
      ctx.lineCap = 'square';
      for (let i = 0; i < 4; i++) {
        const a = (i / 4) * Math.PI * 2;
        ctx.save();
        ctx.translate(m + Math.cos(a) * 86, m + Math.sin(a) * 86);
        ctx.rotate(a);
        ctx.beginPath();
        ctx.moveTo(-14, -22);
        ctx.lineTo(14, 0);
        ctx.lineTo(-14, 22);
        ctx.stroke();
        ctx.restore();
      }
    });
    return this.vfxChevronTex;
  }

  getVfxBlastPadTex(): THREE.CanvasTexture {
    if (this.vfxBlastPadTex) return this.vfxBlastPadTex;
    this.vfxBlastPadTex = this.makeCanvasTex(256, (ctx, s) => {
      const m = s / 2;
      const g = ctx.createRadialGradient(m, m, 4, m, m, 122);
      g.addColorStop(0.0, 'rgba(34,42,54,0.72)');
      g.addColorStop(0.66, 'rgba(24,30,40,0.48)');
      g.addColorStop(0.86, 'rgba(14,18,26,0.18)');
      g.addColorStop(1.0, 'rgba(0,0,0,0.0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(m, m, 122, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = 'rgba(255,190,74,0.92)';
      ctx.lineWidth = 6;
      ctx.setLineDash([14, 10]);
      ctx.beginPath();
      ctx.arc(m, m, 104, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.strokeStyle = 'rgba(255,215,130,0.6)';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(m, m, 94, 0, Math.PI * 2);
      ctx.stroke();
      ctx.strokeStyle = 'rgba(210,224,240,0.45)';
      ctx.lineWidth = 3;
      for (let i = 0; i < 4; i++) {
        const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
        ctx.beginPath();
        ctx.moveTo(m + Math.cos(a) * 68, m + Math.sin(a) * 68);
        ctx.lineTo(m + Math.cos(a) * 114, m + Math.sin(a) * 114);
        ctx.stroke();
      }
      ctx.strokeStyle = 'rgba(255,232,190,0.5)';
      ctx.lineWidth = 3;
      for (let i = 0; i < 4; i++) {
        const a = (i / 4) * Math.PI * 2;
        ctx.beginPath();
        ctx.moveTo(m + Math.cos(a) * 110, m + Math.sin(a) * 110);
        ctx.lineTo(m + Math.cos(a) * 120, m + Math.sin(a) * 120);
        ctx.stroke();
      }
    });
    return this.vfxBlastPadTex;
  }

  getVfxPlinthTex(): THREE.CanvasTexture {
    if (this.vfxPlinthTex) return this.vfxPlinthTex;
    this.vfxPlinthTex = this.makeCanvasTex(256, (ctx, s) => {
      const m = s / 2;
      const g = ctx.createRadialGradient(m, m, 8, m, m, 122);
      g.addColorStop(0.0, 'rgba(30,248,255,0.22)');
      g.addColorStop(0.58, 'rgba(18,175,214,0.14)');
      g.addColorStop(0.84, 'rgba(10,70,110,0.08)');
      g.addColorStop(1.0, 'rgba(0,0,0,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      ctx.strokeStyle = 'rgba(98,244,255,0.9)';
      ctx.lineWidth = 5;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (i / 6) * Math.PI * 2;
        const x = m + Math.cos(a) * 108;
        const y = m + Math.sin(a) * 108;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      ctx.stroke();
      ctx.strokeStyle = 'rgba(255,210,122,0.55)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(m, m, 86, 0, Math.PI * 2);
      ctx.stroke();
      ctx.strokeStyle = 'rgba(98,244,255,0.55)';
      ctx.lineWidth = 2;
      for (let i = 0; i < 6; i++) {
        const a = (i / 6) * Math.PI * 2;
        ctx.beginPath();
        ctx.moveTo(m + Math.cos(a) * 76, m + Math.sin(a) * 76);
        ctx.lineTo(m + Math.cos(a) * 116, m + Math.sin(a) * 116);
        ctx.stroke();
        ctx.fillStyle = 'rgba(180,252,255,0.85)';
        ctx.beginPath();
        ctx.arc(m + Math.cos(a) * 108, m + Math.sin(a) * 108, 4.5, 0, Math.PI * 2);
        ctx.fill();
      }
    });
    return this.vfxPlinthTex;
  }

  getVfxMyceliumTex(): THREE.CanvasTexture {
    if (this.vfxMyceliumTex) return this.vfxMyceliumTex;
    this.vfxMyceliumTex = this.makeCanvasTex(256, (ctx, s) => {
      const m = s / 2;
      const g = ctx.createRadialGradient(m, m, 10, m, m, 122);
      g.addColorStop(0.0, 'rgba(34,12,48,0.75)');
      g.addColorStop(0.55, 'rgba(64,18,86,0.45)');
      g.addColorStop(0.82, 'rgba(140,32,120,0.16)');
      g.addColorStop(1.0, 'rgba(0,0,0,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      ctx.lineCap = 'round';
      for (let i = 0; i < 12; i++) {
        const a = (i / 12) * Math.PI * 2 + (i % 3) * 0.17;
        ctx.strokeStyle = i % 3 === 0 ? 'rgba(92,248,200,0.52)' : 'rgba(220,76,196,0.58)';
        ctx.lineWidth = i % 2 === 0 ? 5 : 3;
        ctx.beginPath();
        ctx.moveTo(m + Math.cos(a) * 28, m + Math.sin(a) * 28);
        const mx = m + Math.cos(a + 0.18) * 70;
        const my = m + Math.sin(a + 0.18) * 70;
        const ex = m + Math.cos(a - 0.12) * (102 + (i % 3) * 10);
        const ey = m + Math.sin(a - 0.12) * (102 + (i % 3) * 10);
        ctx.quadraticCurveTo(mx, my, ex, ey);
        ctx.stroke();
        ctx.fillStyle = i % 2 === 0 ? 'rgba(120,255,220,0.75)' : 'rgba(255,110,224,0.68)';
        ctx.beginPath();
        ctx.arc(ex, ey, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }
    });
    return this.vfxMyceliumTex;
  }

  footprintTexForFaction(faction: number): THREE.CanvasTexture {
    if (faction === Faction.Axiom) return this.getVfxPlinthTex();
    if (faction === Faction.Xenovir) return this.getVfxMyceliumTex();
    return this.getVfxBlastPadTex();
  }

  selectionTexForFaction(faction: number): THREE.CanvasTexture {
    if (faction === Faction.Axiom) return this.getVfxHexTex();
    if (faction === Faction.Xenovir) return this.getVfxRingTex();
    return this.getVfxChevronTex();
  }

  selectionColorForFaction(faction: number): number {
    if (faction === Faction.Axiom) return 0x62f4ff;
    if (faction === Faction.Xenovir) return 0xe84aff;
    return 0xffc663;
  }

  ensureResourceFxTextures(): void {
    if (!this.plasmaSwirlTex) {
      const c = document.createElement('canvas');
      c.width = c.height = 128;
      const ctx = c.getContext('2d')!;
      const g = ctx.createRadialGradient(64, 64, 4, 64, 64, 62);
      g.addColorStop(0.0, 'rgba(210, 255, 255, 0.95)');
      g.addColorStop(0.32, 'rgba(56, 232, 255, 0.85)');
      g.addColorStop(0.68, 'rgba(18, 128, 224, 0.50)');
      g.addColorStop(1.0, 'rgba(8, 40, 120, 0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 128, 128);
      ctx.save();
      ctx.translate(64, 64);
      ctx.strokeStyle = 'rgba(230, 255, 255, 0.72)';
      ctx.lineWidth = 4;
      for (let i = 0; i < 4; i++) {
        ctx.beginPath();
        ctx.arc(0, 0, 18 + i * 9, i * 1.4, i * 1.4 + 2.3);
        ctx.stroke();
      }
      ctx.restore();
      this.plasmaSwirlTex = new THREE.CanvasTexture(c);
      this.plasmaSwirlTex.colorSpace = THREE.SRGBColorSpace;
    }
    if (!this.acidPoolTex) {
      this.acidPoolTex = this.createRadialGlowTexture(
        'rgba(185,255,140,0.92)',
        'rgba(86,232,88,0.52)',
        'rgba(18,64,20,0.0)',
      );
    }
    if (!this.plasmaVaporTex) {
      this.plasmaVaporTex = this.createRadialGlowTexture(
        'rgba(220,255,255,0.92)',
        'rgba(78,224,255,0.38)',
        'rgba(14,84,180,0.0)',
      );
    }
    if (!this.resourceGlowTex.has(ResourceKind.Resonance)) {
      this.resourceGlowTex.set(
        ResourceKind.Resonance,
        this.createRadialGlowTexture('rgba(255,210,255,0.92)', 'rgba(210,88,255,0.36)', 'rgba(80,20,160,0.0)'),
      );
      this.resourceGlowTex.set(
        ResourceKind.Flux,
        this.createRadialGlowTexture('rgba(205,255,255,0.90)', 'rgba(56,220,255,0.35)', 'rgba(12,72,180,0.0)'),
      );
      this.resourceGlowTex.set(
        ResourceKind.Alloy,
        this.createRadialGlowTexture('rgba(255,232,190,0.85)', 'rgba(255,152,66,0.30)', 'rgba(120,40,8,0.0)'),
      );
    }
  }
}
