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


def test_step2_shorts_symbols_instant_final_and_preview_naming(tmp_path: Path):
    from btb.gemini import steps as GSTEPS
    from btb.shorts import pipeline as SH

    # Symbol preservation: % must not be dropped from bignumber hooks
    hook = SH._punchy_hook_from_scene(
        {"type": "bignumber", "number": {"value": 50.6, "unit": "%", "label": "of business profit"}},
        1,
    )
    assert "%" in hook and "50.6" in hook

    # Preview Shorts have _preview in filename; final Shorts are 1080x1920 without _preview
    GSTEPS.run_make("sh-name", "How Spotify makes money", dry_run=True, root=tmp_path)
    res_prev = SH.generate_shorts("sh-name", dry_run=True, preview=True, root=tmp_path, quiet=True)
    res_final = SH.generate_shorts("sh-name", dry_run=True, preview=False, root=tmp_path, quiet=True)
    assert all("_preview.mp4" in s["output"] for s in res_prev["shorts"])
    assert all("_preview.mp4" not in s["output"] and s["resolution"] == [1080, 1920] for s in res_final["shorts"])
