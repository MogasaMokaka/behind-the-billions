"""`python -m btb doctor` — environment health check."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile

from . import config as C


def _check_python():
    ok = sys.version_info >= (3, 11)
    return ok, platform.python_version()


def _check_ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        return False, "ffmpeg not on PATH (winget install Gyan.FFmpeg)"
    try:
        out = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=20).stdout
        return True, out.splitlines()[0][:60]
    except Exception as e:  # pragma: no cover
        return False, str(e)


def _check_ffprobe():
    exe = shutil.which("ffprobe")
    return bool(exe), exe or "ffprobe not on PATH"


def _check_fonts():
    b = C.brand()
    missing = [v for v in b["fonts"].values() if not (C.ROOT / v).exists()]
    lic = [p for p in ("OFL-Montserrat.txt", "OFL-Inter.txt") if not (C.FONTS_DIR / p).exists()]
    if missing or lic:
        return False, "missing: " + ", ".join(missing + lic)
    return True, f"{len(b['fonts'])} fonts + OFL licences"


def _check_sfx():
    missing = [n for n in C.SFX_NAMES if not (C.SFX_DIR / f"{n}.wav").exists()]
    if missing:
        return False, "missing: " + ", ".join(missing) + " (run python -m btb.audio.make_sfx)"
    return True, ", ".join(C.SFX_NAMES)


def _check_brand():
    try:
        b = C.brand()
        need = ["colors", "fonts", "video", "captions", "audio"]
        miss = [k for k in need if k not in b]
        if miss:
            return False, "brand.yaml missing: " + ", ".join(miss)
        return True, f"navy {b['colors']['navy']}, gold {b['colors']['gold']}"
    except Exception as e:
        return False, f"cannot load brand.yaml: {e}"


def _check_projects_write():
    try:
        C.PROJECTS.mkdir(exist_ok=True)
        fd, p = tempfile.mkstemp(dir=C.PROJECTS, prefix=".doctor_")
        os.close(fd)
        os.remove(p)
        return True, str(C.PROJECTS)
    except Exception as e:
        return False, str(e)


def _check_packages():
    import importlib.util
    pkgs = ["moviepy", "numpy", "PIL", "matplotlib", "yaml", "dotenv", "faster_whisper", "rembg",
            "noisereduce", "soundfile", "pydub", "pyloudnorm", "google.genai", "telegram", "rich", "edge_tts"]
    missing = []
    for p in pkgs:
        try:
            if importlib.util.find_spec(p) is None:
                missing.append(p)
        except ModuleNotFoundError:
            missing.append(p)
    if missing:
        return False, "missing: " + ", ".join(missing)
    return True, f"{len(pkgs)} packages importable"


def run(dry_run: bool = False) -> bool:
    """Run every check, print a table, return True if all required checks pass."""
    checks = [
        ("Python >= 3.11", _check_python, True),
        ("ffmpeg", _check_ffmpeg, True),
        ("ffprobe", _check_ffprobe, True),
        ("Python packages", _check_packages, True),
        ("brand.yaml", _check_brand, True),
        ("Fonts", _check_fonts, True),
        ("SFX", _check_sfx, True),
        ("projects/ writable", _check_projects_write, True),
    ]
    rows = []
    all_ok = True
    for name, fn, required in checks:
        ok, detail = fn()
        rows.append((name, "PASS" if ok else "FAIL", detail))
        if required and not ok:
            all_ok = False
    for key, is_set in C.env_status().items():
        rows.append((f".env {key}", "set" if is_set else "not set", "(value hidden)" if is_set else ""))

    try:
        from rich.console import Console
        from rich.table import Table
        t = Table(title="Behind the Billions — doctor" + (" (dry-run)" if dry_run else ""))
        t.add_column("Check")
        t.add_column("Status")
        t.add_column("Detail")
        colors = {"PASS": "green", "FAIL": "red", "set": "green", "not set": "yellow"}
        for n, s, d in rows:
            t.add_row(n, f"[{colors.get(s, 'white')}]{s}[/]", d)
        Console().print(t)
    except Exception:
        for n, s, d in rows:
            print(f"{n:28} {s:8} {d}")
    print("RESULT:", "ALL REQUIRED CHECKS PASS" if all_ok else "SOME CHECKS FAILED")
    return all_ok
