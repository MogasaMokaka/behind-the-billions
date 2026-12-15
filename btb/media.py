"""Media helpers (ffprobe, frame grabs, black-frame detection)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path


def ffprobe_exe() -> str:
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("ffprobe not found on PATH")
    return exe


def probe(path: Path | str) -> dict:
    res = subprocess.run([ffprobe_exe(), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def duration(path: Path | str) -> float:
    return float(probe(path)["format"]["duration"])


def video_info(path: Path | str) -> dict:
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    num, den = v["r_frame_rate"].split("/")
    return {
        "width": int(v["width"]), "height": int(v["height"]), "fps": float(num) / float(den),
        "vcodec": v["codec_name"], "pix_fmt": v.get("pix_fmt"), "duration": float(info["format"]["duration"]),
        "acodec": a["codec_name"] if a else None, "abitrate": int(a.get("bit_rate", 0)) if a else 0,
    }


def black_segments(path: Path | str, min_d: float = 0.1) -> list[tuple[float, float]]:
    from .audio.io import ffmpeg_exe
    res = subprocess.run([ffmpeg_exe(), "-v", "info", "-i", str(path), "-vf", f"blackdetect=d={min_d}:pix_th=0.05",
                          "-an", "-f", "null", "-"], capture_output=True, text=True)
    segs = []
    for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", res.stderr):
        segs.append((float(m.group(1)), float(m.group(2))))
    return segs


def grab_frames(path: Path | str, times: list[float], out_dir: Path, prefix: str = "frame") -> list[Path]:
    from .audio.io import ffmpeg_exe
    out_dir.mkdir(parents=True, exist_ok=True)
    outs = []
    for t in times:
        p = out_dir / f"{prefix}_{t:06.2f}.png"
        subprocess.run([ffmpeg_exe(), "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", str(p)],
                       check=True)
        outs.append(p)
    return outs
