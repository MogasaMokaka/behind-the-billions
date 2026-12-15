# REPORT FINAL — Behind the Billions Pipeline (Queue A + Queue B Complete)

## 1. What Works End to End
All phases (00 through 07) are built, tested (**68/68 pytest passing**), committed, and pushed to `main`:

- **Phase 00–02 (Queue A — Core Renderer, Audio & Captions):**
  - Branded 1920x1080 30 fps 2D cartoon renderer (`btb/render/`) with `rembg` mascot cutouts, 12 motion presets, transitions, animated charts (`bar`, `line`, `counter`, `bar_race`), and branded placeholders for missing assets.
  - Voice audio cleanup (`btb/audio/clean.py`: 80 Hz high-pass, noise reduction, compression), -14 LUFS loudness normalization with SFX and optional voice-ducked music (`btb/audio/mix.py`).
  - `faster-whisper` word-timestamp alignment (`btb/captions/align.py`) where captions **strictly use script text**, mismatch flagging (< 0.8 match ratio), 1-line bottom long-video captions + `.srt` export, and 2–4 word gold-highlighted Shorts captions.
- **Phase 03 (Gemini Text Layer):**
  - `btb/gemini/client.py` (`google-genai`) reading `GEMINI_TEXT_MODEL` from `.env` (defaulting to `gemini-3.5-flash-lite`, blocking deprecated `gemini-2.5-flash`), with exponential backoff on 429/5xx, JSON validation + 1 retry, and free-tier Search grounding fallback.
  - 9 modular prompt templates in `prompts/*.md` (`DRAFT — Claude will replace`) enforcing **Section 5 YouTube Monetization Guardrails** (strictly business education from primary filings, never investment/stock advice; varied hook styles, scene types, and chart types to avoid repetitive slideshow flags; flat 2D cartoon only).
  - Plain-language checker (`btb/gemini/plain.py` + `config/jargon.yaml`) checking sentences > 20 words, unexplained finance jargon, and Flesch Reading Ease < 60, with 1 automatic Gemini rewrite pass.
  - Live-verified end-to-end on `gemini-3.5-flash-lite` (`projects/costco-gemini-test/`).
- **Phase 04 (Telegram Control Bot):**
  - Async `python-telegram-bot` control panel (`btb/bot/app.py`, `run_bot.ps1`) strictly locked to `ADMIN_CHAT_ID`, with 20 MB download / 50 MB upload guards, 720p/480p preview compression, persistent `state.json`, background workers, full offline `--dry-run` simulator, and live-verified online ping via `@BehindBillionsBot`.
- **Phase 05 (Shorts & Thumbnails):**
  - Vertical 1080x1920 Shorts generator (`btb/shorts/pipeline.py`): 3–4 clips of 30–45 s, native vertical re-layout (not cropped), safe-zone-enforced `ShortsCaptions` (`x <= 84%`, `y <= 80%`), instant frame-0 hook pill, 2 s pointing-mascot end card, and `shorts_posting.md`. Verified with 3 rendered 1080x1920 Shorts on `costco-pilot`.
  - Pillow 1280x720 thumbnail compositor (`btb/thumbs/compose.py`): 3 variants (`thumb_A/B/C.png`) + 320x180 phone-size contact sheet (`thumbs_small.png`), zero text clipping. Visually verified on `costco-pilot`.
- **Phase 06 (Full Pipeline, Tracking, Backup & Hardening):**
  - Resumable, idempotent 11-stage orchestrator (`btb/orchestrator.py`), `/buffer` & `data/tracking.csv` + `python -m btb stats` tracking toward 1,000 subs + 8,000 watch hours (`btb/tracking.py`), `BACKUP_DIR` backup on `/published`, published-only `build/` cache cleanup, rotating logs in `logs/btb.log`, upgraded `btb doctor`, and rewritten `README.md`.
