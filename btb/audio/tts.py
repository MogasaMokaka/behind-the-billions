"""AI narrator voice synthesis with edge-tts ("Buck's voice").

Per-sentence synthesis with natural sentence/section pauses, gentle de-essing,
loudness normalization, and content-hash caching.
"""
from __future__ import annotations

import asyncio
import hashlib
import re
from pathlib import Path
from typing import Iterable

import numpy as np

from .. import config as C
from . import io as AIO

DEFAULT_VOICE = "en-US-AndrewMultilingualNeural"
SAMPLE_VOICES = [
    ("en-US-AndrewMultilingualNeural", "Andrew (US, warm & clear)"),
    ("en-US-BrianMultilingualNeural", "Brian (US, deep & calm)"),
    ("en-US-GuyNeural", "Guy (US, crisp news)"),
    ("en-GB-RyanNeural", "Ryan (UK, engaging)"),
]
FALLBACK_VOICES = ["en-US-AndrewMultilingualNeural", "en-US-GuyNeural", "en-US-BrianMultilingualNeural"]


def _key(text: str, voice: str, rate: str, pitch: str) -> str:
    return hashlib.sha1(f"{voice}|{rate}|{pitch}|{text}".encode("utf-8")).hexdigest()[:16]


def split_sentences(text: str) -> list[str]:
    """Split text into spoken sentences while preserving U.S., $1.50, etc."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return []
    # Protect common abbreviations and decimals
    protected = re.sub(r"\bU\.S\.", "U_S_", t)
    protected = re.sub(r"(\d)\.(\d)", r"\1_DOT_\2", protected)
    parts = re.split(r"(?<=[.!?])\s+", protected)
    out = [p.replace("U_S_", "U.S.").replace("_DOT_", ".").strip() for p in parts if p.strip()]
    return out or [t]


async def _synth(text: str, out: Path, voice: str, rate: str, pitch: str) -> None:
    import edge_tts
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await comm.save(str(out))


def synth(
    text: str,
    cache_dir: Path,
    voice: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
) -> Path:
    """Synthesize `text` to an mp3 in cache_dir and return its path (cached)."""
    vc = C.voice_config()
    v_use = (voice or vc["name"] or DEFAULT_VOICE).strip()
    r_use = str(rate if rate is not None else vc["rate"])
    p_use = str(pitch if pitch is not None else vc["pitch"])
    cache_dir.mkdir(parents=True, exist_ok=True)
    last_err = None
    for v in [v_use] + [x for x in FALLBACK_VOICES if x != v_use]:
        out = cache_dir / f"tts_{_key(text, v, r_use, p_use)}.mp3"
        if out.exists() and out.stat().st_size > 1000:
            return out
        for _ in range(3):
            try:
                asyncio.run(_synth(text, out, v, r_use, p_use))
                if out.exists() and out.stat().st_size > 1000:
                    return out
            except Exception as e:
                last_err = e
    raise RuntimeError(f"edge-tts failed (needs internet): {last_err}")


def deess_and_normalize(wav: np.ndarray, sr: int = AIO.SR, target_lufs: float = -16.0) -> np.ndarray:
    """Apply gentle sibilance softening (6-8.5 kHz) and normalize loudness."""
    if len(wav) < int(sr * 0.05):
        return wav.astype(np.float32)
    y = wav.astype(np.float32)
    try:
        from scipy.signal import butter, sosfilt
        nyq = sr * 0.5
        lo, hi = min(6000.0 / nyq, 0.90), min(8500.0 / nyq, 0.95)
        if lo < hi:
            sos = butter(2, [lo, hi], btype="bandpass", output="sos")
            sib = sosfilt(sos, y).astype(np.float32)
            # Gentle -3 dB reduction (~0.28 subtraction) on sibilant band
            y = y - 0.28 * sib
    except Exception:
        pass
    try:
        import pyloudnorm as pyln
        if len(y) >= int(sr * 0.45):
            meter = pyln.Meter(sr)
            lufs = meter.integrated_loudness(y.astype(np.float64))
            if np.isfinite(lufs) and lufs > -60.0:
                gain = 10.0 ** ((target_lufs - lufs) / 20.0)
                y = y * float(np.clip(gain, 0.2, 4.0))
    except Exception:
        pass
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    if peak > 0.92:
        y = y * (0.92 / peak)
    return y.astype(np.float32)


def synth_sentences_wav(
    text: str,
    cache_dir: Path,
    sr: int = AIO.SR,
    voice: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
    sentence_pause_s: float | None = None,
) -> np.ndarray:
    """Synthesize text sentence-by-sentence with natural pauses, de-essing, and normalization."""
    vc = C.voice_config()
    spause = float(sentence_pause_s if sentence_pause_s is not None else vc["sentence_pause_s"])
    from ..captions.numbers import speech_text
    sents = split_sentences(speech_text(text))
    if not sents:
        return np.zeros(int(sr * 0.2), dtype=np.float32)
    gap = np.zeros(int(round(spause * sr)), dtype=np.float32)
    parts: list[np.ndarray] = []
    for idx, sent in enumerate(sents):
        mp3 = synth(sent, cache_dir, voice=voice, rate=rate, pitch=pitch)
        raw = AIO.load(mp3, sr)
        trimmed = AIO.trim_silence(raw, sr, keep=0.04)
        if idx > 0 and len(gap):
            parts.append(gap)
        parts.append(trimmed)
    joined = np.concatenate(parts) if parts else np.zeros(int(sr * 0.2), dtype=np.float32)
    return deess_and_normalize(joined, sr=sr)


def generate_voice_samples(
    out_dir: Path,
    sample_text: str,
    voices: Iterable[str] | None = None,
) -> list[Path]:
    """Render MP3 comparison samples for candidate edge-tts voices into `out_dir/<voice>.mp3`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_dir / "_cache"
    vc = C.voice_config()
    vlist = list(voices) if voices else [v for v, _ in SAMPLE_VOICES]
    results: list[Path] = []
    for v in vlist:
        wav = synth_sentences_wav(sample_text, cache_dir, sr=AIO.SR, voice=v, rate=vc["rate"], pitch=vc["pitch"])
        tmp_wav = cache_dir / f"{v}.wav"
        AIO.save(tmp_wav, wav, AIO.SR)
        mp3_out = out_dir / f"{v}.mp3"
        import subprocess
        import imageio_ffmpeg
        subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(tmp_wav), "-codec:a", "libmp3lame", "-b:a", "192k", str(mp3_out)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        results.append(mp3_out)
    return results
