"""Original procedural background music + subtle sound effects.

The music is generated from scratch (no samples), so there is no copyright or Content ID risk.
Each video gets a different seed -> different key, chord progression and texture.
"""
from __future__ import annotations

import numpy as np

SR = 48000

PROGRESSIONS = [
    [0, 5, 3, 4], [0, 3, 4, 4], [0, 5, 1, 4], [5, 3, 0, 4], [0, 4, 5, 3], [1, 4, 0, 5],
]
SCALE_MAJOR = [0, 2, 4, 5, 7, 9, 11]


def _midi_hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _chord(root_degree: int, key: int, octave: int = 3) -> list[float]:
    notes = []
    for k in (0, 2, 4, 6):  # 7th chords
        deg = root_degree + k
        semis = SCALE_MAJOR[deg % 7] + 12 * (deg // 7)
        notes.append(12 * (octave + 1) + key + semis)
    return notes


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    # one-pole low-pass, vectorized via cumulative filter approximation (two passes)
    a = np.exp(-2 * np.pi * cutoff / SR)
    from scipy.signal import lfilter  # type: ignore
    return lfilter([1 - a], [1, -a], x)


def _lp(x: np.ndarray, cutoff: float) -> np.ndarray:
    try:
        return _lowpass(_lowpass(x, cutoff), cutoff)
    except Exception:
        # fallback: moving average
        k = max(1, int(SR / cutoff / 2))
        return np.convolve(x, np.ones(k) / k, mode="same")


def generate_music(duration: float, seed: int, bpm: int | None = None) -> np.ndarray:
    """Calm, modern 'explainer' bed: soft pads, sub bass, gentle plucks. Stereo float32."""
    rng = np.random.default_rng(seed)
    bpm = bpm or int(rng.choice([84, 88, 92, 96]))
    key = int(rng.integers(0, 12))
    prog = PROGRESSIONS[int(rng.integers(0, len(PROGRESSIONS)))]
    beat = 60.0 / bpm
    bar = beat * 4
    n = int(duration * SR) + SR
    t = np.arange(n) / SR
    L = np.zeros(n, np.float32)
    R = np.zeros(n, np.float32)
    n_bars = int(np.ceil(duration / bar)) + 1
    for b in range(n_bars):
        deg = prog[b % len(prog)]
        notes = _chord(deg, key, 3)
        s0 = int(b * bar * SR)
        s1 = min(n, int((b + 1) * bar * SR) + int(0.6 * SR))
        if s0 >= n:
            break
        seg = t[s0:s1] - b * bar
        env = np.minimum(1, seg / 0.9) * np.exp(-np.maximum(0, seg - bar) / 0.35)
        for i, m in enumerate(notes):
            f = _midi_hz(m)
            det = 1 + (rng.random() - 0.5) * 0.004
            ph = rng.random() * 6.28
            tone = (np.sin(2 * np.pi * f * seg + ph) + 0.35 * np.sin(2 * np.pi * 2 * f * det * seg)
                    + 0.12 * np.sin(2 * np.pi * 3 * f * seg))
            pan = 0.3 + 0.4 * (i / 3)
            L[s0:s1] += (tone * env * 0.06 * (1 - pan)).astype(np.float32)
            R[s0:s1] += (tone * env * 0.06 * pan).astype(np.float32)
        # sub bass on beats 1 and 3
        root_hz = _midi_hz(12 * 2 + key + SCALE_MAJOR[deg % 7])
        for bt in (0, 2):
            p0 = s0 + int(bt * beat * SR)
            p1 = min(n, p0 + int(beat * 1.8 * SR))
            if p0 >= n:
                continue
            st = np.arange(p1 - p0) / SR
            benv = np.minimum(1, st / 0.02) * np.exp(-st / 0.9)
            bass = np.sin(2 * np.pi * root_hz * st) * benv * 0.11
            L[p0:p1] += bass.astype(np.float32)
            R[p0:p1] += bass.astype(np.float32)
        # sparse plucks (pentatonic) every 8th note with probability
        for e in range(8):
            if rng.random() > 0.38:
                continue
            p0 = s0 + int(e * beat / 2 * SR)
            p1 = min(n, p0 + int(0.9 * SR))
            if p0 >= n:
                continue
            deg2 = int(rng.choice([0, 1, 2, 4, 5]))
            m = 12 * 6 + key + SCALE_MAJOR[(deg + deg2) % 7]
            f = _midi_hz(m)
            st = np.arange(p1 - p0) / SR
            penv = np.minimum(1, st / 0.005) * np.exp(-st / 0.22)
            pl = (np.sin(2 * np.pi * f * st) + 0.2 * np.sin(2 * np.pi * 2 * f * st)) * penv * 0.028
            pan = rng.random()
            L[p0:p1] += (pl * (1 - pan)).astype(np.float32)
            R[p0:p1] += (pl * pan).astype(np.float32)
        # soft shaker on off-beats
        for e in range(8):
            p0 = s0 + int((e + 0.5) * beat / 2 * SR)
            p1 = min(n, p0 + int(0.06 * SR))
            if p0 >= n:
                continue
            st = np.arange(p1 - p0) / SR
            nz = rng.standard_normal(p1 - p0) * np.exp(-st / 0.015) * 0.008
            L[p0:p1] += nz.astype(np.float32)
            R[p0:p1] += nz.astype(np.float32)
    L, R = _lp(L, 5200), _lp(R, 5200)
    # simple stereo delay/reverb tail
    d = int(beat * 0.75 * SR)
    L[d:] += 0.22 * R[:-d]
    R[d:] += 0.22 * L[:-d]
    out = np.stack([L, R], axis=1)[: int(duration * SR)]
    # fade in/out
    fi, fo = int(1.5 * SR), int(3.0 * SR)
    out[:fi] *= np.linspace(0, 1, fi)[:, None]
    out[-fo:] *= np.linspace(1, 0, fo)[:, None]
    peak = np.max(np.abs(out)) or 1
    return (out / peak * 0.7).astype(np.float32)


def whoosh(seed: int = 0, dur: float = 0.45) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    env = np.sin(np.pi * t / dur) ** 2
    sweep = _lp(noise, 1800) * env
    s = (sweep / (np.max(np.abs(sweep)) or 1) * 0.5).astype(np.float32)
    return np.stack([s, s], axis=1)


def tick(dur: float = 0.12) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * 1400 * t) * np.exp(-t / 0.018) * 0.5).astype(np.float32)
    return np.stack([s, s], axis=1)


def place(track: np.ndarray, clip: np.ndarray, at_sec: float, gain: float = 1.0):
    i = int(at_sec * SR)
    if i >= len(track):
        return
    j = min(len(track), i + len(clip))
    track[i:j] += clip[: j - i] * gain
