"""Per-project persistent bot & pipeline state (`projects/<slug>/state.json`)."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .. import config as C

STAGES = [
    "topic",
    "researched",
    "scripted",
    "script_approved",
    "images_ready",
    "voice_ready",
    "aligned",
    "rendered",
    "shorts_done",
    "thumbs_done",
    "published",
]

BOT_ACTIVE_FILE = C.ROOT / "data" / "bot_active.json"


def state_path(slug: str, root: Path | None = None) -> Path:
    return (root or C.PROJECTS) / slug / "state.json"


def default_state(slug: str, topic: str = "") -> dict[str, Any]:
    return {
        "slug": slug,
        "topic": topic,
        "stage": "topic",
        "completed_stages": [],
        "images_expected": [],
        "images_received": [],
        "images_skipped": False,
        "audio_expected": [],
        "audio_received": [],
        "mismatches": [],
        "accepted_mismatches": [],
        "youtube_url": "",
        "published_at": "",
        "backed_up": False,
        "pending_action": None,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def load_state(slug: str, root: Path | None = None) -> dict[str, Any]:
    p = state_path(slug, root=root)
    if not p.is_file():
        return default_state(slug)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        base = default_state(slug)
        base.update(data)
        return base
    except Exception:
        return default_state(slug)


def save_state(slug: str, state: dict[str, Any], root: Path | None = None) -> Path:
    p = state_path(slug, root=root)
    p.parent.mkdir(parents=True, exist_ok=True)
    state["slug"] = slug
    state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def mark_stage(slug: str, stage: str, root: Path | None = None, **extra: Any) -> dict[str, Any]:
    st = load_state(slug, root=root)
    if stage in STAGES:
        st["stage"] = stage
        done = list(st.get("completed_stages", []))
        if stage not in done:
            done.append(stage)
        st["completed_stages"] = done
    st.update(extra)
    save_state(slug, st, root=root)
    return st


def is_stage_done(state: dict[str, Any], stage: str) -> bool:
    if stage in state.get("completed_stages", []):
        return True
    cur = state.get("stage", "topic")
    if cur in STAGES and stage in STAGES:
        return STAGES.index(cur) >= STAGES.index(stage)
    return False


def list_projects(root: Path | None = None) -> list[dict[str, Any]]:
    base = root or C.PROJECTS
    if not base.is_dir():
        return []
    out = []
    for d in sorted(base.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        if (d / "state.json").is_file():
            out.append(load_state(d.name, root=base))
        elif (d / "scenes.json").is_file():
            st = default_state(d.name)
            st["stage"] = "rendered" if any((d / "out").glob("*.mp4")) else "scripted"
            out.append(st)
    return out


def get_active_slug(active_file: Path | None = None) -> str | None:
    p = active_file or BOT_ACTIVE_FILE
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("active_slug") or None
    except Exception:
        return None


def set_active_slug(slug: str | None, active_file: Path | None = None) -> None:
    p = active_file or BOT_ACTIVE_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"active_slug": slug}, indent=2), encoding="utf-8")
