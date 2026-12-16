"""Phase EP1 Fix Step 2 — Plain on-screen text, rounding, and unit enforcement.

Used both during `scenes` validation (auto-fix + warn) and at render time.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import Any

import yaml

from . import config as C

DEFAULT_ONSCREEN_MAP = {
    "gaap operating income": "Profit from running the business",
    "operating income": "Profit from running the business",
    "operating profit": "Profit from running the business",
    "gross margin": "Kept from each sale",
    "skus": "items",
    "sku": "items",
    "accounts payable": "money owed to suppliers",
    "ex-fees": "without card fees",
    "ex fees": "without card fees",
    "gold star": "basic card",
    "inventory days": "days on the shelf",
    "retention rate": "still there after 1 year",
    "retention": "still there after 1 year",
}


@lru_cache(maxsize=1)
def onscreen_jargon_map() -> dict[str, str]:
    p = C.CONFIG_DIR / "jargon.yaml"
    out = dict(DEFAULT_ONSCREEN_MAP)
    if p.is_file():
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        for k, v in (data.get("onscreen") or {}).items():
            out[str(k).strip().lower()] = str(v).strip()
    return out


def round_for_onscreen(val: float, *, keep_cents: bool = False) -> float:
    """Round a number to max 3 significant digits and <= 1 decimal (except currency cents like $1.50)."""
    if val == 0 or not math.isfinite(val):
        return 0.0
    if keep_cents and abs(val) < 10.0 and abs(val - round(val)) > 1e-6:
        return round(val, 2)
    av = abs(val)
    if av >= 1000.0:
        # Round large numbers cleanly to 2 sig figs (e.g. 2143 -> 2100, 670000 -> 670000)
        exp = int(math.floor(math.log10(av)))
        factor = 10 ** max(0, exp - 1)
        return round(val / factor) * factor
    if av >= 20.0:
        # Whole number for >= 20 (303.2 -> 303, 84.1 -> 84, 92.3 -> 92, 25.9 -> 26, 116.9 -> 117)
        return float(round(val))
    if av >= 10.0:
        r = round(val, 1)
        return float(round(r)) if abs(r - round(r)) < 0.05 else r
    # < 10: at most 1 decimal
    r = round(val, 1)
    return float(round(r)) if abs(r - round(r)) < 1e-6 else r


def sanitize_unit_affixes(prefix: str = "", suffix: str = "") -> tuple[str, str]:
    """Ensure unit combos never produce invalid pairs like `$` + `¢`."""
    p = str(prefix or "").strip()
    s = str(suffix or "").strip()
    if "¢" in s and p == "$":
        p = ""
    if p == "$" and s.startswith("$"):
        s = s.lstrip("$").strip()
    return p, s


def format_onscreen_number(val: Any, prefix: str = "", suffix: str = "", *, exact_display: str | None = None) -> str:
    """Format an on-screen number cleanly:
    - `$1.50` keeps two decimals (never `$1.5`)
    - `3¢` never gets a `$` prefix
    - Large numbers round to <= 3 sig figs and <= 1 decimal
    - Non-numeric display strings (e.g. 'Under 4,000', 'Since 1985') pass through cleanly.
    """
    if exact_display:
        return str(exact_display).strip()
    if isinstance(val, str):
        try:
            num = float(val.replace(",", "").strip())
        except ValueError:
            return val.strip()
    else:
        num = float(val)

    p, s = sanitize_unit_affixes(prefix, suffix)
    keep_cents = (p == "$" and s == "" and abs(num) < 10.0 and abs(num - round(num)) > 1e-6)
    r = round_for_onscreen(num, keep_cents=keep_cents)

    if keep_cents:
        body = f"{r:,.2f}"
    elif abs(r - round(r)) < 1e-6:
        body = f"{int(round(r)):,}"
    else:
        body = f"{r:,.1f}"
    return f"{p}{body}{s}"


def clean_onscreen_text(text: str, *, max_words: int = 6) -> tuple[str, list[str]]:
    """Replace jargon + `FY20XX` -> `20XX` and check word count."""
    if not text:
        return "", []
    out = str(text).strip()
    # Replace FY2026 -> 2026
    out = re.sub(r"\bFY\s*(20\d{2})\b", r"\1", out, flags=re.IGNORECASE)
    # Apply jargon map (longest keys first)
    jmap = onscreen_jargon_map()
    for term in sorted(jmap.keys(), key=len, reverse=True):
        pat = re.compile(r"\b" + re.escape(term) + r"\b", flags=re.IGNORECASE)
        if pat.search(out):
            out = pat.sub(jmap[term], out)
    out = re.sub(r"\s+", " ", out).strip()
    warns: list[str] = []
    if len(out.split()) > max_words:
        warns.append(f"On-screen text exceeds {max_words} words: '{out}'")
    return out, warns


def sanitize_scene_onscreen(sc: dict[str, Any]) -> list[str]:
    """Clean a single scene's on-screen labels/titles/numbers in place; return warnings."""
    warns: list[str] = []
    stype = sc.get("type")
    if stype == "bignumber" and isinstance(sc.get("bignumber"), dict):
        bn = sc["bignumber"]
        p, s = sanitize_unit_affixes(bn.get("prefix", ""), bn.get("suffix", ""))
        bn["prefix"], bn["suffix"] = p, s
        if bn.get("label"):
            cleaned, w = clean_onscreen_text(bn["label"], max_words=6)
            bn["label"] = cleaned
            warns.extend(w)
    if stype == "bignumber" and isinstance(sc.get("number"), dict):
        bn = sc["number"]
        p, s = sanitize_unit_affixes(bn.get("prefix", ""), bn.get("suffix", ""))
        bn["prefix"], bn["suffix"] = p, s
        # Rule (PHASE_EP2_FINAL Step 2.2): red is ONLY for money lost (negative money value or loss label)
        if str(bn.get("color", "")).strip().lower() == "red":
            val = float(bn.get("value", 0) or 0)
            disp = str(bn.get("display") or "").strip()
            lbl = str(bn.get("label") or "").lower()
            is_loss = (
                val < 0
                or disp.startswith(("-", "−"))
                or p.startswith(("-", "−"))
                or any(k in lbl for k in ("loss", "losses", "lost", "deficit"))
            )
            if not is_loss:
                bn["color"] = "gold"
    elif stype == "chart" and isinstance(sc.get("chart"), dict):
        ch = sc["chart"]
        if ch.get("title"):
            cleaned, w = clean_onscreen_text(ch["title"], max_words=6)
            ch["title"] = cleaned
            warns.extend(w)
        if isinstance(ch.get("labels"), list):
            new_lbls = []
            for lbl in ch["labels"]:
                cl, w = clean_onscreen_text(str(lbl), max_words=5)
                new_lbls.append(cl)
                warns.extend(w)
            ch["labels"] = new_lbls
    elif stype == "compare" and isinstance(sc.get("compare"), dict):
        cp = sc["compare"]
        if cp.get("title"):
            cleaned, w = clean_onscreen_text(cp["title"], max_words=6)
            cp["title"] = cleaned
            warns.extend(w)
        for side in ("left", "right"):
            if isinstance(cp.get(side), dict) and cp[side].get("label"):
                cl, w = clean_onscreen_text(cp[side]["label"], max_words=5)
                cp[side]["label"] = cl
                warns.extend(w)
    elif stype == "title" and sc.get("text"):
        cleaned, w = clean_onscreen_text(sc["text"], max_words=6)
        sc["text"] = cleaned
        warns.extend(w)
    return warns


def sanitize_scenes_onscreen(scenes: list[dict[str, Any]]) -> list[str]:
    warns: list[str] = []
    for sc in scenes:
        warns.extend(sanitize_scene_onscreen(sc))
    return warns
