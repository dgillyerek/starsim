import { SimEventKind, UnitKind } from './simBridge';

export class SoundEngine {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private noiseBuffer: AudioBuffer | null = null;
  private muted = false;
  private lastPlayed = new Map<string, number>();

  unlock(): void {
    if (!this.ctx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtx) return;
      this.ctx = new AudioCtx();
      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = this.muted ? 0 : 0.35;
      this.masterGain.connect(this.ctx.destination);
      this.noiseBuffer = this.createNoiseBuffer(this.ctx);
    }
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume();
    }
  }

  setMuted(muted: boolean): void {
    this.muted = muted;
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setTargetAtTime(muted ? 0 : 0.35, this.ctx.currentTime, 0.02);
    }
  }

  isMuted(): boolean {
    return this.muted;
  }

  private createNoiseBuffer(ctx: AudioContext): AudioBuffer {
    const len = ctx.sampleRate * 0.5;
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < len; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    return buf;
  }

  private canPlay(key: string, minGapMs: number): boolean {
    if (this.muted || !this.ctx || !this.masterGain || this.ctx.state !== 'running') {
      return false;
    }
    const now = performance.now();
    const prev = this.lastPlayed.get(key) ?? 0;
    if (now - prev < minGapMs) return false;
    this.lastPlayed.set(key, now);
    return true;
  }

  playCommand(kind: 'move' | 'attack' | 'ability'): void {
    if (!this.canPlay(`cmd_${kind}`, 45) || !this.ctx || !this.masterGain) return;
    const t = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = kind === 'attack' ? 'triangle' : 'sine';
    const baseFreq = kind === 'attack' ? 760 : kind === 'ability' ? 960 : 590;
    osc.frequency.setValueAtTime(baseFreq, t);
    osc.frequency.exponentialRampToValueAtTime(baseFreq * 1.38, t + 0.045);

    gain.gain.setValueAtTime(0.13, t);
    gain.gain.exponentialRampToValueAtTime(0.001, t + 0.065);

    osc.connect(gain);
    gain.connect(this.masterGain);
    osc.start(t);
    osc.stop(t + 0.07);
  }

  private static readonly SHOT_SFX: Record<number, { k: string; g: number; n?: [number, number, number, number]; t?: [OscillatorType, number, number, number, number]; t2?: [OscillatorType, number, number, number, number] }> = {
    [UnitKind.Ranger]: { k: 'rail_rifle', g: 32, n: [0.04, 2100, 1.5, 0.14], t: ['sawtooth', 320, 110, 0.045, 0.11] },
    [UnitKind.Aegis]: { k: 'rail_rifle', g: 32, n: [0.04, 2100, 1.5, 0.14], t: ['sawtooth', 320, 110, 0.045, 0.11] },
    [UnitKind.Argus]: { k: 'argus_flak', g: 28, n: [0.035, 2400, 1.7, 0.12], t: ['square', 280, 90, 0.04, 0.09] },
    [UnitKind.Vulcan]: { k: 'vulcan_mortar', g: 70, n: [0.14, 520, 0.8, 0.24], t: ['sine', 140, 42, 0.16, 0.22] },
    [UnitKind.PrismObelisk]: { k: 'obelisk_beam', g: 55, t: ['sine', 980, 220, 0.12, 0.18], t2: ['triangle', 1480, 420, 0.08, 0.10] },
    [UnitKind.SanctumWarden]: { k: 'warden_pulse', g: 48, t: ['sine', 620, 180, 0.10, 0.16], t2: ['triangle', 1240, 360, 0.07, 0.09] },
    [UnitKind.VeilCantor]: { k: 'cantor_choir', g: 52, t: ['sine', 540, 160, 0.12, 0.17], t2: ['triangle', 1080, 320, 0.08, 0.10] },
    [UnitKind.UmbraBombard]: { k: 'bombard_mortar', g: 72, n: [0.16, 480, 0.75, 0.26], t: ['sine', 120, 38, 0.18, 0.24] },
    [UnitKind.VectorDrone]: { k: 'axiom_zap', g: 42, t: ['triangle', 840, 260, 0.085, 0.14] },
    [UnitKind.Tessera]: { k: 'axiom_zap', g: 42, t: ['triangle', 840, 260, 0.085, 0.14] },
    [UnitKind.NaniteWeaver]: { k: 'axiom_zap', g: 42, t: ['triangle', 840, 260, 0.085, 0.14] },
    [UnitKind.VesperSlinger]: { k: 'vesper', g: 60, t: ['sine', 380, 140, 0.11, 0.15] },
  };
  private static readonly EVENT_SFX: Record<number, { k: string; g: number; n?: [number, number, number, number]; t?: [OscillatorType, number, number, number, number] }> = {
    [SimEventKind.RailBeam]: { k: 'valkyrie_rail', g: 85, n: [0.16, 1100, 0.9, 0.28], t: ['sawtooth', 520, 68, 0.22, 0.30] },
    [SimEventKind.EmpPulse]: { k: 'emp', g: 100, n: [0.14, 1500, 1.2, 0.20], t: ['sine', 920, 48, 0.28, 0.32] },
    [SimEventKind.BioNova]: { k: 'bionova', g: 100, n: [0.26, 460, 0.7, 0.36], t: ['sine', 160, 38, 0.28, 0.34] },
    [SimEventKind.SplashExplosion]: { k: 'splash', g: 60, n: [0.18, 600, 0.8, 0.26], t: ['sine', 150, 42, 0.18, 0.24] },
    [SimEventKind.DashOrBuff]: { k: 'buff', g: 80, n: [0.12, 3200, 1.4, 0.18], t: ['triangle', 460, 1020, 0.11, 0.14] },
    [SimEventKind.PounceOrShift]: { k: 'shift', g: 65, t: ['sine', 880, 280, 0.12, 0.18] },
    [SimEventKind.UnitDied]: { k: 'die', g: 45, n: [0.07, 920, 1.0, 0.10] },
  };

  playSimEvent(eventType: number, arg: number): void {
    if (!this.ctx || !this.masterGain || this.muted || this.ctx.state !== 'running') return;
    const t = this.ctx.currentTime;
    const s = eventType === SimEventKind.ShotFired
      ? SoundEngine.SHOT_SFX[Math.round(arg)] ?? { k: 'melee', g: 50, n: [0.035, 2900, 2.0, 0.08] as [number, number, number, number] }
      : SoundEngine.EVENT_SFX[eventType];
    if (!s || !this.canPlay(s.k, s.g)) return;
    if (s.n) this.playNoiseBurst(t, s.n[0], s.n[1], s.n[2], s.n[3]);
    if (s.t) this.playTone(t, s.t[0], s.t[1], s.t[2], s.t[3], s.t[4]);
    const t2 = 't2' in s ? (s.t2 as [OscillatorType, number, number, number, number] | undefined) : undefined;
    if (t2) this.playTone(t, t2[0], t2[1], t2[2], t2[3], t2[4]);
  }

  private playTone(
    t: number,
    type: OscillatorType,
    f0: number,
    f1: number,
    dur: number,
    vol: number,
  ): void {
    if (!this.ctx || !this.masterGain) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(f0, t);
    osc.frequency.exponentialRampToValueAtTime(Math.max(20, f1), t + dur);
    gain.gain.setValueAtTime(vol, t);
    gain.gain.exponentialRampToValueAtTime(0.001, t + dur);
    osc.connect(gain);
    gain.connect(this.masterGain);
    osc.start(t);
    osc.stop(t + dur + 0.01);
  }

  private playNoiseBurst(
    t: number,
    dur: number,
    filterFreq: number,
    q: number,
    vol: number,
  ): void {
    if (!this.ctx || !this.masterGain || !this.noiseBuffer) return;
    const src = this.ctx.createBufferSource();
    src.buffer = this.noiseBuffer;
    const filter = this.ctx.createBiquadFilter();
    filter.type = 'bandpass';
    filter.frequency.setValueAtTime(filterFreq, t);
    filter.Q.value = q;
    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(vol, t);
    gain.gain.exponentialRampToValueAtTime(0.001, t + dur);
    src.connect(filter);
    filter.connect(gain);
    gain.connect(this.masterGain);
    src.start(t);
    src.stop(t + dur + 0.01);
  }
}
