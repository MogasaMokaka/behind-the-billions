"""Phase Polish Step 5 — Gemini Deep Research importer (`python -m btb research-import`).

Accepts `.md`, `.txt`, and `.docx` exports from Gemini Pro Deep Research / Google Docs:
- Saves the original file to `projects/<slug>/research_deep.<ext>`.
- Writes cleaned `projects/<slug>/research.md` (removes `[span_N]` markers, unescapes
  markdown backslashes, fixes glued numbers/units like `$303,154million(`).
- Parses the JSON facts array (supports both fenced ```json and Google Docs backtick-per-line
  exports) into `projects/<slug>/facts.json` with `verified: false` and `weak_source` flags.
- Writes `projects/<slug>/research_meta.json` with `research_source: "deep_research"` and
  the report's Executive Summary so `btb research` / `btb make` never overwrite it unless `--force`.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import config as C

WEAK_DOMAINS = (
    "medium.com",
    "scribd.com",
    "wikipedia.org",
    "reddit.com",
    "cheapism.com",
    "blogspot.com",
    "wordpress.com",
    "substack.com",
    "quora.com",
    "fandom.com",
    "youtube.com",
    "youtu.be",
)


def is_weak_source(url: str, source_title: str = "", status: str = "") -> bool:
    """Flag weak/unconfirmed sources (blogs, medium, scribd, wikipedia, reddit, cheapism, unconfirmed)."""
    if str(status or "").strip().lower() == "unconfirmed":
        return True
    u = (url or "").strip().lower()
    if not u:
        return True
    try:
        parsed = urlparse(u)
        host = (parsed.netloc or "").lower()
        path = (parsed.path or "").lower()
    except Exception:
        return True
    if not host or "." not in host:
        return True
    for dom in WEAK_DOMAINS:
        if host == dom or host.endswith("." + dom):
            return True
    if "/blog/" in path or path.endswith("/blog") or host.startswith("blog."):
        return True
    if "blog" in (source_title or "").lower():
        return True
    return False


def read_research_file(src_path: Path) -> str:
    ext = src_path.suffix.lower()
    if ext in (".md", ".txt", ".markdown"):
        return src_path.read_text(encoding="utf-8", errors="replace")
    if ext == ".docx":
        import docx
        doc = docx.Document(str(src_path))
        parts = [p.text for p in doc.paragraphs]
        for tbl in doc.tables:
            for row in tbl.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        return "\n".join(parts)
    raise ValueError(f"Unsupported Deep Research file format '{ext}' (use .md, .txt, or .docx)")


def clean_research_text(raw: str) -> str:
    """Clean Google Docs / Gemini Deep Research export artifacts."""
    txt = raw.replace("\r\n", "\n")
    # Remove [span_N](start_span) / [span_N](end_span) / [span_N] markers
    txt = re.sub(r"\[span_\d+\]\((?:start_span|end_span)\)", "", txt)
    txt = re.sub(r"\[/?span_\d+\]", "", txt)
    # Unescape common Google Docs Markdown escapes (\$ \- \. \_ \: \+ \) \= \|)
    txt = re.sub(r"\\([$\-._:+)=|])", r"\1", txt)
    # Fix glued number+unit/paren artifacts like `$303,154million(` -> `$303,154 million (`
    txt = re.sub(r"(\d)(million|billion|thousand)\(", r"\1 \2 (", txt, flags=re.IGNORECASE)
    txt = re.sub(r"(\d)(million|billion|thousand)\b", r"\1 \2", txt, flags=re.IGNORECASE)
    txt = re.sub(r"(%)([A-Za-z])", r"\1 \2", txt)
    return txt.strip() + "\n"


def _extract_executive_summary(cleaned_md: str) -> str:
    m = re.search(
        r"##\s*\*?\*?1?\.?\s*Executive Summary\*?\*?\s*\n+(.*?)(?=\n##\s|\Z)",
        cleaned_md,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m:
        para = re.sub(r"\s+", " ", m.group(1)).strip()
        return para[:1800]
    # Fallback: first non-heading paragraph
    for block in cleaned_md.split("\n\n"):
        b = block.strip()
        if b and not b.startswith("#"):
            return re.sub(r"\s+", " ", b)[:1200]
    return ""


def _try_parse_json_array(candidate: str) -> list[dict[str, Any]] | None:
    try:
        obj = json.loads(candidate)
        if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
            if any("claim" in x or "value" in x or "id" in x for x in obj):
                return obj
    except Exception:
        return None
    return None


def parse_facts_block(raw_text: str) -> list[dict[str, Any]]:
    """Extract the JSON facts array from fenced ```json blocks or backtick-wrapped lines."""
    # 1. Try fenced ```json ... ``` blocks first
    for m in re.finditer(r"```(?:json)?\s*(\[\s*\{.*?\}\s*\])\s*```", raw_text, flags=re.DOTALL | re.IGNORECASE):
        parsed = _try_parse_json_array(m.group(1))
        if parsed:
            return parsed

    # 2. Handle Google Docs Markdown export where each JSON line is wrapped in inline backticks
    lines = raw_text.splitlines()
    unwrapped: list[str] = []
    for line in lines:
        s = line.strip()
        if len(s) >= 2 and s.startswith("`") and s.endswith("`"):
            s = s[1:-1]
        # Unescape any backslash-escaped chars inside JSON lines (e.g. \_ in URLs)
        s = re.sub(r"\\([_\-.:])", r"\1", s)
        unwrapped.append(s)
    joined = "\n".join(unwrapped)

    # Locate JSON array containing `"claim"` and `"id"`
    start = joined.find('[\n  {\n    "id"')
    if start == -1:
        # More flexible search: `[` followed closely by `{` and `"id":`
        m_start = re.search(r"\[\s*\{\s*\"id\"\s*:", joined)
        start = m_start.start() if m_start else -1
    if start != -1:
        # Find matching closing bracket using bracket depth outside strings
        depth = 0
        in_str = False
        esc = False
        end_idx = -1
        for i in range(start, len(joined)):
            ch = joined[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        end_idx = i
                        break
        if end_idx != -1:
            parsed = _try_parse_json_array(joined[start:end_idx + 1])
            if parsed:
                return parsed
    return []


def map_deep_facts(raw_facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mapped: list[dict[str, Any]] = []
    for idx, f in enumerate(raw_facts, start=1):
        fid = str(f.get("id") or f"F{idx:03d}").strip()
        period = str(f.get("period") or f.get("year") or "").strip()
        src_title = str(f.get("source_title") or f.get("source") or "").strip()
        src_url = str(f.get("source_url") or f.get("url") or "").strip()
        status = str(f.get("status") or "UNVERIFIED").strip()
        weak = is_weak_source(src_url, src_title, status)
        mapped.append({
            "id": fid,
            "claim": str(f.get("claim") or "").strip(),
            "value": f.get("value"),
            "unit": str(f.get("unit") or "").strip(),
            "year": period,
            "period": period,
            "source": src_title or "Primary filing",
            "source_title": src_title or "Primary filing",
            "source_url": src_url,
            "source_type": str(f.get("source_type") or "secondary").strip(),
            "confidence": str(f.get("confidence") or "medium").strip(),
            "status": status,
            "notes": str(f.get("notes") or "").strip(),
            "weak_source": weak,
            "verified": False,
        })
    return mapped


def import_deep_research(
    slug: str,
    file_path: Path | str,
    topic: str | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Import a Gemini Pro Deep Research export into `projects/<slug>/` without any Gemini API calls."""
    src = Path(file_path)
    if not src.is_file():
        raise FileNotFoundError(f"Deep Research file not found: {src}")

    pdir = (root or C.PROJECTS) / slug
    pdir.mkdir(parents=True, exist_ok=True)

    # 1. Preserve original file
    orig_dest = pdir / f"research_deep{src.suffix.lower()}"
    if src.resolve() != orig_dest.resolve():
        shutil.copy2(src, orig_dest)

    # 2. Read & clean markdown
    raw_text = read_research_file(src)
    cleaned_md = clean_research_text(raw_text)
    (pdir / "research.md").write_text(cleaned_md, encoding="utf-8")

    # 3. Parse and map facts
    raw_facts = parse_facts_block(raw_text)
    facts = map_deep_facts(raw_facts)
    weak_count = sum(1 for f in facts if f.get("weak_source"))

    # Infer topic from first H1 heading if not provided
    inferred_topic = (topic or "").strip()
    if not inferred_topic:
        m_h1 = re.search(r"^#\s*\*?\*?([^\n*]+)", cleaned_md, flags=re.MULTILINE)
        inferred_topic = m_h1.group(1).split(":")[0].strip() if m_h1 else slug.replace("-", " ").title()

    facts_doc = {
        "slug": slug,
        "topic": inferred_topic,
        "grounded": True,
        "research_source": "deep_research",
        "facts": facts,
    }
    (pdir / "facts.json").write_text(json.dumps(facts_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    # 4. Write research_meta.json
    summary = _extract_executive_summary(cleaned_md)
    meta = {
        "slug": slug,
        "topic": inferred_topic,
        "summary": summary,
        "key_angles": [],
        "grounded": True,
        "research_source": "deep_research",
        "source_file": str(orig_dest.name),
        "facts_count": len(facts),
        "weak_source_count": weak_count,
    }
    (pdir / "research_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "slug": slug,
        "topic": inferred_topic,
        "facts_count": len(facts),
        "weak_source_count": weak_count,
        "weak_fact_ids": [f["id"] for f in facts if f.get("weak_source")],
        "research_md": str(pdir / "research.md"),
        "facts_json": str(pdir / "facts.json"),
        "meta_json": str(pdir / "research_meta.json"),
    }
