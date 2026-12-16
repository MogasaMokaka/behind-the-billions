"""Phase 06 tests — Orchestrator state machine & resume, tracking CSV, stats, backup, clean."""
from __future__ import annotations

from pathlib import Path

from btb import orchestrator as ORCH
from btb import tracking as TR
from btb.bot import state as ST


def test_orchestrator_full_dry_run_and_idempotent_resume(tmp_path: Path):
    res1 = ORCH.run_pipeline("demo-full", topic="How IKEA makes money", dry_run=True, root=tmp_path, quiet=True)
    assert res1["stage"] == "thumbs_done"
    assert "researched" in res1["executed"]
    assert "thumbs_done" in res1["executed"]
    assert (tmp_path / "demo-full" / "out" / "thumbs" / "thumbs_small.png").is_file()

    # Re-running without --force skips all already-completed stages
    res2 = ORCH.run_pipeline("demo-full", dry_run=True, root=tmp_path, quiet=True)
    assert res2["stage"] == "thumbs_done"
    assert res2["executed"] == []


def test_orchestrator_resumes_after_simulated_crash(tmp_path: Path):
    # Simulate a crash right after `scripted`
    ORCH.run_pipeline("crash-test", topic="How LEGO makes money", dry_run=True, root=tmp_path, quiet=True)
    st = ST.load_state("crash-test", root=tmp_path)
    st["stage"] = "scripted"
    st["completed_stages"] = ["topic", "researched", "scripted"]
    ST.save_state("crash-test", st, root=tmp_path)

    res = ORCH.run_pipeline("crash-test", dry_run=True, root=tmp_path, quiet=True)
    assert "researched" not in res["executed"]
    assert "scripted" not in res["executed"]
    assert "rendered" in res["executed"]
    from btb import config as C
    if C.shorts_enabled():
        assert "shorts_done" in res["executed"]
    else:
        assert "shorts_done" not in res["executed"]
    assert "thumbs_done" in res["executed"]
    assert res["stage"] == "thumbs_done"


def test_tracking_csv_and_stats_calculation(tmp_path: Path):
    csv_path = tmp_path / "tracking.csv"
    TR.upsert_row("vid-1", {
        "title": "Video One",
        "publish_date": "2026-12-01",
        "url": "https://youtu.be/111",
        "ctr": "7.5",
        "retention_30s_pct": "68.0",
        "subs_gained": "250",
        "watch_hours_total": "1200.5",
    }, csv_path=csv_path)
    TR.upsert_row("vid-2", {
        "title": "Video Two",
        "publish_date": "2026-12-08",
        "url": "https://youtu.be/222",
        "ctr": "4.2",
        "retention_30s_pct": "54.0",
        "subs_gained": "150",
        "watch_hours_total": "800.5",
    }, csv_path=csv_path)

    rows = TR.read_rows(csv_path)
    assert len(rows) == 2
    stats = TR.compute_stats(csv_path)
    assert stats["subs_total"] == 400
    assert stats["subs_pct"] == 40.0
    assert stats["watch_hours_total"] == 2001.0
    assert stats["best_ctr"] == ("vid-1", 7.5)
    assert stats["worst_ctr"] == ("vid-2", 4.2)
    assert stats["best_retention_30s"] == ("vid-1", 68.0)
    assert stats["worst_retention_30s"] == ("vid-2", 54.0)


def test_backup_copy_and_clean_published_only(tmp_path: Path):
    proj_root = tmp_path / "projects"
    backup_root = tmp_path / "backup"
    csv_path = tmp_path / "tracking.csv"

    ORCH.run_pipeline("pub-test", topic="How Costco makes money", dry_run=True, root=proj_root, quiet=True)
    # Buffer should contain pub-test before publishing
    buf = TR.get_buffer(root=proj_root)
    assert any(p["slug"] == "pub-test" for p in buf)

    # Clean must refuse before published
    refusal = ORCH.clean_project("pub-test", root=proj_root, confirmed=True)
    assert "Refusing" in refusal

    # Mark published -> triggers backup to Published/<slug>/
    pub = ORCH.mark_published("pub-test", "https://youtu.be/abc", root=proj_root, dry_run=True,
                              csv_path=csv_path, backup_dir=backup_root)
    assert pub["backup"]["ok"] is True
    assert (backup_root / "Published" / "pub-test" / "scenes.json").is_file()
    assert (backup_root / "Published" / "pub-test" / "out" / "thumbs" / "thumbs_small.png").is_file()

    # Archive=move deletes build/ immediately on published; clean_project also works if build/ is recreated later
    assert not (proj_root / "pub-test" / "build").exists()
    (proj_root / "pub-test" / "build").mkdir()
    msg = ORCH.clean_project("pub-test", root=proj_root, confirmed=True)
    assert "Deleted" in msg
    assert not (proj_root / "pub-test" / "build").exists()
