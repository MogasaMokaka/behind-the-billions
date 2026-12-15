# PHASE 06 — Full pipeline, tracking, backup, hardening

**Read `PROJECT_BRIEF.md` first.** Full permission to run every step yourself without asking. Fix anything else you find broken and list every change in plain words in your report.

## Tasks
1. **Orchestrator**: one state machine for a video: `topic → researched → scripted → script_approved → images_ready → voice_ready → aligned → rendered → shorts_done → thumbs_done → published`. Each step is resumable and idempotent (re-running a finished step skips it unless `--force`). Both CLI (`python -m btb run <slug>`) and the bot use it.
2. **Buffer view**: `/buffer` in the bot and `python -m btb buffer` list finished-but-unpublished videos (goal: keep 3 ready). `/published <slug> <youtube_url>` marks one published.
3. **Tracking sheet**: `data/tracking.csv` with columns: slug, title, publish_date, url, views_48h, views_7d, ctr, avg_view_duration, retention_30s_pct, end_screen_ctr, shorts_views, shorts_to_long_clicks, subs_gained, watch_hours_total, notes. Bot command `/track <slug>` asks for each number in turn (Jaqcus copies them from YouTube Studio) and saves them. `python -m btb stats` prints a summary: weekly watch hours and progress toward **1,000 subs + 8,000 watch hours**, best/worst videos by CTR and retention.
4. **Backup**: after `published`, copy the project's final outputs, scripts, audio and images into `BACKUP_DIR` from `.env` (Jaqcus will point this at his Google Drive for desktop folder). Skip with a warning if not set.
5. **Cleanup**: `python -m btb clean <slug>` deletes `build/` caches for published projects to save disk space (asks for confirmation in CLI; in the bot, a confirm button).
6. **Logging**: rotating log files in `logs/`; every error message tells which step failed and how to retry.
7. **Health**: `doctor` now also checks the Gemini key works (one tiny call, skipped in dry-run), the bot token is valid, disk space, and ffmpeg version.
8. **Docs**: update README with the full weekly workflow in plain steps for Jaqcus.

## Tests
- State machine transitions + resume after a simulated crash, tracking CSV write/read, stats calculation, backup copy with a temp dir.

## Gate
- `pytest` passes; a full dry-run `run` of a demo project goes from topic to thumbs without errors.
- Fix all errors, commit + push, write `handoff/REPORT_06.md`, continue to Phase 07.
