"""Tests for PHASE_EP1_FINAL — no caption underline, >=40px caption-mascot gap,
real Buck only (no fallback silhouette), and no watermark in rendered frames."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from btb import config as C
from btb import scenes as S
from btb.captions import render as CAP_RENDER
from btb.render import engine as ENG
from btb.render import layers as LAY
from btb.render import pipeline as PIPE


def test_step3_captions_have_no_underline():
    words = [
        {"word": "Costco", "start": 0.0, "end": 0.5},
        {"word": "sells", "start": 0.5, "end": 1.0},
        {"word": "cheap", "start": 1.0, "end": 1.5},
    ]
    caps = CAP_RENDER.LongCaptions(words, 1920, 1080)
    # Render active word 0 and verify there is NO underline rectangle drawn below the glyph baseline
    im_hi = caps._render_chunk(0, 0)
    im_no = caps._render_chunk(0, None)
    assert im_hi.size == im_no.size
    # Bottom 3 rows inside the pill (below glyph descenders) must have ZERO gold highlight pixels
    arr = np.asarray(im_hi)
    bottom_strip = arr[-4:, :, :]
    gold_pixels = (
        (bottom_strip[:, :, 0] > 220)
        & (bottom_strip[:, :, 1] > 160)
        & (bottom_strip[:, :, 2] < 40)
        & (bottom_strip[:, :, 3] > 200)
    )
    assert int(gold_pixels.sum()) == 0, "Gold underline pixels found at bottom of caption pill"


def test_step4_captions_never_overlap_buck_in_mascot_scenes():
    proj = S.load_project("costco-ep1")
    mascot_scenes = [sc for sc in proj.scenes if sc.get("type") == "mascot"]
    assert len(mascot_scenes) >= 10

    W, H = 1920, 1080
    timings = [{"id": sc["id"], "start": i * 4.0, "end": (i + 1) * 4.0} for i, sc in enumerate(mascot_scenes)]
    words = PIPE._even_words_from_scenes(mascot_scenes, timings)
    caps = CAP_RENDER.LongCaptions(words, W, H)
    src = ENG.FrameSource(proj, mascot_scenes, timings, W, H, 30, captions=caps)

    for i, tm in enumerate(timings):
        t_mid = (tm["start"] + tm["end"]) * 0.5
        r = src.renderer(i)
        r.frame(t_mid - tm["start"])
        mbox = getattr(r, "mascot_box", None)
        assert mbox is not None, f"Mascot scene {mascot_scenes[i]['id']} missing mascot_box"
        cbox = caps.caption_box(t_mid, avoid_box=mbox)
        assert cbox is not None
        # Horizontal clearance must be >= 40 px at 1080p when vertically overlapping
        cx1, cy1, cx2, cy2 = cbox
        mx1, my1, mx2, my2 = mbox
        vert_overlap = not (cy2 < my1 or cy1 > my2)
        if vert_overlap:
            gap = max(mx1 - cx2, cx1 - mx2)
            assert gap >= 40, f"Caption overlaps or too close to Buck in {mascot_scenes[i]['id']}: gap={gap}px (cbox={cbox}, mbox={mbox})"


def test_step4_real_buck_only_missing_pose_raises(tmp_path: Path):
    class DummyProj:
        build = tmp_path / "build"
        def resolve_asset(self, rel):
            return None

    with pytest.raises(FileNotFoundError):
        LAY.mascot_image(DummyProj(), "mascot/pose_does_not_exist.png")


def test_step4_no_watermark_in_top_right_corner(tmp_path: Path):
    C.brand.cache_clear()
    assert C.watermark_enabled() is False

    pdir = tmp_path / "ep-nowm"
    pdir.mkdir(parents=True)
    (pdir / "scenes.json").write_text(json.dumps({
        "slug": "ep-nowm", "title": "No Watermark", "format": "long", "episode": 1,
        "sections": [{"id": "s01", "name": "Hook", "script": "Test.", "audio": "audio/s01.m4a"}],
        "scenes": [{"id": "sc001", "section": "s01", "line": "Test.", "type": "title", "text": "No watermark"}],
    }), encoding="utf-8")
    proj = S.load_project("ep-nowm", root=tmp_path)
    src = ENG.FrameSource(proj, proj.scenes, [{"id": "sc001", "start": 0.0, "end": 2.0}], 1280, 720, 30, captions=None)
    assert src.bug_img is None
    assert src.bug_box is None
    frame = src.frame(1.0)
    # Compare top-right corner against raw scene renderer output -> must be pixel-identical (no corner bug)
    raw_scene = src.renderer(0).frame(1.0)
    diff = np.abs(np.asarray(frame)[:140, -160:, :].astype(int) - np.asarray(raw_scene)[:140, -160:, :].astype(int)).sum()
    assert diff == 0, "Unexpected watermark pixels in top-right corner"
