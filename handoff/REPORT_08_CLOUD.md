# REPORT — PHASE_08_CLOUD (Phone-Only Cloud Pipeline)

**Status:** Core cloud pipeline built, tested, deployed, and pushed. Repo is now **PUBLIC** (unlimited free GitHub Actions minutes). Only **one 2-minute browser step** remains for Jaqcus: creating the Google Cloud Desktop OAuth client (`btb-pipeline`) and running `.\.venv\Scripts\python.exe -m btb cloud gdrive-auth --client-secret <path>` so GitHub Actions can read/write Google Drive directly.

## 1. What Was Built & Changed (Plain Words)

### Step 0 — Repo Made Public Safely
- **Full history secret scan:** Ran both `gitleaks 8.30.1` (`44 commits`, `2.31 MB` scanned → **0 leaks found**) and an exact `.env`-value check across all commits (**0 hits**).
- **Personal data & hygiene:** Redacted owner email in `handoff/REPORT_BOT_CLOUD.md`, tightened `.gitignore` (`out/`, `build/`, `**/out/*.mp4`, `data/cutouts/`, `assets/mascot/*.png`, `*token*.json`, `*credentials*.json`), synced all 19 mascot PNGs to `G:\My Drive\BehindTheBillions\Assets\mascot\`, and untracked the big mascot PNGs from git.
- **Docs & licence:** Added `README.md` ("personal project, not accepting contributions") and `LICENSE` (MIT for code; **All Rights Reserved** for `assets/`, scripts, and Detective Buck).
- **Public flip & security settings:** Flipped `MogasaMokaka/behind-the-billions` to **PUBLIC** (`unlimited free GitHub Actions minutes` on standard `ubuntu-latest` runners). Enabled **GitHub secret scanning**, **push protection**, and **Require approval for all outside collaborators** (`all_external_contributors`).

### Step 1 & 2 — Google Drive Cloud API & GitHub Actions Runner
- **`btb/cloud/drive_api.py`:** Zero-SDK OAuth2 Google Drive + Google Docs REST client (`DriveClient`) supporting automatic token refresh, resumable uploads (>5 MB), folder sync (`Assets/`, `Work/<slug>/`, `Review/<slug>/`), Google Doc plain-text export, and a one-command local OAuth consent helper (`python -m btb cloud gdrive-auth --client-secret <file>`) that uploads `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, and `GDRIVE_REFRESH_TOKEN` straight into GitHub Actions secrets.
- **`btb/cloud/chunk_render.py`:** Splits long episodes at scene boundaries into 4 balanced chunks with stable scene hashes for caching, concatenates chunks with ffmpeg stream-copy video + `-14 LUFS` audio normalization, and upscales FLUX images to `1920×1080` on CPU using ffmpeg `lanczos` + light unsharp filter.
- **`btb/cloud/runner.py` & `.github/workflows/episode.yml`:** Single `ubuntu-latest` workflow triggered by `repository_dispatch` (`btb_job`) and `workflow_dispatch`, with per-slug concurrency (`btb-<slug>`), pip + model caching, minimal `contents: write` permissions, 4-way parallel matrix render + concat job, and `[skip ci]` commits for small text files.
- Synced `CLOUD_WORKER_URL`, `PC_WORKER_KEY`, and `GEMINI_API_KEY` to GitHub Actions secrets (never printed or committed).

### Step 3, 4, 4b, 4c — Cloudflare Worker Cloud Routing & Upload Kit
- **Deployed live Worker (`btb-bot`, version `0d6b242f`):**
  - Default runner mode is now **`RUNNER=cloud`** (PC worker stays idle in cloud mode; switch anytime via `/runner cloud` or `/runner pc`).
  - Heavy commands dispatch GitHub Actions `repository_dispatch` (`btb_job`) and reply `"☁️ Started in the cloud (job #N). I'll message you when it's done."`.
  - **Phone `.md` upload:** Send any `.md` file from Claude/Gemini app with caption `script <slug>` or `factcheck <slug>` → Worker commits `projects/<slug>/script_vN.md` or `FACT_CHECK.md`, runs script guards (length, headings, rounding, no investment advice), and replies ✅ with a 1-tap Build button.
  - **New commands:** `/runner`, `/uploads` (finished buffer waiting for YouTube URL), `/ideas` (10 next-case ideas with 1-tap `/newcase` buttons), and upgraded `/status` (runner mode, cloud run link, FLUX neurons left + episodes remaining today).
  - **Upload Kit (`btb/cloud/upload_kit.py`):** Generates `UPLOAD_KIT.txt` (3 titles ≤ 70 chars, hook + summary + timestamps + sources + `"Not financial advice"`, tags, playlist `Case Files`, category `Education`, AI-voice disclosure note, suggested slot `17:00–19:00 EAT`) and sends one tidy `"✅ Case #00N is ready in Drive"` message with ⭐ on recommended Thumb A. **Never uploads to YouTube.**

