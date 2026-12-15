# REPORT 06 — Full pipeline, tracking, backup, hardening

## 1. Summary
Phase 06 is complete. The resumable/idempotent pipeline orchestrator (`btb/orchestrator.py`), buffer view & YouTube Studio tracking CSV + stats (`btb/tracking.py`), `BACKUP_DIR` backup and published-only cache cleanup, rotating file logging (`btb/logging_setup.py`), enhanced `doctor` health checks (`btb/doctor.py`), and updated plain-English `README.md` are all built, tested (63/63 passing), and verified end-to-end with `python -m btb run demo-phase06 --dry-run`.

## 2. What was built
- **Orchestrator, backup & cleanup**: [btb/orchestrator.py](btb/orchestrator.py) — full 11-stage resumable, idempotent state machine (`topic → researched → scripted → script_approved → images_ready → voice_ready → aligned → rendered → shorts_done → thumbs_done → published`), skips finished stages unless `--force`, copies final outputs/scripts/audio/images to `BACKUP_DIR` on `/published` (skips with a clear warning if unset), and refuses to delete `build/` caches unless a project is `published` and confirmed.
- **Buffer & YouTube Studio tracking**: [btb/tracking.py](btb/tracking.py) — manages `data/tracking.csv` with all 15 specified columns, `/buffer` + `python -m btb buffer` (goal: 3 ready videos), `/track <slug>` interactive bot prompt + `python -m btb stats` tracking progress toward **1,000 subs + 8,000 watch hours** plus best/worst CTR and 30 s retention.
- **Rotating logging**: [btb/logging_setup.py](btb/logging_setup.py) — writes rotating logs to `logs/btb.log` (2 MB × 5 backups, `logs/` added to `.gitignore`) and formats step errors with the failing step and exact retry command.
- **Health checks**: [btb/doctor.py](btb/doctor.py) — added free disk space check (`>= 2 GB`), live `gemini-3.5-flash-lite` API check (skipped in `--dry-run`), and live Telegram bot `getMe` check (skipped in `--dry-run`).
- **CLI & Docs**: Added `run`, `buffer`, `published`, `stats`, and `clean` commands to [btb/cli.py](btb/cli.py) and rewrote [README.md](README.md) with the complete weekly workflow in plain steps for Jaqcus.
- **Tests**: [tests/test_phase06.py](tests/test_phase06.py) — tests full dry-run `run` from topic to thumbs, idempotent re-run skipping, resume after a simulated crash mid-pipeline, tracking CSV read/write, stats calculation, `BACKUP_DIR` backup copy to a temp directory, and published-only `clean` guard.

## 3. Every change in plain words
- Built `btb/orchestrator.py` so both the CLI (`python -m btb run <slug>`) and Telegram bot share the same resumable 11-stage state machine in `state.json`.
- Wired `BACKUP_DIR` into `mark_published` and `backup_project` so published projects automatically back up `out/`, scripts, `audio/`, and `images/` to Jaqcus's Google Drive folder (or skip cleanly with a warning if `BACKUP_DIR` is not yet set in `.env`).
- Added `data/tracking.csv` and `python -m btb stats` / `/track <slug>` to monitor weekly watch hours and progress toward 1,000 subscribers and 8,000 watch hours.
- Added rotating file logs in `logs/btb.log` and upgraded `btb doctor` to verify disk space, ffmpeg version, live Gemini API, and live Telegram bot token.
- Updated `README.md` with clear step-by-step weekly instructions and CLI reference.

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (63 passed)**.
- `.venv\Scripts\python -m btb run demo-phase06 --topic "How LEGO makes money" --dry-run`: **PASS** (ran cleanly from `topic` through `thumbs_done`).
- `.venv\Scripts\python -m btb doctor --dry-run`: **PASS** (all required checks pass; 52.2 GB free disk space; ffmpeg 9.1).
- `.venv\Scripts\python -m btb stats`: **PASS**.

## 5. Needs Jaqcus
- Set `BACKUP_DIR=` in `.env` (e.g., your Google Drive for Desktop folder path) whenever you want automatic backups after `/published`.

## 6. Known issues / ideas for next phase
- `mark_published` already calls `btb.channel.poster.post_new_video` when available, so Phase 07's channel announcer plugs in seamlessly.
