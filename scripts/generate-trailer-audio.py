import math
import os
import random
import struct
import wave

SAMPLE_RATE = 48000
DURATION = 15.0
NUM_SAMPLES = int(SAMPLE_RATE * DURATION)
OUT_PATH = r"C:\Users\derek\.gemini\antigravity\brain\7d66fba6-643b-4fa1-b23e-2ca95c386fb9\scratch\trailer\trailer_audio.wav"


def soft_clip(x: float) -> float:
    return math.tanh(x * 0.95)


def add_bwaam(left, right, t0: float, dur: float, f0: float, amp: float, brightness: float = 1.0):
    i0 = max(0, int(t0 * SAMPLE_RATE))
    i1 = min(NUM_SAMPLES, int((t0 + dur) * SAMPLE_RATE))
    rng = random.Random(int(t0 * 1000) + 17)
    lp = 0.0
    for i in range(i0, i1):
        lt = (i - i0) / SAMPLE_RATE
        env = min(1.0, lt / 0.035) * math.exp(-lt * (2.6 / dur))
        # Slight pitch drop for heavy cinematic brass weight
        freq = f0 * (1.0 + 0.06 * math.exp(-lt * 10.0))
        sub = math.sin(2.0 * math.pi * freq * lt)
        fifth = math.sin(2.0 * math.pi * (freq * 1.5) * lt)
        # Rich brassy saw-like harmonic stack
        brass = 0.0
        for h in range(1, 7):
            brass += (math.sin(2.0 * math.pi * freq * h * lt + 0.15 * h) / (h ** (1.15 / brightness)))
        noise = (rng.random() * 2.0 - 1.0) * math.exp(-lt * 12.0) * 0.25
        lp = lp * 0.85 + (brass * 0.42 + noise) * 0.15
        sL = (sub * 0.72 + fifth * 0.22 + brass * 0.35 + lp * 0.45) * env * amp
        sR = (sub * 0.72 + fifth * 0.22 + brass * 0.33 * math.cos(0.05) + lp * 0.48) * env * amp
        left[i] += sL
        right[i] += sR


def add_perc_hit(left, right, t0: float, dur: float, f_start: float, f_end: float, amp: float, pan: float = 0.0):
    i0 = max(0, int(t0 * SAMPLE_RATE))
    i1 = min(NUM_SAMPLES, int((t0 + dur) * SAMPLE_RATE))
    rng = random.Random(int(t0 * 1000) + 99)
    phase = 0.0
    gL = math.sqrt(0.5 * (1.0 - pan))
    gR = math.sqrt(0.5 * (1.0 + pan))
    for i in range(i0, i1):
        lt = (i - i0) / SAMPLE_RATE
        freq = f_end + (f_start - f_end) * math.exp(-lt * 32.0)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        body = math.sin(phase) * math.exp(-lt * (7.5 / max(0.15, dur)))
        snap = (rng.random() * 2.0 - 1.0) * math.exp(-lt * 45.0) * 0.45
        val = (body + snap) * amp
        left[i] += val * gL
        right[i] += val * gR


def add_cyber_cut(left, right, t0: float, amp: float, pitch: float = 1100.0, pan: float = 0.0):
    i0 = max(0, int(t0 * SAMPLE_RATE))
    i1 = min(NUM_SAMPLES, int((t0 + 0.16) * SAMPLE_RATE))
    rng = random.Random(int(t0 * 1000) + 33)
    gL = math.sqrt(0.5 * (1.0 - pan))
    gR = math.sqrt(0.5 * (1.0 + pan))
    for i in range(i0, i1):
        lt = (i - i0) / SAMPLE_RATE
        env = math.exp(-lt * 26.0)
        tone = math.sin(2.0 * math.pi * pitch * (1.0 - 0.55 * lt / 0.16) * lt)
        glitch = (rng.random() * 2.0 - 1.0) * 0.35
        val = (tone * 0.65 + glitch) * env * amp
        left[i] += val * gL
        right[i] += val * gR


def add_rail_shot(left, right, t0: float, amp: float, pan: float = 0.0):
    i0 = max(0, int(t0 * SAMPLE_RATE))
    i1 = min(NUM_SAMPLES, int((t0 + 0.36) * SAMPLE_RATE))
    rng = random.Random(int(t0 * 1000) + 211)
    phase = 0.0
    gL = math.sqrt(0.5 * (1.0 - pan))
    gR = math.sqrt(0.5 * (1.0 + pan))
    for i in range(i0, i1):
        lt = (i - i0) / SAMPLE_RATE
        freq = 160.0 + 2800.0 * math.exp(-lt * 22.0)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        zap = math.sin(phase) * math.exp(-lt * 11.0)
        crack = (rng.random() * 2.0 - 1.0) * math.exp(-lt * 28.0) * 0.55
        val = (zap * 0.78 + crack) * amp
        left[i] += val * gL
        right[i] += val * gR


