"""Text rendering helpers (brand fonts, outlines, auto-fit)."""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .. import config as C


@lru_cache(maxsize=256)
def font(key: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(C.font_path(key)), max(4, int(size)))


@lru_cache(maxsize=64)
def font_file(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(4, int(size)))


def text_size(text: str, f: ImageFont.FreeTypeFont, stroke: int = 0) -> tuple[int, int]:
    l, t, r, b = f.getbbox(text, stroke_width=stroke)
    return r - l, b - t


def fit_font(text: str, key: str, max_w: int, start_size: int, min_size: int = 10) -> ImageFont.FreeTypeFont:
    size = start_size
    while size > min_size:
        f = font(key, size)
        if text_size(text, f)[0] <= max_w:
            return f
        size = int(size * 0.92)
    return font(key, min_size)


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_size(trial, f)[0] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_text(text: str, f: ImageFont.FreeTypeFont, fill, stroke: int = 0, stroke_fill=(0, 0, 0),
                shadow: int = 0) -> Image.Image:
    """Single line of text as a tight RGBA image (with optional outline and hard drop shadow)."""
    if not text:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    l, t, r, b = f.getbbox(text, stroke_width=stroke)
    w, h = r - l + shadow + 2, b - t + shadow + 2
    img = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if shadow:
        d.text((1 - l + shadow, 1 - t + shadow), text, font=f, fill=(0, 0, 0, 150),
               stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
    d.text((1 - l, 1 - t), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return img


def render_lines(lines: list[str], f: ImageFont.FreeTypeFont, fill, stroke: int = 0,
                 stroke_fill=(0, 0, 0), align: str = "center", spacing: float = 1.15,
                 shadow: int = 0) -> Image.Image:
    imgs = [render_text(ln, f, fill, stroke, stroke_fill, shadow) for ln in lines]
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * spacing)
    w = max(i.width for i in imgs)
    h = lh * (len(imgs) - 1) + imgs[-1].height
    out = Image.new("RGBA", (w, max(1, h)), (0, 0, 0, 0))
    for k, im in enumerate(imgs):
        x = (w - im.width) // 2 if align == "center" else 0 if align == "left" else w - im.width
        out.alpha_composite(im, (x, k * lh))
    return out


def fmt_number(v: float, decimals: int = 0, prefix: str = "", suffix: str = "") -> str:
    p = str(prefix or "").strip()
    suf = str(suffix or "").strip()
    if "¢" in suf and p == "$":
        p = ""
    dec = int(decimals)
    if p == "$" and suf == "" and 0 < abs(v) < 10.0 and abs(v - round(v)) > 1e-6:
        dec = 2
    s = f"{v:,.{dec}f}"
    return f"{p}{s}{suf}"
