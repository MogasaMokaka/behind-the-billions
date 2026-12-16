"""Chunked cloud rendering (4 parallel matrix jobs at scene boundaries) + ffmpeg concat & Lanczos upscale."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .. import config as C


def _estimate_scene_weight(sc: dict[str, Any]) -> float:
    """Estimate relative duration weight for balanced scene-boundary splitting."""
    if "duration" in sc and sc["duration"]:
        return max(1.0, float(sc["duration"]))
    if "start" in sc and "end" in sc:
        return max(1.0, float(sc["end"]) - float(sc["start"]))
    words = len(str(sc.get("line", "")).split())
    return max(2.0, words / 2.6)


def scene_chunk_hash(scenes: list[dict[str, Any]]) -> str:
    """Stable SHA-256 prefix for caching unchanged render chunks."""
    canonical = json.dumps(scenes, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()[:16]


def split_scene_ranges(scenes: list[dict[str, Any]], num_chunks: int = 4) -> list[dict[str, Any]]:
    """Split scenes into up to `num_chunks` contiguous ranges at scene borders, balanced by weight."""
    n = len(scenes)
    if n == 0:
        return []
    k = max(1, min(int(num_chunks), n))
    weights = [_estimate_scene_weight(sc) for sc in scenes]
    total = sum(weights)
    target = total / k

    chunks: list[dict[str, Any]] = []
    start = 0
    for ci in range(k):
        if ci == k - 1:
            end = n
        else:
            acc = 0.0
            end = start
            remaining_chunks = k - ci - 1
            max_end = n - remaining_chunks
            while end < max_end:
                w = weights[end]
                if end > start and acc + w * 0.5 > target:
                    break
                acc += w
                end += 1
            if end == start:
                end = start + 1
        sub = scenes[start:end]
        chunks.append({
            "chunk_idx": ci,
            "start_scene": start,
            "end_scene": end,
            "scene_ids": [str(s.get("id", f"sc{start + j + 1:03d}")) for j, s in enumerate(sub)],
            "weight": round(sum(weights[start:end]), 2),
            "hash": scene_chunk_hash(sub),
        })
        start = end
    return chunks


def render_chunk(
    slug: str,
    chunk_idx: int,
    *,
    num_chunks: int = 4,
    preview: bool = False,
    out_path: Path | None = None,
    root: Path | None = None,
) -> Path:
    """Render one chunk (subset of scenes) of a project using the standard BTB render pipeline."""
    from ..render.pipeline import render_project

    base = Path(root) if root else C.ROOT
    proj_dir = base / "projects" / slug
    scenes_path = proj_dir / "scenes.json"
    data = json.loads(scenes_path.read_text(encoding="utf-8"))
    all_scenes = list(data.get("scenes", []))
    ranges = split_scene_ranges(all_scenes, num_chunks=num_chunks)
    if chunk_idx < 0 or chunk_idx >= len(ranges):
        raise ValueError(f"chunk_idx {chunk_idx} out of range (0..{len(ranges) - 1})")

    r = ranges[chunk_idx]
    sub_scenes = all_scenes[r["start_scene"]:r["end_scene"]]
    # Keep only sections referenced by these scenes
    sec_ids = {s.get("section") for s in sub_scenes}
    sub_sections = [sec for sec in data.get("sections", []) if sec.get("id") in sec_ids]

    chunks_dir = proj_dir / "build" / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    target_out = Path(out_path) if out_path else (chunks_dir / f"chunk_{chunk_idx}_{r['hash']}.mp4")
    if target_out.is_file() and target_out.stat().st_size > 10_000:
        return target_out

    # Temporarily render via a lightweight chunk project directory that symlinks/copies assets
    chunk_data = dict(data)
    chunk_data["scenes"] = sub_scenes
    chunk_data["sections"] = sub_sections

    orig_text = scenes_path.read_text(encoding="utf-8")
    try:
        scenes_path.write_text(json.dumps(chunk_data, indent=2, ensure_ascii=False), encoding="utf-8")
        render_project(slug, preview=preview, out_path=target_out)
    finally:
        scenes_path.write_text(orig_text, encoding="utf-8")
    return target_out


def concat_chunks(
    chunk_paths: list[Path],
    out_path: Path,
    *,
    normalize_lufs: float | None = -14.0,
) -> Path:
    """Concatenate rendered chunk MP4s with ffmpeg stream-copy video and optional -14 LUFS audio normalization."""
    if not chunk_paths:
        raise ValueError("No chunk paths provided for concatenation.")
    for cp in chunk_paths:
        if not Path(cp).is_file():
            raise FileNotFoundError(f"Chunk file missing: {cp}")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        list_file = Path(td) / "concat.txt"
        lines = []
        for cp in chunk_paths:
            escaped = str(Path(cp).resolve()).replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c:v", "copy"]
        if normalize_lufs is not None:
            cmd += [
                "-af", f"loudnorm=I={normalize_lufs}:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            ]
        else:
            cmd += ["-c:a", "copy"]
        cmd += ["-movflags", "+faststart", str(out_path)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out_path


def upscale_image_lanczos(src: Path, dst: Path, width: int = 1920, height: int = 1080) -> Path:
    """CPU-fast cloud upscale to 1920x1080 using ffmpeg Lanczos + light unsharp filter."""
    src = Path(src)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-vf", f"scale={width}:{height}:flags=lanczos,unsharp=5:5:0.5:5:5:0.0",
        "-frames:v", "1",
        str(dst),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return dst
