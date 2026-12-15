"""Telegram bot helpers: admin filter, size guards, filename mapping, compression, chunking."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .. import config as C
from ..audio.io import ffmpeg_exe

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024  # 20 MB Telegram bot download limit
MAX_UPLOAD_BYTES = 50 * 1024 * 1024    # 50 MB Telegram bot upload limit


def get_admin_chat_id() -> int | None:
    C.load_env()
    raw = os.environ.get("ADMIN_CHAT_ID", "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def is_admin(chat_id: int | str | None, admin_chat_id: int | str | None = None) -> bool:
    """Strictly allow ONLY the configured admin chat; everyone else is ignored silently."""
    target = admin_chat_id if admin_chat_id is not None else get_admin_chat_id()
    if chat_id is None or target is None:
        return False
    try:
        return int(chat_id) == int(target)
    except (TypeError, ValueError):
        return False


def check_download_size(size_bytes: int | None) -> tuple[bool, str]:
    if size_bytes is None:
        return True, ""
    if size_bytes > MAX_DOWNLOAD_BYTES:
        mb = size_bytes / (1024 * 1024)
        return False, f"File is {mb:.1f} MB — Telegram bots can only download files up to 20 MB. Please split or compress it."
    return True, ""


def check_upload_size(path: Path) -> tuple[bool, int]:
    size = path.stat().st_size if path.is_file() else 0
    return size <= MAX_UPLOAD_BYTES, size


def map_image_filename(filename: str | None = None, caption: str | None = None,
                       expected: list[str] | None = None) -> str | None:
    """Map an uploaded image filename or caption to canonical `IMG01.png` / `thumb_bg_A.png`."""
    candidates = [filename or "", caption or ""]
    for raw in candidates:
        txt = raw.strip()
        if not txt:
            continue
        # Match thumb_bg_A / thumb_bg_1
        m_th = re.search(r"(thumb_bg[_-]?[a-z0-9]+)", txt, flags=re.IGNORECASE)
        if m_th:
            stem = m_th.group(1)
            return f"{stem}.png"
        # Match IMG01, img1, IMG_02, etc.
        m_img = re.search(r"\bimg[\s_-]*0*(\d+)\b", txt, flags=re.IGNORECASE)
        if m_img:
            num = int(m_img.group(1))
            return f"IMG{num:02d}.png"
        # Exact match against expected list
        if expected:
            low = Path(txt).name.lower()
            for exp in expected:
                if exp.lower() == low or Path(exp).stem.lower() == Path(low).stem.lower():
                    return exp
    return None


def map_audio_filename(filename: str | None = None, caption: str | None = None,
                       expected_sections: list[str] | None = None,
                       default_ext: str = ".m4a") -> str | None:
    """Map uploaded audio filename or caption to canonical `s01.m4a` / `s01.mp3` / `s01.ogg`."""
    ext = Path(filename).suffix.lower() if filename and Path(filename).suffix else default_ext
    if ext not in {".m4a", ".mp3", ".wav", ".ogg", ".oga", ".aac"}:
        ext = default_ext

    for raw in (filename or "", caption or ""):
        txt = raw.strip()
        if not txt:
            continue
        m = re.search(r"\bs[\s_-]*0*(\d+)\b", txt, flags=re.IGNORECASE)
        if m:
            num = int(m.group(1))
            sid = f"s{num:02d}"
            if expected_sections and sid not in expected_sections:
                # Allow matching e.g. s1 if expected uses s1
                alt = f"s{num}"
                if alt in expected_sections:
                    sid = alt
            return f"{sid}{ext}"
    return None


def chunk_text(text: str, max_len: int = 3800) -> list[str]:
    """Split text on paragraph/line boundaries under Telegram's 4096-char message limit."""
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for line in text.splitlines(keepends=True):
        if len(line) > max_len:
            if cur:
                chunks.append("".join(cur).rstrip())
                cur, cur_len = [], 0
            for i in range(0, len(line), max_len):
                chunks.append(line[i:i + max_len])
            continue
        if cur_len + len(line) > max_len and cur:
            chunks.append("".join(cur).rstrip())
            cur, cur_len = [], 0
        cur.append(line)
        cur_len += len(line)
    if cur:
        chunks.append("".join(cur).rstrip())
    return chunks


def compress_for_telegram(video_path: Path, out_path: Path | None = None,
                          max_bytes: int = 47 * 1024 * 1024) -> Path:
    """Return video_path if already under max_bytes; else compress to 720p (or 480p) MP4."""
    if video_path.stat().st_size <= max_bytes:
        return video_path
    dest = out_path or video_path.with_name(video_path.stem + "_tg.mp4")
    dest.parent.mkdir(parents=True, exist_ok=True)
    for height, crf in ((720, 28), (480, 31)):
        cmd = [
            ffmpeg_exe(), "-y", "-v", "error", "-i", str(video_path),
            "-vf", f"scale=-2:{height}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
            str(dest),
        ]
        rc = subprocess.run(cmd, capture_output=True).returncode
        if rc == 0 and dest.is_file() and dest.stat().st_size <= max_bytes:
            return dest
    return dest if dest.is_file() else video_path
