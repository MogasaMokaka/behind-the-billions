"""Synthesize licence-free default sound effects with numpy.

Writes whoosh.wav, pop.wav, ding.wav, cash.wav into assets/sfx/.
Run:  .venv\\Scripts\\python -m btb.audio.make_sfx
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "sfx"


def _t(sec: float) -> np.ndarray:
    return np.arange(int(SR * sec)) / SR


def _env(n: int, attack: float, release: float) -> np.ndarray:
    a = max(1, int(SR * attack))
    env = np.ones(n)
    env[:a] = np.linspace(0, 1, a)
    r_len = n - a
    if r_len > 0:
        env[a:] = np.exp(-np.linspace(0, release, r_len))
    return env


def whoosh(rng: np.random.Generator) -> np.ndarray:
    dur = 0.55
    t = _t(dur)
    n = len(t)
    noise = rng.standard_normal(n)
    # sweeping band-pass via simple one-pole filters whose cutoff moves up then down
    cutoff = 300 + 3500 * np.sin(np.pi * t / dur) ** 2
    out = np.zeros(n)
    lp = 0.0
    lp2 = 0.0
    for i in range(n):
        a = 1 - np.exp(-2 * np.pi * cutoff[i] / SR)
        lp += a * (noise[i] - lp)
        lp2 += a * (lp - lp2)
        out[i] = lp - lp2 * 0.6
    env = np.sin(np.pi * t / dur) ** 1.5
    return out * env


def pop(rng: np.random.Generator) -> np.ndarray:
    dur = 0.12
    t = _t(dur)
    freq = 900 * np.exp(-t * 30) + 250
    phase = 2 * np.pi * np.cumsum(freq) / SR
    tone = np.sin(phase)
    click = rng.standard_normal(len(t)) * np.exp(-t * 400) * 0.3
    return (tone + click) * _env(len(t), 0.002, 9)


def ding() -> np.ndarray:
    dur = 1.2
    t = _t(dur)
    f = 1318.5  # E6
    sig = (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 2.01 * t)
           + 0.25 * np.sin(2 * np.pi * f * 3.02 * t))
    return sig * _env(len(t), 0.003, 6)


def cash(rng: np.random.Generator) -> np.ndarray:
    # "ka-ching": short metallic click + bright bell chord
    dur = 0.9
    t = _t(dur)
    n = len(t)
    click = np.zeros(n)
    c_len = int(SR * 0.04)
    click[:c_len] = rng.standard_normal(c_len) * np.exp(-np.linspace(0, 8, c_len))
    bell_start = int(SR * 0.07)
    tb = t[: n - bell_start]
    bell = np.zeros(n)
    chord = sum(np.sin(2 * np.pi * f * tb) for f in (2093.0, 2637.0, 3136.0)) / 3
    bell[bell_start:] = chord * np.exp(-tb * 5)
    return click * 0.6 + bell


def _write(path: Path, sig: np.ndarray, peak: float = 0.8) -> None:
    sig = sig - np.mean(sig)
    m = np.max(np.abs(sig)) or 1.0
    sig = sig / m * peak
    fade = int(SR * 0.005)
    sig[-fade:] *= np.linspace(1, 0, fade)
    data = (sig * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def make_all(out_dir: Path = OUT) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    sounds = {
        "whoosh": whoosh(rng),
        "pop": pop(rng),
        "ding": ding(),
        "cash": cash(rng),
    }
    paths = []
    for name, sig in sounds.items():
        p = out_dir / f"{name}.wav"
        _write(p, sig)
        paths.append(p)
    return paths


if __name__ == "__main__":
    for p in make_all():
        print(f"wrote {p}")
