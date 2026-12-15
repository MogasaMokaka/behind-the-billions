# REPORT 07 — Behind the Billions Telegram channel (daily facts)

## 1. Summary
Phase 07 is complete. The verified facts bank (`btb/channel/bank.py`, `data/facts_bank.json`), 1080x1080 Pillow branded fact card generator with transparent cutout mascot badge (`btb/channel/card.py`), Telegram channel poster & `/published` video announcer (`btb/channel/poster.py`), and GitHub Actions daily scheduler (`.github/workflows/daily_channel.yml`, 18:00 `Africa/Dar_es_Salaam` = `15:00 UTC`) are all built, tested (68/68 passing), and dry-run verified with 3 sample posts and 1080x1080 cards.

## 2. What was built
- **Config**: Added `CHANNEL_ID=` to [.env.example](.env.example) and `CHANNEL_ID` to `ENV_KEYS` in [btb/config.py](btb/config.py) (kept `.env` secrets untouched).
- **Verified facts bank**: [btb/channel/bank.py](btb/channel/bank.py) + [data/facts_bank.json](data/facts_bank.json) — collects only `verified: true` facts from `projects/*/facts.json`, enforces a strict verified-only posting gate and duplicate prevention (`posted: true` + `posted_at`), drafts new `verified: false` facts via Gemini (`prompts/daily_facts.md`) when unposted facts < 14 for admin approval in the control bot (`bank_ok:` / `bank_no:` inline buttons). Seeded with the 3 confirmed FY2026 Costco facts from `NOTES_FOR_CLAUDE.md`.
- **1080x1080 branded fact card**: [btb/channel/card.py](btb/channel/card.py) — renders flat-2D 1080x1080 PNG cards in brand colours (`navy`, `navy_light`, `gold`, `green`, `white`) with company tag, bold headline, fact body, 1-line explanation, primary source line, and a `rembg`-cutout mascot corner badge (with a clean white-key fallback for lightweight CI runners without `rembg`).
- **Channel poster & new-video announcer**: [btb/channel/poster.py](btb/channel/poster.py) — `post_daily` (dry-run prints posts and saves 1080x1080 cards to `data/channel_cards/`), `post_new_video` (wired into `/published` to post video link + `thumb_A.png` + 1-line hook), and `test_channel_post` (posts and immediately deletes one test message).
- **Scheduler (GitHub Actions)**: [.github/workflows/daily_channel.yml](.github/workflows/daily_channel.yml) — scheduled at `0 15 * * *` UTC (= **18:00 Africa/Dar_es_Salaam**, UTC+3) plus manual `workflow_dispatch`.
  - **Why GitHub Actions instead of Windows Task Scheduler:** Jaqcus's PC is not always on at 18:00 EAT. Because `data/facts_bank.json` lives in the private GitHub repo, GitHub Actions runs reliably every single day even when the PC is powered off, posts 1 verified fact using repo secrets (`TELEGRAM_BOT_TOKEN`, `CHANNEL_ID`), and commits `data/facts_bank.json` back so no fact is ever posted twice.
- **CLI**: Added `python -m btb channel {build-bank,post,draft,test-post} [--count N] [--dry-run]` to [btb/cli.py](btb/cli.py).
- **Tests**: [tests/test_phase07.py](tests/test_phase07.py) — verifies unverified facts can never be posted, no duplicate posts, 1080x1080 card image dimensions, dry-run 3-post output, draft facts default to `verified: false`, and valid GitHub Actions cron config (`0 15 * * *`).

## 3. Every change in plain words
- Built `btb/channel/bank.py`, `btb/channel/card.py`, and `btb/channel/poster.py` for automated daily verified company-money facts and new-video announcements.
- During visual inspection of the first 1080x1080 card (`data/channel_cards/BF_COSTCO_01.png`), caught that the mascot corner badge showed a solid white square because it opened the raw PNG directly instead of the `rembg` cutout. Switched `_load_mascot_badge` to use `btb.render.layers.cutout` (with an automatic white-backdrop fallback for lightweight GitHub Actions runners) and visually re-verified a crisp transparent mascot cutout.
- Chose a GitHub Actions daily workflow (`.github/workflows/daily_channel.yml`) over Windows Task Scheduler so daily 18:00 EAT posts fire reliably even when Jaqcus's PC is off.
- Skipped the live channel test post because `CHANNEL_ID` is not yet set in `.env` (listed under "Needs Jaqcus").

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (68 passed)**.
- `.venv\Scripts\python -m btb channel post --count 3 --dry-run`: **PASS** — printed 3 formatted posts and generated 3 verified 1080x1080 cards in `data/channel_cards/BF_COSTCO_01..03.png` (visually verified).
- Live channel test post: **SKIPPED** (`CHANNEL_ID` is not set in `.env`).

## 5. Needs Jaqcus
- Add your public Telegram channel as `CHANNEL_ID=` in `.env` (e.g., `@BehindTheBillions` or `-100xxxxxxxxxx`), make sure `@BehindBillionsBot` is added as an Admin of that channel with permission to post/delete messages, and run:
  ```powershell
  .\.venv\Scripts\python.exe -m btb channel test-post
  ```
- In GitHub repo Settings → Secrets and variables → Actions, add `TELEGRAM_BOT_TOKEN` and `CHANNEL_ID` so the daily 18:00 EAT GitHub Actions workflow can post automatically while your PC is off.

## 6. Known issues / ideas for next phase
- Queue B (Phases 03–07) is complete. See `handoff/REPORT_FINAL.md` for the full end-to-end summary and open items for Claude's review.
