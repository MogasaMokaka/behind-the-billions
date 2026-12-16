"""Shared paths and brand config loading."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
ASSETS = ROOT / "assets"
FONTS_DIR = ASSETS / "fonts"
SFX_DIR = ASSETS / "sfx"
MUSIC_DIR = ASSETS / "music"
MASCOT_DIR = ASSETS / "mascot"
PROJECTS = ROOT / "projects"

ENV_KEYS = ["GEMINI_API_KEY", "GEMINI_TEXT_MODEL", "TELEGRAM_BOT_TOKEN", "ADMIN_CHAT_ID", "BACKUP_DIR", "CHANNEL_ID"]
SFX_NAMES = ["whoosh", "pop", "ding", "cash"]


@lru_cache(maxsize=1)
def brand() -> dict:
    with open(CONFIG_DIR / "brand.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def color(name: str) -> str:
    return brand()["colors"][name]


def rgb(name_or_hex: str) -> tuple[int, int, int]:
    h = brand()["colors"].get(name_or_hex, name_or_hex).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def font_path(key: str) -> Path:
    return ROOT / brand()["fonts"][key]


def project_dir(slug: str) -> Path:
    return PROJECTS / slug


def load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    except ImportError:  # pragma: no cover
        pass


def env_status() -> dict[str, bool]:
    load_env()
    return {k: bool(os.environ.get(k, "").strip()) for k in ENV_KEYS}


def shorts_enabled() -> bool:
    return bool(brand().get("shorts", {}).get("enabled", True))


def watermark_enabled() -> bool:
    return bool(brand().get("watermark", {}).get("enabled", False))


def voice_config() -> dict:
    defaults = {
        "mode": "ai",
        "engine": "edge-tts",
        "name": "en-US-AndrewMultilingualNeural",
        "rate": "-4%",
        "pitch": "+0Hz",
        "section_pause_s": 0.6,
        "sentence_pause_s": 0.25,
    }
    cfg = dict(defaults)
    cfg.update(brand().get("voice") or {})
    if not str(cfg.get("name") or "").strip():
        cfg["name"] = "en-US-AndrewMultilingualNeural"
    return cfg


def voice_mode() -> str:
    return str(voice_config().get("mode", "human")).strip().lower()


def is_test_project(slug: str, root: Path | None = None) -> bool:
    """Return True if `projects/<slug>/project.json` has `{"test": true}`."""
    import json
    base = root or PROJECTS
    pj = base / slug / "project.json"
    if not pj.is_file():
        return False
    try:
        return bool(json.loads(pj.read_text(encoding="utf-8")).get("test"))
    except Exception:
        return False



