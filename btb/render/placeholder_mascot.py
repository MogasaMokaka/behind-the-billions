"""Draws a flat 2D placeholder detective mascot (until Jaqcus's Gemini poses arrive).

Flat colours, thick black outlines, no gradients. Poses: neutral, point, shocked, smug.
Run:  .venv\\Scripts\\python -m btb.render.placeholder_mascot   -> assets/mascot/placeholder_<pose>.png
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from .. import config as C

POSES = ("neutral", "point", "shocked", "smug")
OUT_W, OUT_H = 800, 1000
SS = 2  # supersampling

COAT = (200, 161, 101)
COAT_DARK = (160, 122, 70)
SKIN = (242, 201, 160)
HAT = (92, 66, 40)
BAND = (11, 31, 58)
GOLD = (245, 183, 0)
LENS = (191, 227, 255)
HANDLE = (110, 70, 35)
INK = (20, 20, 24)
WHITE = (255, 255, 255)


def _s(*v):
    return [int(x * SS) for x in v]


def draw_pose(pose: str = "neutral") -> Image.Image:
    W, H = OUT_W * SS, OUT_H * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ow = 9 * SS  # outline width

    # legs
    d.rounded_rectangle(_s(300, 840, 370, 985), radius=14 * SS, fill=(50, 50, 60), outline=INK, width=ow)
    d.rounded_rectangle(_s(430, 840, 500, 985), radius=14 * SS, fill=(50, 50, 60), outline=INK, width=ow)
    d.rounded_rectangle(_s(270, 950, 380, 990), radius=18 * SS, fill=INK)
    d.rounded_rectangle(_s(420, 950, 530, 990), radius=18 * SS, fill=INK)

    # coat body (trapezoid)
    d.polygon(_s(290, 470, 510, 470, 580, 880, 220, 880), fill=COAT, outline=INK, width=ow)
    # coat centre line + buttons
    d.line(_s(400, 520, 400, 880), fill=INK, width=6 * SS)
    for y in (600, 690, 780):
        d.ellipse(_s(372, y - 10, 392, y + 10), fill=COAT_DARK, outline=INK, width=4 * SS)
        d.ellipse(_s(408, y - 10, 428, y + 10), fill=COAT_DARK, outline=INK, width=4 * SS)
    # belt
    d.polygon(_s(250, 700, 550, 700, 556, 740, 244, 740), fill=COAT_DARK, outline=INK, width=6 * SS)
    d.rectangle(_s(375, 695, 425, 745), outline=GOLD, width=7 * SS)
    # lapels / collar
    d.polygon(_s(290, 470, 400, 470, 400, 600, 330, 560), fill=COAT_DARK, outline=INK, width=6 * SS)
    d.polygon(_s(510, 470, 400, 470, 400, 600, 470, 560), fill=COAT_DARK, outline=INK, width=6 * SS)

    # left arm (viewer's left) hanging / on hip
    d.polygon(_s(295, 490, 240, 520, 190, 720, 240, 735, 300, 560), fill=COAT, outline=INK, width=ow)
    d.ellipse(_s(180, 700, 250, 770), fill=SKIN, outline=INK, width=ow)

    # right arm holding the magnifying glass
    if pose == "point":
        # arm raised, pointing up-right; glass in other hand is hidden
        d.polygon(_s(500, 490, 560, 500, 690, 330, 650, 300), fill=COAT, outline=INK, width=ow)
        d.ellipse(_s(640, 260, 710, 330), fill=SKIN, outline=INK, width=ow)
        d.rounded_rectangle(_s(680, 210, 705, 285), radius=12 * SS, fill=SKIN, outline=INK, width=6 * SS)
        # glass held low in the left hand
        d.line(_s(215, 740, 150, 840), fill=HANDLE, width=26 * SS)
        d.ellipse(_s(60, 800, 200, 940), fill=LENS, outline=GOLD, width=16 * SS)
        d.ellipse(_s(60, 800, 200, 940), outline=INK, width=5 * SS)
        d.line(_s(95, 840, 125, 820), fill=WHITE, width=10 * SS)
    else:
        d.polygon(_s(505, 490, 560, 520, 610, 650, 560, 670, 500, 560), fill=COAT, outline=INK, width=ow)
        d.ellipse(_s(555, 625, 625, 695), fill=SKIN, outline=INK, width=ow)
        # handle + lens (big)
        d.line(_s(595, 650, 640, 520), fill=HANDLE, width=30 * SS)
        d.line(_s(595, 650, 640, 520), fill=INK, width=4 * SS)
        d.ellipse(_s(560, 300, 780, 520), fill=LENS, outline=GOLD, width=20 * SS)
        d.ellipse(_s(560, 300, 780, 520), outline=INK, width=6 * SS)
        d.ellipse(_s(582, 322, 758, 498), outline=INK, width=4 * SS)
        d.arc(_s(600, 340, 740, 480), 200, 250, fill=WHITE, width=12 * SS)

    # neck + head
    d.rectangle(_s(370, 430, 430, 480), fill=SKIN, outline=INK, width=6 * SS)
    d.ellipse(_s(285, 215, 515, 455), fill=SKIN, outline=INK, width=ow)
    # ears
    d.ellipse(_s(268, 310, 300, 360), fill=SKIN, outline=INK, width=6 * SS)
    d.ellipse(_s(500, 310, 532, 360), fill=SKIN, outline=INK, width=6 * SS)

    # face
    if pose == "shocked":
        for cx in (355, 445):
            d.ellipse(_s(cx - 26, 305, cx + 26, 365), fill=WHITE, outline=INK, width=6 * SS)
            d.ellipse(_s(cx - 9, 325, cx + 9, 345), fill=INK)
        d.arc(_s(320, 270, 385, 300), 200, 340, fill=INK, width=7 * SS)
        d.arc(_s(415, 270, 480, 300), 200, 340, fill=INK, width=7 * SS)
        d.ellipse(_s(380, 385, 420, 435), fill=(120, 30, 30), outline=INK, width=6 * SS)
    else:
        # smug half-closed eyes
        for cx in (355, 445):
            d.ellipse(_s(cx - 24, 318, cx + 24, 362), fill=WHITE, outline=INK, width=6 * SS)
            d.ellipse(_s(cx - 8, 334, cx + 8, 354), fill=INK)
            d.chord(_s(cx - 26, 316, cx + 26, 364), 180, 360, fill=SKIN, outline=INK, width=6 * SS)
        # eyebrows (one raised)
        d.line(_s(325, 300, 380, 296), fill=INK, width=8 * SS)
        d.line(_s(420, 286, 475, 296), fill=INK, width=8 * SS)
        # smirk
        if pose == "smug":
            d.arc(_s(360, 370, 460, 420), 10, 120, fill=INK, width=8 * SS)
        else:
            d.arc(_s(355, 365, 455, 420), 20, 150, fill=INK, width=8 * SS)
    d.ellipse(_s(390, 345, 410, 375), fill=(230, 180, 140))  # nose

    # fedora: crown + band + brim
    d.rounded_rectangle(_s(305, 140, 495, 265), radius=40 * SS, fill=HAT, outline=INK, width=ow)
    d.line(_s(400, 150, 400, 200), fill=INK, width=6 * SS)  # crease
    d.rectangle(_s(308, 225, 492, 262), fill=BAND, outline=INK, width=6 * SS)
    d.ellipse(_s(225, 245, 575, 300), fill=HAT, outline=INK, width=ow)
    d.rectangle(_s(312, 238, 488, 268), fill=BAND)
    d.line(_s(312, 238, 488, 238), fill=INK, width=6 * SS)

    return img.resize((OUT_W, OUT_H), Image.LANCZOS)


def pose_for_name(name: str) -> str:
    n = name.lower()
    for p in ("shocked", "point", "smug"):
        if p in n:
            return p
    if any(k in n for k in ("surprise", "wow", "gasp")):
        return "shocked"
    return "neutral"


def placeholder_path(pose: str) -> Path:
    return C.MASCOT_DIR / f"placeholder_{pose}.png"


def ensure_all() -> list[Path]:
    C.MASCOT_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for p in POSES:
        path = placeholder_path(p)
        if not path.exists():
            draw_pose(p).save(path)
        out.append(path)
    return out


if __name__ == "__main__":
    C.MASCOT_DIR.mkdir(parents=True, exist_ok=True)
    for p in POSES:
        draw_pose(p).save(placeholder_path(p))
        print("wrote", placeholder_path(p))