- **Phase 07 (Public Telegram Channel):**
  - Verified-only facts bank (`btb/channel/bank.py`, `data/facts_bank.json`), 1080x1080 branded fact cards with transparent cutout mascot badge (`btb/channel/card.py`, visually verified), channel poster + `/published` video announcer (`btb/channel/poster.py`), and GitHub Actions daily scheduler (`.github/workflows/daily_channel.yml`, 18:00 `Africa/Dar_es_Salaam` = `15:00 UTC`).

## 2. How Jaqcus Runs a Week
1. Run `.\run_bot.ps1` on your PC (or leave it running while producing).
2. In Telegram (`@BehindBillionsBot`), tap `/new` → pick a topic → review the script & tap ✅/✏️ on each fact → tap **Approve script**.
3. Copy `image_prompts.md` into the Gemini app and send back `IMG01.png`… as Files (or `/skipimages`).
4. Record each script section in your real voice (`s01.m4a`, `s02.m4a`…) and send as Files. If any line is flagged for mismatch, re-record just that section or tap **Accept**.
5. The bot renders the 1080p video + `.srt`, sends a compressed preview + titles + description, and offers **Make Shorts** and **Make Thumbnails** buttons.
6. Upload the full 1080p video (`projects/<slug>/out/`), 3 thumbnails (for Studio A/B testing), and Shorts (with **Related Video** linked to the long video) to YouTube Studio.
7. Send `/published <slug> <youtube_url>` to log the video, back it up to `BACKUP_DIR`, and announce it on the public Telegram channel. Use `/track <slug>` a week later and `python -m btb stats` to track progress toward 1,000 subs + 8,000 watch hours.

## 3. Open Items & Assumptions for Claude + Jaqcus to Review
### Needs Jaqcus (manual config / assets)
1. **`CHANNEL_ID` in `.env` + GitHub Actions secrets:** Add `CHANNEL_ID=` to `.env` (make `@BehindBillionsBot` admin of the public channel), run `python -m btb channel test-post`, and add `TELEGRAM_BOT_TOKEN` + `CHANNEL_ID` as GitHub Actions repository secrets so `.github/workflows/daily_channel.yml` posts daily at 18:00 EAT while your PC is off.
2. **`BACKUP_DIR` in `.env`:** Point `BACKUP_DIR=` to your Google Drive for Desktop folder path so `/published` backs up finished videos, scripts, audio, and images automatically.
3. **Royalty-free background music:** `assets/music/` is still empty — drop 1–2 royalty-free tracks (e.g. YouTube Audio Library) there to enable automatic voice-ducked background music.
4. **`pose_shocked.png` halo:** As noted in `NOTES_FOR_CLAUDE.md`, `assets/mascot/pose_shocked.png` still has a faint white `rembg` halo between the magnifying glass and cheek (visible in `thumb_A.png`).

### Notes & Assumptions for Claude's Review
1. **Prompt templates (`prompts/*.md`):** All 9 templates are clean working drafts marked `DRAFT — Claude will replace`, embedding Section 5 YouTube guardrails and Brief Section 7b plain-language rules. Claude can replace any `.md` file directly without touching Python code.
2. **Gemini model & free-tier quirks:** `GEMINI_TEXT_MODEL=gemini-3.5-flash-lite` works cleanly and never falls back to `gemini-2.5-flash`. Free-tier Google Search grounding returned `429 RESOURCE_EXHAUSTED`, so `research` gracefully falls back to ungrounded generation and marks all facts `UNVERIFIED` for manual checking. `gemini-3.5-flash-lite` also had brief `503 UNAVAILABLE` high-demand spikes; 6-attempt exponential backoff recovered automatically.
3. **Offline Flesch Reading Ease:** `textstat` tried to download NLTK `cmudict` over the network when offline; `btb/gemini/plain.py` now uses `textstat` if `cmudict` is cached locally and falls back to the exact Flesch formula with offline `pyphen` syllable counts (zero network noise).
4. **Scope discipline:** Per instructions, Cloudflare Workers and YouTube Data API auto-upload were **not** built — Queue B stayed strictly on the core pipeline so Claude can review everything cleanly before any future PC-off migration.
