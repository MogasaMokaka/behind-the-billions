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


def _check_disk_space():
    try:
        usage = shutil.disk_usage(C.ROOT)
        free_gb = usage.free / (1024 ** 3)
        ok = free_gb >= 2.0
        if not ok:
            return False, f"{free_gb:.1f} GB free on C: (< 2 GB critical low disk)"
        if free_gb < 20.0:
            return True, f"{free_gb:.1f} GB free on C: (WARNING: < 20 GB — run `btb clean --all-published`)"
        return True, f"{free_gb:.1f} GB free on C:"
    except Exception as e:
        return False, str(e)


def _check_gemini_live():
    C.load_env()
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return False, "GEMINI_API_KEY not set"
    try:
        from google import genai
        client = genai.Client(api_key=key)
        model = (os.environ.get("GEMINI_TEXT_MODEL", "") or "gemini-3.5-flash-lite").strip()
        resp = client.models.generate_content(model=model, contents="Reply with OK")
        txt = (getattr(resp, "text", "") or "").strip()[:24]
        return True, f"{model} OK ({txt or 'responded'})"
    except Exception as e:
        return False, f"Gemini check failed: {str(e)[:80]}"


def _check_telegram_live():
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return False, "TELEGRAM_BOT_TOKEN not set"
    try:
        import asyncio
        from telegram import Bot

        async def _get_me():
            async with Bot(token=token) as bot:
                return await bot.get_me()

        me = asyncio.run(_get_me())
        return True, f"@{me.username} valid"
    except Exception as e:
        return False, f"Telegram check failed: {str(e)[:80]}"


def run(dry_run: bool = False) -> bool:
    """Run every check, print a table, return True if all required checks pass."""
    checks = [
        ("Python >= 3.11", _check_python, True),
        ("ffmpeg", _check_ffmpeg, True),
        ("ffprobe", _check_ffprobe, True),
        ("Disk space (C:, warn < 20 GB)", _check_disk_space, True),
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
        from . import git_sync
        git_ok, git_detail = git_sync.check_behind_origin(dry_run=dry_run)
        rows.append(("Git main vs origin", "PASS" if git_ok else "WARN", git_detail))
    except Exception:
        pass
    if not dry_run:
        if os.environ.get("GEMINI_API_KEY", "").strip():
            ok, detail = _check_gemini_live()
            rows.append(("Gemini API live", "PASS" if ok else "FAIL", detail))
        if os.environ.get("TELEGRAM_BOT_TOKEN", "").strip():
            ok, detail = _check_telegram_live()
            rows.append(("Telegram bot live", "PASS" if ok else "FAIL", detail))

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
