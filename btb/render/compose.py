"""Compositing helpers."""
from __future__ import annotations

from PIL import Image

from .motion import Xform


def apply_alpha(img: Image.Image, alpha: float) -> Image.Image:
    if alpha >= 0.999:
        return img
    a = img.getchannel("A").point(lambda v: int(v * alpha))
    out = img.copy()
    out.putalpha(a)
    return out


def place(canvas: Image.Image, layer: Image.Image, x: float, y: float, xf: Xform | None = None,
          anchor: str = "center") -> None:
    """Paste RGBA `layer` onto `canvas` with transform. (x, y) is the anchor point in canvas px.

    anchor: 'center' | 'bottom' (bottom-centre) | 'topleft'.
    """
    xf = xf or Xform()
    if xf.alpha <= 0.003 or layer is None:
        return
    img = layer
    if abs(xf.scale - 1.0) > 1e-3:
        w, h = max(1, round(img.width * xf.scale)), max(1, round(img.height * xf.scale))
        img = img.resize((w, h), Image.BILINEAR)
    if abs(xf.angle) > 0.05:
        img = img.rotate(xf.angle, resample=Image.BICUBIC, expand=True)
    img = apply_alpha(img, xf.alpha)
    if anchor == "center":
        px, py = x + xf.dx - img.width / 2, y + xf.dy - img.height / 2
    elif anchor == "bottom":
        px, py = x + xf.dx - img.width / 2, y + xf.dy - img.height
    else:
        px, py = x + xf.dx, y + xf.dy
    canvas.paste(img, (round(px), round(py)), img)


def zoom_frame(frame: Image.Image, zoom: float, cx: float = 0.5, cy: float = 0.5) -> Image.Image:
    """Zoom into an RGB frame around (cx, cy) fractions, keeping size (sub-pixel smooth)."""
    if abs(zoom - 1.0) < 1e-4:
        return frame
    W, H = frame.size
    cw, ch = W / zoom, H / zoom
    x0 = (W - cw) * cx
    y0 = (H - ch) * cy
    return frame.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
