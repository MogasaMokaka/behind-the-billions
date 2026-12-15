"""Short (0.25-0.4 s) transitions between scenes: quick slide or zoom-punch (no slow cross-fades)."""
from __future__ import annotations

from PIL import Image

from . import easing as E
from .compose import zoom_frame


def pick(scene: dict, index: int) -> str:
    tr = scene.get("transition", "auto") or "auto"
    if tr != "auto":
        return tr
    if index == 0:
        return "cut"
    if scene.get("type") in ("title", "bignumber"):
        return "zoom"
    return "slide" if index % 2 else "zoom"


def blend(kind: str, out_frame: Image.Image, in_frame: Image.Image, p: float, direction: int = 1) -> Image.Image:
    """p in 0..1 across the transition window."""
    W, H = in_frame.size
    if kind == "cut" or p >= 1:
        return in_frame
    if kind == "slide":
        e = E.ease_in_out_cubic(p)
        canvas = Image.new("RGB", (W, H))
        off = int(round(W * e)) * direction
        canvas.paste(out_frame, (-off, 0))
        canvas.paste(in_frame, (W * direction - off, 0))
        return canvas
    if kind == "zoom":
        # zoom-punch: outgoing pushes in fast, incoming lands from slightly zoomed with a quick flash
        if p < 0.5:
            q = E.ease_in_cubic(p / 0.5)
            f = zoom_frame(out_frame, 1.0 + 0.35 * q)
            flash = q * 0.55
        else:
            q = E.ease_out_cubic((p - 0.5) / 0.5)
            f = zoom_frame(in_frame, 1.18 - 0.18 * q)
            flash = (1 - q) * 0.55
        if flash > 0.01:
            f = Image.blend(f, Image.new("RGB", (W, H), (255, 255, 255)), flash)
        return f
    return in_frame
