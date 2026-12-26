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

  playSimEvent(eventType: number, arg: number): void {
    if (!this.ctx || !this.masterGain || this.muted || this.ctx.state !== 'running') return;
    const t = this.ctx.currentTime;

    if (eventType === SimEventKind.ShotFired) {
      const kind = Math.round(arg);
      if (kind === UnitKind.Ranger || kind === UnitKind.Aegis) {
        if (!this.canPlay('rail_rifle', 32)) return;
        this.playNoiseBurst(t, 0.04, 2100, 1.5, 0.14);
        this.playTone(t, 'sawtooth', 320, 110, 0.045, 0.11);
      } else if (kind === UnitKind.Argus) {
        if (!this.canPlay('argus_flak', 28)) return;
        this.playNoiseBurst(t, 0.035, 2400, 1.7, 0.12);
        this.playTone(t, 'square', 280, 90, 0.04, 0.09);
      } else if (kind === UnitKind.Vulcan) {
        if (!this.canPlay('vulcan_mortar', 70)) return;
        this.playNoiseBurst(t, 0.14, 520, 0.8, 0.24);
        this.playTone(t, 'sine', 140, 42, 0.16, 0.22);
      } else if (kind === UnitKind.PrismObelisk) {
        if (!this.canPlay('obelisk_beam', 55)) return;
        this.playTone(t, 'sine', 980, 220, 0.12, 0.18);
        this.playTone(t, 'triangle', 1480, 420, 0.08, 0.10);
      } else if (kind === UnitKind.SanctumWarden) {
        if (!this.canPlay('warden_pulse', 48)) return;
        this.playTone(t, 'sine', 620, 180, 0.10, 0.16);
        this.playTone(t, 'triangle', 1240, 360, 0.07, 0.09);
      } else if (kind === UnitKind.VeilCantor) {
        if (!this.canPlay('cantor_choir', 52)) return;
        this.playTone(t, 'sine', 540, 160, 0.12, 0.17);
        this.playTone(t, 'triangle', 1080, 320, 0.08, 0.10);
      } else if (kind === UnitKind.UmbraBombard) {
        if (!this.canPlay('bombard_mortar', 72)) return;
        this.playNoiseBurst(t, 0.16, 480, 0.75, 0.26);
        this.playTone(t, 'sine', 120, 38, 0.18, 0.24);
      } else if (
        kind === UnitKind.VectorDrone ||
        kind === UnitKind.Tessera ||
        kind === UnitKind.NaniteWeaver
      ) {
        if (!this.canPlay('axiom_zap', 42)) return;
        this.playTone(t, 'triangle', 840, 260, 0.085, 0.14);
      } else if (kind === UnitKind.VesperSlinger) {
        if (!this.canPlay('vesper', 60)) return;
        this.playTone(t, 'sine', 380, 140, 0.11, 0.15);
      } else {
        if (!this.canPlay('melee', 50)) return;
        this.playNoiseBurst(t, 0.035, 2900, 2.0, 0.08);
      }
    } else if (eventType === SimEventKind.RailBeam) {
      if (!this.canPlay('valkyrie_rail', 85)) return;
      this.playNoiseBurst(t, 0.16, 1100, 0.9, 0.28);
      this.playTone(t, 'sawtooth', 520, 68, 0.22, 0.30);
    } else if (eventType === SimEventKind.EmpPulse) {
      if (!this.canPlay('emp', 100)) return;
      this.playTone(t, 'sine', 920, 48, 0.28, 0.32);
      this.playNoiseBurst(t, 0.14, 1500, 1.2, 0.20);
    } else if (eventType === SimEventKind.BioNova) {
      if (!this.canPlay('bionova', 100)) return;
      this.playNoiseBurst(t, 0.26, 460, 0.7, 0.36);
      this.playTone(t, 'sine', 160, 38, 0.28, 0.34);
    } else if (eventType === SimEventKind.SplashExplosion) {
      if (!this.canPlay('splash', 60)) return;
      this.playNoiseBurst(t, 0.18, 600, 0.8, 0.26);
      this.playTone(t, 'sine', 150, 42, 0.18, 0.24);
    } else if (eventType === SimEventKind.DashOrBuff) {
      if (!this.canPlay('buff', 80)) return;
      this.playNoiseBurst(t, 0.12, 3200, 1.4, 0.18);
      this.playTone(t, 'triangle', 460, 1020, 0.11, 0.14);
    } else if (eventType === SimEventKind.PounceOrShift) {
      if (!this.canPlay('shift', 65)) return;
      this.playTone(t, 'sine', 880, 280, 0.12, 0.18);
    } else if (eventType === SimEventKind.UnitDied) {
      if (!this.canPlay('die', 45)) return;
      this.playNoiseBurst(t, 0.07, 920, 1.0, 0.10);
    }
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
