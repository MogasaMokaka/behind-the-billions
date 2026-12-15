"""1080x1080 branded fact card renderer (Pillow) for the daily Telegram channel."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .. import config as C
from ..render.compose import place
from ..render.text import font, render_lines, render_text, wrap

CARD_SIZE = 1080


def _load_mascot_badge(pose: str = "pose_smug.png", size: int = 230) -> Image.Image | None:
    from ..render.layers import cutout, has_transparency, trim_alpha
    p = C.MASCOT_DIR / pose
    if not p.is_file():
        cands = sorted(C.MASCOT_DIR.glob("pose_*.png")) if C.MASCOT_DIR.is_dir() else []
        if not cands:
            return None
        p = cands[0]
    im, _ = cutout(p, C.ROOT / "data" / "cutouts")
    if not has_transparency(im):
        # Fallback white-backdrop key for lightweight CI environments without rembg
        import numpy as np
        arr = np.asarray(im.convert("RGBA")).copy()
        white = (arr[:, :, 0] > 240) & (arr[:, :, 1] > 240) & (arr[:, :, 2] > 240)
        arr[white, 3] = 0
        im = trim_alpha(Image.fromarray(arr))
    scale = size / max(im.width, im.height)
    return im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)


def render_fact_card(fact: dict[str, Any], out_path: Path) -> Path:
    """Render a 1080x1080 flat-2D branded fact card PNG with mascot corner badge."""
    W = H = CARD_SIZE
    navy = C.rgb("navy")
    navy_lt = C.rgb("navy_light")
    gold = C.rgb("gold")
    white = C.rgb("white")
    green = C.rgb("green")

    im = Image.new("RGB", (W, H), navy)
    d = ImageDraw.Draw(im)

    # Outer border + inner card frame
    d.rounded_rectangle([32, 32, W - 32, H - 32], radius=36, fill=navy_lt, outline=gold, width=8)

    # Top brand header pill
    d.rounded_rectangle([76, 76, 700, 146], radius=24, fill=gold)
    hdr = render_text("BEHIND THE BILLIONS  •  DAILY FACT", font("title", 28), navy, stroke=0)
    im.paste(hdr, (104, 94), hdr)

    # Company tag
    company = str(fact.get("company") or "BUSINESS FACT").upper()
    ctag = render_text(company, font("title", 40), green, stroke=4, stroke_fill=(0, 0, 0))
    im.paste(ctag, (76, 178), ctag)

    # Headline
    headline = str(fact.get("headline") or "").strip()
    y_cursor = 250
    if headline:
        hf = font("title", 64)
        hlines = wrap(headline, hf, W - 160)[:2]
        h_img = render_lines(hlines, hf, gold, stroke=6, stroke_fill=(0, 0, 0), align="left")
        im.paste(h_img, (76, y_cursor), h_img)
        y_cursor += h_img.height + 36

    # Main fact body
    fact_txt = str(fact.get("fact") or "").strip()
    bf = font("title_bold", 42)
    blines = wrap(fact_txt, bf, W - 160)[:5]
    b_img = render_lines(blines, bf, white, stroke=4, stroke_fill=(0, 0, 0), align="left")
    im.paste(b_img, (76, y_cursor), b_img)
    y_cursor += b_img.height + 34

    # One-line explanation (narrower on right to leave room for mascot badge)
    expl = str(fact.get("explanation") or "").strip()
    if expl:
        ef = font("label_semibold", 30)
        elines = wrap(expl, ef, W - 380)[:4]
        e_img = render_lines(elines, ef, (215, 226, 240), stroke=2, stroke_fill=(0, 0, 0), align="left")
        im.paste(e_img, (76, min(y_cursor, H - 300)), e_img)

    # Source line at bottom-left
    src = str(fact.get("source") or "Primary public filing").strip()
    sf = font("label", 24)
    s_img = render_text(f"Source: {src[:58]}", sf, (180, 196, 220), stroke=0)
    im.paste(s_img, (76, H - 96), s_img)

    # Mascot corner badge (bottom-right)
    badge = _load_mascot_badge("pose_smug.png", size=250)
    if badge is not None:
        place(im, badge, W - 170, H - 42, anchor="bottom")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, format="PNG")
    return out_path
