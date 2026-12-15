"""Phase 05 — Pillow Thumbnail Compositor (`btb/thumbs/compose.py`).

- 1280x720 PNG variants (`out/thumbs/thumb_A.png`, `thumb_B.png`, `thumb_C.png`).
- Background image (`images/thumb_bg_A.png` / `thumb_bg*.png`) or branded flat-2D navy burst.
- Mascot pose cutout (`assets/mascot/pose_*.png`), optional prop cutout, bold highlight arrow,
  2-4 words in Montserrat ExtraBold with thick black outline (auto-fitted, zero clipping).
- Exports 320x180 phone-size contact sheet (`out/thumbs/thumbs_small.png`).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .. import config as C
from .. import scenes as S
from ..render.compose import place
from ..render.layers import mascot_image, prop_image
from ..render.text import fit_font, font, render_lines, render_text, text_size, wrap

THUMB_W = 1280
THUMB_H = 720
SMALL_W = 320
SMALL_H = 180


def _burst_background(W: int, H: int, accent: str = "gold") -> Image.Image:
    """Flat 2D cartoon starburst navy background (no photorealism, no gradients)."""
    navy = C.rgb("navy")
    navy_lt = C.rgb("navy_light")
    acc = C.rgb(accent if accent in C.brand()["colors"] else "gold")

    im = Image.new("RGB", (W, H), navy)
    d = ImageDraw.Draw(im)
    cx, cy = int(W * 0.72), int(H * 0.55)
    radius = int(math.hypot(W, H))
    num_rays = 14
    for i in range(0, num_rays, 2):
        a1 = (2 * math.pi * i) / num_rays
        a2 = (2 * math.pi * (i + 1)) / num_rays
        pts = [
            (cx, cy),
            (cx + int(radius * math.cos(a1)), cy + int(radius * math.sin(a1))),
            (cx + int(radius * math.cos(a2)), cy + int(radius * math.sin(a2))),
        ]
        d.polygon(pts, fill=navy_lt)
    # Bold flat accent stripe along bottom edge
    d.rectangle([0, H - 18, W, H], fill=acc)
    return im


def _load_thumb_bg(proj: S.Project, variant_id: str, accent: str) -> Image.Image:
    cands = [
        proj.dir / "images" / f"thumb_bg_{variant_id}.png",
        proj.dir / "images" / f"thumb_bg_{variant_id.lower()}.png",
        proj.dir / "images" / "thumb_bg.png",
    ]
    for c in cands:
        if c.is_file():
            im = Image.open(c).convert("RGB")
            return im.resize((THUMB_W, THUMB_H), Image.LANCZOS)
    return _burst_background(THUMB_W, THUMB_H, accent=accent)


def _draw_accent_arrow(frame: Image.Image, accent: str) -> None:
    d = ImageDraw.Draw(frame)
    col = C.rgb(accent if accent in C.brand()["colors"] else "gold")
    pts = [
        (560, 495), (685, 495), (685, 460), (760, 520),
        (685, 580), (685, 545), (560, 545),
    ]
    d.polygon(pts, fill=col, outline=(0, 0, 0), width=6)


def _fit_thumb_text(words_text: str, max_w: int, max_h: int) -> tuple[list[str], Any, int]:
    """Fit 2-4 words cleanly inside (max_w, max_h) with zero clipping."""
    clean = " ".join(words_text.strip().split()[:4]).upper() or "HOW IT WORKS"
    stroke = 10
    for sz in range(138, 44, -6):
        f = font("title", sz)
        lines = wrap(clean, f, max_w)
        if len(lines) > 2:
            continue
        widths = [text_size(ln, f, stroke)[0] for ln in lines]
        line_h = text_size("Ag", f, stroke)[1]
        total_h = line_h * len(lines) + max(0, len(lines) - 1) * int(sz * 0.14)
        if max(widths, default=0) <= max_w and total_h <= max_h:
            return lines, f, stroke
    f = font("title", 44)
    return wrap(clean, f, max_w)[:2], f, 6


def compose_thumbnail(proj: S.Project, concept: dict[str, Any], out_path: Path) -> dict[str, Any]:
    """Compose a single 1280x720 thumbnail PNG and return metadata including text bounding box."""
    vid = str(concept.get("id") or "A")
    accent = str(concept.get("accent_color") or "gold")
    if accent not in C.brand()["colors"]:
        accent = "gold"
    text = str(concept.get("text") or "HOW IT WORKS")
    pose = str(concept.get("mascot_pose") or "mascot/pose_shocked.png")

    frame = _load_thumb_bg(proj, vid, accent)

    # Mascot on the right side
    m_img, _ = mascot_image(proj, pose)
    mh = int(THUMB_H * 0.90)
    mw = int(m_img.width * mh / m_img.height)
    if mw > int(THUMB_W * 0.48):
        mw = int(THUMB_W * 0.48)
        mh = int(m_img.height * mw / m_img.width)
    m_res = m_img.resize((mw, mh), Image.LANCZOS)
    place(frame, m_res, THUMB_W * 0.78, THUMB_H * 1.02, anchor="bottom")

    # Optional prop cutout
    prop_rel = concept.get("prop")
    if prop_rel:
        p_img, _ = prop_image(proj, str(prop_rel))
        if p_img is not None:
            ph = int(THUMB_H * 0.34)
            pw = int(p_img.width * ph / p_img.height)
            place(frame, p_img.resize((pw, ph), Image.LANCZOS), THUMB_W * 0.50, THUMB_H * 0.72)

    # Bold arrow pointing toward mascot
    _draw_accent_arrow(frame, accent)

    # Left-side bold text (2-4 words) strictly inside safe canvas box
    margin_x = 56
    margin_y = 64
    max_w = int(THUMB_W * 0.54)
    max_h = int(THUMB_H * 0.54)
    lines, f, stroke = _fit_thumb_text(text, max_w, max_h)

    txt_img = render_lines(lines, f, C.rgb("white"), stroke=stroke, stroke_fill=(0, 0, 0),
                           shadow=10, align="left")
    # Highlight badge behind first line if accent is gold/green
    tx = margin_x
    ty = margin_y + max(0, (max_h - txt_img.height) // 2)
    tx2 = tx + txt_img.width
    ty2 = ty + txt_img.height
    frame.paste(txt_img, (tx, ty), txt_img)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    frame.save(out_path, format="PNG")
    return {
        "id": vid,
        "path": str(out_path),
        "size": [THUMB_W, THUMB_H],
        "text": " ".join(lines),
        "text_box": [tx, ty, tx2, ty2],
    }


def build_contact_sheet(thumb_paths: list[Path], out_path: Path) -> Path:
    """Create phone-size 320x180 contact sheet (`thumbs_small.png`) for readability review."""
    pad = 20
    label_h = 34
    n = max(1, len(thumb_paths))
    sheet_w = n * SMALL_W + (n + 1) * pad
    sheet_h = SMALL_H + label_h + pad * 2
    sheet = Image.new("RGB", (sheet_w, sheet_h), C.rgb("navy"))
    d = ImageDraw.Draw(sheet)
    lbl_font = font("label_semibold", 20)
    for i, tp in enumerate(thumb_paths):
        im = Image.open(tp).convert("RGB").resize((SMALL_W, SMALL_H), Image.LANCZOS)
        x = pad + i * (SMALL_W + pad)
        y = pad + label_h
        sheet.paste(im, (x, y))
        d.rectangle([x - 2, y - 2, x + SMALL_W + 1, y + SMALL_H + 1], outline=C.rgb("gold"), width=2)
        d.text((x, pad + 4), tp.stem, fill=C.rgb("white"), font=lbl_font)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    return out_path


def _default_concepts(proj: S.Project) -> list[dict[str, Any]]:
    words = [w for w in proj.data.get("title", "HOW IT WORKS").split() if len(w) > 2]
    brand_word = words[1].upper() if len(words) > 1 else "THE"
    return [
        {"id": "A", "mascot_pose": "mascot/pose_shocked.png", "text": f"{brand_word} SECRET", "accent_color": "gold"},
        {"id": "B", "mascot_pose": "mascot/pose_smug.png", "text": "NO PROFIT?!", "accent_color": "green"},
        {"id": "C", "mascot_pose": "mascot/pose_moneybag.png", "text": "THE REAL MATH", "accent_color": "gold"},
    ]


def generate_thumbnails(slug: str, root: Path | None = None) -> dict[str, Any]:
    """Generate 3 thumbnail variants + phone-size contact sheet for a project."""
    proj = S.load_project(slug, root=root)
    pkg_path = proj.dir / "packaging.json"
    concepts: list[dict[str, Any]] = []
    if pkg_path.is_file():
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        concepts = pkg.get("thumbnails", [])[:3]
    if len(concepts) < 3:
        defaults = _default_concepts(proj)
        concepts = (concepts + defaults)[:3]

    out_dir = proj.out / "thumbs"
    out_dir.mkdir(parents=True, exist_ok=True)

    metas = []
    paths: list[Path] = []
    for idx, c in enumerate(concepts):
        vid = str(c.get("id") or chr(ord("A") + idx))
        p = out_dir / f"thumb_{vid}.png"
        meta = compose_thumbnail(proj, {**c, "id": vid}, p)
        metas.append(meta)
        paths.append(p)

    sheet = build_contact_sheet(paths, out_dir / "thumbs_small.png")
    return {
        "slug": slug,
        "thumbnails": [str(p) for p in paths],
        "variants": metas,
        "contact_sheet": str(sheet),
    }
