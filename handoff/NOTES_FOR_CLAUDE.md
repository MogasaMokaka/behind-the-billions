# Notes & Updates for Claude (Pre-Queue B Review)

## 1. Queue A Done — Ready for Your Review
- `REPORT_00.md`, `REPORT_01.md`, and `REPORT_02.md` are complete (44/44 tests passing) and `agy` stopped before Phase 03.
- 1080p TTS pilot (`projects/costco-pilot/out/costco-pilot_PILOT_TTS.mp4`) and `pilot_review.md` are ready to review.
- Flagged items to check during review:
  - `pose_shocked.png` has a faint white `rembg` halo between the magnifying glass and cheek.
  - Chart scenes render on-screen source text above the 1-line bottom captions—check spacing and make sure no blog/Scribd sources appear on screen.
  - `assets/music/` is empty (background music ducking hasn't been tested yet).

## 2. Keys, Accounts & Research Updates
- **`.env` verified (`btb doctor` + live tests passed):** `GEMINI_API_KEY` (free tier, separate project), `TELEGRAM_BOT_TOKEN` (`@BehindBillionsBot`), and `ADMIN_CHAT_ID` are set and working.
- **Model change needed for Queue B:** `gemini-2.5-flash` returned `404` ("no longer available to new users"). Set `GEMINI_TEXT_MODEL=gemini-3.5-flash-lite` in `.env`—please update Phase 03 / `QUEUE_B.md` so it respects `GEMINI_TEXT_MODEL` and doesn't hardcode `gemini-2.5-flash`.
- **Telegram:** Both the control-panel bot (`@BehindBillionsBot`) and the public channel are created.
- **YouTube Studio:** Phone is verified (`Intermediate features` enabled); `Advanced features` is `Eligible` and being enabled for A/B testing + Related Video links.
- **Costco FY2026 numbers confirmed:** Total revenue `$303.15B` (`$297,247M` sales + `$5,907M` fees), membership fees `$5.91B`, operating profit `$11.69B` (`50.6%` from fees).

## 3. New Ideas to Incorporate into Queue B (Phases 3–7)
- **Automated Google Drive Backup (`BACKUP_DIR`):** Wire `BACKUP_DIR` cleanly into the pipeline (using Google Drive for Desktop in Stream mode or `rclone copy` while keeping code/`.venv`/`.git` local on `C:\`) so scripts, generated images, voice recordings, and finished videos back up automatically after each run.
- **Google Drive Image Inbox (Automation Idea):** Add an optional watched Drive folder (e.g., `BehindTheBillions-Inbox`) so scene images generated in the Gemini app from phone or browser can be dropped there and automatically pulled/copied into the active project's folder.
- **Frame Rate Check:** Currently `30 fps` (fine for speed and 2D explainers). Confirm whether to keep `30 fps` locked or expose `fps` as an easy setting in `config/brand.yaml` if we ever test `60 fps`.
- **Confirm Queue B Scope:** Verify `QUEUE_B.md` includes the Telegram section-by-section script & audio upload workflow plus the full Shorts cutter (9:16, 30–45s, mid-screen 2–4 word highlighted captions).

## 4. Final Decisions: Strict $0 (Option A), Deep Research & Phased PC-Off Plan
- **Strict $0 (Option A) locked in:** No card or paid billing in AI Studio. Keep the pipeline on the free Gemini text API (`GEMINI_TEXT_MODEL=gemini-3.5-flash-lite`).
- **Deep Research for every topic:** Using my Gemini Pro app, every video will start with full Deep Research exported to Google Drive (same workflow as Costco) so each topic has thorough, verified understanding.
- **Build the full pipeline first, then move to phone-only / PC-off:** Finish building Queue B cleanly first so the complete pipeline works end-to-end. Once it is running, we will evaluate which parts to move off the PC so I can run as much as possible from my phone.
- **Future PC-off roadmap to keep in mind (design Queue B cleanly for easy migration later, without slowing Queue B down now):**
  - **Cloudflare Workers (webhook, KV state, Cron Triggers)** dispatching **GitHub Actions (`ubuntu-latest`)** via `repository_dispatch` for rendering and uploads while my PC is off.
  - **Google Drive (`Review/` + `Inbox/`) → YouTube auto-upload:** Review finished long videos and Shorts in Drive on my phone, then approve in Telegram to auto-upload via YouTube Data API v3 (`videos.insert` no longer locks unverified projects to private as of Nov 2, 2026; `thumbnails.set` supports Shorts as of Nov 3, 2026; publish OAuth app to "In Production" and explicitly set `hasPaidProductPlacement: false` per Nov 16, 2026 update).

## 5. YouTube Monetization & Inauthentic Content Guardrails (July 2026 Policy)
- **Business education only (never investment advice):** Script prompts must strictly explain how companies make money from primary filings (SEC EDGAR, annual reports, World Bank) and never give stock picks, buy/sell opinions, or personal financial advice.
- **Avoid "repetitive template / slideshow" flags:** Vary hook styles, scene order, chart types, and visual pacing across episodes so videos do not look stamped from an identical mold.
- **Real voice for published videos:** Keep `edge-tts` for fast pilots/previews only; published YouTube videos will use my real voice recordings via the Telegram section workflow to avoid AI-voice + template monetization rejections.
- **Audio & disclosure hygiene:** Use royalty-free background music (avoid undisclosed AI music). 2D animated detective/charts do not require synthetic-media disclosure as long as no photorealistic real people/events are generated.

## 6. Post-Queue B Visual Feedback & Review Flags for Claude
- **Shorts subtitle placement (needs fix):** In the rendered `costco-pilot` Shorts, subtitles sit too close to the center directly over the visuals, making both the captions and the on-screen content harder to read/see. Reposition `ShortsCaptions` out of the center (e.g., into a dedicated lower band just above the bottom ~20% YouTube/TikTok UI safe zone, or split the vertical frame so charts/mascot sit higher and captions sit cleanly below them without overlap).
- **Company logos in thumbnails (new feature idea):** Add optional support in `btb/thumbs/compose.py` to place a clean, unaltered subject company logo alongside the detective mascot (nominative editorial use only—never implying endorsement/sponsorship, and keeping our detective + brand styling primary).
- **4 Queue B items to review & tighten:**
  1. **Replace the 9 draft prompts (`prompts/*.md`):** All 9 are marked `DRAFT — Claude will replace`; tighten script voice, hooks, and scene pacing so videos don't feel templated.
  2. **Add a Deep Research import path:** Because free-tier API Search grounding hits `429` and falls back to ungrounded `UNVERIFIED` facts, add a clean way to feed my Gemini Pro Deep Research export directly into `projects/<slug>/research.md` without `btb research` overwriting it.
  3. **Check `.github/workflows/daily_channel.yml` install weight:** Verify the daily 18:00 EAT workflow only installs lightweight deps (skipping `faster-whisper` / `rembg`) so it doesn't waste free GitHub Actions minutes.
  4. **Confirm `BACKUP_DIR` timing:** Currently backup only triggers on `/published`; decide whether it should also back up right after render. (Holding off on configuring Google Drive / `BACKUP_DIR` until your review.)
