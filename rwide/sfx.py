"""Synthesised game sound effects written as 16-bit mono WAV."""
import io
import math
import random
import struct
import wave

RATE = 22050
KINDS = ["cannon", "gun", "laser", "plasma", "missile", "explosion", "select", "move", "alert", "repair", "engine"]


def samples(kind="cannon", seed=1, pitch=1.0, length=1.0):
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    rng = random.Random(seed)
    pitch, length = max(.25, min(4.0, float(pitch))), max(.2, min(4.0, float(length)))
    pitch *= rng.uniform(.92, 1.08)
    seconds = {"cannon": .55, "gun": .18, "laser": .28, "plasma": .42, "missile": .8, "explosion": 1.1,
               "select": .14, "move": .22, "alert": .7, "repair": .6, "engine": 1.0}[kind] * length
    out, phase, low = [], 0.0, 0.0
    total = int(RATE * seconds)
    for i in range(total):
        t, p = i / RATE, i / total
        noise = rng.uniform(-1, 1)
        freq, mix, hiss, env = 440.0, 0.0, 0.0, (1 - p) ** 2
        if kind == "cannon":
            freq, mix, hiss, env = 110 - 70 * p, .9, .8 * (1 - p), math.exp(-6 * p)
        elif kind == "gun":
            freq, mix, hiss, env = 190 - 90 * p, .4, 1.0, math.exp(-9 * p)
        elif kind == "laser":
            freq, mix = 1800 * (1 - p) + 240, .8
        elif kind == "plasma":
            freq, mix, hiss = 520 - 300 * p + 90 * math.sin(t * 190), .8, .2
        elif kind == "missile":
            freq, mix, hiss, env = 90 + 60 * p, .2, .9, min(1, p * 12) * (1 - p)
        elif kind == "explosion":
            freq, mix, hiss, env = 70 - 40 * p, .7, 1.0, math.exp(-4 * p)
        elif kind == "select":
            freq, mix = 880 if p < .5 else 1320, .5
        elif kind == "move":
            freq, mix = 520 + 260 * p, .5
        elif kind == "alert":
            freq, mix, env = 740 if int(p * 4) % 2 == 0 else 560, .5, min(1, (1 - p) * 8)
        elif kind == "repair":
            freq, mix, hiss, env = 300 + 120 * math.sin(t * 40), .4, .1, .6 * math.sin(math.pi * p)
        elif kind == "engine":
            freq, mix, hiss, env = 58 + 4 * math.sin(t * 25), .7, .25, min(1, p * 8, (1 - p) * 8)
        phase += 2 * math.pi * freq * pitch / RATE
        low += (noise - low) * min(1.0, .25 * pitch)
        tone = math.sin(phase) if kind != "engine" else math.asin(math.sin(phase)) * .64
        out.append((tone * mix + low * hiss * 1.6) * env)
    peak = max(map(abs, out), default=1) or 1
    fade = min(200, total)
    return [v / peak * .85 * min(1, (total - i) / fade) for i, v in enumerate(out)]


def wav(kind="cannon", seed=1, pitch=1.0, length=1.0):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        data = samples(kind, seed, pitch, length)
        handle.writeframes(struct.pack(f"<{len(data)}h", *(int(v * 32767) for v in data)))
    return buffer.getvalue()
