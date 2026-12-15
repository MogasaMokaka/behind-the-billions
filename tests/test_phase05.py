"""Phase 05 tests — Shorts (30-45 s, 1080x1920, safe zones) and Thumbnails (1280x720, text fit)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from btb import config as C
from btb.captions.render import ShortsCaptions
from btb.gemini import steps as GSTEPS
from btb.shorts import pipeline as SHORTS
from btb.thumbs import compose as THUMBS


def test_shorts_pick_and_dry_run_duration_and_resolution(tmp_path: Path):
    GSTEPS.run_make("demo-shorts", "How Spotify makes money", dry_run=True, root=tmp_path)
    res = SHORTS.generate_shorts("demo-shorts", dry_run=True, preview=False, root=tmp_path, quiet=True)
    assert 3 <= len(res["shorts"]) <= 4
    for s in res["shorts"]:
        assert 30.0 <= s["duration"] <= 45.0, f"Short duration {s['duration']} outside 30-45s"
        assert s["resolution"] == [1080, 1920]
    posting = Path(res["posting_md"])
    assert posting.is_file()
    txt = posting.read_text(encoding="utf-8")
    assert "Related Video" in txt


def test_shorts_captions_inside_safe_zone():
    W, H = 1080, 1920
    words = [
        {"word": "Costco", "start": 0.0, "end": 0.4},
        {"word": "membership", "start": 0.4, "end": 0.9},
        {"word": "fees", "start": 0.9, "end": 1.3},
        {"word": "make", "start": 1.3, "end": 1.6},
        {"word": "billions", "start": 1.6, "end": 2.1},
    ]
    caps = ShortsCaptions(words, W, H)
    for t in (0.1, 0.5, 1.0, 1.7):
        box = caps.caption_box(t)
        assert box is not None
        x1, y1, x2, y2 = box
        # Safe zone: keep clear of right 15% (x <= 0.85*W) and bottom 20% (y <= 0.80*H)
        assert 0 <= x1 < x2 <= int(W * 0.85), f"Caption X {x1}..{x2} intrudes into right UI zone"
        assert int(H * 0.10) <= y1 < y2 <= int(H * 0.80), f"Caption Y {y1}..{y2} intrudes into bottom/top UI zone"


def test_thumbnails_size_contact_sheet_and_no_text_clipping(tmp_path: Path):
    GSTEPS.run_make("demo-thumbs", "How Spotify makes money", dry_run=True, root=tmp_path)
    res = THUMBS.generate_thumbnails("demo-thumbs", root=tmp_path)
    assert len(res["thumbnails"]) == 3
    for var in res["variants"]:
        p = Path(var["path"])
        assert p.is_file()
        with Image.open(p) as im:
            assert im.size == (1280, 720)
        x1, y1, x2, y2 = var["text_box"]
        assert 0 <= x1 < x2 <= 1280, f"Text clipped horizontally: {var['text_box']}"
        assert 0 <= y1 < y2 <= 720, f"Text clipped vertically: {var['text_box']}"
    sheet = Path(res["contact_sheet"])
    assert sheet.is_file()
    with Image.open(sheet) as sh_im:
        assert sh_im.width >= 3 * 320
        assert sh_im.height >= 180
