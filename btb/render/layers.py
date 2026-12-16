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


def _flood_remove_white_bg(img: Image.Image, thresh: int = 228) -> Image.Image:
    """Remove border-connected near-white background cleanly without touching interior whites (eyes/collar)."""
    from collections import deque

    rgba = img.convert("RGBA")
    arr = np.asarray(rgba).copy()
    h, w = arr.shape[:2]
    is_white = (arr[:, :, 0] >= thresh) & (arr[:, :, 1] >= thresh) & (arr[:, :, 2] >= thresh)
    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()

    # Seed from all four borders where pixel is near-white
    for x in range(w):
        if is_white[0, x] and not visited[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if is_white[h - 1, x] and not visited[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_white[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if is_white[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_white[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    arr[visited, 3] = 0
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
