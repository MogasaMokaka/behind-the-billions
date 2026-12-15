"""Final mix: voice + SFX + optional music (ducked under the voice), loudness-normalised.

Ducking is a sidechain compressor equivalent done in numpy: an envelope follower on the voice
drives gain reduction on the music. Output is normalised to about -14 LUFS integrated with a
true-peak limiter keeping peaks below -1 dBTP.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
from scipy.signal import lfilter, resample_poly

from .. import config as C
from . import io as AIO

SR = AIO.SR


def place(track: np.ndarray, clip: np.ndarray, t: float, gain: float = 1.0, sr: int = SR) -> None:
    i = int(round(t * sr))
    if i < 0:
        clip = clip[-i:]
        i = 0
    if i >= len(track):
        return
    n = min(len(clip), len(track) - i)
    track[i:i + n] += clip[:n] * gain


def envelope(x: np.ndarray, sr: int = SR, attack: float = 0.01, release: float = 0.35) -> np.ndarray:
    """Peak-ish envelope follower (fast attack via max filter, smooth release)."""
    a = np.abs(x)
    a = maximum_filter1d(a, size=max(1, int(sr * attack)))
    alpha = np.exp(-1.0 / (sr * release))
    return lfilter([1 - alpha], [1, -alpha], a)


def duck(music: np.ndarray, voice: np.ndarray, sr: int = SR, depth_db: float = -12.0,
         threshold: float = 0.02) -> np.ndarray:
    """Reduce music by up to depth_db wherever the voice is active."""
    n = min(len(music), len(voice))
    env = envelope(voice[:n], sr)
    amt = np.clip(env / threshold, 0, 1)
    # smooth the gain so ducking breathes naturally
    amt = uniform_filter1d(amt, size=int(sr * 0.08))
    gain = 1 - (1 - AIO.db_to_gain(depth_db)) * amt
    out = music.copy()
    out[:n] *= gain
    return out


def true_peak(x: np.ndarray) -> float:
    if len(x) == 0:
        return 0.0
    os = resample_poly(x, 4, 1)
    return float(np.max(np.abs(os)))


def true_peak_db(x: np.ndarray) -> float:
    return 20 * np.log10(max(true_peak(x), 1e-9))


def limit(x: np.ndarray, sr: int = SR, ceiling_db: float = -1.2, lookahead: float = 0.005) -> np.ndarray:
    """Look-ahead true-peak limiter."""
    thr = AIO.db_to_gain(ceiling_db)
    os = np.abs(resample_poly(x, 4, 1))
    n = len(x)
    os = np.pad(os, (0, max(0, n * 4 - len(os))))[: n * 4]
    peak = os.reshape(n, 4).max(axis=1)
    g = np.minimum(1.0, thr / np.maximum(peak, 1e-9))
    L = max(1, int(sr * lookahead))
    g = minimum_filter1d(g, size=2 * L + 1)
    g = uniform_filter1d(g, size=L)
    return x * g


def loudness(x: np.ndarray, sr: int = SR) -> float:
    import pyloudnorm as pyln
    if len(x) < sr * 0.5:
        x = np.pad(x, (0, int(sr * 0.5) - len(x)))
    return float(pyln.Meter(sr).integrated_loudness(x.astype(np.float64)))


def normalize(x: np.ndarray, sr: int = SR, target_lufs: float | None = None, tp_db: float | None = None) -> np.ndarray:
    a = C.brand()["audio"]
    target_lufs = a["loudness_lufs"] if target_lufs is None else target_lufs
    tp_db = a["true_peak_db"] if tp_db is None else tp_db
    y = x.astype(np.float64)
    for _ in range(4):
        L = loudness(y, sr)
        if not np.isfinite(L):
            return y.astype(np.float32)
        y = y * AIO.db_to_gain(target_lufs - L)
        y = limit(y, sr, ceiling_db=tp_db - 0.3)
        if abs(loudness(y, sr) - target_lufs) < 0.3 and true_peak_db(y) < tp_db:
            break
    # final safety pass on true peak
    if true_peak_db(y) >= tp_db:
        y = limit(y, sr, ceiling_db=tp_db - 0.5)
    return y.astype(np.float32)


def pick_music() -> Path | None:
    if not C.MUSIC_DIR.exists():
        return None
    tracks = sorted(p for p in C.MUSIC_DIR.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".flac"))
    return tracks[0] if tracks else None


def build_mix(duration: float, voice: np.ndarray | None, sfx_events: list[tuple[float, str]],
              music_path: Path | None = None, sr: int = SR, normalize_out: bool = True) -> tuple[np.ndarray, dict]:
    """Return (mix, info). sfx_events: [(time_s, name)]."""
    a = C.brand()["audio"]
    n = int(round(duration * sr))
    vtrack = np.zeros(n, dtype=np.float64)
    if voice is not None and len(voice):
        # bring voice to a sensible level before mixing (final loudness is set at the end)
        L = loudness(voice, sr)
        vg = AIO.db_to_gain(-16.0 - L) if np.isfinite(L) else 1.0
        place(vtrack, voice.astype(np.float64), 0.0, vg, sr)
    fx = np.zeros(n, dtype=np.float64)
    cache: dict[str, np.ndarray] = {}
    sfx_gain = AIO.db_to_gain(a["sfx_gain_db"])
    for t, name in sfx_events:
        if not name or name == "none":
            continue
        if name not in cache:
            p = C.SFX_DIR / f"{name}.wav"
            if not p.exists():
                continue
            cache[name] = AIO.load(p, sr).astype(np.float64)
        lead = 0.12 if name == "whoosh" else 0.0  # whoosh leads into the cut
        place(fx, cache[name], t - lead, sfx_gain, sr)
    mus = np.zeros(n, dtype=np.float64)
    info: dict = {"music": None}
    if music_path is None:
        music_path = pick_music()
    if music_path is not None and Path(music_path).exists():
        m = AIO.load(music_path, sr).astype(np.float64)
        if len(m):
            reps = int(np.ceil(n / len(m)))
            m = np.tile(m, reps)[:n]
            L = loudness(m, sr)
            # music sits music_gain_db below the voice level (-16 LUFS pre-master), ducked further under speech
            mg = AIO.db_to_gain((-16.0 + a["music_gain_db"]) - (L if np.isfinite(L) else -16.0))
            m = m * mg
            # fade in/out
            f = min(int(sr * 1.5), len(m) // 2)
            if f > 1:
                m[:f] *= np.linspace(0, 1, f)
                m[-f:] *= np.linspace(1, 0, f)
            mus = duck(m, vtrack, sr, depth_db=a.get("duck_depth_db", -12.0))
            info["music"] = str(music_path)
    mix = vtrack + fx + mus
    if normalize_out and np.any(mix):
        mix = normalize(mix, sr)
    info["lufs"] = round(loudness(mix, sr), 2) if np.any(mix) else None
    info["true_peak_db"] = round(true_peak_db(mix), 2) if np.any(mix) else None
    return mix.astype(np.float32), info