def add_emp_drop(left, right, t0: float, amp: float):
    i0 = max(0, int(t0 * SAMPLE_RATE))
    i1 = min(NUM_SAMPLES, int((t0 + 0.65) * SAMPLE_RATE))
    phase = 0.0
    for i in range(i0, i1):
        lt = (i - i0) / SAMPLE_RATE
        freq = 42.0 + 620.0 * math.exp(-lt * 9.0)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        wobble = 0.7 + 0.3 * math.sin(2.0 * math.pi * 24.0 * lt)
        val = math.sin(phase) * wobble * math.exp(-lt * 4.8) * amp
        left[i] += val
        right[i] += val


def add_xenovir_chime(left, right, t0: float, amp: float):
    i0 = max(0, int(t0 * SAMPLE_RATE))
    i1 = min(NUM_SAMPLES, int((t0 + 1.1) * SAMPLE_RATE))
    for i in range(i0, i1):
        lt = (i - i0) / SAMPLE_RATE
        env = min(1.0, lt / 0.14) * math.exp(-lt * 2.4)
        # Eerie dissonant bio-whale / crystalline harmonics
        s1 = math.sin(2.0 * math.pi * (415.0 + 14.0 * math.sin(lt * 5.0)) * lt)
        s2 = math.sin(2.0 * math.pi * (622.0 - 9.0 * math.sin(lt * 3.7)) * lt)
        s3 = math.sin(2.0 * math.pi * 155.5 * lt)
        left[i] += (s1 * 0.45 + s2 * 0.25 + s3 * 0.3) * env * amp
        right[i] += (s1 * 0.30 + s2 * 0.45 + s3 * 0.3) * env * amp


def add_bionova_roar(left, right, t0: float, amp: float):
    i0 = max(0, int(t0 * SAMPLE_RATE))
    i1 = min(NUM_SAMPLES, int((t0 + 0.85) * SAMPLE_RATE))
    rng = random.Random(int(t0 * 1000) + 503)
    lp = 0.0
    for i in range(i0, i1):
        lt = (i - i0) / SAMPLE_RATE
        env = min(1.0, lt / 0.03) * math.exp(-lt * 3.2)
        sub = math.sin(2.0 * math.pi * (72.0 - 28.0 * lt) * lt)
        growl = math.sin(2.0 * math.pi * 108.0 * lt + 1.8 * math.sin(2.0 * math.pi * 31.0 * lt))
        n = (rng.random() * 2.0 - 1.0)
        lp = lp * 0.82 + n * 0.18
        val = (sub * 0.65 + growl * 0.35 + lp * 0.45) * env * amp
        left[i] += val
        right[i] += val * 0.96


