# Phase 08+ plan — PC-off, phone-only, $0 (roadmap, not a build prompt yet)

Principle: keep ALL the Python we already have. Cloudflare is only a thin router; the heavy work runs in GitHub Actions; Google Drive is the shared disk; Telegram is the remote control. Each step is useful on its own and testable with the PC still on.

## 08a — YouTube upload from the PC (do first)
- Google Cloud project + OAuth client (Desktop), scopes `youtube.upload` + `youtube` (thumbnails), consent screen published "In Production" (unverified is fine for your own account; avoids 7-day token expiry of "Testing").
- `btb upload <slug>`: `videos.insert` (title/description/tags/chapters from packaging, `privacyStatus: private` + `publishAt` for scheduling, `containsSyntheticMedia: false`, `hasPaidProductPlacement: false`, category Education), then `thumbnails.set` (thumb A; Studio A/B stays manual), then Shorts (same flow, vertical files).
- Bot: "Approve & upload" button after the preview. Store refresh token in `.env` (later a GitHub secret).
- Why first: biggest time saver, zero new infrastructure, proves the API path.

## 08b — Drive as the shared disk
- Same OAuth client + `drive.file` scope (service accounts have no storage on personal Drive).
- Folders: `BehindTheBillions/Inbox/<slug>/` (images + voice from phone), `Review/<slug>/` (already filled by BACKUP_DIR), `Published/<slug>/`.
- `btb drive pull <slug>` / `push <slug>` so any machine can rebuild a project from Drive + git.

## 08c — Render in GitHub Actions
- `render.yml` (`workflow_dispatch` + `repository_dispatch`): checkout → cached pip + cached whisper `small.en` + rembg model (actions/cache) → `drive pull` → align → render → shorts → thumbs → `drive push` to Review → Telegram message with Drive links.
- Measure minutes on the first run. Private repo free plan ≈ 2,000 min/month on a 2-core runner; budget ~4 episodes/month. If it's too slow: render Shorts in a separate job, preview-quality first.
- Secrets: GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, ADMIN_CHAT_ID, CHANNEL_ID, GOOGLE_OAUTH_* (refresh token).

## 08d — Cloudflare Worker = Telegram webhook (replaces the PC bot)
- Worker receives Telegram updates (admin chat only), keeps tiny state in KV (current slug, step), forwards files to Drive Inbox, and fires GitHub `repository_dispatch` events (`make`, `render`, `upload`) with the slug.
- The Python steps run in Actions and reply to Telegram themselves (Bot API), so we don't rewrite the pipeline in JavaScript.
- Switch: `/mode pc` ↔ `/mode cloud` sets or deletes the Telegram webhook (webhook and PC polling can't run at the same time).

## 08e — Approve → publish from the phone
- Preview links in Telegram → tap ✅ → Worker dispatches `upload.yml` → YouTube upload from Drive Review → move to Published → channel post → tracking row.

## 08f — Schedules
- Keep the daily facts workflow. Add a weekly Worker cron: "Ready for a new episode?" with 5 topic buttons.

## Order and gates
08a → 08b → 08c → 08d → 08e → 08f. Each one ships with dry-run tests and a real test while the PC is still on; only after 08e works twice do we switch to `/mode cloud` for good.
