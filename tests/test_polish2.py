"""Phase Polish 2 tests — Steps 9, 10, 11."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from btb import brand_assets as BA
from btb import config as C
from btb import scenes as S
from btb.render import engine


def test_step9_brand_config_bug_head_and_channel_assets(tmp_path: Path):
    m = C.brand()["mascot"]
    assert m["name"] == "Detective Buck"
    assert m["catchphrase_open"]
    assert m["catchphrase_close"]

    assets = BA.export_channel_brand_assets(out_dir=tmp_path)
    with Image.open(assets["avatar_800"]) as im:
        assert im.size == (800, 800)
    with Image.open(assets["banner_2560x1440"]) as im:
        assert im.size == (2560, 1440)
    with Image.open(assets["telegram_avatar_640"]) as im:
        assert im.size == (640, 640)
    with Image.open(assets["watermark_150"]) as im:
        assert im.size == (150, 150)
    assert assets["bug_head"].is_file()


def test_step9_intro_outro_durations_corner_bug_and_coverage():
    assert 2.0 <= BA.INTRO_DURATION_S <= 3.0
    assert 5.0 <= BA.OUTRO_DURATION_S <= 8.0

    proj = S.load_project("costco-pilot")
    # Render intro & outro frames cleanly
    intro_im = BA.draw_case_intro_frame(proj, 1280, 720, 1.0)
    assert intro_im.size == (1280, 720)
    outro_im = BA.draw_case_outro_frame(proj, 1280, 720, 2.0)
    assert outro_im.size == (1280, 720)

    # Corner bug on long video: top-right, ~7% width, 70% opacity; NOT on Shorts
    timings = [{"id": proj.scenes[0]["id"], "start": 0.0, "end": 3.0}]
    src_long = engine.FrameSource(proj, [proj.scenes[0]], timings, 1920, 1080, 30)
    assert src_long.bug_box is not None
    bx1, by1, bx2, by2 = src_long.bug_box
    assert bx1 > 1920 * 0.85 and by1 < 1080 * 0.10
    assert abs((bx2 - bx1) - int(round(1920 * 0.07))) <= 2
    assert abs(src_long.bug_opacity - 0.70) < 0.01

    src_short = engine.FrameSource(proj, [proj.scenes[0]], timings, 1080, 1920, 30)
    assert src_short.bug_box is None

    # Coverage warning fires when mascot < 25% or section lacks mascot
    bad_data = {
        "sections": [{"id": "s01", "name": "Hook", "script": "Hi"}, {"id": "s02", "name": "Body", "script": "Body"}],
        "scenes": [
            {"id": "sc1", "section": "s01", "type": "title", "line": "Hi"},
            {"id": "sc2", "section": "s02", "type": "chart", "line": "Chart"},
            {"id": "sc3", "section": "s02", "type": "image", "line": "Img"},
            {"id": "sc4", "section": "s02", "type": "image", "line": "Img2"},
            {"id": "sc5", "section": "s02", "type": "image", "line": "Img3"},
        ],
    }
    warns = S.validate_warnings(bad_data)
    assert any("Mascot coverage low" in w for w in warns)
    assert any("has no mascot scene" in w for w in warns)


def test_step10_visual_fixes_counters_compare_dangling_and_overlap():
    from btb.captions.srt import chunk_long_captions
    from btb.render.scenes_draw import BigNumberScene, CompareScene
    from btb.shorts.pipeline import validate_shorts_no_overlap

    proj = S.load_project("costco-pilot")

    # Shorts counter finishes <= 0.6s; long counter <= 1.2s
    bn_sc = next(sc for sc in proj.scenes if sc["type"] == "bignumber")
    r_short = BigNumberScene(proj, bn_sc, 1080, 1920, 4.0)
    r_long = BigNumberScene(proj, bn_sc, 1920, 1080, 4.0)
    assert r_short.count_s <= 0.6
    assert r_long.count_s <= 1.2

    # Default compare colors: subject = gold, competitor = white (never red by default)
    cmp_sc = {
        "id": "sc_cmp", "section": "s01", "line": "Compare two stores.", "type": "compare",
        "compare": {"left": {"label": "Subject", "value": 10}, "right": {"label": "Competitor", "value": 20}},
    }
    rc = CompareScene(proj, cmp_sc, 1920, 1080, 4.0)
    assert rc.sides[0]["colour"] == C.rgb("gold")
    assert rc.sides[1]["colour"] == C.rgb("white")

    # Dangling words ("the", "of", "a") are not left at the end of a long caption line
    sent = "Costco keeps almost all of the money from yearly membership fees in the warehouse."
    words = [{"word": w, "start": i * 0.3, "end": (i + 1) * 0.3} for i, w in enumerate(sent.split())]
    chunks = chunk_long_captions(words, max_chars=36)
    for ch in chunks[:-1]:
        last_w = ch["text"].split()[-1].strip(".,!?;:").lower()
        assert last_w not in {"the", "a", "an", "of", "to", "in"}, f"Dangling word '{last_w}' in '{ch['text']}'"

    # No-overlap Shorts validator catches overlapping scenes & repeated fact_ids
    scenes_stub = [{"id": "sc1", "fact_ids": ["F01"]}, {"id": "sc2", "fact_ids": ["F02"]}, {"id": "sc3", "fact_ids": ["F01"]}]
    errs_ok = validate_shorts_no_overlap(
        [{"id": "short1", "scene_ids": ["sc1"]}, {"id": "short2", "scene_ids": ["sc2"]}],
        scenes_stub,
    )
    assert errs_ok == []
    errs_bad = validate_shorts_no_overlap(
        [{"id": "short1", "scene_ids": ["sc1", "sc2"]}, {"id": "short2", "scene_ids": ["sc2", "sc3"]}],
        scenes_stub,
    )
    assert len(errs_bad) >= 2
