"""Asset layers: backgrounds, props, mascot cutouts (rembg, cached), branded placeholders."""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .. import config as C
from . import placeholder_mascot as PM
from .text import font, render_lines, wrap


def cover_resize(img: Image.Image, w: int, h: int) -> Image.Image:
    """Scale to fully cover w x h (crop the overflow, centred)."""
    s = max(w / img.width, h / img.height)
    nw, nh = max(w, round(img.width * s)), max(h, round(img.height * s))
    img = img.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, (nh - h) // 2
    return img.crop((x, y, x + w, y + h))


def solid(w: int, h: int, color="navy") -> Image.Image:
    return Image.new("RGB", (w, h), C.rgb(color))


@lru_cache(maxsize=8)
def _pattern(w: int, h: int) -> Image.Image:
    """Navy background with faint diagonal stripes (flat, no gradient)."""
    img = solid(w, h)
    d = ImageDraw.Draw(img)
    step = max(24, w // 24)
    col = C.rgb("navy_light")
    for x in range(-h, w, step):
        d.line([(x, h), (x + h, 0)], fill=col, width=max(2, step // 6))
    return img


def navy_background(w: int, h: int) -> Image.Image:
    return _pattern(w, h).copy()


def placeholder_card(w: int, h: int, label: str, description: str = "") -> Image.Image:
    """Preview-only review frame: dashed rounded border filling the image area with large visual description + IMGxx."""
    img = navy_background(w, h)
    d = ImageDraw.Draw(img)
    s = min(w, h) / 1080.0

    # Dashed rounded frame filling the image area (keeps bottom 16% clear for captions)
    m_x, m_top, m_bot = int(w * 0.08), int(h * 0.10), int(h * 0.80)
    box = [m_x, m_top, w - m_x, m_bot]
    d.rounded_rectangle(box, radius=int(24 * s), fill=C.rgb("navy_light"))

    dash, gap = max(12, int(24 * s)), max(8, int(14 * s))
    col_gold = C.rgb("gold")
    bw = max(3, int(5 * s))
    for x in range(m_x + int(20 * s), w - m_x - int(20 * s), dash + gap):
        d.line([(x, m_top), (min(x + dash, w - m_x - int(20 * s)), m_top)], fill=col_gold, width=bw)
        d.line([(x, m_bot), (min(x + dash, w - m_x - int(20 * s)), m_bot)], fill=col_gold, width=bw)
    for y in range(m_top + int(20 * s), m_bot - int(20 * s), dash + gap):
        d.line([(m_x, y), (m_x, min(y + dash, m_bot - int(20 * s)))], fill=col_gold, width=bw)
        d.line([(w - m_x, y), (w - m_x, min(y + dash, m_bot - int(20 * s)))], fill=col_gold, width=bw)

    tag_txt = (label or "IMG").upper()
    tf = font("title", max(22, int(38 * s)))
    ti = render_lines([tag_txt], tf, C.rgb("navy"))
    pad_x, pad_y = int(20 * s), int(10 * s)
    bx, by = m_x + int(28 * s), m_top + int(24 * s)
    d.rounded_rectangle([bx, by, bx + ti.width + pad_x * 2, by + ti.height + pad_y * 2],
                        radius=int(12 * s), fill=col_gold)
    img.paste(ti, (bx + pad_x, by + pad_y), ti)

    desc = (description or f"Scene illustration: {tag_txt}").strip()
    df = font("title_bold", max(24, int(44 * s)))
    max_dw = int((w - 2 * m_x) * 0.86)
    dlines = wrap(desc, df, max_dw)[:5]
    di = render_lines(dlines, df, C.rgb("white"), stroke=max(2, int(3 * s)), stroke_fill=(0, 0, 0), align="center")
    dx = (w - di.width) // 2
    dy = max(by + ti.height + pad_y * 2 + int(20 * s), m_top + ((m_bot - m_top) - di.height) // 2 + int(16 * s))
    img.paste(di, (dx, dy), di)
    return img


def load_rgba(path: Path) -> Image.Image:
    img = Image.open(path)
    img.load()
    return img.convert("RGBA")


def has_transparency(img: Image.Image) -> bool:
    if img.mode != "RGBA":
        return False
    a = np.asarray(img.getchannel("A"))
    return bool((a < 250).mean() > 0.02)


def trim_alpha(img: Image.Image, pad: int = 4) -> Image.Image:
    bbox = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not bbox:
        return img
    l, t, r, b = bbox
    return img.crop((max(0, l - pad), max(0, t - pad), min(img.width, r + pad), min(img.height, b + pad)))


def _flood_remove_white_bg(img: Image.Image, thresh: int = 228) -> Image.Image:
    """Remove border-connected near-white background cleanly without touching interior whites (eyes/collar)."""
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba).copy()
    is_white = (arr[:, :, 0] >= thresh) & (arr[:, :, 1] >= thresh) & (arr[:, :, 2] >= thresh)
    try:
        from scipy.ndimage import label
        labeled, _ = label(is_white)
        border_labels = np.unique(np.concatenate([
            labeled[0, :], labeled[-1, :], labeled[:, 0], labeled[:, -1]
        ]))
        border_labels = border_labels[border_labels > 0]
        bg_mask = np.isin(labeled, border_labels)
    except Exception:
        bg_mask = is_white
    arr[bg_mask, 3] = 0
    return Image.fromarray(arr)


def _decontaminate_cutout(img: Image.Image) -> Image.Image:
    """Apply 1-2 px alpha erosion + white-fringe decontamination to remove rembg halos."""
    from PIL import ImageFilter

    rgba = img.convert("RGBA")
    _, _, _, a = rgba.split()
    a_eroded = a.filter(ImageFilter.MinFilter(3))
    arr = np.asarray(rgba).copy()
    a_arr = np.asarray(a_eroded).copy()

    a_edge = np.asarray(a_eroded.filter(ImageFilter.MinFilter(5)))
    near_edge = (a_arr > 0) & (a_edge < 245)
    near_white = (arr[:, :, 0] > 200) & (arr[:, :, 1] > 200) & (arr[:, :, 2] > 200)
    fringe = (near_edge & near_white) | ((a_arr < 180) & near_white)
    a_arr[fringe] = 0
    a_arr[a_arr < 24] = 0
    arr[:, :, 3] = a_arr
    return Image.fromarray(arr)


def cutout(path: Path, cache_dir: Path) -> tuple[Image.Image, str]:
    """Background-removed mascot: rembg alpha matting + white-backdrop flood-fill + edge erosion + fringe removal.

    Returns (image, note). Images that already have transparency are used as-is.
    """
    img = load_rgba(path)
    if has_transparency(img):
        return trim_alpha(img), "already transparent"
    digest = hashlib.sha1(path.read_bytes()).hexdigest()[:12]
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / f"v3_{path.stem}_{digest}.png"
    if cached.exists():
        return trim_alpha(load_rgba(cached)), "cached cutout"

    flood = _flood_remove_white_bg(img)
    note = "flood cutout"
    out = flood
    try:
        from rembg import remove
        try:
            rm = remove(
                img,
                alpha_matting=True,
                alpha_matting_foreground_threshold=240,
                alpha_matting_background_threshold=15,
                alpha_matting_erode_size=8,
            )
        except Exception:
            rm = remove(img)
        if not isinstance(rm, Image.Image):
            import io
            rm = Image.open(io.BytesIO(rm))
        rm = rm.convert("RGBA")
        # Intersect rembg alpha with flood-fill alpha so trapped white pockets (e.g. between magnifying glass & cheek) vanish
        f_arr = np.asarray(flood).copy()
        r_arr = np.asarray(rm)
        f_arr[:, :, 3] = np.minimum(f_arr[:, :, 3], r_arr[:, :, 3])
        out = Image.fromarray(f_arr)
        note = "rembg+flood cutout"
    except Exception:
        pass

    out = _decontaminate_cutout(out)
    out.save(cached)
    return trim_alpha(out), note


def mascot_image(proj, rel: str | None) -> tuple[Image.Image, bool]:
    """(RGBA mascot, is_placeholder). Fails loudly if an approved Detective Buck pose file is missing."""
    p = proj.resolve_asset(rel) if rel else None
    if p is not None:
        img, _ = cutout(p, proj.build / "cutouts")
        return img, False
    raise FileNotFoundError(
        f"Missing approved Detective Buck pose '{rel}'. "
        f"Fallback silhouette is disabled — use an existing pose in assets/mascot/."
    )


def background_image(proj, rel: str | None, w: int, h: int, label: str = "", description: str = "",
                     overscan: float = 1.0) -> tuple[Image.Image, bool]:
    """(RGB background at (w*overscan, h*overscan), is_placeholder). No rel -> brand navy."""
    W, H = int(round(w * overscan)), int(round(h * overscan))
    if not rel:
        return navy_background(W, H), False
    p = proj.resolve_asset(rel)
    if p is None:
        return placeholder_card(W, H, label or Path(rel).stem, description), True
    img = Image.open(p).convert("RGB")
    return cover_resize(img, W, H), False


def prop_image(proj, rel: str | None, label: str = "") -> tuple[Image.Image | None, bool]:
    if not rel:
        return None, False
    p = proj.resolve_asset(rel)
    if p is None:
        # small gold-framed tag so it is obvious a prop is missing, without hiding the scene
        s = 420
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([8, 8, s - 8, s - 8], radius=40, fill=C.rgb("navy_light") + (255,),
                            outline=C.rgb("gold") + (255,), width=10)
        t = render_lines(wrap(f"PROP: {label or Path(rel).stem}", font("title", 40), s - 60),
                         font("title", 40), C.rgb("white"))
        img.alpha_composite(t, ((s - t.width) // 2, (s - t.height) // 2))
        return img, True
    img = load_rgba(p)
    if not has_transparency(img):
        img, _ = cutout(p, proj.build / "cutouts")
    return img, False
