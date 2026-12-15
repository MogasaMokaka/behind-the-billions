"""Verified facts bank (`data/facts_bank.json`) for the daily Telegram channel.

Rules:
- Collects ONLY `verified: true` facts from `projects/*/facts.json`.
- NEVER posts unverified facts (`verified: true` is strictly enforced).
- NEVER posts duplicates (`posted: true` + `posted_at` tracked per fact).
- When unposted verified facts fall below `MIN_UNPOSTED` (14), can draft new facts
  via Gemini marked `verified: false` for Jaqcus to approve in the control bot.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from .. import config as C
from ..gemini import client as GC
from ..gemini import prompts as PR

BANK_PATH = C.ROOT / "data" / "facts_bank.json"
MIN_UNPOSTED = 14


def _fact_uid(company: str, fact_text: str) -> str:
    raw = f"{company.strip().lower()}|{fact_text.strip().lower()}"
    return "BF_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def load_bank(bank_path: Path | None = None) -> dict[str, Any]:
    p = bank_path or BANK_PATH
    if not p.is_file():
        return {"facts": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("facts"), list):
            return data
    except Exception:
        pass
    return {"facts": []}


def save_bank(data: dict[str, Any], bank_path: Path | None = None) -> Path:
    p = bank_path or BANK_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def _normalize_project_fact(slug: str, topic: str, raw: dict[str, Any]) -> dict[str, Any]:
    company = topic.replace("How ", "").replace(" makes money", "").strip() or slug.replace("-", " ").title()
    val = f"{raw.get('value', '')} {raw.get('unit', '')}".strip()
    yr_val = raw.get("year") or raw.get("period") or ""
    yr = f" ({yr_val})" if yr_val else ""
    claim = str(raw.get("claim") or raw.get("fact") or "").strip()
    fact_line = f"{claim}: {val}{yr}." if val and val not in claim else claim
    headline = f"{val} — {company}" if val else company
    explanation = str(raw.get("explanation") or f"From {company}'s public filings — a key piece of how the business makes money.").strip()
    uid = _fact_uid(company, fact_line)
    return {
        "id": uid,
        "slug": slug,
        "company": company,
        "headline": headline[:48],
        "fact": fact_line,
        "explanation": explanation,
        "source": str(raw.get("source") or raw.get("source_title") or "Primary public filing").strip(),
        "source_url": str(raw.get("source_url") or raw.get("url") or "").strip(),
        "verified": bool(raw.get("verified", False)),
        "posted": False,
        "posted_at": "",
    }


def build_bank_from_projects(projects_root: Path | None = None, bank_path: Path | None = None) -> dict[str, Any]:
    """Scan all `projects/*/facts.json` and import every `verified: true` fact without duplicates."""
    base = projects_root or C.PROJECTS
    bank = load_bank(bank_path)
    by_id = {f["id"]: f for f in bank["facts"]}
    added = 0

    if base.is_dir():
        for pdir in sorted(base.iterdir()):
            fpath = pdir / "facts.json"
            if not fpath.is_file():
                continue
            try:
                doc = json.loads(fpath.read_text(encoding="utf-8"))
            except Exception:
                continue
            topic = str(doc.get("topic") or pdir.name)
            items = doc.get("facts", []) if isinstance(doc, dict) else (doc if isinstance(doc, list) else [])
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                if not raw.get("verified", False):
                    continue  # Strictly verified facts only!
                entry = _normalize_project_fact(pdir.name, topic, raw)
                if entry["id"] not in by_id:
                    bank["facts"].append(entry)
                    by_id[entry["id"]] = entry
                    added += 1

    save_bank(bank, bank_path)
    return {"total": len(bank["facts"]), "added": added, "unposted_verified": len(unposted_verified(bank))}


def unposted_verified(bank: dict[str, Any]) -> list[dict[str, Any]]:
    return [f for f in bank.get("facts", []) if f.get("verified") is True and not f.get("posted") and not f.get("rejected")]


def next_fact_to_post(bank_path: Path | None = None) -> dict[str, Any] | None:
    bank = load_bank(bank_path)
    cands = unposted_verified(bank)
    return cands[0] if cands else None


def mark_posted(fact_id: str, bank_path: Path | None = None) -> dict[str, Any]:
    bank = load_bank(bank_path)
    for f in bank["facts"]:
        if f["id"] == fact_id:
            if not f.get("verified"):
                raise ValueError(f"Refusing to mark unverified fact '{fact_id}' as posted")
            f["posted"] = True
            f["posted_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            save_bank(bank, bank_path)
            return f
    raise KeyError(f"Fact '{fact_id}' not found in bank")


def approve_fact(fact_id: str, approved: bool = True, bank_path: Path | None = None) -> dict[str, Any]:
    bank = load_bank(bank_path)
    for f in bank["facts"]:
        if f["id"] == fact_id:
            f["verified"] = bool(approved)
            f["rejected"] = not bool(approved)
            save_bank(bank, bank_path)
            return f
    raise KeyError(f"Fact '{fact_id}' not found in bank")


def draft_new_facts(count: int = 5, dry_run: bool = False, bank_path: Path | None = None,
                    client: GC.GeminiClient | GC.DryRunClient | None = None) -> list[dict[str, Any]]:
    """Draft new facts via Gemini, strictly marked `verified: false` for human approval."""
    bank = load_bank(bank_path)
    existing_lines = "\n".join(f"- {f.get('company')}: {f.get('fact')}" for f in bank["facts"][-30:]) or "(none yet)"
    cli = client or GC.get_client(dry_run=dry_run)
    prompt = PR.render_template("daily_facts", {"count": count, "existing_facts": existing_lines})
    data, _ = cli.generate_json(prompt, step="daily_facts")

    by_id = {f["id"] for f in bank["facts"]}
    drafted: list[dict[str, Any]] = []
    for raw in data.get("facts", []):
        company = str(raw.get("company") or "Company").strip()
        fact_txt = str(raw.get("fact") or "").strip()
        if not fact_txt:
            continue
        uid = _fact_uid(company, fact_txt)
        if uid in by_id:
            continue
        entry = {
            "id": uid,
            "slug": "draft",
            "company": company,
            "headline": str(raw.get("headline") or company).strip()[:48],
            "fact": fact_txt,
            "explanation": str(raw.get("explanation") or "").strip(),
            "source": str(raw.get("source") or "Primary public filing").strip(),
            "source_url": str(raw.get("source_url") or "").strip(),
            "verified": False,  # ALWAYS unverified until Jaqcus approves
            "posted": False,
            "posted_at": "",
        }
        bank["facts"].append(entry)
        by_id.add(uid)
        drafted.append(entry)

    save_bank(bank, bank_path)
    return drafted
