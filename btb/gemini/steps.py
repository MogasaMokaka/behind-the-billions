"""Phase 03 Gemini text-layer pipeline steps.

Commands:
- topics        -> data/topics.json
- research      -> projects/<slug>/research.md + facts.json
- script        -> projects/<slug>/script.json + script.md (with plain-language check/rewrite)
- scenes        -> projects/<slug>/scenes.json (validated by btb.scenes.validate)
- imageprompts  -> projects/<slug>/image_prompts.md
- package       -> projects/<slug>/packaging.json
- make          -> research -> script -> scenes -> imageprompts -> package
- facts         -> list / verify facts in projects/<slug>/facts.json
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import config as C
from .. import gates as GATES
from .. import scenes as S
from . import client as GC
from . import plain as PL
from . import prompts as PR

EDUCATIONAL_DISCLAIMER = (
    "Note: This video is for business education and informational purposes only. "
    "It is based on public filings and is not financial or investment advice."
)


def _proj_dir(slug: str, root: Path | None = None) -> Path:
    d = (root or C.PROJECTS) / slug
    d.mkdir(parents=True, exist_ok=True)
    return d


def _available_mascot_poses() -> list[str]:
    if not C.MASCOT_DIR.is_dir():
        return ["mascot/pose_neutral.png"]
    poses = sorted(f"mascot/{p.name}" for p in C.MASCOT_DIR.glob("pose_*.png"))
    return poses or ["mascot/pose_neutral.png"]


def _existing_topics_list(root: Path | None = None) -> list[str]:
    base = root or C.PROJECTS
    out: list[str] = []
    if base.is_dir():
        for p in sorted(base.iterdir()):
            if p.is_dir() and not p.name.startswith("."):
                out.append(p.name)
    return out


def _clean_research_notes(text: str, max_chars: int = 30000) -> str:
    """Strip Gemini Deep Research `[span_N]` markers and cap length."""
    cleaned = re.sub(r"\[span_\d+\]\((?:start_span|end_span)\)", "", text or "")
    cleaned = re.sub(r"\[/?span_\d+\]", "", cleaned)
    cleaned = cleaned.strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + "\n...(truncated)"
    return cleaned


def _recent_hook_styles(root: Path | None = None, limit: int = 4, exclude_slug: str | None = None) -> str:
    """Return hook_style / structure of the last `limit` projects (by mtime), or '(none yet)'."""
    base = root or C.PROJECTS
    if not base.is_dir():
        return "(none yet)"
    entries: list[tuple[float, str, str, str]] = []
    for p in base.iterdir():
        if not p.is_dir() or p.name.startswith(".") or p.name == exclude_slug:
            continue
        sp = p / "script.json"
        if not sp.is_file():
            continue
        try:
            d = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            continue
        hs = str(d.get("hook_style", "")).strip()
        st = str(d.get("structure", "")).strip()
        if hs or st:
            entries.append((sp.stat().st_mtime, p.name, hs or "unspecified", st or "unspecified"))
    if not entries:
        return "(none yet)"
    entries.sort(key=lambda x: x[0], reverse=True)
    return "\n".join(f"- {slug}: hook_style={hs}, structure={st}" for _, slug, hs, st in entries[:limit])


def _validate_topics(data: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    items = data.get("topics")
    if not isinstance(items, list) or len(items) < 1:
        return ["'topics' must be a non-empty list"]
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errs.append(f"topics[{i}] must be an object")
            continue
        for k in ("slug", "title", "hook"):
            if not str(item.get(k, "")).strip():
                errs.append(f"topics[{i}] missing '{k}'")
    return errs


def run_topics(dry_run: bool = False, out_path: Path | None = None,
               client: GC.GeminiClient | GC.DryRunClient | None = None,
               root: Path | None = None) -> dict[str, Any]:
    cli = client or GC.get_client(dry_run=dry_run)
    existing = _existing_topics_list(root=root)
    prompt = PR.render_template("topics", {
        "existing_topics": "\n".join(f"- {t}" for t in existing) if existing else "(none yet)",
        "recent_hook_styles": _recent_hook_styles(root=root),
    })
    data, _ = cli.generate_json(prompt, step="topics", validator=_validate_topics)
    dest = out_path or (C.ROOT / "data" / "topics.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def _validate_research(data: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if not str(data.get("summary", "")).strip():
        errs.append("missing 'summary'")
    facts = data.get("facts")
    if not isinstance(facts, list) or not facts:
        errs.append("'facts' must be a non-empty list")
    else:
        for i, f in enumerate(facts):
            if not isinstance(f, dict):
                errs.append(f"facts[{i}] must be an object")
                continue
            if not str(f.get("claim", "")).strip():
                errs.append(f"facts[{i}] missing 'claim'")
            if "value" not in f:
                errs.append(f"facts[{i}] missing 'value'")
    return errs


def run_research(slug: str, topic: str, dry_run: bool = False, root: Path | None = None,
                 client: GC.GeminiClient | GC.DryRunClient | None = None,
                 force: bool = False) -> dict[str, Any]:
    pdir = _proj_dir(slug, root=root)
    meta_path = pdir / "research_meta.json"
    facts_path = pdir / "facts.json"
    if not force and meta_path.is_file() and facts_path.is_file():
        try:
            meta_existing = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta_existing.get("research_source") == "deep_research":
                print(f"[research] Skipping Gemini research for '{slug}' — Deep Research already imported (use --force to overwrite).")
                return json.loads(facts_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    cli = client or GC.get_client(dry_run=dry_run)
    prompt = PR.render_template("research", {"topic": topic})
    data, grounded = cli.generate_json(prompt, step="research", validator=_validate_research, use_search=not dry_run)

    # Normalize facts: always start unverified so human approves them
    norm_facts: list[dict[str, Any]] = []
    for idx, f in enumerate(data.get("facts", []), start=1):
        fid = str(f.get("id") or f"F{idx:02d}")
        src = str(f.get("source") or "Primary filing (check source)").strip()
        url = str(f.get("source_url") or "").strip()
        norm_facts.append({
            "id": fid,
            "claim": str(f.get("claim", "")).strip(),
            "value": f.get("value"),
            "unit": str(f.get("unit", "")).strip(),
            "year": str(f.get("year", "")).strip(),
            "source": src,
            "source_url": url,
            "verified": False,
            "status": "UNVERIFIED",
            "grounded": bool(grounded and url),
        })

    facts_doc = {
        "slug": slug,
        "topic": topic,
        "grounded": grounded,
        "facts": norm_facts,
    }
    (pdir / "facts.json").write_text(json.dumps(facts_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    md = str(data.get("research_markdown") or "").strip()
    if not md:
        lines = [f"# Research Notes: {topic}", "", "## Summary", str(data.get("summary", "")), "", "## Key Facts"]
        for f in norm_facts:
            lines.append(f"- **{f['id']}**: {f['claim']} — `{f['value']} {f['unit']}` ({f['year']}) [{f['source']}]")
        md = "\n".join(lines)
    (pdir / "research.md").write_text(md + "\n", encoding="utf-8")

    meta = {
        "slug": slug,
        "topic": topic,
        "summary": str(data.get("summary", "")).strip(),
        "key_angles": data.get("key_angles", []),
        "grounded": grounded,
    }
    (pdir / "research_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return facts_doc


def _validate_script(data: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if not str(data.get("title", "")).strip():
        errs.append("missing 'title'")
    secs = data.get("sections")
    if not isinstance(secs, list) or not secs:
        return ["'sections' must be a non-empty list"]
    for i, s in enumerate(secs):
        if not isinstance(s, dict):
            errs.append(f"sections[{i}] must be an object")
            continue
        for k in ("id", "name", "script"):
            if not str(s.get(k, "")).strip():
                errs.append(f"sections[{i}] missing '{k}'")
    return errs


def _write_script_md(pdir: Path, title: str, sections: list[dict], report: dict) -> Path:
    lines = [
        f"# {title}",
        "",
        PL.format_summary_md(report),
        "",
        "---",
        "",
    ]
    rep_map = {r["id"]: r for r in report["sections"]}
    for sec in sections:
        sid = sec["id"]
        r = rep_map.get(sid, {"ok": True, "problems": []})
        flag = "" if r["ok"] else " ⚠️"
        lines.append(f"## {sid} — {sec['name']}{flag}")
        lines.append("")
        lines.append(sec["script"].strip())
        if not r["ok"]:
            lines.append("")
            for p in r["problems"]:
                lines.append(f"> ⚠️ {p}")
        lines.append("")
    out = pdir / "script.md"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return out


def run_script(slug: str, dry_run: bool = False, root: Path | None = None,
               client: GC.GeminiClient | GC.DryRunClient | None = None,
               force: bool = False) -> dict[str, Any]:
    pdir = _proj_dir(slug, root=root)
    existing_sp = pdir / "script.json"
    if not force and existing_sp.is_file():
        try:
            existing_doc = json.loads(existing_sp.read_text(encoding="utf-8"))
            if existing_doc.get("source") == "claude":
                print(f"[script] Skipping Gemini script for '{slug}' — Claude script already imported (use --force to overwrite).")
                return existing_doc
        except Exception:
            pass
    cli = client or GC.get_client(dry_run=dry_run)
    facts_path = pdir / "facts.json"
    if not facts_path.is_file():
        raise FileNotFoundError(f"facts.json not found at {facts_path}; run research first")
    facts_doc = json.loads(facts_path.read_text(encoding="utf-8"))
    topic = facts_doc.get("topic", slug)
    meta_path = pdir / "research_meta.json"
    summary = ""
    if meta_path.is_file():
        summary = json.loads(meta_path.read_text(encoding="utf-8")).get("summary", "")
    elif (pdir / "research.md").is_file():
        summary = (pdir / "research.md").read_text(encoding="utf-8")[:1500]

    research_notes = ""
    if (pdir / "research.md").is_file():
        research_notes = _clean_research_notes((pdir / "research.md").read_text(encoding="utf-8"))
    if not research_notes:
        research_notes = summary or "(no research notes provided)"

    prompt = PR.render_template("script", {
        "topic": topic,
        "research_summary": summary,
        "research_notes": research_notes,
        "recent_hook_styles": _recent_hook_styles(root=root, exclude_slug=slug),
        "facts_json": json.dumps(facts_doc.get("facts", []), indent=2),
    })
    data, _ = cli.generate_json(prompt, step="script", validator=_validate_script)

    sections = data["sections"]
    # Ensure section IDs are s01, s02, ...
    for i, sec in enumerate(sections, start=1):
        if not re.match(r"^s\d+$", str(sec.get("id", ""))):
            sec["id"] = f"s{i:02d}"
        sec["audio"] = f"audio/{sec['id']}.m4a"

    # Plain-language + rounding + length checks (for backup Gemini script)
    from ..script_import import check_rounding_issues
    report = PL.check_script_sections(sections)
    rounding_hits = check_rounding_issues(sections)
    if report["flagged_count"] > 0 or (rounding_hits and not dry_run):
        rep_map = {r["id"]: r for r in report["sections"]}
        for sec in sections:
            r = rep_map.get(sec["id"])
            sec_round = [h for h in rounding_hits if h.startswith(f"{sec['id']}:")]
            probs = list(r["problems"]) if (r and not r["ok"]) else []
            if sec_round and not dry_run:
                probs.extend([f"Round this number for speaking: {h}" for h in sec_round])
            if probs:
                rw_prompt = PR.render_template("rewrite_plain", {
                    "section_id": sec["id"],
                    "section_name": sec["name"],
                    "original_script": sec["script"],
                    "problems": "\n".join(f"- {p}" for p in probs),
                })
                try:
                    rw_data, _ = cli.generate_json(rw_prompt, step="rewrite_plain")
                    new_txt = str(rw_data.get("script", "")).strip()
                    if new_txt:
                        sec["script"] = new_txt
                except Exception:
                    pass
        report = PL.check_script_sections(sections)
        rounding_hits = check_rounding_issues(sections)

    length_warnings: list[str] = []
    if report["total_words"] < 1300 or report["total_words"] > 1900:
        length_warnings.append(f"⚠️ Word count is {report['total_words']} (target 1,300-1,900 words for 8+ min video)")
    if len(sections) < 8:
        length_warnings.append(f"⚠️ Only {len(sections)} sections (target >= 8 sections)")
    if sections and PL.word_count(sections[0]["script"]) > 22:
        length_warnings.append(f"⚠️ Hook s01 has {PL.word_count(sections[0]['script'])} words (target <= 22 words)")

    script_doc = {
        "slug": slug,
        "topic": topic,
        "title": str(data["title"]).strip(),
        "source": "gemini",
        "hook_style": str(data.get("hook_style", "")).strip(),
        "structure": str(data.get("structure", "")).strip(),
        "length_warnings": length_warnings,
        "rounding_issues": rounding_hits,
        "readability": report,
        "sections": sections,
    }
    (pdir / "script.json").write_text(json.dumps(script_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_script_md(pdir, script_doc["title"], sections, report)
    return script_doc


def _normalize_scenes_payload(data: dict[str, Any], slug: str, script_doc: dict[str, Any],
                              facts: list[dict[str, Any]]) -> dict[str, Any]:
    """Repair minor LLM schema hiccups before running strict btb.scenes.validate()."""
    default_source = facts[0]["source"] if facts and facts[0].get("source") else "Company annual report"
    poses = _available_mascot_poses()
    default_pose = poses[0] if poses else "mascot/pose_neutral.png"

    data["slug"] = slug
    data["format"] = "long" if data.get("format") not in S.FORMATS else data["format"]
    data["title"] = str(data.get("title") or script_doc.get("title") or slug).strip()

    # Keep sections aligned with script_doc if missing/broken
    if not isinstance(data.get("sections"), list) or not data["sections"]:
        data["sections"] = script_doc["sections"]
    sec_ids = []
    for i, s in enumerate(data["sections"], start=1):
        if not isinstance(s, dict):
            continue
        if not s.get("id"):
            s["id"] = f"s{i:02d}"
        if not s.get("name"):
            s["name"] = f"Section {i}"
        if not s.get("script") and i - 1 < len(script_doc["sections"]):
            s["script"] = script_doc["sections"][i - 1]["script"]
        if not s.get("audio"):
            s["audio"] = f"audio/{s['id']}.m4a"
        sec_ids.append(s["id"])

    valid_sec_set = set(sec_ids)
    scenes = data.get("scenes")
    if not isinstance(scenes, list):
        scenes = []
    fixed_scenes = []
    for i, sc in enumerate(scenes, start=1):
        if not isinstance(sc, dict):
            continue
        sc["id"] = str(sc.get("id") or f"sc{i:03d}")
        if sc.get("section") not in valid_sec_set:
            sc["section"] = sec_ids[min(i - 1, len(sec_ids) - 1)] if sec_ids else "s01"
        if not str(sc.get("line", "")).strip():
            sc["line"] = f"Scene {i} narration."
        t = sc.get("type")
        if t not in S.SCENE_TYPES:
            sc["type"] = "mascot"
            t = "mascot"
        if sc.get("motion") not in S.MOTIONS:
            sc["motion"] = "none"
        if (sc.get("sfx") or "none") not in S.SFX:
            sc["sfx"] = "none"
        if sc.get("transition", "auto") not in S.TRANSITIONS:
            sc["transition"] = "auto"

        assets = sc.get("assets")
        if not isinstance(assets, dict):
            assets = {}
            sc["assets"] = assets

        if t == "mascot":
            if not assets.get("mascot"):
                assets["mascot"] = default_pose
        elif t == "image":
            if not (assets.get("background") or assets.get("image")):
                assets["background"] = f"images/IMG{i:02d}.png"
        elif t == "chart":
            ch = sc.get("chart")
            if not isinstance(ch, dict):
                sc["type"] = "mascot"
                assets["mascot"] = default_pose
            else:
                if not str(ch.get("source", "")).strip():
                    ch["source"] = default_source
                if ch.get("kind") not in S.CHART_KINDS:
                    ch["kind"] = "bar"
        elif t == "bignumber":
            n = sc.get("number")
            if not isinstance(n, dict) or not isinstance(n.get("value"), (int, float)):
                sc["type"] = "title"
                sc["text"] = str(sc.get("line", ""))[:36].upper()
        elif t == "compare":
            cmp_ = sc.get("compare")
            ok_cmp = (
                isinstance(cmp_, dict)
                and isinstance(cmp_.get("left"), dict)
                and isinstance(cmp_.get("right"), dict)
                and isinstance(cmp_["left"].get("value"), (int, float))
                and isinstance(cmp_["right"].get("value"), (int, float))
                and cmp_["left"].get("label")
                and cmp_["right"].get("label")
            )
            if not ok_cmp:
                sc["type"] = "title"
                sc["text"] = str(sc.get("line", ""))[:36].upper()
        elif t == "title":
            if not str(sc.get("text", "")).strip():
                sc["text"] = str(sc.get("line", ""))[:36].upper()
        # Preserve optional fact_ids list (never drop it)
        if "fact_ids" in sc and sc["fact_ids"] is not None:
            if isinstance(sc["fact_ids"], list):
                sc["fact_ids"] = [str(fid).strip() for fid in sc["fact_ids"] if str(fid).strip()]
            elif isinstance(sc["fact_ids"], str) and sc["fact_ids"].strip():
                sc["fact_ids"] = [sc["fact_ids"].strip()]
            else:
                sc["fact_ids"] = []
        fixed_scenes.append(sc)
    data["scenes"] = fixed_scenes
    return data


def run_scenes(slug: str, dry_run: bool = False, root: Path | None = None,
               client: GC.GeminiClient | GC.DryRunClient | None = None) -> dict[str, Any]:
    cli = client or GC.get_client(dry_run=dry_run)
    pdir = _proj_dir(slug, root=root)
    script_path = pdir / "script.json"
    if not script_path.is_file():
        raise FileNotFoundError(f"script.json not found at {script_path}; run script first")
    script_doc = json.loads(script_path.read_text(encoding="utf-8"))
    facts_path = pdir / "facts.json"
    facts: list[dict[str, Any]] = []
    if facts_path.is_file():
        raw_f = json.loads(facts_path.read_text(encoding="utf-8"))
        facts = raw_f if isinstance(raw_f, list) else raw_f.get("facts", [])

    prompt = PR.render_template("scenes", {
        "slug": slug,
        "title": script_doc["title"],
        "sections_json": json.dumps(script_doc["sections"], indent=2),
        "facts_json": json.dumps(facts, indent=2),
        "mascot_poses": ", ".join(_available_mascot_poses()),
    })

    def _val(payload: dict[str, Any]) -> list[str]:
        norm = _normalize_scenes_payload(payload, slug, script_doc, facts)
        return S.validate(norm)

    data, _ = cli.generate_json(prompt, step="scenes", validator=_val)
    data = _normalize_scenes_payload(data, slug, script_doc, facts)
    errs = S.validate(data)
    from .. import onscreen as ON
    on_warns = ON.sanitize_scenes_onscreen(data.get("scenes", []))
    if on_warns:
        data["onscreen_warnings"] = on_warns
    if errs:
        raise S.SceneValidationError(errs)
    if not isinstance(data.get("episode"), int) or data["episode"] <= 0:
        data["episode"] = resolve_episode_number(pdir)
    (pdir / "scenes.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def _collect_needed_images(proj: S.Project) -> list[dict[str, Any]]:
    by_file: dict[str, dict[str, Any]] = {}
    for sc in proj.scenes:
        for role, rel in S.asset_refs(sc):
            if role == "mascot" or rel.startswith("mascot/"):
                continue
            fname = Path(rel).name
            if fname not in by_file:
                by_file[fname] = {
                    "filename": fname,
                    "rel_path": rel,
                    "role": role,
                    "scene_ids": [],
                    "visuals": [],
                    "lines": [],
                }
            by_file[fname]["scene_ids"].append(sc["id"])
            if sc.get("visual"):
                by_file[fname]["visuals"].append(sc["visual"])
            if sc.get("line"):
                by_file[fname]["lines"].append(sc["line"])
    return sorted(by_file.values(), key=lambda x: x["filename"])


def run_imageprompts(slug: str, dry_run: bool = False, root: Path | None = None,
                     client: GC.GeminiClient | GC.DryRunClient | None = None) -> Path:
    cli = client or GC.get_client(dry_run=dry_run)
    proj = S.load_project(slug, root=root)
    needed = _collect_needed_images(proj)
    style = C.brand().get("image_style", {})
    suffix = style.get("suffix", "flat 2D cartoon, thick outlines, brand colours, not photorealistic, no real people")
    cutout_suffix = style.get("cutout_suffix", suffix)

    if not needed:
        out = proj.dir / "image_prompts.md"
        out.write_text(f"# Image Prompts — {slug}\n\nNo custom images needed (all scenes use mascot poses or charts).\n", encoding="utf-8")
        return out

    prompt = PR.render_template("image_prompts", {
        "style_suffix": suffix,
        "cutout_suffix": cutout_suffix,
        "mascot_poses": ", ".join(_available_mascot_poses()),
        "needed_images_json": json.dumps(needed, indent=2),
    })

    def _val(d: dict[str, Any]) -> list[str]:
        ps = d.get("prompts")
        if not isinstance(ps, list) or not ps:
            return ["'prompts' must be a non-empty list"]
        return []

    data, _ = cli.generate_json(prompt, step="image_prompts", validator=_val)
    items = data["prompts"]

    lines = [
        f"# Image Prompts — {proj.data['title']} (`{slug}`)",
        "",
        "Generate each image in the Gemini app and send back as a file with the exact filename below.",
        "Mascot poses are already in `assets/mascot/` and reused automatically.",
        "",
    ]
    for idx, item in enumerate(items, start=1):
        fname = str(item.get("filename") or f"IMG{idx:02d}.png")
        aspect = str(item.get("aspect") or "16:9")
        is_cutout = bool(item.get("is_cutout", False))
        scene_ids = ", ".join(item.get("scene_ids", [])) or "n/a"
        raw_p = str(item.get("prompt", "")).strip()
        req_suffix = cutout_suffix if is_cutout else suffix
        if "not photorealistic" not in raw_p.lower():
            raw_p = f"{raw_p.rstrip(',. ')}, {req_suffix}"
        lines.append(f"## {fname} ({aspect} — scenes: {scene_ids})")
        lines.append("")
        lines.append(raw_p)
        lines.append("")

    out = proj.dir / "image_prompts.md"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return out


def _validate_packaging(data: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if not isinstance(data.get("titles"), list) or len(data["titles"]) < 3:
        errs.append("'titles' must have at least 3 options")
    if not isinstance(data.get("thumbnails"), list) or len(data["thumbnails"]) < 3:
        errs.append("'thumbnails' must have 3 concepts")
    if not str(data.get("description", "")).strip():
        errs.append("missing 'description'")
    return errs


def _build_sources_block(facts: list[dict[str, Any]]) -> str:
    from .. import research_import as RI

    seen: set[str] = set()
    lines: list[str] = []
    for f in facts:
        if f.get("weak_source") is True:
            continue
        src = str(f.get("source") or f.get("source_title") or "").strip()
        url = str(f.get("source_url", "")).strip()
        if not src:
            continue
        if url and RI.is_weak_source(url, src, str(f.get("status", ""))):
            continue
        key = f"{src}|{url}"
        if key in seen:
            continue
        seen.add(key)
        if url:
            lines.append(f"- {src}: {url}")
        else:
            lines.append(f"- {src}")
    return "\n".join(lines) if lines else "- Primary public company filings (SEC EDGAR / annual reports)"


def _fmt_chapter_ts(seconds: float) -> str:
    tot = max(0, int(round(seconds)))
    m, s = divmod(tot, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def build_chapters_block(pdir: Path, chapter_titles: list[dict[str, Any]] | None = None) -> str:
    """Build YouTube chapters from real section timings (first 0:00, >=3 chapters, each >=10 s)."""
    from .. import timing as TM

    sc_path = pdir / "scenes.json"
    if not sc_path.is_file():
        return ""
    data = json.loads(sc_path.read_text(encoding="utf-8"))
    sections = data.get("sections", [])
    scenes = data.get("scenes", [])
    if not sections or not scenes:
        return ""

    timings, _ = TM.compute_timings(scenes, pdir / "build" / "timings.json")
    sec_starts: dict[str, float] = {}
    sec_ends: dict[str, float] = {}
    for sc, tm in zip(scenes, timings):
        sid = sc.get("section", "")
        if sid not in sec_starts:
            sec_starts[sid] = float(tm["start"])
        sec_ends[sid] = float(tm["end"])

    title_map = {
        str(ch.get("section", "")): str(ch.get("title", "")).strip()
        for ch in (chapter_titles or [])
        if isinstance(ch, dict) and ch.get("section") and ch.get("title")
    }

    raw_chapters: list[dict[str, Any]] = []
    for sec in sections:
        sid = sec["id"]
        if sid not in sec_starts:
            continue
        raw_chapters.append({
            "section": sid,
            "start": sec_starts[sid],
            "end": sec_ends[sid],
            "title": title_map.get(sid) or str(sec.get("name") or sid).strip(),
        })
    if not raw_chapters:
        return ""

    # Force first chapter to start at 0:00 and merge chapters shorter than 10s
    raw_chapters[0]["start"] = 0.0
    merged: list[dict[str, Any]] = []
    for ch in raw_chapters:
        dur = ch["end"] - ch["start"]
        if not merged:
            merged.append(dict(ch))
        elif (merged[-1]["end"] - merged[-1]["start"]) < 10.0:
            # Previous chapter (e.g. <=8s Hook) is too short -> absorb into it, keeping the better title
            merged[-1]["end"] = ch["end"]
            if merged[-1]["title"].lower() == "hook":
                merged[-1]["title"] = ch["title"]
        elif dur < 10.0:
            # Current chapter is too short -> merge into previous
            merged[-1]["end"] = ch["end"]
        else:
            merged.append(dict(ch))

    if len(merged) < 3:
        return ""
    return "\n".join(f"{_fmt_chapter_ts(ch['start'])} {ch['title']}" for ch in merged)


def resolve_episode_number(pdir: Path, csv_path: Path | None = None) -> int:
    """Resolve episode/case number: scenes.json `episode`, else tracking.csv index, else len(rows)+1."""
    sp = pdir / "scenes.json"
    if sp.is_file():
        try:
            d = json.loads(sp.read_text(encoding="utf-8"))
            ep = d.get("episode")
            if isinstance(ep, int) and ep > 0:
                return ep
        except Exception:
            pass
    try:
        from .. import tracking as TR
        rows = TR.read_rows(csv_path=csv_path)
        for idx, row in enumerate(rows, start=1):
            if str(row.get("slug", "")).strip() == pdir.name:
                return idx
        return len(rows) + 1
    except Exception:
        return 1


def format_case_title(hook_title: str, episode: int, max_len: int = 70) -> str:
    """Format YouTube title as `<hook title> | Case #NNN` (<= max_len chars; never drops Case tag)."""
    tag = f" | Case #{int(episode):03d}"
    clean = re.sub(r"\s*\|\s*Case\s*#\d+\s*$", "", str(hook_title or "").strip(), flags=re.IGNORECASE).strip()
    if not clean:
        clean = "Behind the Billions"
    budget = max(8, max_len - len(tag))
    if len(clean) > budget:
        words = clean.split()
        out = ""
        for w in words:
            cand = f"{out} {w}".strip()
            if len(cand) <= budget:
                out = cand
            else:
                break
        clean = (out or clean[:budget]).rstrip(" ,;:-")
    return f"{clean}{tag}"


def case_description_first_line(topic: str, episode: int) -> str:
    """Build required Case #NNN description opener."""
    t = str(topic or "").strip().rstrip(".")
    if not t:
        t = "how the business makes money"
    elif re.match(r"^(How|Why|What|Where|When|The)\b", t):
        t = t[0].lower() + t[1:]
    return f"Case #{int(episode):03d} of Behind the Billions — Detective Buck investigates {t}."


