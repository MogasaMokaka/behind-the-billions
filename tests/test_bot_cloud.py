"""Tests for PHASE_BOT_CLOUD — Worker TS auth/owner/heartbeat checks, PC worker job execution
reusing existing handlers, and webhook/polling fallback."""
from __future__ import annotations

import json
from pathlib import Path

from btb import worker as WKR


def test_worker_source_enforces_secrets_owner_and_stale_requeue():
    src = Path("cloud/worker/src/index.ts").read_text(encoding="utf-8")
    # Secret header checks return 401
    assert "X-Telegram-Bot-Api-Secret-Token" in src
    assert "X-PC-Key" in src
    assert "status: 401" in src
    # Owner-only guard
    assert "chatId !== ownerId" in src
    # Heartbeat online window (< 2 min) & stale running job re-queue (> 30 min)
    assert "PC_ONLINE_WINDOW_MS = 2 * 60 * 1000" in src
    assert "STALE_JOB_WINDOW_MS = 30 * 60 * 1000" in src
    assert "requeueStaleJobs" in src
    # Atomic claim
    assert "UPDATE jobs SET status = 'running'" in src


def test_pc_worker_reuses_existing_handlers(tmp_path: Path, monkeypatch):
    # 1. Test /clean job reuses orchestrator.clean_project (refuses unpublished)
    pdir = tmp_path / "ep-wk"
    pdir.mkdir(parents=True)
    status, msg = WKR.execute_job({"id": 1, "command": "clean", "args": "ep-wk"}, root=tmp_path, send_media=False)
    assert status == "done"
    assert "Refusing" in msg

    # 2. Test /pullimages job reuses drive.pull_inbox_images
    fake_drive = tmp_path / "Drive"
    (pdir / "scenes.json").write_text(json.dumps({
        "slug": "ep-wk", "title": "WK", "format": "long", "episode": 1,
        "sections": [{"id": "s01", "name": "Hook", "script": "Hi.", "audio": "audio/s01.m4a"}],
        "scenes": [{"id": "sc001", "section": "s01", "line": "Hi.", "type": "image", "assets": {"background": "images/IMG01.png"}}],
    }), encoding="utf-8")
    inbox = fake_drive / "Inbox" / "ep-wk"
    inbox.mkdir(parents=True)
    from PIL import Image
    Image.new("RGB", (64, 36), (10, 20, 30)).save(inbox / "img01.png")

    monkeypatch.setenv("BACKUP_DIR", str(fake_drive))
    notes: list[str] = []
    status2, msg2 = WKR.execute_job(
        {"id": 2, "command": "pullimages", "args": "ep-wk"},
        root=tmp_path,
        notify=notes.append,
        send_media=False,
    )
    assert status2 == "done"
    assert any("started" in n.lower() for n in notes)
    assert (pdir / "images" / "IMG01.png").is_file()

    # 3. Unsupported command returns failed cleanly
    status3, msg3 = WKR.execute_job({"id": 3, "command": "nonexistent_cmd", "args": ""}, root=tmp_path, send_media=False)
    assert status3 == "failed"
    assert "Unsupported" in msg3


def test_startup_artifacts_exist():
    assert Path("start_worker.vbs").is_file()
    assert Path("start_worker.bat").is_file()
    assert Path("cloud/worker/wrangler.toml").is_file()
    assert Path("cloud/worker/schema.sql").is_file()
