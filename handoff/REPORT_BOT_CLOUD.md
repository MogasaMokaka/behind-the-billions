# Phase Bot Cloud Report — 24/7 Cloudflare Worker + Hidden Windows PC Worker

## 1. Diagnosis (Step 1)
- **Cloudflare `wrangler`:** Installed (`4.173.1`) and already authenticated (`Mokakamogasa4@gmail.com's Account`, permissions include `workers (write)` and `d1 (write)`). No browser login needed.
- **GitHub Actions secrets:** `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL_ID`, `CHANNEL_ID`, and `ADMIN_CHAT_ID` all present.
- **`gems\` folder:** Present locally and synced to `G:\My Drive\BehindTheBillions\Assets\gems\`.

## 2. What Was Built & Deployed

### Step 2 — Cloudflare Worker `btb-bot` (`cloud/worker/`)
- Created D1 database `btb-bot-db` (`4ec75dba-ae2d-4f02-b3d9-9b0652e59fdf`, Free Plan) and initialized 3 tables (`jobs`, `heartbeat`, `state`) via [schema.sql](file:///C:/Users/mokaka/behind-the%20billions/cloud/worker/schema.sql).
- Deployed TypeScript Worker [index.ts](file:///C:/Users/mokaka/behind-the%20billions/cloud/worker/src/index.ts) + [wrangler.toml](file:///C:/Users/mokaka/behind-the%20billions/cloud/worker/wrangler.toml) to:
  **`https://btb-bot.f1-telegram-bot-worker.workers.dev`**
- Uploaded all 5 Worker secrets via `wrangler secret put` (never committed): `TELEGRAM_BOT_TOKEN`, `OWNER_CHAT_ID`, `WEBHOOK_SECRET`, `PC_WORKER_KEY`, `GITHUB_TOKEN`. Saved `CLOUD_WORKER_URL`, `WEBHOOK_SECRET`, and `PC_WORKER_KEY` into local `.env`.
- **Instant cloud commands (work 24/7 when PC is off):** `/start`, `/help`, `/status` (PC online/offline < 2 min, buffer count, last 5 jobs), `/queue`, `/cancel <id>`, `/releases`, `/release <slug> <url> <YYYY-MM-DD> <HH:MM>`, `/unrelease <slug>` (edits `release/schedule.yaml` via GitHub API with commit `release: ...`).
- **Queued PC commands:** `/pullimages`, `/usescript`, `/render`, `/build`, `/thumbs`, `/clean`, inline button taps (`callback_query`), etc. Replies `"🖥️ PC is offline. Queued (job #N), will run when it's back on."` when PC heartbeat is > 2 min old.
- **PC Worker HTTP API (`X-PC-Key`):** `GET /pc/next` (atomic claim, 1 job at a time, re-queues stale running jobs after 30 min without heartbeat), `POST /pc/done`, `POST /pc/heartbeat`, `POST /pc/notify`.

### Step 3 & Step 6 — PC Worker (`btb/worker.py`) & Emergency Polling Fallback
- Built [btb/worker.py](file:///C:/Users/mokaka/behind-the%20billions/btb/worker.py) (`python -m btb worker`): sends heartbeat every 60 s (with ready buffer count), polls `/pc/next` every 10 s, reuses existing BTB handlers (`drive.pull_inbox_images`, `script_import.import_claude_script`, `render.pipeline.render_project`, `thumbs.compose.generate_thumbnails`, `orchestrator.clean_project`, button callbacks), sends media directly via Telegram Bot API, logs to `logs/worker.log` (5 MB rotating), and auto-recovers with 30 s backoff.
- **Emergency polling fallback (Step 6):**
  - Switch to local polling: `python -m btb bot --polling` (calls `deleteWebhook` first, then polls).
  - Switch back to 24/7 Cloud Worker: `python -m btb cloud webhook-on`.

### Step 4 — Auto-Start on Windows (Hidden)
- Created [start_worker.vbs](file:///C:/Users/mokaka/behind-the%20billions/start_worker.vbs) (runs `.venv\Scripts\pythonw.exe -m btb worker` completely hidden, logging to `logs/worker.log`).
- Added Startup shortcut: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\BehindTheBillionsWorker.lnk` (the single approved outside-project change).
- Created [start_worker.bat](file:///C:/Users/mokaka/behind-the%20billions/start_worker.bat) (visible debug window) and updated [start_bot.bat](file:///C:/Users/mokaka/behind-the%20billions/start_bot.bat) as the emergency polling fallback launcher.

### Step 5 — End-to-End Dry Run & Live Webhook Switch
- Verified against the deployed Worker:
  - Wrong `X-Telegram-Bot-Api-Secret-Token` → **`401`**
  - Wrong `X-PC-Key` → **`401`**
  - Non-owner chat ID → silently ignored (`200`, no job created)
  - Offline `/status`, `/queue`, `/pullimages costco-ep1` → queued in D1, claimed & completed by PC worker (sent contact sheet to Telegram), post-worker `/status` showed `🟢 PC Worker: ONLINE`.
- Stopped the old polling bot, ran `python -m btb cloud webhook-on` → verified `Webhook ON -> https://btb-bot.f1-telegram-bot-worker.workers.dev/webhook (pending=0)`, and started the live PC worker daemon.

## 3. Test Results
- Added [tests/test_bot_cloud.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_bot_cloud.py) covering Worker auth/owner/heartbeat/stale-requeue logic, PC worker handler reuse, and startup artifacts.
- Full test suite: **`pytest -q` → 117 passed, 0 failed**.

## 4. How Jaqcus Uses It
1. **Message `@BehindBillionsBot` anytime (24/7, phone or PC):** `/status`, `/queue`, `/releases`, `/release …`, and `/unrelease …` answer instantly even when your PC is turned off.
2. **Send heavy commands anytime:** `/pullimages <slug>`, `/usescript <slug>`, `/render <slug>`, `/thumbs <slug>` — if your PC is on, it starts within 10 seconds; if your PC is off, it queues and runs automatically the next time you log into Windows (completely hidden, no terminal window).
3. **Debug / logs:** Check `logs/worker.log` or double-click `start_worker.bat` to watch live logs.
4. **Emergency fallback:** If Cloudflare is ever down, run `python -m btb bot --polling` (or `start_bot.bat`), and switch back with `python -m btb cloud webhook-on`.
