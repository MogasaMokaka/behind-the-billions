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
    """Branded placeholder for a missing image, telling Jaqcus what belongs here."""
    img = navy_background(w, h)
    d = ImageDraw.Draw(img)
    s = h / 1080
    m = int(60 * s)
    d.rounded_rectangle([m, m, w - m, h - m], radius=int(30 * s), outline=C.rgb("gold"), width=max(3, int(8 * s)))
    # simple picture icon
    cx, cy = w // 2, int(h * 0.36)
    r = int(110 * s)
    d.rounded_rectangle([cx - r * 1.4, cy - r, cx + r * 1.4, cy + r], radius=int(18 * s),
                        outline=C.rgb("white"), width=max(3, int(8 * s)))
    d.polygon([(cx - r * 1.1, cy + r * 0.7), (cx - r * 0.3, cy - r * 0.2), (cx + r * 0.2, cy + r * 0.4),
               (cx + r * 0.6, cy), (cx + r * 1.1, cy + r * 0.7)], fill=C.rgb("white"))
    d.ellipse([cx + r * 0.5, cy - r * 0.7, cx + r * 0.9, cy - r * 0.3], fill=C.rgb("gold"))
    t = render_lines([f"IMAGE NEEDED: {label}"], font("title", int(56 * s)), C.rgb("gold"))
    img.paste(t, ((w - t.width) // 2, int(h * 0.55)), t)
    if description:
        f = font("label", int(34 * s))
        lines = wrap(description, f, int(w * 0.7))[:3]
        tt = render_lines(lines, f, C.rgb("white"))
        img.paste(tt, ((w - tt.width) // 2, int(h * 0.64)), tt)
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


def cutout(path: Path, cache_dir: Path) -> tuple[Image.Image, str]:
    """Background-removed mascot. Uses rembg once per file and caches in build/cutouts/.

    Returns (image, note). Images that already have transparency are used as-is.
    """
    img = load_rgba(path)
    if has_transparency(img):
        return trim_alpha(img), "already transparent"
    digest = hashlib.sha1(path.read_bytes()).hexdigest()[:12]
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / f"{path.stem}_{digest}.png"
    if cached.exists():
        return trim_alpha(load_rgba(cached)), "cached cutout"
    try:
        from rembg import remove
        out = remove(img)
        if not isinstance(out, Image.Image):
            import io
            out = Image.open(io.BytesIO(out))
        out = out.convert("RGBA")
        out.save(cached)
        return trim_alpha(out), "rembg cutout"
    except Exception as e:  # never crash the render because of rembg
        return trim_alpha(img), f"rembg failed ({e.__class__.__name__}); used original"


def mascot_image(proj, rel: str | None) -> tuple[Image.Image, bool]:
    """(RGBA mascot, is_placeholder)."""
    p = proj.resolve_asset(rel) if rel else None
    if p is not None:
        img, _ = cutout(p, proj.build / "cutouts")
        return img, False
    PM.ensure_all()
    pose = PM.pose_for_name(rel or "")
    return trim_alpha(load_rgba(PM.placeholder_path(pose))), True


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
