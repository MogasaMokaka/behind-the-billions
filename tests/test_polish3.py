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


def test_step4_fast_entrances_line_chart_and_missing_images_gate(tmp_path: Path):
    import pytest
    from btb import gates as GATES
    from btb.charts.draw import LineChart
    from btb.gemini import steps as GSTEPS
    from btb.render import motion as M

    assert M.ENTRANCE_S <= 0.40
    assert M.POP_S <= 0.40
    assert M.BOUNCE_S <= 0.40

    lc = LineChart({"kind": "line", "title": "Trend", "labels": ["2024", "2025", "2026"],
                    "values": [10, 20, 30], "unit": "$B", "source": "10-K"}, 1920, 1080, 4.0)
    assert lc.draw_s <= 1.2

    # Missing scene images block final render unless --allow-missing-images
    GSTEPS.run_make("miss-img", "How Spotify makes money", dry_run=True, root=tmp_path)
    proj = S.load_project("miss-img", root=tmp_path)
    with pytest.raises(GATES.SafetyGateError):
        GATES.check_missing_images_gate(proj, preview=False, allow_missing_images=False, dry_run=False)
    GATES.check_missing_images_gate(proj, preview=True, allow_missing_images=False, dry_run=False)
    GATES.check_missing_images_gate(proj, preview=False, allow_missing_images=True, dry_run=False)
    assert "allow_missing_images" in (tmp_path / "miss-img" / "build" / "overrides.log").read_text(encoding="utf-8")


def test_step5_karaoke_word_spacing_matches_plain_text():
    from btb.captions.render import LongCaptions
    from btb.render.text import font_file, text_size

    W, H = 1920, 1080
    words = [
        {"word": "Costco", "start": 0.0, "end": 0.4},
        {"word": "keeps", "start": 0.4, "end": 0.8},
        {"word": "prices", "start": 0.8, "end": 1.2},
        {"word": "low.", "start": 1.2, "end": 1.6},
    ]
    caps = LongCaptions(words, W, H)
    lay = caps._layout_chunk(0)
    f = font_file(caps.font_path, caps.base_size)
    plain_w, _ = text_size("Costco keeps prices low.", f, caps.stroke)
    pill_inner_w = lay["pill_size"][0] - caps.pad_x * 2
    # Karaoke line width must match plain text width closely (within 15%)
    assert abs(pill_inner_w - plain_w) <= plain_w * 0.15, f"Karaoke width {pill_inner_w} vs plain {plain_w}"


def test_step6_thumbnail_prompts_appended_and_object_rendering(tmp_path: Path):
    from btb.gemini import steps as GSTEPS
    from btb.thumbs import compose as THUMBS

    GSTEPS.run_make("th-obj", "How Costco makes money", dry_run=True, root=tmp_path)
    ip_txt = (tmp_path / "th-obj" / "image_prompts.md").read_text(encoding="utf-8")
    assert "THUMB_OBJ_A.png" in ip_txt
    assert "THUMB_BG_A.png" in ip_txt

    res = THUMBS.generate_thumbnails("th-obj", root=tmp_path)
    assert len(res["thumbnails"]) == 3
