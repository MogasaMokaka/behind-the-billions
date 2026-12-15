"""Audio file I/O via ffmpeg (any format in, float32 numpy out)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000


def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH (winget install Gyan.FFmpeg)")
    return exe


def load(path: Path | str, sr: int = SR) -> np.ndarray:
    """Decode any audio file to mono float32 at `sr`."""
    cmd = [ffmpeg_exe(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"]
    res = subprocess.run(cmd, capture_output=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg could not decode {path}: {res.stderr.decode(errors='ignore')[:400]}")
    return np.frombuffer(res.stdout, dtype=np.float32).copy()


def save(path: Path | str, x: np.ndarray, sr: int = SR, subtype: str = "PCM_24") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(x, -1.0, 1.0).astype(np.float32), sr, subtype=subtype)
    return path


def duration(path: Path | str) -> float:
    try:
        info = sf.info(str(path))
        return info.frames / info.samplerate
    except Exception:
        return len(load(path)) / SR


def db_to_gain(db: float) -> float:
    return float(10 ** (db / 20))


def trim_silence(x: np.ndarray, sr: int = SR, thresh_db: float = -45.0, keep: float = 0.08) -> np.ndarray:
    """Trim leading/trailing silence, keeping `keep` seconds of air."""
    if len(x) == 0:
        return x
    win = int(sr * 0.02)
    n = len(x) // win
    if n == 0:
        return x
    rms = np.sqrt(np.mean(x[: n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-12)
    loud = np.where(db > thresh_db)[0]
    if len(loud) == 0:
        return x[: int(sr * 0.1)]
    a = max(0, loud[0] * win - int(keep * sr))
    b = min(len(x), (loud[-1] + 1) * win + int(keep * sr))
    return x[a:b]