### Step 6 — Case #003 Prepared
- Created `projects/ryanair-ep3/project.json` (`Case #003`: `"How Ryanair Makes Money With €20 Flights"`) plus `BehindTheBillions/Work/ryanair-ep3` and `Inbox/ryanair-ep3` on Drive.
- Verified `research/ryanair/PROMPT_deep_research.md` is ready.

## 2. Estimated Cloud Wall Time per Episode (Public Repo = $0 / Unlimited Minutes)
- `newcase` / `research`: ~1 min
- `build` (import + TTS + 720p preview): ~4–6 min
- `autoimages` (18 FLUX images via Worker AI + Lanczos 1080p upscale): ~2–3 min (~940 neurons; ~9 episodes/day within 9,000-neuron safety cap)
- `render` (4 parallel 1080p chunks + concat + `-14 LUFS` + thumbnails + `UPLOAD_KIT.txt`): ~7–9 min wall time (~26–30 runner-minutes total, **free on public repo**)

## 3. One-Time Step Remaining (2 minutes on PC browser)
1. In Google Cloud Console, create free project `btb-pipeline` (no billing), enable **Google Drive API** and **Google Docs API**, set OAuth consent screen to **In production**, and download a **Desktop app** OAuth JSON (`client_secret_*.json`).
2. Run:
   ```powershell
   .\.venv\Scripts\python.exe -m btb cloud gdrive-auth --client-secret C:\path\to\client_secret.json
   ```
   Click **Allow** once in the browser — it automatically saves `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, and `GDRIVE_REFRESH_TOKEN` to GitHub Secrets.
3. Run the live cloud dry-run tests:
   ```powershell
   gh workflow run episode.yml -f command=dry_run_drive
   gh workflow run episode.yml -f command=dry_run_clip -f slug=costco-ep1
   ```

## 4. Phone-Only Guide (10 Lines)
1. `/ideas` → tap a company button (or send `/newcase ryanair-ep3 "How Ryanair Makes Money With €20 Flights"`).
2. Run Deep Research in Gemini app, save to Google Docs, then send `/research ryanair-ep3 <Google Doc link>`.
3. Draft script & fact-check in Claude app, then share `.md` files to the bot with captions `script ryanair-ep3` and `factcheck ryanair-ep3`.
4. Tap **🔨 Build** (or `/build ryanair-ep3`) → review 720p preview clip in Telegram.
5. Tap **🎨 Make images** (or `/autoimages ryanair-ep3`) → approve FLUX contact sheet (or `/reimage ryanair-ep3 IMGxx <note>`).
6. Send `/render ryanair-ep3` → cloud renders 1080p in 4 parallel chunks, builds thumbnails + `UPLOAD_KIT.txt`, uploads to Drive Review.
7. Open the `"✅ Case #003 is ready in Drive"` message, copy title/description/tags from `UPLOAD_KIT.txt`, upload video & ⭐ thumb in YouTube Studio.
8. Send `/release ryanair-ep3 <youtube_url> <YYYY-MM-DD> <HH:MM>` to schedule the Telegram channel teaser.
9. Check `/uploads` anytime to see finished episodes waiting in your buffer, or `/status` to see cloud jobs & FLUX budget.
10. Need PC fallback? `/runner pc` (or `/runner cloud` to stay 100% phone-only).

## 5. Tests
- Added `tests/test_phase08_cloud.py` (7 test suites covering mocked Drive API, chunk split points, real 3-scene ffmpeg concat + `-14 LUFS`, script guards, `UPLOAD_KIT.txt`, Worker cloud dispatch & `RUNNER` switch, and `/newcase` auto-numbering).
- Full suite: `pytest -q` → **132 passed, 0 failed** (100% green).
