# Phase Telegram Release Report — Automated Channel Release Poster

## 1. Changes in Plain Words

### Step 1 — Release Pack per Episode (`btb/release.py`)
- Built [btb/release.py](file:///C:/Users/mokaka/behind-the%20billions/btb/release.py) with `build_release_pack(slug, thumb="A")` + CLI `python -m btb release pack <slug> [--thumb A|B|C]`, and wired it to run automatically at the end of every non-preview final render in [btb/render/pipeline.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/pipeline.py).
- Built the release pack for `costco-ep1` in `release/costco-ep1/`:
  - `thumb.jpg`: **174 KB** (Thumb A, limit ≤ 1 MB)
  - `teaser.mp4`: **7.83 MB** (69.07s sentence-end cut + 3s `"Full case on YouTube"` Buck end card, 1280×720 H.264 AAC `+faststart`, limit ≤ 20 MB)
  - `post.md`: **327 chars** (title, 2-line hook with figures, 3 key figures, `▶️ Watch the full case: {youtube_url}`, `#BehindTheBillions #Case001`, limit ≤ 900 chars)
- Updated `.gitignore` with `!release/*/teaser.mp4` so teaser clips are tracked in git for GitHub Actions while full renders remain ignored.

### Step 2 — Release Schedule & Telegram Bot Commands
- Created `release/schedule.yaml` (committed to git) storing `slug`, `case`, `title`, `youtube_url`, `publish_at` (converted from `Africa/Dar_es_Salaam` UTC+3 to UTC ISO-8601), `status` (`waiting_url | scheduled | posted`), and `failures`.
- Added 3 admin-only Telegram bot commands in [btb/bot/app.py](file:///C:/Users/mokaka/behind-the%20billions/btb/bot/app.py):
  - `/release <slug> <youtube_url> <YYYY-MM-DD> <HH:MM>` — schedules in Dar es Salaam time, commits `release/<slug>/` + `release/schedule.yaml`, pushes, and replies with an exact preview of the channel post.
  - `/releases` — lists all episodes with status and Dar es Salaam post time.
  - `/unrelease <slug>` — cancels a scheduled release and pushes.
- Enforced all 3 strict posting rules in `is_entry_due()`: never post without a valid `youtube_url`, never post before `publish_at`, never post the same slug twice.

### Step 3 & Step 4 — GitHub Actions Poster & Live Dry-Run Verification
- Created [.github/workflows/release_poster.yml](file:///C:/Users/mokaka/behind-the%20billions/.github/workflows/release_poster.yml) running every 30 minutes (`*/30 * * * *`) + manual `workflow_dispatch` (with `dry_run` toggle).
- Synced `TELEGRAM_CHANNEL_ID` and `ADMIN_CHAT_ID` into GitHub Actions repository secrets (alongside existing `TELEGRAM_BOT_TOKEN` and `CHANNEL_ID`).
- **Live dry-run verified:** Dispatched GitHub Actions run `#49748659150` with `dry_run=true` and a temporary due entry for `costco-ep1` — all steps passed green and delivered the `[DRY RUN]` thumbnail photo + caption + 7.83 MB teaser clip + link directly to Jaqcus's private Telegram chat.
- Reset `release/schedule.yaml` back to clean `waiting_url` for `costco-ep1` (no fake YouTube URL).

## 2. Test Results
- Added [tests/test_release.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_release.py) covering Dar es Salaam → UTC conversion, never-without-URL, never-before-time, never-twice, schedule/unrelease roundtrip, and actual `costco-ep1` release pack size/caption limits.
- Full test suite: **`pytest -q` → 114 passed, 0 failed**.

## 3. How Jaqcus Uses It (5-Line Guide)
1. Upload your finished video in **YouTube Studio**, pick a publish date/time (Dar es Salaam time), and copy the video's YouTube link.
2. Open `@BehindBillionsBot` in Telegram and send: `/release costco-ep1 <youtube_url> YYYY-MM-DD HH:MM` (the exact time you set in YouTube Studio).
3. Check the instant post preview the bot sends back; use `/releases` to see your queue or `/unrelease <slug>` to cancel.
4. Turn your PC off — **GitHub Actions** checks every 30 minutes and automatically posts the thumbnail + caption + teaser clip + YouTube link to your Telegram channel once the video goes live.
5. Each episode posts **once** and never before its scheduled time; if anything ever fails 3 times, the bot DMs you the error.
