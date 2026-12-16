# PHASE_BOT_CLOUD — Bot always online (Cloudflare Worker) + PC worker that runs automatically

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, installs, `wrangler` deploys, Cloudflare and GitHub setup, Telegram webhook changes, bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Jaqcus approves adding ONE Windows startup entry for the PC worker (Step 4). Still ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on. Everything must stay on free plans ($0).

## Goal
- @BehindBillionsBot answers **24/7**, even when the PC is off: a free Cloudflare Worker receives Telegram updates (webhook).
- Light commands are answered by the Worker directly.
- Heavy commands (render, pull images, TTS, script import) become **jobs** in a queue. The PC worker picks them up whenever the PC is on, runs them, and reports back in Telegram. If the PC is off, the bot says: "🖥️ PC is offline. Queued, will run when it's back on."
- The PC worker starts automatically at Windows login, hidden (no terminal window).

## Step 1 — Check accounts (read-only first)
1. Check whether `wrangler` is installed and logged in (`npx wrangler whoami`). If not, install it and run `npx wrangler login` (Jaqcus clicks Allow once in the browser), then continue.
2. Check that GitHub repo secrets have `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL_ID` and Jaqcus's chat id.
3. Write what you found in the report under "Diagnosis".

## Step 2 — Cloudflare Worker `btb-bot`
- Folder `cloud/worker/` (TypeScript, wrangler.toml). Free plan only.
- Storage: **Cloudflare D1** (free) with tables:
  - `jobs` (id, command, args, status `queued|running|done|failed`, created_at, started_at, finished_at, result_text)
  - `heartbeat` (pc_last_seen)
  - `state` (key/value for small status info)
- Secrets (via `wrangler secret put`):
  - `TELEGRAM_BOT_TOKEN`, `OWNER_CHAT_ID`
  - `WEBHOOK_SECRET` (random, checked against Telegram's `X-Telegram-Bot-Api-Secret-Token` header)
  - `PC_WORKER_KEY` (random, shared with the PC worker in `.env`)
- Only `OWNER_CHAT_ID` may use commands; ignore everyone else silently.
- **Worker answers directly (no PC needed):**
  - `/start`, `/help`, `/status`: PC online/offline (heartbeat < 2 min = online), last 5 jobs, buffer count
  - `/queue`: queued jobs
  - `/cancel <id>`
  - `/releases`, `/release …`, `/unrelease …`: edit `release/schedule.yaml` through the GitHub API (contents endpoint, commit message `release: …`). This replaces the PC-side handlers from PHASE_TELEGRAM_RELEASE.
  - Inline button taps that only need to be stored (voice pick, logo approve, thumbnail choice): save to D1 as a job for the PC to apply.
- **Queued for the PC:** `/pullimages`, `/usescript`, `/render`, `/build`, `/thumbs`, `/voice`, and any other command that needs files, ffmpeg or Python.
- HTTP API for the PC worker (requires header `X-PC-Key`):
  - `GET /pc/next`: claims the next queued job (atomic) and updates the heartbeat
  - `POST /pc/done`: result text + status
  - `POST /pc/heartbeat`
  - `POST /pc/notify`: text, so the PC can still send progress messages
- **Files** (contact sheets, thumbnails, preview clips): the PC worker sends them straight to Telegram with the Bot API `sendPhoto`/`sendVideo`/`sendDocument`. Webhook mode doesn't block sending; it only blocks `getUpdates` polling.

## Step 3 — PC worker
- `python -m btb worker`: every 10 s it calls `/pc/next` (and sends a heartbeat every 60 s), runs the job with the **existing** command handlers (reuse the code in `btb/bot/app.py`; don't duplicate logic), posts progress/results, then loops.
- Long jobs: send "⏳ started" and "✅ done" / "❌ failed: <reason>" messages.
- One job at a time. If the PC shuts down mid-job, the job goes back to `queued` after 30 minutes without a heartbeat.
- Retire the old polling bot: `python -m btb bot` is no longer started (keep the code; add a `--polling` fallback flag for emergencies, see Step 6).

## Step 4 — Auto-start on Windows (hidden)
- Create `start_worker.vbs` in the project. It runs `.venv\Scripts\pythonw.exe -m btb worker` hidden, logging to `logs/worker.log` (rotate at 5 MB).
- Put a shortcut to it in the current user's Startup folder (`shell:startup`). This is the ONE change outside the project that Jaqcus approved.
- Update `start_bot.bat` → `start_worker.bat` (visible window with logs, for debugging).
- If the worker crashes, it restarts itself (wrapper loop with a 30 s backoff).

## Step 5 — Dry run first, then go live
1. Deploy the Worker. Test it with `curl` using fake Telegram updates (correct secret header) for `/status`, `/queue` and `/pullimages costco-ep1`. Check that the job appears in D1 and that the PC worker picks it up and finishes it.
2. Test a wrong secret header (must return 401) and a wrong `X-PC-Key` (must return 401).
3. Only then: stop the polling bot, call `setWebhook` (url = Worker URL, `secret_token` = `WEBHOOK_SECRET`, `drop_pending_updates=false`), and check with `getWebhookInfo`.
4. Live test from Telegram: send `/status` (Worker answers), then `/pullimages costco-ep1` (the PC runs it and sends the contact sheet).
5. Offline test: stop the PC worker, send `/status` (must say PC offline), send `/render costco-ep1` (must say queued), start the worker, and check that the job runs.

## Step 6 — Emergency fallback
`python -m btb bot --polling` must call `deleteWebhook` first, then poll as before, and print how to switch back (`python -m btb cloud webhook-on`). Document both in the report.

## Step 7 — Also
- Copy the `gems` folder to `G:\My Drive\BehindTheBillions\Assets\gems\` and keep it in sync whenever `gems\` changes.
- Tests: secret checks, owner-only, job claim/retry logic, heartbeat online/offline, PC worker reuses the handlers. Run `pytest -q`; everything must pass.
- Commit and push (`git pull --rebase` first; never commit secrets).
- Write `handoff/REPORT_BOT_CLOUD.md` with every change in plain words, plus a short "How Jaqcus uses it" section.
- Stop.