def _thumbnail_script_mismatches(thumbnails: list[dict[str, Any]], script_text: str) -> list[str]:
    """Check if any thumbnail concept references concrete items/numbers never mentioned in the script."""
    low_script = (script_text or "").lower()
    # Concrete food/product/price phrases that must be backed by the script if used on a thumbnail
    concrete_checks = [
        "hot dog", "chicken", "rotisserie", "meatball", "popcorn", "gold bar", "gas",
        "$1.50", "$4.99", "$65", "$5.9", "1.50", "4.99",
    ]
    mismatches: list[str] = []
    for th in thumbnails:
        vid = str(th.get("id") or "?")
        combined = f"{th.get('text', '')} {th.get('object', '')}".lower()
        for kw in concrete_checks:
            if kw in combined:
                # Accept spoken equivalents ("one dollar fifty" for "$1.50", "four ninety-nine" for "$4.99")
                alts = {
                    "$1.50": ("$1.50", "1.50", "one dollar fifty"),
                    "1.50": ("$1.50", "1.50", "one dollar fifty"),
                    "$4.99": ("$4.99", "4.99", "four ninety-nine"),
                    "4.99": ("$4.99", "4.99", "four ninety-nine"),
                    "$65": ("$65", "65", "sixty-five"),
                    "$5.9": ("$5.9", "5.9", "five point nine"),
                }.get(kw, (kw,))
                if not any(a in low_script for a in alts):
                    mismatches.append(f"Thumbnail {vid} mentions '{kw}' which is not in the script")
    return mismatches


