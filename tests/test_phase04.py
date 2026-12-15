"""Phase 04 tests — Telegram control bot: admin filter, size guard, state, filename mapper, dry-run flow."""
from __future__ import annotations

from pathlib import Path

from btb.bot import dry_run as DRY
from btb.bot import helpers as H
from btb.bot import state as ST


def test_admin_only_filter():
    assert H.is_admin(123456, 123456) is True
    assert H.is_admin("123456", 123456) is True
    assert H.is_admin(999999, 123456) is False
    assert H.is_admin(None, 123456) is False
    assert H.is_admin(123456, None) is False


def test_file_size_guards(tmp_path: Path):
    ok, msg = H.check_download_size(5 * 1024 * 1024)
    assert ok and msg == ""

    ok_big, msg_big = H.check_download_size(25 * 1024 * 1024)
    assert not ok_big
    assert "20 MB" in msg_big

    small = tmp_path / "small.mp4"
    small.write_bytes(b"0" * 1024)
    ok_up, sz = H.check_upload_size(small)
    assert ok_up and sz == 1024


def test_image_and_audio_filename_mappers():
    assert H.map_image_filename("IMG01.png", "") == "IMG01.png"
    assert H.map_image_filename("photo.jpg", "img2") == "IMG02.png"
    assert H.map_image_filename("img_003.webp", "") == "IMG03.png"
    assert H.map_image_filename("thumb_bg_A.jpg", "") == "thumb_bg_A.png"
    assert H.map_image_filename("random.png", "hello") is None

    assert H.map_audio_filename("s01.m4a", "") == "s01.m4a"
    assert H.map_audio_filename("voice.ogg", "s3", default_ext=".ogg") == "s03.ogg"
    assert H.map_audio_filename("recording.mp3", "S02") == "s02.mp3"
    assert H.map_audio_filename("random.mp3", "") is None


def test_state_save_and_resume(tmp_path: Path):
    st = ST.mark_stage("demo-video", "scripted", root=tmp_path, topic="How X works")
    assert st["stage"] == "scripted"
    reloaded = ST.load_state("demo-video", root=tmp_path)
    assert reloaded["stage"] == "scripted"
    assert reloaded["topic"] == "How X works"
    assert ST.is_stage_done(reloaded, "researched") is True
    assert ST.is_stage_done(reloaded, "rendered") is False


def test_full_dry_run_bot_conversation(tmp_path: Path):
    res = DRY.run_dry_conversation(root=tmp_path)
    slug = res["slug"]
    assert res["final_stage"] == "rendered"
    assert len(res["messages"]) >= 10
    pdir = tmp_path / slug
    assert (pdir / "state.json").is_file()
    assert (pdir / "images" / "IMG01.png").is_file()
    assert (pdir / "audio" / "s01.m4a").is_file()
    assert (pdir / "build" / "plan.json").is_file()
