"""Phase Logo — Automatic official company logo fetcher (Wikidata -> Wikimedia Commons).

Source order (official files only, never random image sites):
1. Wikidata `wbsearchentities` -> pick business entity (or return top 3 if ambiguous).
2. Read `P154` (logo image) or fallback `P8972` (small logo).
3. Download from Wikimedia Commons with proper User-Agent (`BehindTheBillions/1.0 (contact: Jaqcus)`).
4. Convert SVG -> 1024 px transparent PNG (via `cairosvg` or Wikimedia Commons `thumburl` fallback),
   keeping original file alongside `assets/logo.png` and `assets/logo_source.json` (`approved: false`).
"""
from __future__ import annotations

import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from .. import config as C

USER_AGENT = "BehindTheBillions/1.0 (contact: Jaqcus)"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

BUSINESS_HINTS = (
    "company", "corporation", "enterprise", "retailer", "business", "brand",
    "airline", "manufacturer", "conglomerate", "supermarket", "warehouse club",
    "chain", "software", "bank", "financial", "streaming", "restaurant",
    "automaker", "pharmaceutical", "telecommunications", "technology", "inc",
)


def _default_get_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _default_get_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _score_candidate(item: dict[str, Any], company: str, topic: str = "") -> int:
    label = str(item.get("label") or "").lower()
    desc = str(item.get("description") or "").lower()
    comp = company.strip().lower()
    score = 0
    if label == comp:
        score += 40
    elif comp in label:
        score += 20
    if any(k in desc for k in BUSINESS_HINTS):
        score += 35
    if topic:
        topic_words = {w for w in re.findall(r"[a-z]{4,}", topic.lower()) if w not in {"make", "makes", "money", "this", "that", "from", "with"}}
        hits = sum(1 for w in topic_words if w in desc or w in label)
        score += hits * 15
    # Penalize non-company entities
    if any(bad in desc for bad in ("disambiguation", "given name", "surname", "river", "letter", "album", "song", "film", "municipality", "village")):
        score -= 50
    return score


