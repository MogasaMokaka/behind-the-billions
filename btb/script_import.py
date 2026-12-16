"""Phase EP1 Step 2 — Standard Claude script importer (`python -m btb script-import <slug>`).

Workflow: Gemini Deep Research -> Claude writes `script_claude_vN.md` -> pipeline builds everything else.
- Highest `vN` wins.
- Parses `# title`, `Shape:` / `Hook style:` line, and `## sNN — Name` sections.
- Runs plain-language, length, and rounding checks (report only — NO Gemini rewrite).
- Saves `script.json` (`source: "claude"`), `script.md`, and `RECORD_ME.md`.
- Optionally runs `scenes` -> `imageprompts` -> `package`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import config as C
from .gemini import plain as PL
from .gemini import steps as GSTEPS


def find_latest_claude_script(pdir: Path) -> Path | None:
    """Return the highest-numbered `script_claude_vN.md` in `pdir`, or None."""
    cands: list[tuple[int, Path]] = []
    for p in pdir.glob("script_claude_v*.md"):
        m = re.match(r"^script_claude_v(\d+)\.md$", p.name, flags=re.IGNORECASE)
        if m:
            cands.append((int(m.group(1)), p))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0], reverse=True)
    return cands[0][1]


def parse_claude_script(md_path: Path) -> dict[str, Any]:
    """Parse `script_claude_vN.md` into {title, structure, hook_style, sections}."""
    raw = md_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = raw.splitlines()

    title = ""
    structure = ""
    hook_style = ""
    sections: list[dict[str, str]] = []
    cur_sec: dict[str, Any] | None = None

    for line in lines:
        s = line.strip()
        if not title and s.startswith("# "):
            title = s[2:].strip()
            # Clean leading "Case #001 — " prefix if present so episode title stays crisp
            title = re.sub(r"^Case\s*#\d+\s*[—–-]\s*", "", title, flags=re.IGNORECASE).strip()
            continue
        if s.lower().startswith("shape:"):
            m_sh = re.search(r"Shape:\s*([^·|\n]+)", s, flags=re.IGNORECASE)
            if m_sh:
                structure = m_sh.group(1).strip()
            m_hk = re.search(r"Hook\s*style:\s*([^·|\n]+)", s, flags=re.IGNORECASE)
            if m_hk:
                hook_style = m_hk.group(1).strip()
            if not hook_style and structure:
                hook_style = structure
            continue
        m_sec = re.match(r"^##\s+(s\d+)\s*[—–:-]\s*(.+)$", s, flags=re.IGNORECASE)
        if m_sec:
            if cur_sec is not None:
                cur_sec["script"] = " ".join(cur_sec["lines"]).strip()
                del cur_sec["lines"]
                sections.append(cur_sec)
            sid = m_sec.group(1).lower()
            cur_sec = {
                "id": sid,
                "name": m_sec.group(2).strip(),
                "audio": f"audio/{sid}.m4a",
                "lines": [],
            }
            continue
        if cur_sec is not None and s:
            cur_sec["lines"].append(s)

    if cur_sec is not None:
        cur_sec["script"] = " ".join(cur_sec["lines"]).strip()
        del cur_sec["lines"]
        sections.append(cur_sec)

    if not sections:
        raise ValueError(f"No `## sNN — Name` sections found in {md_path}")
    return {
        "title": title or md_path.parent.name.replace("-", " ").title(),
        "structure": structure or "myth-bust",
        "hook_style": hook_style or structure or "myth-bust",
        "sections": sections,
    }


def check_rounding_issues(sections: list[dict[str, Any]]) -> list[str]:
    """Flag spoken numbers with > 1 decimal place (e.g. 50.55) or > 3 significant digits (e.g. 303,154)."""
    issues: list[str] = []
    for sec in sections:
        sid = sec.get("id", "s??")
        txt = sec.get("script", "")
        # Check decimals with 2+ digits after dot (ignore years like 1985 or prices like $1.50 / $4.99)
        for m in re.finditer(r"(?<![A-Za-z])\$?(\d[\d,]*\.\d{2,})", txt):
            val = m.group(1)
            # Allow classic retail prices like 1.50, 4.99
            if val in ("1.50", "4.99"):
                continue
            issues.append(f"{sid}: unrounded decimal '{m.group(0)}' (round to 1 decimal or plain words)")
        # Check raw 4+ digit numbers with > 3 significant digits (ignore 4-digit years 1900-2099)
        for m in re.finditer(r"\b(\d{1,3}(?:,\d{3})+)\b", txt):
            digits = m.group(1).replace(",", "").rstrip("0")
            if len(digits) > 3:
                issues.append(f"{sid}: exact number '{m.group(1)}' (>3 significant digits; round for speaking)")
    return issues


def write_record_me(pdir: Path, title: str, sections: list[dict[str, Any]]) -> Path:
    lines = [
        f"# Recording Guide — {title} (`{pdir.name}`)",
        "",
        "Record each section in your real voice as M4A or MP3 (under 20 MB) and send it **as a File** in Telegram (or drop into `audio/`).",
        "",
    ]
    for sec in sections:
        lines.append(f"## {sec['id']}.m4a — {sec['name']}")
        lines.append("")
        lines.append(sec["script"].strip())
        lines.append("")
    out = pdir / "RECORD_ME.md"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return out


def parse_fact_check_md(pdir: Path) -> list[dict[str, Any]]:
    """Parse `projects/<slug>/FACT_CHECK.md` markdown table into structured fact-check rows."""
    fp = pdir / "FACT_CHECK.md"
    if not fp.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in fp.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s.startswith("|") or s.startswith("|---") or "| Spoken |" in s:
            continue
        parts = [c.strip() for c in s.strip("|").split("|")]
        if len(parts) < 2:
            continue
        spoken = parts[0]
        fact_col = parts[1]
        note = parts[2] if len(parts) > 2 else ""
        fids = re.findall(r"F\d+", fact_col, flags=re.IGNORECASE)
        if fids:
            rows.append({
                "spoken": spoken,
                "fact_ids": [fid.upper() for fid in fids],
                "note": note,
            })
    return rows


def apply_claude_fact_approvals(pdir: Path) -> list[str]:
    """Parse `Approved:` line in `FACT_CHECK.md` (supports ranges like F045-F054) and mark verified_by='claude'.
    Never auto-verifies weak_source or unconfirmed facts."""
    import time
    fc_path = pdir / "FACT_CHECK.md"
    fp = pdir / "facts.json"
    if not fc_path.is_file() or not fp.is_file():
        return []
    text = fc_path.read_text(encoding="utf-8")
    approved_ids: set[str] = set()
    for line in text.splitlines():
        m = re.match(r"^\s*(?:\*\*)?Approved\s*:(?:\*\*)?\s*(.+)$", line, flags=re.IGNORECASE)
        if not m:
            continue
        rhs = m.group(1)
        # Expand ranges like F045-F054 or F045–F054
        for rm in re.finditer(r"\bF(\d{2,4})\s*[-–—]\s*F?(\d{2,4})\b", rhs, flags=re.IGNORECASE):
            a, b = int(rm.group(1)), int(rm.group(2))
            for n in range(min(a, b), max(a, b) + 1):
                approved_ids.add(f"F{n:03d}")
        for fm in re.finditer(r"\bF(\d{2,4})\b", rhs, flags=re.IGNORECASE):
            approved_ids.add(f"F{int(fm.group(1)):03d}")
    if not approved_ids:
        return []
    raw = json.loads(fp.read_text(encoding="utf-8"))
    facts = raw if isinstance(raw, list) else raw.get("facts", [])
    ts = time.strftime("%Y-%m-%d")
    applied: list[str] = []
    for f in facts:
        if not isinstance(f, dict):
            continue
        fid = str(f.get("id", "")).strip().upper()
        if fid not in approved_ids:
            continue
        if f.get("weak_source") is True or str(f.get("status", "")).lower() == "unconfirmed":
            continue
        f["verified"] = True
        f["verified_by"] = "claude"
        f["verified_at"] = ts
        applied.append(fid)
    fp.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
    return applied


def import_claude_script(
    slug: str,
    *,
    root: Path | None = None,
    run_chain: bool = True,
    dry_run: bool = False,
    allow_unverified: bool = True,
) -> dict[str, Any]:
    """Import newest `script_claude_vN.md` into `script.json` (no Gemini rewrite), write RECORD_ME.md, and optionally run scenes/imageprompts/package."""
    pdir = (root or C.PROJECTS) / slug
    if not pdir.is_dir():
        raise FileNotFoundError(f"Project folder not found: {pdir}")
    md_path = find_latest_claude_script(pdir)
    if md_path is None:
        raise FileNotFoundError(f"No `script_claude_v*.md` found in {pdir}")

    parsed = parse_claude_script(md_path)
    sections = parsed["sections"]
    report = PL.check_script_sections(sections)
    rounding = check_rounding_issues(sections)
    hook_words = PL.word_count(sections[0]["script"]) if sections else 0

    topic = parsed["title"]
    meta_path = pdir / "research_meta.json"
    if meta_path.is_file():
        try:
            topic = json.loads(meta_path.read_text(encoding="utf-8")).get("topic") or topic
        except Exception:
            pass

    script_doc = {
        "slug": slug,
        "topic": topic,
        "title": parsed["title"],
        "source": "claude",
        "source_file": md_path.name,
        "hook_style": parsed["hook_style"],
        "structure": parsed["structure"],
        "hook_words": hook_words,
        "rounding_issues": rounding,
        "readability": report,
        "sections": sections,
    }
    (pdir / "script.json").write_text(json.dumps(script_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    GSTEPS._write_script_md(pdir, script_doc["title"], sections, report)
    rec_path = write_record_me(pdir, script_doc["title"], sections)
    claude_verified = apply_claude_fact_approvals(pdir)

    chain_res: dict[str, Any] = {}
    if run_chain:
        sc_doc = GSTEPS.run_scenes(slug, dry_run=dry_run, root=root)
        ip_path = GSTEPS.run_imageprompts(slug, dry_run=dry_run, root=root)
        pkg_doc = GSTEPS.run_package(slug, dry_run=dry_run, root=root, allow_unverified=allow_unverified)
        chain_res = {
            "scenes_count": len(sc_doc.get("scenes", [])),
            "image_prompts": str(ip_path),
            "titles_count": len(pkg_doc.get("titles", [])),
        }

    return {
        "slug": slug,
        "source_file": md_path.name,
        "title": script_doc["title"],
        "sections_count": len(sections),
        "total_words": report["total_words"],
        "flesch": report["overall_flesch"],
        "flagged_count": report["flagged_count"],
        "rounding_issues": rounding,
        "claude_verified_facts": claude_verified,
        "record_me": str(rec_path),
        **chain_res,
    }