def run_package(slug: str, dry_run: bool = False, root: Path | None = None,
                client: GC.GeminiClient | GC.DryRunClient | None = None,
                allow_unverified: bool = False) -> dict[str, Any]:
    cli = client or GC.get_client(dry_run=dry_run)
    pdir = _proj_dir(slug, root=root)
    GATES.check_facts_gate(pdir, step="package", allow_unverified=allow_unverified, dry_run=dry_run)
    script_path = pdir / "script.json"
    scenes_path = pdir / "scenes.json"
    full_script_text = ""
    if script_path.is_file():
        script_doc = json.loads(script_path.read_text(encoding="utf-8"))
        title = script_doc.get("title", slug)
        topic = script_doc.get("topic", title)
        full_script_text = " ".join(s.get("script", "") for s in script_doc.get("sections", []))
        summary = full_script_text[:2400]
    elif scenes_path.is_file():
        sc_doc = json.loads(scenes_path.read_text(encoding="utf-8"))
        title = sc_doc.get("title", slug)
        topic = title
        full_script_text = " ".join(s.get("script", "") for s in sc_doc.get("sections", []))
        summary = full_script_text[:2400]
    else:
        raise FileNotFoundError(f"Neither script.json nor scenes.json found in {pdir}")

    facts_path = pdir / "facts.json"
    facts: list[dict[str, Any]] = []
    if facts_path.is_file():
        raw_f = json.loads(facts_path.read_text(encoding="utf-8"))
        facts = raw_f if isinstance(raw_f, list) else raw_f.get("facts", [])

    prompt = PR.render_template("packaging", {
        "title": title,
        "topic": topic,
        "script_summary": summary,
        "facts_json": json.dumps(facts, indent=2),
        "mascot_poses": ", ".join(_available_mascot_poses()),
    })
    data, _ = cli.generate_json(prompt, step="packaging", validator=_validate_packaging)

    # Step 3: thumbnail <-> script consistency check (regenerate once if mismatch, else warn)
    mm = _thumbnail_script_mismatches(data.get("thumbnails", []), full_script_text)
    if mm and not dry_run:
        retry_p = prompt + "\n\nFIX THESE MISMATCHES (thumbnails must ONLY show things actually discussed in the script):\n- " + "\n- ".join(mm)
        try:
            data2, _ = cli.generate_json(retry_p, step="packaging", validator=_validate_packaging)
            data = data2
            mm = _thumbnail_script_mismatches(data.get("thumbnails", []), full_script_text)
        except Exception:
            pass
    if mm:
        data["thumbnail_warnings"] = [f"⚠️ {m}" for m in mm]

    # Step 6: Episode / Case #NNN title format, description opener & Case Files playlist
    episode = resolve_episode_number(pdir)
    data["episode"] = episode
    data["playlist"] = "Case Files"
    data["titles"] = [format_case_title(t, episode, max_len=70) for t in data.get("titles", [])]

    # Ensure scenes.json records the exact same episode number (intro/outro read scenes.json)
    if scenes_path.is_file():
        try:
            sc_doc = json.loads(scenes_path.read_text(encoding="utf-8"))
            if sc_doc.get("episode") != episode:
                sc_doc["episode"] = episode
                scenes_path.write_text(json.dumps(sc_doc, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    sources_block = _build_sources_block(facts)
    chapters_block = build_chapters_block(pdir, data.get("chapters"))
    desc = str(data.get("description", "")).strip()
    opener = case_description_first_line(topic, episode)
    if not desc.startswith(f"Case #{episode:03d} of Behind the Billions"):
        desc = f"{opener}\n\n{desc}" if desc else opener
    if chapters_block and "Chapters:" not in desc:
        desc = f"{desc}\n\nChapters:\n{chapters_block}"
    if "Sources:" not in desc:
        desc = f"{desc}\n\nSources:\n{sources_block}\n\n{EDUCATIONAL_DISCLAIMER}"
    data["description"] = desc
    data["slug"] = slug
    (pdir / "packaging.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    # Step 6: append THUMB_OBJ_A/B/C and THUMB_BG_A/B/C prompts to image_prompts.md
    _append_thumbnail_prompts(pdir, data.get("thumbnails", []))
    return data


def _append_thumbnail_prompts(pdir: Path, thumbnails: list[dict[str, Any]]) -> None:
    if not thumbnails:
        return
    style = C.brand().get("image_style", {})
    suffix = style.get("suffix", "flat 2D cartoon, thick outlines, brand colours, not photorealistic, no real people")
    cutout_suffix = style.get("cutout_suffix", suffix)

    ip_path = pdir / "image_prompts.md"
    existing = ip_path.read_text(encoding="utf-8") if ip_path.is_file() else f"# Image Prompts — `{pdir.name}`\n\n"
    if "## THUMB_OBJ_" in existing:
        # Strip older thumbnail prompt section before re-appending fresh ones
        existing = existing.split("\n---\n\n# Thumbnail Prompts")[0].rstrip() + "\n"

    lines = [existing.rstrip(), "", "---", "", "# Thumbnail Prompts (save into `thumbs_src/`)", ""]
    for idx, th in enumerate(thumbnails[:3]):
        vid = str(th.get("id") or chr(ord("A") + idx)).upper()
        obj = str(th.get("object") or "").strip()
        bg = str(th.get("bg_prompt") or "").strip()
        if obj:
            lines.append(f"## THUMB_OBJ_{vid}.png (1:1 cutout — save as `thumbs_src/thumb_obj_{vid}.png`)")
            lines.append("")
            lines.append(f"{obj}, {cutout_suffix}")
            lines.append("")
        if bg:
            lines.append(f"## THUMB_BG_{vid}.png (16:9 — save as `thumbs_src/thumb_bg_{vid}.png`)")
            lines.append("")
            lines.append(f"{bg}, {suffix}")
            lines.append("")
    ip_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    write_gemini_image_pack(pdir)


def write_gemini_image_pack(pdir: Path) -> Path | None:
    """Auto-generate `projects/<slug>/GEMINI_IMAGE_PACK.md` (single-paste Gemini app image workflow)."""
    ip_path = pdir / "image_prompts.md"
    if not ip_path.is_file():
        return None
    raw = ip_path.read_text(encoding="utf-8")
    items: list[tuple[str, str]] = []
    cur_name: str | None = None
    cur_lines: list[str] = []
    for line in raw.splitlines():
        m = re.match(r"^##\s+((?:IMG\d+|THUMB_(?:OBJ|BG)_[A-C])\.png)\b", line.strip(), flags=re.IGNORECASE)
        if m:
            if cur_name and cur_lines:
                items.append((cur_name, " ".join(cur_lines).strip()))
            cur_name = m.group(1)
            cur_lines = []
        elif cur_name is not None:
            s = line.strip()
            if s.startswith("---") or s.startswith("# "):
                if cur_lines:
                    items.append((cur_name, " ".join(cur_lines).strip()))
                cur_name = None
                cur_lines = []
            elif s:
                cur_lines.append(s)
    if cur_name and cur_lines:
        items.append((cur_name, " ".join(cur_lines).strip()))
    if not items:
        return None

    # Strip trailing style suffix from each item so the pack stays concise & punchy
    style_marker = "flat 2D cartoon illustration"
    clean_items: list[tuple[str, str]] = []
    for fname, desc in items:
        idx = desc.lower().find(style_marker.lower())
        short = desc[:idx].rstrip(" ,.") if idx > 0 else desc
        if fname.upper().startswith("THUMB_OBJ_"):
            short = f"{short} (square, white background)"
        clean_items.append((fname, short))

    out_lines = [
        f"You are my image maker for a YouTube channel. Make {len(clean_items)} images for me, ONE image per reply, in the exact order below.",
        "",
        "STYLE (use for every image, no exceptions):",
        "flat 2D cartoon illustration, thick clean dark outlines, simple bold geometric shapes, no gradients, colors navy #0B1F3A, white, green #22C55E, gold #F5B700 (red #EF4444 only as a tiny accent), strictly NOT photorealistic. NO people, NO detective, NO hands, NO text, NO letters, NO numbers, NO logos, NO brand names anywhere in the image.",
        "",
        "RULES:",
        '- Make image 1 now. After each image, write only its file name (example: "IMG01.png") and wait.',
        '- When I type "next", make the next image in the list.',
        '- When I type "again", remake the same image, fixing what I say.',
        "- IMG01 to IMG12 and all THUMB_BG images: wide landscape 16:9.",
        "- THUMB_OBJ images: square 1:1, the object alone on a plain solid white background.",
        "",
        "LIST:",
    ]
    for i, (fname, short) in enumerate(clean_items, start=1):
        out_lines.append(f"{i}. {fname}: {short}")
    out_lines.extend(["", "Start now with image 1."])
    out_p = pdir / "GEMINI_IMAGE_PACK.md"
    out_p.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return out_p


def run_make(slug: str, topic: str, dry_run: bool = False, root: Path | None = None,
             client: GC.GeminiClient | GC.DryRunClient | None = None,
             allow_unverified: bool = True, force: bool = False) -> dict[str, Any]:
    cli = client or GC.get_client(dry_run=dry_run)
    facts_doc = run_research(slug, topic, dry_run=dry_run, root=root, client=cli, force=force)
    script_doc = run_script(slug, dry_run=dry_run, root=root, client=cli, force=force)
    scenes_doc = run_scenes(slug, dry_run=dry_run, root=root, client=cli)
    img_path = run_imageprompts(slug, dry_run=dry_run, root=root, client=cli)
    # Initial draft `make` produces unverified facts before human review; allow_unverified defaults True here,
    # while standalone `package`, final `render`, and `/published` strictly enforce verified facts.
    pkg_doc = run_package(slug, dry_run=dry_run, root=root, client=cli, allow_unverified=allow_unverified)
    if not dry_run and any(th.get("use_logo") for th in pkg_doc.get("thumbnails", [])):
        try:
            from ..thumbs import logo as LOGO
            company = re.sub(r"^(?:how|why|the real cost of)\s+", "", topic, flags=re.IGNORECASE)
            company = re.sub(r"\s+(?:makes? money|is failing).*$", "", company, flags=re.IGNORECASE).strip() or slug
            LOGO.fetch_company_logo(slug, company, topic=topic, approve=False, dry_run=False, root=root)
        except Exception:
            pass
    return {
        "slug": slug,
        "topic": topic,
        "model": cli.model,
        "facts_count": len(facts_doc.get("facts", [])),
        "sections_count": len(script_doc.get("sections", [])),
        "scenes_count": len(scenes_doc.get("scenes", [])),
        "image_prompts": str(img_path),
        "titles_count": len(pkg_doc.get("titles", [])),
        "usage": {
            "calls": cli.usage.calls,
            "prompt_tokens": cli.usage.prompt_tokens,
            "output_tokens": cli.usage.output_tokens,
            "total_tokens": cli.usage.total_tokens,
        },
    }


def load_facts(slug: str, root: Path | None = None) -> dict[str, Any]:
    p = (root or C.PROJECTS) / slug / "facts.json"
    if not p.is_file():
        raise FileNotFoundError(f"facts.json not found at {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def verify_fact(slug: str, fact_id: str, verified: bool = True, root: Path | None = None) -> dict[str, Any]:
    p = (root or C.PROJECTS) / slug / "facts.json"
    doc = load_facts(slug, root=root)
    found = None
    for f in doc.get("facts", []):
        if str(f.get("id", "")).upper() == fact_id.strip().upper():
            f["verified"] = bool(verified)
            f["status"] = "VERIFIED" if verified else "NEEDS_FIX"
            found = f
            break
    if found is None:
        raise KeyError(f"Fact '{fact_id}' not found in {p}")
    p.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return found


def print_facts(slug: str, root: Path | None = None) -> list[dict[str, Any]]:
    doc = load_facts(slug, root=root)
    facts = doc.get("facts", [])
    print(f"Facts for {slug} ({len(facts)} total):")
    for f in facts:
        mark = "VERIFIED" if f.get("verified") else "UNVERIFIED"
        val = f"{f.get('value')} {f.get('unit', '')}".strip()
        yr = f" ({f.get('year')})" if f.get("year") else ""
        url = f" | {f.get('source_url')}" if f.get("source_url") else ""
        print(f"  [{mark:10}] {f.get('id', '?'):4} | {val}{yr} — {f.get('claim', '')} [{f.get('source', '')}{url}]")
    return facts
