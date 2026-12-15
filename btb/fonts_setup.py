"""Make static TTF instances from the variable Google Fonts downloads.

The google/fonts repo now only ships variable fonts (e.g. Montserrat[wght].ttf).
PIL and ffmpeg want a fixed weight, so we instance them with fontTools.

Run:  .venv\\Scripts\\python -m btb.fonts_setup
"""
from __future__ import annotations

from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"

JOBS = [
    ("Montserrat-VF.ttf", "Montserrat-ExtraBold.ttf", {"wght": 800}, "ExtraBold"),
    ("Montserrat-VF.ttf", "Montserrat-Bold.ttf", {"wght": 700}, "Bold"),
    ("Inter-VF.ttf", "Inter-Regular.ttf", {"wght": 400, "opsz": 14}, "Regular"),
    ("Inter-VF.ttf", "Inter-SemiBold.ttf", {"wght": 600, "opsz": 14}, "SemiBold"),
]


def _rename(font: TTFont, family: str, style: str) -> None:
    name = font["name"]
    full = f"{family} {style}"
    ps = f"{family}-{style}"
    for rec in list(name.names):
        if rec.nameID in (1, 16):
            name.setName(family if rec.nameID == 1 else family, rec.nameID, rec.platformID, rec.platEncID, rec.langID)
        elif rec.nameID in (2, 17):
            name.setName(style, rec.nameID, rec.platformID, rec.platEncID, rec.langID)
        elif rec.nameID == 4:
            name.setName(full, 4, rec.platformID, rec.platEncID, rec.langID)
        elif rec.nameID == 6:
            name.setName(ps, 6, rec.platformID, rec.platEncID, rec.langID)


def main() -> None:
    for src, dst, axes, style in JOBS:
        src_p, dst_p = FONTS / src, FONTS / dst
        if not src_p.exists():
            print(f"missing {src_p}")
            continue
        vf = TTFont(src_p)
        valid = {a.axisTag for a in vf["fvar"].axes}
        loc = {k: v for k, v in axes.items() if k in valid}
        inst = instancer.instantiateVariableFont(vf, loc, updateFontNames=False)
        _rename(inst, src.split("-")[0], style)
        inst.save(dst_p)
        print(f"wrote {dst_p.name}")


if __name__ == "__main__":
    main()
