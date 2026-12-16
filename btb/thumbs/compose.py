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
        proj.dir / "thumbs_src" / f"thumb_bg_{variant_id}.png",
        proj.dir / "thumbs_src" / f"thumb_bg_{variant_id.lower()}.png",
        proj.dir / "images" / f"thumb_bg_{variant_id}.png",
        proj.dir / "images" / f"thumb_bg_{variant_id.lower()}.png",
        proj.dir / "images" / "thumb_bg.png",
    ]
    for c in cands:
        if c.is_file():
            im = Image.open(c).convert("RGB")
            return im.resize((THUMB_W, THUMB_H), Image.LANCZOS)
    return _burst_background(THUMB_W, THUMB_H, accent=accent)


def _load_thumb_object(proj: S.Project, variant_id: str, concept: dict[str, Any], allow_placeholder: bool = True) -> Image.Image | None:
    """Load big thumbnail object from `thumbs_src/thumb_obj_{id}.png` (or simple drawn placeholder in previews)."""
    from ..render.layers import cutout

    cands = [
        proj.dir / "thumbs_src" / f"thumb_obj_{variant_id}.png",
        proj.dir / "thumbs_src" / f"thumb_obj_{variant_id.lower()}.png",
    ]
    if concept.get("prop"):
        p_res = proj.resolve_asset(str(concept["prop"]))
        if p_res is not None:
            cands.insert(0, p_res)
    for c in cands:
        if c.is_file():
            im, _ = cutout(c, proj.build / "cutouts")
            return im

    if not allow_placeholder or not concept.get("object"):
        return None

    # Clean flat-2D placeholder prop shape (bold gold/navy card, wrapped text, zero clipping)
    s = 260
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([14, 34, s - 14, s - 34], radius=34, fill=C.rgb("gold") + (255,),
                        outline=(0, 0, 0, 255), width=8)
    d.rounded_rectangle([30, 50, s - 30, s - 50], radius=22, fill=C.rgb("navy_light") + (255,),
                        outline=(255, 255, 255, 255), width=4)
    lbl = " ".join(str(concept.get("object", "PROP")).split()[:3]).upper()
    inner_w = s - 84
    tf = font("title", 28)
    lines = wrap(lbl, tf, inner_w)[:2]
    if any(text_size(ln, tf, 2)[0] > inner_w for ln in lines):
        tf = font("title", 22)
        lines = wrap(lbl, tf, inner_w)[:2]
    ti = render_lines(lines, tf, C.rgb("gold"), stroke=2, stroke_fill=(0, 0, 0), align="center")
    im.alpha_composite(ti, ((s - ti.width) // 2, (s - ti.height) // 2))
    return im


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


def _load_company_logo(proj: S.Project) -> Image.Image | None:
    """Load unaltered company logo from `projects/<slug>/assets/logo.{png,svg}`.

    If `logo_source.json` exists (auto-downloaded via Wikidata/Commons), requires `approved: true`.
    """
    assets_dir = proj.dir / "assets"
    src_json = assets_dir / "logo_source.json"
    if src_json.is_file():
        try:
            meta = json.loads(src_json.read_text(encoding="utf-8"))
            if not meta.get("approved", False):
                print(f"[thumbs] Note: logo for '{proj.slug}' is not approved yet (tap ✅ in Telegram or pass --approve) — rendered without logo.")
                return None
        except Exception:
            pass
    png_path = assets_dir / "logo.png"
    if png_path.is_file():
        return Image.open(png_path).convert("RGBA")
    svg_path = assets_dir / "logo.svg"
    if svg_path.is_file():
        try:
            import io
            import cairosvg
            png_bytes = cairosvg.svg2png(url=str(svg_path), output_width=512)
            return Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        except Exception as exc:
            print(f"[thumbs] Found {svg_path.name} but could not convert SVG ({exc}); supply logo.png instead.")
    return None


def _build_logo_card(logo: Image.Image, max_card_w: int, max_card_h: int) -> Image.Image:
    """Place unaltered logo (preserving aspect ratio & clear space) on a white rounded card."""
    pad = max(12, int(round(max_card_w * 0.10)))
    inner_w = max(20, max_card_w - pad * 2)
    inner_h = max(20, max_card_h - pad * 2)
    scale = min(inner_w / max(1, logo.width), inner_h / max(1, logo.height))
    lw = max(1, int(round(logo.width * scale)))
    lh = max(1, int(round(logo.height * scale)))
    res = logo.resize((lw, lh), Image.LANCZOS)

    cw, ch = lw + pad * 2, lh + pad * 2
    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=18, fill=(255, 255, 255, 255),
                        outline=(11, 31, 58, 255), width=4)
    card.alpha_composite(res, (pad, pad))
    return card


def compose_thumbnail(proj: S.Project, concept: dict[str, Any], out_path: Path) -> dict[str, Any]:
    """Compose a single 1280x720 thumbnail PNG and return metadata including text/logo/mascot boxes."""
    vid = str(concept.get("id") or "A")
    accent = str(concept.get("accent_color") or "gold")
    if accent not in C.brand()["colors"]:
        accent = "gold"
    text = str(concept.get("text") or "HOW IT WORKS")
    pose = str(concept.get("mascot_pose") or "").strip() or "mascot/pose_shocked.png"
    use_logo = bool(concept.get("use_logo", False))

    frame = _load_thumb_bg(proj, vid, accent)

    # Mascot on the right side (stays the largest visual element)
    m_img, _ = mascot_image(proj, pose)
    mh = int(THUMB_H * 0.90)
    mw = int(m_img.width * mh / m_img.height)
    if mw > int(THUMB_W * 0.48):
        mw = int(THUMB_W * 0.48)
        mh = int(m_img.height * mw / m_img.width)
    m_res = m_img.resize((mw, mh), Image.LANCZOS)
    mx_center = int(round(THUMB_W * 0.78))
    my_bottom = int(round(THUMB_H * 1.02))
    place(frame, m_res, mx_center, my_bottom, anchor="bottom")
    mascot_box = [mx_center - mw // 2, my_bottom - mh, mx_center + mw // 2, my_bottom]

    # Optional big object (bottom-left/centre, large)
    obj_img = _load_thumb_object(proj, vid, concept, allow_placeholder=bool(concept.get("preview_placeholder", True)))
    has_obj = obj_img is not None
    obj_right_x = 0
    if obj_img is not None:
        oh = int(THUMB_H * 0.32)
        ow = int(obj_img.width * oh / max(1, obj_img.height))
        if ow > int(THUMB_W * 0.24):
            ow = int(THUMB_W * 0.24)
            oh = int(obj_img.height * ow / max(1, obj_img.width))
        obj_x = int(THUMB_W * (0.41 if use_logo else 0.25))
        place(frame, obj_img.resize((ow, oh), Image.LANCZOS), obj_x, THUMB_H * 0.74)
        obj_right_x = obj_x + ow // 2

    # Arrow is ONLY drawn when pointing at an object or a number, and placed cleanly clear of the object
    has_num = any(ch.isdigit() or ch in "$%" for ch in text)
    if (has_obj or has_num) and obj_right_x < 550:
        _draw_accent_arrow(frame, accent)

    # Left-side bold text (2-4 words) strictly inside safe canvas box (top-left zone)
    margin_x = 56
    margin_y = 56
    max_w = int(THUMB_W * 0.52)
    max_h = int(THUMB_H * 0.48)
    lines, f, stroke = _fit_thumb_text(text, max_w, max_h)

    txt_img = render_lines(lines, f, C.rgb("white"), stroke=stroke, stroke_fill=(0, 0, 0),
                           shadow=10, align="left")
    tx = margin_x
    ty = margin_y + max(0, (max_h - txt_img.height) // 2)
    tx2 = tx + txt_img.width
    ty2 = ty + txt_img.height
    frame.paste(txt_img, (tx, ty), txt_img)

    # Optional unaltered company logo in bottom-left corner (max 18% width, away from text & mascot)
    logo_box: list[int] | None = None
    if use_logo:
        logo_im = _load_company_logo(proj)
        if logo_im is None:
            print(f"[thumbs] Note: thumb_{vid} has use_logo=true, but no logo found at {proj.dir / 'assets' / 'logo.png'} — rendered without logo.")
        else:
            max_lw = int(THUMB_W * 0.18)  # <= 230 px
            max_lh = int(THUMB_H * 0.22)  # <= 158 px
            card = _build_logo_card(logo_im, max_lw, max_lh)
            lx1 = margin_x
            ly2 = THUMB_H - 42
            ly1 = max(ty2 + 16, ly2 - card.height)
            if ly1 + card.height > THUMB_H - 24:
                ly1 = THUMB_H - 24 - card.height
            frame.paste(card, (lx1, ly1), card)
            logo_box = [lx1, ly1, lx1 + card.width, ly1 + card.height]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    frame.save(out_path, format="PNG")
    return {
        "id": vid,
        "path": str(out_path),
        "size": [THUMB_W, THUMB_H],
        "text": " ".join(lines),
        "text_box": [tx, ty, tx2, ty2],
        "mascot_box": mascot_box,
        "logo_box": logo_box,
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
