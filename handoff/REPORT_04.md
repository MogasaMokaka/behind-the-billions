# REPORT 04 — Telegram control bot

## 1. Summary
Phase 04 is complete. The async `python-telegram-bot` control panel (`btb/bot/app.py`), persistent per-project state (`btb/bot/state.py`), admin/size/filename/compression helpers (`btb/bot/helpers.py`), offline dry-run conversation simulator (`btb/bot/dry_run.py`), and auto-restarting launcher (`run_bot.ps1`) are all built, tested (56/56 passing), dry-run verified (41 messages end-to-end), and live-verified with an online ping via `@BehindBillionsBot`.

## 2. What was built
- **Persistent state**: [btb/bot/state.py](btb/bot/state.py) — saves/loads `projects/<slug>/state.json` and `data/bot_active.json` across restarts, tracking stage, expected/received images and audio sections, mismatches, and pending actions.
- **Helpers**: [btb/bot/helpers.py](btb/bot/helpers.py) — strict `ADMIN_CHAT_ID` filter, 20 MB download / 50 MB upload guards, flexible image (`IMG01.png`, `img1`, `thumb_bg_A.png`) and audio (`s01.m4a`, `s1`) filename/caption mappers, message chunker (< 3800 chars), and `ffmpeg` 720p/480p Telegram preview compressor.
- **Control bot**: [btb/bot/app.py](btb/bot/app.py) — full async workflow (`/new` with inline topic buttons + "More ideas", script & fact verification buttons, `image_prompts.md` delivery + image intake + `/skipimages`, voice section intake with voice-note quality warning, `faster-whisper` alignment & mismatch re-record/accept loop, final render + preview/SRT/titles/description delivery, plus `/status`, `/projects`, `/resume`, `/cancel`, `/help`, and hooks for Phase 05–07 actions). Heavy tasks run in background worker threads so the bot remains responsive and reports failures in plain words.
- **Offline dry-run simulator**: [btb/bot/dry_run.py](btb/bot/dry_run.py) — `FakeBot` + `DryRunClient` walking the entire weekly flow from unauthorized-user check and `/new` through `rendered` with zero real messages.
- **Launcher & CLI**: [run_bot.ps1](run_bot.ps1) (activates `.venv` and restarts on crash) and `python -m btb bot [--dry-run] [--ping]` in [btb/cli.py](btb/cli.py).
- **Tests**: [tests/test_phase04.py](tests/test_phase04.py) — 5 tests covering admin-only filtering, file size guards, image/audio filename mapping, state save/resume, and a full dry-run conversation.

## 3. Every change in plain words
- Built the complete Telegram control-panel bot so Jaqcus can run the weekly video workflow from his phone.
- Enforced strict `ADMIN_CHAT_ID` checks on every command, callback, file, and text handler so non-admin users are silently ignored.
- Added 20 MB download and 50 MB upload size guards plus automatic 720p/480p preview compression for Telegram while keeping full-quality 1080p renders on disk.
- Added `run_bot.ps1` so the bot auto-restarts after any crash, and added `--ping` to verify bot connectivity cleanly.

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (56 passed)**.
- `.venv\Scripts\python -m btb bot --dry-run`: **PASS** (`how-spotify-makes-money`: 41 messages, final stage `rendered`, unauthorized user silently ignored).
- `.venv\Scripts\python -m btb bot --ping`: **PASS** — sent `"Behind the Billions bot is online ✅"` to `ADMIN_CHAT_ID` via `@BehindBillionsBot` (`message_id=45`) and exited cleanly.

## 5. Needs Jaqcus
- Run `.\run_bot.ps1` whenever you want the control-panel bot online on your PC.
- Telegram bot token (`@BehindBillionsBot`) and `ADMIN_CHAT_ID` are already set and verified.

## 6. Known issues / ideas for next phase
- Phase 05 will wire the "Make Shorts" and "Make Thumbnails" inline buttons (already stubbed in `btb/bot/app.py`) to the real vertical Shorts and Pillow thumbnail generators.