def search_wikidata_company(
    company: str,
    topic: str = "",
    get_json: Callable[[str], dict[str, Any]] = _default_get_json,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Return (best_entity, top_candidates). best_entity is None if ambiguous or not found."""
    qs = urllib.parse.urlencode({
        "action": "wbsearchentities",
        "search": company,
        "language": "en",
        "format": "json",
        "limit": 8,
    })
    data = get_json(f"{WIKIDATA_API}?{qs}")
    raw = data.get("search") or []
    if not raw:
        return None, []

    scored = []
    for item in raw:
        sc = _score_candidate(item, company, topic=topic)
        scored.append((sc, {
            "id": item.get("id", ""),
            "label": item.get("label", ""),
            "description": item.get("description", ""),
            "score": sc,
        }))
    scored.sort(key=lambda x: x[0], reverse=True)
    top = [x[1] for x in scored[:3]]

    # Filter to plausible business candidates
    biz = [c for c in top if c["score"] >= 35]
    if not biz:
        return None, top
    if len(biz) >= 2 and abs(biz[0]["score"] - biz[1]["score"]) <= 10:
        return None, top  # Ambiguous -> ask Jaqcus in Telegram
    return biz[0], top


def get_entity_logo_filename(
    qid: str,
    get_json: Callable[[str], dict[str, Any]] = _default_get_json,
) -> tuple[str | None, str]:
    """Read P154 (logo image) or fallback P8972 (small logo) from Wikidata entity."""
    qs = urllib.parse.urlencode({
        "action": "wbgetentities",
        "ids": qid,
        "props": "claims",
        "format": "json",
    })
    data = get_json(f"{WIKIDATA_API}?{qs}")
    ent = (data.get("entities") or {}).get(qid) or {}
    claims = ent.get("claims") or {}
    for prop in ("P154", "P8972"):
        vals = claims.get(prop) or []
        # Prefer SVG if multiple logo claims exist
        names = []
        for c in vals:
            dv = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
            if isinstance(dv, str) and dv.strip():
                names.append(dv.strip())
        if names:
            svgs = [n for n in names if n.lower().endswith(".svg")]
            return (svgs[0] if svgs else names[0]), prop
    return None, ""


def get_commons_file_info(
    filename: str,
    get_json: Callable[[str], dict[str, Any]] = _default_get_json,
) -> dict[str, str]:
    """Fetch direct URL, 1024px PNG thumburl, and licence/trademark metadata from Wikimedia Commons."""
    title = filename if filename.startswith("File:") else f"File:{filename}"
    qs = urllib.parse.urlencode({
        "action": "query",
        "titles": title,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 1024,
        "format": "json",
    })
    data = get_json(f"{COMMONS_API}?{qs}")
    pages = (data.get("query") or {}).get("pages") or {}
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if infos:
            info = infos[0]
            meta = info.get("extmetadata") or {}
            lic = (meta.get("LicenseShortName") or {}).get("value") or (meta.get("UsageTerms") or {}).get("value") or "Wikimedia Commons (trademarked logo — nominative editorial use)"
            lic_clean = re.sub(r"<[^>]+>", "", str(lic)).strip()
            return {
                "url": str(info.get("url") or ""),
                "thumburl": str(info.get("thumburl") or ""),
                "descriptionurl": str(info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(title)}"),
                "licence": lic_clean,
            }
    return {"url": "", "thumburl": "", "descriptionurl": "", "licence": ""}


def _svg_bytes_to_png(svg_bytes: bytes, thumb_bytes: bytes | None = None, long_side: int = 1024) -> Image.Image:
    """Convert SVG bytes to transparent PNG (long side <= 1024 px); falls back to Commons rendered PNG."""
    try:
        import cairosvg
        png_bytes = cairosvg.svg2png(bytestring=svg_bytes, output_width=long_side)
        return Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    except Exception:
        if thumb_bytes:
            return Image.open(io.BytesIO(thumb_bytes)).convert("RGBA")
        raise RuntimeError("SVG conversion requires cairosvg (with libcairo) or Wikimedia Commons PNG thumburl.")


def _fit_long_side(im: Image.Image, long_side: int = 1024) -> Image.Image:
    rgba = im.convert("RGBA")
    m = max(rgba.width, rgba.height)
    if m > 0 and m != long_side:
        sc = long_side / m
        rgba = rgba.resize((max(1, int(round(rgba.width * sc))), max(1, int(round(rgba.height * sc)))), Image.LANCZOS)
    return rgba


def approve_logo(slug: str, approved: bool = True, root: Path | None = None) -> dict[str, Any]:
    p = (root or C.PROJECTS) / slug / "assets" / "logo_source.json"
    if not p.is_file():
        raise FileNotFoundError(f"logo_source.json not found at {p}")
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["approved"] = bool(approved)
    p.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return doc


def fetch_company_logo(
    slug: str,
    company: str,
    *,
    topic: str = "",
    qid: str | None = None,
    approve: bool = False,
    dry_run: bool = False,
    root: Path | None = None,
    get_json: Callable[[str], dict[str, Any]] = _default_get_json,
    get_bytes: Callable[[str], bytes] = _default_get_bytes,
) -> dict[str, Any]:
    """Fetch official company logo from Wikidata -> Wikimedia Commons and save to `projects/<slug>/assets/`."""
    pdir = (root or C.PROJECTS) / slug
    assets_dir = pdir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    if dry_run:
        return {
            "status": "dry_run",
            "slug": slug,
            "company": company,
            "message": f"[dry-run] Would search Wikidata for '{company}' and download P154/P8972 logo to {assets_dir / 'logo.png'}.",
        }

    if not topic and (pdir / "research_meta.json").is_file():
        try:
            topic = json.loads((pdir / "research_meta.json").read_text(encoding="utf-8")).get("topic", "")
        except Exception:
            pass

    if qid:
        entity = {"id": qid, "label": company, "description": ""}
        candidates = [entity]
    else:
        entity, candidates = search_wikidata_company(company, topic=topic, get_json=get_json)
        if entity is None:
            if candidates:
                return {
                    "status": "ambiguous",
                    "slug": slug,
                    "company": company,
                    "candidates": candidates,
                    "message": f"Multiple Wikidata matches for '{company}'. Pick one in Telegram or specify a clearer name.",
                }
            return {
                "status": "not_found",
                "slug": slug,
                "company": company,
                "message": f"No Wikidata entity found for '{company}'. Send a PNG/SVG logo via `/logo {slug}`.",
            }

    fname, prop_used = get_entity_logo_filename(entity["id"], get_json=get_json)
    if not fname:
        return {
            "status": "not_found",
            "slug": slug,
            "company": company,
            "wikidata_id": entity["id"],
            "message": f"Wikidata entity {entity['id']} ({entity['label']}) has no P154/P8972 logo. Send a PNG/SVG via `/logo {slug}`.",
        }

    info = get_commons_file_info(fname, get_json=get_json)
    if not info.get("url"):
        return {
            "status": "not_found",
            "slug": slug,
            "company": company,
            "wikidata_id": entity["id"],
            "message": f"Could not resolve Commons URL for '{fname}'. Send a PNG/SVG via `/logo {slug}`.",
        }

    raw_bytes = get_bytes(info["url"])
    ext = Path(fname).suffix.lower() or ".png"
    orig_path = assets_dir / f"logo_orig{ext}"
    orig_path.write_bytes(raw_bytes)

    if ext == ".svg":
        thumb_bytes = get_bytes(info["thumburl"]) if info.get("thumburl") else None
        png_im = _svg_bytes_to_png(raw_bytes, thumb_bytes=thumb_bytes, long_side=1024)
    else:
        png_im = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")

    png_im = _fit_long_side(png_im, long_side=1024)
    logo_png = assets_dir / "logo.png"
    png_im.save(logo_png, format="PNG")

    source_doc = {
        "company": company,
        "entity_label": entity.get("label") or company,
        "wikidata_id": entity["id"],
        "wikidata_property": prop_used,
        "commons_file": fname,
        "commons_url": info["descriptionurl"],
        "file_url": info["url"],
        "licence": info["licence"],
        "original_file": orig_path.name,
        "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "approved": bool(approve),
    }
    src_json = assets_dir / "logo_source.json"
    src_json.write_text(json.dumps(source_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "status": "ok",
        "slug": slug,
        "company": company,
        "logo_png": str(logo_png),
        "logo_source": str(src_json),
        "meta": source_doc,
        "message": f"Downloaded official logo for {company} ({entity['id']}, {prop_used}) -> {logo_png}",
    }