def main():
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    left = [0.0] * NUM_SAMPLES
    right = [0.0] * NUM_SAMPLES
    rng = random.Random(42)

    # 1. Brooding dark C1/G1 sub-drone & atmospheric tension pad (0.0s - 15.0s)
    lpL = 0.0
    lpR = 0.0
    for i in range(NUM_SAMPLES):
        t = i / SAMPLE_RATE
        # Silence drop right before 13.0s climax slam (12.88s - 13.00s)
        if 12.88 <= t < 13.00:
            continue
        fade_in = min(1.0, t / 0.35)
        fade_out = 1.0 if t < 14.3 else max(0.0, (15.0 - t) / 0.7)
        swell = 0.22 + 0.12 * math.sin(t * 1.4)
        if t >= 8.9:
            swell += 0.08
        c1 = math.sin(2.0 * math.pi * 32.70 * t)
        g1 = math.sin(2.0 * math.pi * 49.00 * t + 0.4)
        c2 = math.sin(2.0 * math.pi * 65.41 * t)
        pad = math.sin(2.0 * math.pi * 130.81 * t + 0.3 * math.sin(t * 2.2)) * 0.35
        pad_minor = math.sin(2.0 * math.pi * 155.56 * t) * 0.25
        air = (rng.random() * 2.0 - 1.0) * 0.08
        lpL = lpL * 0.94 + air * 0.06
        lpR = lpR * 0.94 + ((rng.random() * 2.0 - 1.0) * 0.08) * 0.06
        env = fade_in * fade_out * swell
        left[i] += (c1 * 0.55 + g1 * 0.28 + c2 * 0.18 + pad + pad_minor + lpL) * env
        right[i] += (c1 * 0.55 + g1 * 0.28 + c2 * 0.18 + pad * 0.92 + pad_minor * 1.05 + lpR) * env

    # 2. Signature BWAAM drops aligned to major act shifts
    add_bwaam(left, right, 0.04, 1.25, 49.0, 0.52, 0.9)
    add_bwaam(left, right, 1.30, 1.2, 58.27, 0.48, 1.0)
    add_bwaam(left, right, 2.60, 1.1, 65.4, 0.52, 1.1)
    add_bwaam(left, right, 3.40, 0.95, 41.2, 0.56, 1.2)
    add_bwaam(left, right, 4.80, 1.5, 49.0, 0.65, 1.25)
    add_bwaam(left, right, 8.90, 1.3, 43.65, 0.62, 1.2)
    add_bwaam(left, right, 10.70, 1.4, 49.0, 0.68, 1.3)
    # Huge title slam at 13.00s
    add_bwaam(left, right, 13.00, 1.95, 32.7, 0.88, 1.35)
    add_perc_hit(left, right, 13.00, 0.9, 135.0, 34.0, 0.92, 0.0)

    # 3. Crisp cyber/tech cut hits on portrait & split switches
    for idx, ct in enumerate([1.30, 2.60, 3.40, 4.10, 7.30, 7.83, 8.36, 9.40, 9.85, 10.30]):
        pan = -0.35 if idx % 2 == 0 else 0.35
        add_cyber_cut(left, right, ct, 0.32, 950.0 + idx * 85.0, pan)
        add_perc_hit(left, right, ct, 0.25, 120.0, 42.0, 0.34, pan * 0.5)

    # 4. Driving Battle 1 Percussion (4.80s - 7.25s) + Railgun / EMP SFX
    t = 4.80
    step_idx = 0
    while t < 7.25:
        add_perc_hit(left, right, t, 0.32, 145.0, 42.0, 0.55 if step_idx % 2 == 0 else 0.36, -0.2 if step_idx % 2 else 0.2)
        t += 0.30
        step_idx += 1
    add_rail_shot(left, right, 5.25, 0.48, -0.35)
    add_rail_shot(left, right, 6.05, 0.52, 0.30)
    add_emp_drop(left, right, 6.40, 0.56)
    add_rail_shot(left, right, 6.80, 0.46, -0.15)

    # 5. Alien Twist Chimes (8.90s - 10.65s)
    add_xenovir_chime(left, right, 8.92, 0.44)
    add_xenovir_chime(left, right, 9.87, 0.36)

    # 6. Double-time Battle 2 Climax Percussion (10.70s - 12.82s) + Bio-Nova Roars + Riser
    t = 10.70
    step_idx = 0
    while t < 12.82:
        add_perc_hit(left, right, t, 0.24, 165.0, 40.0, 0.62 if step_idx % 2 == 0 else 0.42, -0.28 if step_idx % 2 else 0.28)
        t += 0.20
        step_idx += 1
    add_bionova_roar(left, right, 11.20, 0.55)
    add_rail_shot(left, right, 11.75, 0.42, 0.4)
    add_bionova_roar(left, right, 12.18, 0.60)

    # Tension riser 11.55s -> 12.88s ending cleanly before 120ms dead-silence drop
    i0 = int(11.55 * SAMPLE_RATE)
    i1 = int(12.88 * SAMPLE_RATE)
    phase = 0.0
    for i in range(i0, i1):
        p = (i - i0) / max(1, (i1 - i0))
        freq = 120.0 + 1350.0 * (p ** 2.2)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        riser = math.sin(phase) * (0.25 + 0.45 * p)
        whoosh = (rng.random() * 2.0 - 1.0) * 0.22 * (p ** 1.5)
        left[i] += (riser + whoosh) * (p ** 0.8) * 0.45
        right[i] += (riser - whoosh) * (p ** 0.8) * 0.45

    # Hard cut silence gate 12.88s - 13.00s so the 13.00s title slam hits like thunder
    for i in range(int(12.88 * SAMPLE_RATE), int(13.00 * SAMPLE_RATE)):
        left[i] = 0.0
        right[i] = 0.0

    # Master soft-clip and normalize to -1.0 dBFS (~0.891)
    peak = 1e-6
    for i in range(NUM_SAMPLES):
        left[i] = soft_clip(left[i])
        right[i] = soft_clip(right[i])
        peak = max(peak, abs(left[i]), abs(right[i]))

    scale = 0.891 / peak
    with wave.open(OUT_PATH, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        frames = bytearray(NUM_SAMPLES * 4)
        for i in range(NUM_SAMPLES):
            l_val = max(-32767, min(32767, int(left[i] * scale * 32767)))
            r_val = max(-32767, min(32767, int(right[i] * scale * 32767)))
            struct.pack_into("<hh", frames, i * 4, l_val, r_val)
        wf.writeframes(frames)

    print(f"Generated {OUT_PATH} ({DURATION}s @ {SAMPLE_RATE}Hz stereo, peak scale={scale:.3f})")


if __name__ == "__main__":
    main()
