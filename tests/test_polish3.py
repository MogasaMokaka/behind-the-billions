"""Phase Polish 3 tests — Steps 1 through 6."""
from __future__ import annotations

from pathlib import Path

from btb import config as C
from btb import scenes as S
from btb.render.scenes_draw import make_renderer


def test_step1_true_vertical_shorts_layout_no_clipped_text_and_band_bounds():
    W, H = 1080, 1920
    lay = C.brand()["layout"]["short"]
    vis_top, vis_bot = int(round(H * lay["visual_band"][0])), int(round(H * lay["visual_band"][1]))
    cap_top = int(round(H * lay["caption_band"][0]))

    proj = S.load_project("costco-pilot")
    for sc in proj.scenes:
        r = make_renderer(proj, sc, W, H, 3.5)
        vx1, vy1, vx2, vy2 = r.visual_bbox
        assert vx1 == int(round(W * 0.05))
        assert vx2 == int(round(W * 0.95))
        assert vis_top <= vy1 < vy2 <= vis_bot
        assert vy2 < cap_top, f"Scene {sc['id']} visual band overlaps caption band"
        im = r.frame(1.5)
        assert im.size == (W, H)
        for tb in r.text_boxes:
            tx1, ty1, tx2, ty2 = tb
            assert 0 <= tx1 < tx2 <= W, f"Scene {sc['id']} text box clipped horizontally: {tb}"
            assert 0 <= ty1 < ty2 <= cap_top, f"Scene {sc['id']} text box clipped vertically: {tb}"
