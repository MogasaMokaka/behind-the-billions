"""Step 4b — Generate UPLOAD_KIT.txt and the single tidy 'Ready to upload' Telegram message.

The bot NEVER uploads to YouTube; Jaqcus uploads manually using UPLOAD_KIT.txt and then
runs `/release <slug> <youtube_url> <YYYY-MM-DD> <HH:MM>` to schedule the Telegram teaser.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import config as C

DISCLOSURE_LINE = (
    "Altered or synthetic content: No (cartoon narration by AI voice: "
    "say yes to the AI voice disclosure if YouTube asks about realistic synthetic voice "
    "— follow YouTube's current rule)"
)
SUGGESTED_SLOT = "17:00–19:00 Dar es Salaam (EAT)"


def _fmt_ts(sec: float) -> str:
    s = max(0, int(round(sec)))
    m, r = divmod(s, 60)
    return f"{m}:{r:02d}"


def _case_label(data: dict[str, Any]) -> str:
    ep = int(data.get("episode") or 1)
    return f"Case #{ep:03d}"


def _build_titles(title: str, case: str, packaging: dict[str, Any]) -> list[str]:
    raw_titles: list[str] = []
    if isinstance(packaging.get("titles"), list):
        raw_titles.extend(str(t).strip() for t in packaging["titles"] if str(t).strip())
    if title:
        raw_titles.insert(0, title)

    out: list[str] = []
    seen: set[str] = set()
    suffix = f" | {case}"
    max_hook = 70 - len(suffix)
    for t in raw_titles:
        base = t.split("|")[0].strip()
        if len(base) > max_hook:
            base = base[: max_hook - 1].rstrip() + "…"
        full = f"{base}{suffix}"
        if full.lower() not in seen:
            seen.add(full.lower())
            out.append(full)
        if len(out) >= 3:
            break

    while len(out) < 3:
        fallback = f"{title[:max_hook].strip()} ({len(out) + 1}){suffix}"
        out.append(fallback)
    return out[:3]


def _extract_chapters(proj_dir: Path, data: dict[str, Any]) -> list[str]:
    plan_path = proj_dir / "build" / "plan.json"
    sec_names = {s.get("id"): s.get("name", s.get("id", "")) for s in data.get("sections", [])}
    chapters: list[str] = []
    if plan_path.is_file():
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            seen_secs: set[str] = set()
            for sc in plan.get("scenes", []):
                sid = str(sc.get("section", ""))
                if sid and sid not in seen_secs:
                    seen_secs.add(sid)
                    name = sec_names.get(sid, sid)
                    chapters.append(f"{_fmt_ts(float(sc.get('start', 0.0)))} {name}")
        except Exception:
            pass
    if not chapters:
        for i, sec in enumerate(data.get("sections", [])):
            chapters.append(f"{_fmt_ts(i * 40)} {sec.get('name', sec.get('id', ''))}")
    return chapters


def _extract_sources(proj_dir: Path) -> list[str]:
    facts_path = proj_dir / "facts.json"
    if not facts_path.is_file():
        return []
    try:
        raw = json.loads(facts_path.read_text(encoding="utf-8"))
        items = raw.get("facts", raw) if isinstance(raw, dict) else raw
        sources: list[str] = []
        seen: set[str] = set()
        for f in items:
            if not isinstance(f, dict):
                continue
            if f.get("verified") is False and f.get("status") not in ("verified", "approved"):
                continue
            src = str(f.get("source") or f.get("citation") or "").strip()
            if src and src.lower() not in seen:
                seen.add(src.lower())
                sources.append(src)
        return sources[:12]
    except Exception:
        return []


def build_upload_kit(
    slug: str,
    *,
    drive_links: dict[str, str] | None = None,
    root: Path | None = None,
) -> tuple[Path, str]:
    """Generate projects/<slug>/out/UPLOAD_KIT.txt and return (path, text)."""
    base = Path(root) if root else C.ROOT
    proj_dir = base / "projects" / slug
    scenes_path = proj_dir / "scenes.json"
    data = json.loads(scenes_path.read_text(encoding="utf-8")) if scenes_path.is_file() else {"slug": slug, "title": slug, "episode": 1}
    pkg_path = proj_dir / "packaging.json"
    packaging = json.loads(pkg_path.read_text(encoding="utf-8")) if pkg_path.is_file() else {}

    case = _case_label(data)
    case_tag = f"#Case{int(data.get('episode') or 1):03d}"
    title = str(data.get("title") or slug)
    titles = _build_titles(title, case, packaging)

    # First 2 lines hook from s01
    hook_lines = ""
    for sec in data.get("sections", []):
        if sec.get("id") == "s01":
            hook_lines = str(sec.get("script", "")).strip()
            break
    if not hook_lines:
        hook_lines = f"Follow the money behind {title}."

    summary = str(packaging.get("description_summary") or f"In {case}, Detective Buck breaks down the real financial filings behind {title}.").strip()
    chapters = _extract_chapters(proj_dir, data)
    sources = _extract_sources(proj_dir)
    raw_tags = packaging.get("tags") or ["Behind the Billions", title, "business explainer", "how companies make money", "financial education"]
    tags_line = ", ".join(str(t).strip() for t in raw_tags if str(t).strip())

    desc_parts = [
        hook_lines,
        "",
        summary,
        "",
        "Chapters:",
        *chapters,
        "",
    ]
    if sources:
        desc_parts.append("Primary Sources:")
        desc_parts.extend(f"- {s}" for s in sources)
        desc_parts.append("")
    desc_parts.extend([
        "Business education only — not financial or investment advice.",
        "",
        f"#BehindTheBillions {case_tag} #BusinessExplainer #HowCompaniesMakeMoney",
    ])
    description = "\n".join(desc_parts)

    lines = [
        f"=== YOUTUBE UPLOAD KIT — {case} ({slug}) ===",
        "",
        "TITLE OPTIONS (<= 70 chars):",
        f"1. {titles[0]}  [RECOMMENDED]",
        f"2. {titles[1]}",
        f"3. {titles[2]}",
        "",
        "DESCRIPTION:",
        description,
        "",
        f"TAGS: {tags_line}",
        "PLAYLIST: Case Files",
        "CATEGORY: Education",
        f"DISCLOSURE: {DISCLOSURE_LINE}",
        f"SUGGESTED PUBLISH SLOT: {SUGGESTED_SLOT}",
    ]
    if drive_links:
        lines.extend(["", "DRIVE LINKS:"])
        for k, v in drive_links.items():
            if v:
                lines.append(f"- {k}: {v}")

    kit_text = "\n".join(lines) + "\n"
    out_dir = proj_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "UPLOAD_KIT.txt"
    out_path.write_text(kit_text, encoding="utf-8")
    return out_path, kit_text


def format_ready_message(
    slug: str,
    case: str,
    drive_links: dict[str, str],
    kit_text: str,
    recommended_thumb: str = "A",
) -> str:
    """Format the single tidy 'Ready to upload' Telegram message (no YouTube upload)."""
    header = [
        f"✅ {case} ({slug}) is ready in Drive",
        "",
        "📁 Google Drive Links:",
        f"• Final video: {drive_links.get('video', '(see Drive/Review)')}",
        f"• Thumb A{' ⭐ (recommended)' if recommended_thumb == 'A' else ''}: {drive_links.get('thumb_A', '(see Drive/Review)')}",
        f"• Thumb B{' ⭐ (recommended)' if recommended_thumb == 'B' else ''}: {drive_links.get('thumb_B', '(see Drive/Review)')}",
        f"• Thumb C{' ⭐ (recommended)' if recommended_thumb == 'C' else ''}: {drive_links.get('thumb_C', '(see Drive/Review)')}",
        f"• UPLOAD_KIT.txt: {drive_links.get('upload_kit', '(see Drive/Review)')}",
        "",
        "After uploading & scheduling in YouTube Studio, reply with:",
        f"/release {slug} <youtube_url> <YYYY-MM-DD> <HH:MM>",
        "",
        "--- Copyable UPLOAD_KIT ---",
        kit_text[:2400],
    ]
    return "\n".join(header)[:3950]
