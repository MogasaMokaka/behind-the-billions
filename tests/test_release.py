"""Tests for PHASE_TELEGRAM_RELEASE — schedule EAT->UTC parsing, strict posting gates
(never before time, never without URL, never twice), teaser <= 20 MB, caption <= 900 chars."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from btb import release as REL


def test_dar_es_salaam_to_utc_conversion():
    # Africa/Dar_es_Salaam is UTC+3 (no DST): 18:00 EAT == 15:00 UTC
    assert REL.parse_eat_to_utc("2026-12-20", "18:00") == "2026-12-20T15:00:00Z"
    assert REL.parse_eat_to_utc("2026-12-20", "01:30") == "2026-12-19T22:30:00Z"


def test_strict_release_posting_rules():
    now = datetime(2026, 12, 20, 15, 0, 0, tzinfo=timezone.utc)

    # 1. Never post without a youtube_url
    no_url = {"slug": "ep1", "youtube_url": "", "publish_at": "2026-12-20T14:00:00Z", "status": "scheduled"}
    assert REL.is_entry_due(no_url, now_utc=now) is False

    # 2. Never post before publish_at
    future = {"slug": "ep1", "youtube_url": "https://youtu.be/abc", "publish_at": "2026-12-20T15:30:00Z", "status": "scheduled"}
    assert REL.is_entry_due(future, now_utc=now) is False

    # 3. Never post the same slug twice (status == 'posted')
    posted = {"slug": "ep1", "youtube_url": "https://youtu.be/abc", "publish_at": "2026-12-20T14:00:00Z", "status": "posted"}
    assert REL.is_entry_due(posted, now_utc=now) is False

    # 4. Due when scheduled + valid URL + publish_at <= now
    due = {"slug": "ep1", "youtube_url": "https://youtu.be/abc", "publish_at": "2026-12-20T15:00:00Z", "status": "scheduled"}
    assert REL.is_entry_due(due, now_utc=now) is True


def test_schedule_and_unrelease_roundtrip(tmp_path: Path):
    sp = tmp_path / "schedule.yaml"
    entry = REL.schedule_release("costco-ep1", "https://youtu.be/demo123", "2026-12-25", "18:00", schedule_path=sp)
    assert entry["publish_at"] == "2026-12-25T15:00:00Z"
    assert entry["status"] == "scheduled"
    assert len(REL.load_schedule(sp)) == 1
    assert REL.unrelease("costco-ep1", schedule_path=sp) is True
    assert REL.load_schedule(sp) == []


def test_costco_ep1_release_pack_size_and_caption_limits():
    rdir = REL.RELEASE_DIR / "costco-ep1"
    thumb = rdir / "thumb.jpg"
    teaser = rdir / "teaser.mp4"
    post = rdir / "post.md"
    assert thumb.is_file() and thumb.stat().st_size <= REL.MAX_THUMB_BYTES
    assert teaser.is_file() and teaser.stat().st_size <= REL.MAX_TEASER_BYTES
    assert post.is_file()
    cap = REL.render_post_caption("costco-ep1", "https://youtu.be/example123")
    assert len(cap) <= REL.MAX_CAPTION_CHARS
    assert "https://youtu.be/example123" in cap
    assert "#BehindTheBillions" in cap and "#Case001" in cap
