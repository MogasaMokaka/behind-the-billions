"""Voice audio cleanup: 48 kHz mono, 80 Hz high-pass, noise reduction, gentle compression, trim."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, sosfiltfilt

from .. import config as C
from . import io as AIO

SR = AIO.SR


def highpass(x: np.ndarray, sr: int = SR, cutoff_hz: float | None = None) -> np.ndarray:
    """Zero-phase 4th-order Butterworth high-pass filter to remove rumble/plosives."""
    if len(x) < 32:
        return x.astype(np.float32)
    hz = float(C.brand()["audio"]["highpass_hz"] if cutoff_hz is None else cutoff_hz)
    sos = butter(4, hz, btype="highpass", fs=sr, output="sos")
    return sosfiltfilt(sos, x.astype(np.float64)).astype(np.float32)


def denoise(x: np.ndarray, sr: int = SR, prop_decrease: float = 0.75) -> np.ndarray:
    """Stationary spectral noise reduction via noisereduce."""
    if len(x) < int(sr * 0.25):
        return x.astype(np.float32)
    import noisereduce as nr
    y = nr.reduce_noise(y=x.astype(np.float32), sr=sr, prop_decrease=prop_decrease, stationary=True)
    return np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def compress(x: np.ndarray, sr: int = SR, threshold_db: float = -18.0, ratio: float = 3.0,
             attack_s: float = 0.008, release_s: float = 0.12) -> np.ndarray:
    """Gentle vocal dynamics compressor with automatic makeup gain."""
    if len(x) == 0:
        return x.astype(np.float32)
    y = x.astype(np.float64)
    # peak-normalise slightly before threshold detection so compressor behaves consistently
    rms = float(np.sqrt(np.mean(y ** 2) + 1e-12))
    if rms < 1e-6:
        return x.astype(np.float32)
    target_rms = AIO.db_to_gain(-18.0)
    y = y * (target_rms / rms)

    env = maximum_filter1d(np.abs(y), size=max(1, int(sr * attack_s)))
    env = uniform_filter1d(env, size=max(1, int(sr * release_s)))
    env_db = 20.0 * np.log10(np.maximum(env, 1e-9))
    over = np.maximum(0.0, env_db - threshold_db)
    gain_red_db = over * (1.0 - 1.0 / ratio)
    gain = np.power(10.0, -gain_red_db / 20.0)
    out = y * gain
    # gentle ceiling at -1 dB
    peak = float(np.max(np.abs(out))) or 1.0
    ceil = AIO.db_to_gain(-1.0)
    if peak > ceil:
        out = out * (ceil / peak)
    return out.astype(np.float32)


def clean_array(x: np.ndarray, sr: int = SR, skip_denoise: bool = False) -> np.ndarray:
    """Full voice cleanup chain on a mono float32 array."""
    if len(x) == 0:
        return x.astype(np.float32)
    y = highpass(x, sr)
    if not skip_denoise:
        y = denoise(y, sr)
    y = compress(y, sr)
    y = AIO.trim_silence(y, sr, thresh_db=-42.0, keep=0.08)
    return y.astype(np.float32)


def clean_section(in_path: Path, out_wav: Path, sr: int = SR, skip_denoise: bool = False) -> Path:
    """Decode any audio file, clean it, and save 48 kHz mono WAV."""
    raw = AIO.load(in_path, sr)
    cleaned = clean_array(raw, sr, skip_denoise=skip_denoise)
    return AIO.save(out_wav, cleaned, sr)


def clean_and_join_sections(section_files: list[tuple[str, Path]], build_dir: Path,
                            sr: int = SR, gap_s: float = 0.28,
                            skip_denoise: bool = False) -> tuple[Path, list[dict]]:
    """Clean each section WAV and join them in order into build/voice.wav.

    Returns (voice_wav_path, section_meta_list) where each meta has:
    {"id", "wav", "start", "end", "duration"}.
    """
    clean_dir = build_dir / "clean_sections"
    clean_dir.mkdir(parents=True, exist_ok=True)
    gap = np.zeros(int(round(sr * gap_s)), dtype=np.float32)
    parts: list[np.ndarray] = []
    metas: list[dict] = []
    t = 0.0
    for i, (sid, src_path) in enumerate(section_files):
        out_p = clean_dir / f"{sid}.wav"
        clean_section(src_path, out_p, sr=sr, skip_denoise=skip_denoise)
        wav = AIO.load(out_p, sr)
        dur = len(wav) / sr
        if i > 0:
            parts.append(gap)
            t += gap_s
        metas.append({
            "id": sid,
            "wav": str(out_p),
            "start": round(t, 3),
            "end": round(t + dur, 3),
            "duration": round(dur, 3),
        })
        parts.append(wav)
        t += dur
    joined = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
    voice_wav = build_dir / "voice.wav"
    AIO.save(voice_wav, joined, sr)
    return voice_wav, metas
