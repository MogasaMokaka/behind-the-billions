"""Step 2 — Push trigger router for commits pushed by Claude to `main`.

Classifies changed paths into:
  - research_prompts: research/*/PROMPT_deep_research.md -> send .md document to Telegram
  - newcase_slugs:    projects/*/CASE.yaml -> create project.json + Drive Work/Inbox folders
  - build_slugs:      projects/*/(script_claude_v*.md|FACT_CHECK.md|scenes.json) -> dispatch cloud build
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

import yaml

from .. import config as C
from .drive_api import DriveClient
from .runner import create_new_case

_RE_RESEARCH_PROMPT = re.compile(r"^research/[^/]+/PROMPT_deep_research\.md$", re.IGNORECASE)
_RE_BUILD_FILE = re.compile(
    r"^projects/([^/]+)/(?:script_claude_v\d+\.md|FACT_CHECK\.md|scenes\.json)$",
    re.IGNORECASE,
)
_RE_CASE_YAML = re.compile(r"^projects/([^/]+)/CASE\.yaml$", re.IGNORECASE)


def should_skip_commit(commit_message: str) -> bool:
    """Return True if the commit message asks CI to skip (e.g. cloud bot commits)."""
    low = str(commit_message or "").lower()
    return "[skip ci]" in low or "[ci skip]" in low


def classify_changed_paths(changed_paths: list[str]) -> dict[str, list[str]]:
    """Classify git diff paths into research_prompts, newcase_slugs, and build_slugs."""
    prompts: list[str] = []
    newcases: list[str] = []
    builds: list[str] = []

    for raw in changed_paths:
        p = str(raw or "").strip().replace("\\", "/")
        if not p:
            continue
        if _RE_RESEARCH_PROMPT.match(p) and p not in prompts:
            prompts.append(p)
        m_case = _RE_CASE_YAML.match(p)
        if m_case and m_case.group(1) not in newcases:
            newcases.append(m_case.group(1))
        m_build = _RE_BUILD_FILE.match(p)
        if m_build and m_build.group(1) not in builds:
            builds.append(m_build.group(1))

    return {
        "research_prompts": prompts,
        "newcase_slugs": newcases,
        "build_slugs": builds,
    }


def _case_label_for_slug(slug: str, root: Path) -> str:
    pdir = root / "projects" / slug
    for fn in ("project.json", "scenes.json"):
        fp = pdir / fn
        if fp.is_file():
            try:
                obj = json.loads(fp.read_text(encoding="utf-8"))
                if obj.get("case"):
                    return str(obj["case"])
                if obj.get("episode"):
                    return f"Case #{int(obj['episode']):03d}"
            except Exception:
                pass
    m = re.search(r"ep(\d+)$", slug)
    if m:
        return f"Case #{int(m.group(1)):03d}"
    return slug


async def _send_document_tg(doc_path: Path, caption: str) -> None:
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("ADMIN_CHAT_ID", "").strip() or os.environ.get("OWNER_CHAT_ID", "").strip()
    if not token or not chat_id or not doc_path.is_file():
        return
    from telegram import Bot
    async with Bot(token=token) as bot:
        with open(doc_path, "rb") as f:
            await bot.send_document(chat_id=int(chat_id), document=f, filename=doc_path.name, caption=caption[:1024])


def _send_text_tg(text: str) -> None:
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("ADMIN_CHAT_ID", "").strip() or os.environ.get("OWNER_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": int(chat_id), "text": text[:4000]}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20):
        pass


def _dispatch_via_worker(command: str, slug: str, args: str = "") -> dict[str, Any]:
    C.load_env()
    base = os.environ.get("CLOUD_WORKER_URL", "").strip().rstrip("/")
    key = os.environ.get("PC_WORKER_KEY", "").strip()
    if not base or not key:
        raise RuntimeError("CLOUD_WORKER_URL or PC_WORKER_KEY not configured")
    payload = json.dumps({"command": command, "slug": slug, "args": args}).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/pc/dispatch",
        data=payload,
        headers={
            "X-PC-Key": key,
            "Content-Type": "application/json",
            "User-Agent": "btb-worker/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def handle_push_events(
    changed_paths: list[str],
    commit_message: str = "",
    *,
    root: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Process changed paths from a push to `main`."""
    base = Path(root) if root else C.ROOT
    if should_skip_commit(commit_message):
        return {"skipped": True, "reason": "[skip ci] commit"}

    classified = classify_changed_paths(changed_paths)
    actions: list[str] = []
    drive = DriveClient() if not dry_run else None

    for rel in classified["research_prompts"]:
        fp = base / rel
        if fp.is_file():
            actions.append(f"send_prompt:{rel}")
            if not dry_run:
                asyncio.run(
                    _send_document_tg(
                        fp,
                        "📚 New research prompt: paste into Gemini Deep Research, then Export to Docs",
                    )
                )

    for slug in classified["newcase_slugs"]:
        case_yaml = base / "projects" / slug / "CASE.yaml"
        title = slug.replace("-", " ").title()
        if case_yaml.is_file():
            try:
                cfg = yaml.safe_load(case_yaml.read_text(encoding="utf-8")) or {}
                title = str(cfg.get("title") or title)
            except Exception:
                pass
        actions.append(f"newcase:{slug}")
        if not dry_run:
            create_new_case(slug, title, drive=drive, root=base)

    for slug in classified["build_slugs"]:
        case_lbl = _case_label_for_slug(slug, base)
        actions.append(f"build:{slug}")
        if not dry_run:
            _send_text_tg(f"✍️ Claude pushed {case_lbl} files → building preview")
            _dispatch_via_worker("build", slug)

    return {"skipped": False, **classified, "actions": actions}
