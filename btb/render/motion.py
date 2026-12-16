"""Motion presets: per-layer transforms over time, with easing.

Entrances use ease-out, pans/zooms use ease-in-out. All offsets are in output pixels.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import easing as E

ENTRANCE_S = 0.36
POP_S = 0.32
BOUNCE_S = 0.40
SHAKE_S = 0.40


@dataclass
class Xform:
    dx: float = 0.0
    dy: float = 0.0
    scale: float = 1.0
    alpha: float = 1.0
    angle: float = 0.0


def layer_motion(motion: str, t: float, W: int, H: int, delay: float = 0.0, idle_float: bool = False) -> Xform:
    """Transform for a foreground layer (mascot, prop, text) at local time t."""
    x = Xform()
    # Clamp delay so no background sits empty for > 0.25 s
    eff_delay = min(max(0.0, delay), 0.15)
    tt = t - eff_delay
    if tt < 0 and motion not in ("none", "float", "shake"):
        # before its entrance the layer is hidden
        x.alpha = 0.0
        return x
    if motion == "slide_in_left":
        p = E.ease_out_cubic(tt / ENTRANCE_S)
        x.dx = -(1 - p) * W * 0.65
    elif motion == "slide_in_right":
        p = E.ease_out_cubic(tt / ENTRANCE_S)
        x.dx = (1 - p) * W * 0.65
    elif motion == "slide_in_up":
        p = E.ease_out_cubic(tt / ENTRANCE_S)
        x.dy = (1 - p) * H * 0.75
    elif motion == "pop":
        p = E.clamp(tt / POP_S)
        x.scale = max(0.01, E.ease_out_back(p, 2.2)) if p < 1 else 1.0
        x.alpha = E.clamp(tt / 0.12)
    elif motion == "bounce":
        p = E.ease_out_bounce(tt / BOUNCE_S)
        x.dy = -(1 - p) * H * 0.8
    elif motion == "shake":
        if 0 <= tt < SHAKE_S:
            decay = 1 - tt / SHAKE_S
            x.dx = math.sin(tt * 2 * math.pi * 14) * 18 * decay * (H / 1080)
            x.angle = math.sin(tt * 2 * math.pi * 11) * 2.0 * decay
    if idle_float or motion == "float":
        # gentle bob that eases in once the entrance is done
        settle = E.ease_in_out_sine((t - delay - ENTRANCE_S) / 0.4) if motion != "float" else 1.0
        x.dy += math.sin(t * 2 * math.pi / 2.6) * 12 * (H / 1080) * settle
        x.angle += math.sin(t * 2 * math.pi / 3.9) * 1.2 * settle
    return x


def background_view(motion: str, t: float, dur: float, default_zoom: float = 0.06) -> tuple[float, float, float]:
    """(zoom, pan_x, pan_y) for a background over the scene.

    zoom: 1.0 = whole overscanned source visible; up to ~1.15 = tighter.
    pan_x/pan_y in -1..1 (fraction of the free travel).
    Backgrounds are never static: no motion -> slow gentle zoom-in.
    """
    p = E.ease_in_out_sine(t / max(dur, 0.01))
    if motion == "kenburns_in":
        return 1.0 + 0.14 * p, 0.0, 0.0
    if motion == "kenburns_out":
        return 1.14 - 0.14 * p, 0.0, 0.0
    if motion == "pan_left":
        return 1.12, 1 - 2 * p, 0.0
    if motion == "pan_right":
        return 1.12, -1 + 2 * p, 0.0
    return 1.0 + default_zoom * p, 0.0, 0.0
