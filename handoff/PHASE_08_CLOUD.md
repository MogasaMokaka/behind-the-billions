# PHASE_08_CLOUD — Make a whole episode from the phone, with the PC OFF

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, installs, `wrangler` deploys, GitHub Actions workflows and secrets, Google Cloud project setup, Telegram webhook and bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on. **Strict $0:** GitHub Actions (public repo = free standard runners), Cloudflare free plan, Gemini free text API, edge-tts, Google Drive API (free). Never enable billing anywhere.

## Goal
Starting with Case #003 (Ryanair), **every step runs in the cloud**. Jaqcus only uses his phone (Telegram, Gemini app, Claude app). His PC can be off. This build is the last job that needs the PC.

```
Phone (Telegram) ──> Cloudflare Worker (bot, always on)
                        │  dispatches
                        ▼
                 GitHub Actions (free cloud computer)
                   import → scenes → FLUX images (via Worker AI) → voice → render
                        │  reads/writes
                        ▼
                 Google Drive  BehindTheBillions/…   (videos, images, previews)
                        │
                        ▼
                 Bot sends previews + approve buttons back to Telegram
```

## Step 0 — Make the repo PUBLIC safely (Jaqcus decided: public = unlimited free Actions minutes)
Do this carefully, read-only checks first, then flip:
1. **Secret scan of the whole git history.** Run `gitleaks detect` (or `trufflehog git file://.`) on all commits. If ANY secret was ever committed (tokens, keys, `.env`, chat ids with tokens, OAuth secrets), STOP the flip, rotate that secret (new Telegram bot token via @BotFather is Jaqcus's job — tell him in Telegram; rotate Cloudflare/GitHub/Gemini keys yourself where you can), and rewrite history to remove it (`git filter-repo`) — this is the one case where `git push --force` is allowed; tell Jaqcus in Telegram before doing it.
2. Check that `.gitignore` covers `.env`, `logs/`, `out/`, `build/`, `**/out/*.mp4`, `tools/`, caches, and any token files. Make sure no personal data is in the repo (phone numbers, emails, chat ids in plain text → move to secrets/config not in git).
3. **Big/private assets out of git:** move videos, audio, rendered images and the mascot source PNGs to Drive (`Assets/`, `Work/`) if they're in git; the cloud downloads them. (Keep small brand files needed for tests.)
4. **Workflow safety for public repos:** no workflow may use `pull_request_target`; heavy workflows trigger only on `repository_dispatch`, `workflow_dispatch`, `schedule` or `push` to main. In repo settings: Actions → "Require approval for all outside collaborators"; fork PR workflows get no secrets; set `permissions:` to the minimum in every workflow. Enable GitHub secret scanning + push protection.
5. Add a short `README.md` (what the project is, "personal project, not accepting contributions") and a `LICENSE` that keeps the brand/mascot rights reserved (code MIT is fine; `assets/` and Detective Buck: all rights reserved).
6. Then make the repo public (`gh repo edit --visibility public --accept-visibility-change-consequences`). Confirm Actions minutes are now unlimited for standard runners and note it in the report.

## Step 1 — Google Drive access from the cloud (one-time, uses the PC browser once)
1. Create a free Google Cloud project `btb-pipeline`, enable the **Google Drive API** and **Google Docs API**, and create an OAuth client of type "Desktop app".
2. Set the OAuth consent screen to **"In production"**, not "Testing". In Testing, refresh tokens expire after 7 days. For a personal app, unverified is fine: Jaqcus clicks "Advanced → continue" once.
3. Run a one-time local consent flow (scope `https://www.googleapis.com/auth/drive`). Jaqcus clicks Allow in the browser. Store `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET` and `GDRIVE_REFRESH_TOKEN` as **GitHub repo secrets**, never in git.
4. Create `btb/cloud/drive_api.py` (upload, download, list, export Google Docs to text, resumable upload for large videos) using the existing folder structure `BehindTheBillions/{Inbox,Review,Published,Archive,Assets,Work}`. `Work/<slug>/` holds the intermediate files (audio, images, scenes) so nothing big goes into git.
5. Test from a GitHub Actions run: list `Assets/`, upload a small test file, and download it back.

## Step 2 — Cloud runner (GitHub Actions)
1. Create `.github/workflows/episode.yml`, triggered by `repository_dispatch` (event type `btb_job`) and `workflow_dispatch`, with the inputs `command`, `slug`, `args`, `job_id`.
2. Runner: `ubuntu-latest`. Install ffmpeg, fonts (Montserrat and Inter from `assets/fonts`), and `requirements-ci.txt`. Use `actions/cache` for pip, the rembg model, the faster-whisper model and any upscaler.
3. Every cloud job:
   - downloads what it needs from `Drive/Work/<slug>/`
   - runs the **same** `btb` code as the PC (no duplicate logic; add a `--cloud` storage backend switch)
   - uploads its results back to Drive
   - commits only small text files (scenes.json, facts.json, reports) with `[skip ci]`
   - reports to the Worker (`/pc/done`, the same API as the PC worker), so Telegram messages keep working
4. Long renders: split the video into **4 parallel matrix jobs by time range** (split at scene borders), then one final job concatenates them with ffmpeg (stream copy) and normalizes loudness to −14 LUFS. Keep each job under 60 minutes.
5. Upscaling in the cloud: GitHub runners have no GPU. Generate FLUX images at the largest free size, then upscale to 1920×1080 with ffmpeg `lanczos` plus a light unsharp filter. Use Real-ESRGAN only if its CPU time per image is under 60 s; measure it and write the time in the report.
6. Measure and report the wall time for a full episode (build, images, voice, preview, final + thumbnails). The repo is public, so minutes are free — optimize for speed: parallel chunks, caching unchanged chunks by scene hash, and allow several episodes to run at the same time (different slugs) without clashing (`concurrency: group: btb-${{ inputs.slug }}`).

## Step 3 — The Worker routes jobs to the cloud
1. Add the setting `RUNNER=cloud` (default from now on) or `RUNNER=pc` (fallback). Switch it from Telegram with `/runner cloud` or `/runner pc`.
2. In cloud mode, heavy commands are sent to GitHub with `repository_dispatch` (store a fine-grained GitHub token, limited to this repo with Actions read/write and Contents read/write, as a Worker secret). The bot replies "☁️ Started in the cloud (job #N). I'll message you when it's done."
3. `/status` shows cloud jobs (queued/running/done with links) and FLUX neurons used today (and how many episodes' images that still allows today).
4. FLUX images in the cloud: Actions calls the existing Worker `/pc/image` endpoint (with `X-PC-Key` stored as a GitHub secret). The same daily neuron guard applies.

## Step 4 — Phone-only commands (Telegram)
| Command | What happens |
|---|---|
| `/newcase <slug> <title>` | creates the project in git + `Drive/Work/<slug>/` + an Inbox folder; sets the case number automatically (next free number) |
| `/research <slug> <Google Doc link>` | the cloud exports the Doc to text, extracts the JSON fact list into `facts.json`, saves the research to `research/<company>/`, replies with "N facts imported" |
| **send a `.md` file** with caption `script <slug>` or `factcheck <slug>` | the Worker downloads the file from Telegram and commits it as `projects/<slug>/script_vN.md` / `FACT_CHECK.md` (next version number). It runs the script guards (length, rounding, structure) and replies ✅ or the exact problems. Jaqcus can share files straight from the Claude or Gemini app into the bot. |
| `/build <slug>` | cloud: import + approvals from FACT_CHECK + scenes + image prompts + voice + 720p preview → sends a 30-frame contact sheet + a 60 s clip, with buttons **🎨 Make images** / **✍️ Fix with note** |
| `/autoimages <slug>` (or the button) | cloud FLUX images → contact sheet with ✅ / 🔁 buttons, as now |
| `/render <slug>` | cloud final 1080p render + 3 thumbnails + release pack → sends thumbnails (A/B/C buttons to pick the default) + a 60 s preview + a Drive link to the full video |
| `/release …`, `/releases`, `/status`, `/cancel`, `/runner` | as before |

Every step that changes something sends a short confirmation and the next suggested command as a button, so Jaqcus can do the whole episode by tapping.

## Step 4b — "Ready to upload" message (NO YouTube upload by the bot — Jaqcus uploads himself)
The bot must never upload to YouTube. When `/render` finishes, it sends ONE tidy message:
- ✅ "Case #00N is ready in Drive" + direct Drive links: final video, thumbnails A/B/C (as photos in the message too, with ⭐ on the recommended one), and a `UPLOAD_KIT.txt`.
- `UPLOAD_KIT.txt` (also pasted as copyable text in Telegram): 3 title options (≤ 70 chars, format `<hook title> | Case #00N`), description (first 2 lines hook, then summary, timestamps/chapters from section starts, sources list from approved facts, "Not financial advice", hashtags), tags, playlist "Case Files", category Education, "Altered or synthetic content: No (cartoon narration by AI voice: say yes to the AI voice disclosure if YouTube asks about realistic synthetic voice — follow YouTube's current rule)", and a suggested publish slot (17:00–19:00 Dar es Salaam).
- After Jaqcus uploads and schedules in YouTube Studio, he sends `/release <slug> <youtube_url> <date> <time>` (existing) so the Telegram teaser goes out on time.
- `/uploads` lists every finished episode not yet released (the buffer), so he always knows what's waiting.

## Step 4c — Make many episodes
- Several episodes can be in progress at once; every command takes a slug.
- Daily FLUX budget: if today's neurons can't cover an episode's images, queue them and auto-run after 00:00 UTC (03:00 Dar es Salaam); tell Jaqcus.
- Gemini free text API: back off and retry on 429, and queue the job instead of failing.
- `/ideas` → returns 10 next-case ideas (company + working title) from the existing topics prompt, with buttons to `/newcase` one directly.

## Step 4d — Claude is the center (Claude pushes files to GitHub; Actions react)
Claude (the planner) will push files straight to this repo from the Claude app (through Jaqcus's linked GitHub account), with no PC involved. Add workflows that react to those pushes:
1. **Research prompt → Telegram:** on a push that adds or changes `research/<company>/PROMPT_deep_research.md`, send that file to Jaqcus in Telegram as a document, with the caption "📚 New research prompt for <company>: paste into Gemini Deep Research, then Export to Docs (it saves to Drive)".
2. **Script in → auto build:** on a push that adds `projects/<slug>/script_*.md` AND `projects/<slug>/FACT_CHECK.md` (both present):
   - run the script guards and apply the `Approved:` line
   - if `projects/<slug>/VISUAL_PLAN.md` exists, use its table as the required data scenes
   - start the cloud `/build <slug>` automatically
   - Telegram: "✍️ Script for Case #00N received from Claude → building now". If a guard fails, send the exact problems instead.
3. **New case from a file:** on a push of `projects/<slug>/CASE.yaml` (`case`, `title`, `next_case`), create the project and Drive folders, the same as `/newcase`.
4. **Images auto-start:** after a successful build, start `/autoimages <slug>` automatically and send the image sheet with ✅/🔁 buttons. Render waits for Jaqcus's ✅ on the images, then runs automatically and sends the "Ready to upload" message.
5. Also add `/researchprompt <company>`: the bot fills `research/DEEP_RESEARCH_TEMPLATE.md` for any company and sends it as a file. This is a fallback when Claude isn't used.
6. Pushes from Claude must never trigger anything destructive. Only these paths trigger jobs: `research/*/PROMPT_deep_research.md`, `projects/*/script_*.md`, `projects/*/FACT_CHECK.md`, `projects/*/VISUAL_PLAN.md` and `projects/*/CASE.yaml`.

## Step 5 — Dry run, then live
1. **Dry run on Case #001:** `/build costco-ep1` in cloud mode with a 60-second clip only. Compare a cloud frame with the PC frame (same scene) and send both to Telegram. Check the Drive output, the Telegram messages and the minutes used.
2. Test the phone file flow: send a small test `.md` file with caption `script test-cloud` and check the commit, then delete the test project.
3. Test Step 4d with a fake `test-cloud` case: push a CASE.yaml, a research prompt, a tiny script + FACT_CHECK. Check the Telegram file, the auto build and the auto images, then delete the test.
4. Test the "Ready to upload" message and UPLOAD_KIT on the costco-ep1 clip (no YouTube upload anywhere).
5. Test with the PC worker **stopped**: `/status` must still work, and all cloud jobs must run.
6. Then set `RUNNER=cloud` as the default. Keep the PC worker startup entry but make it idle in cloud mode; it only takes jobs when `/runner pc` is set.

## Step 6 — Prepare Case #003
- `/newcase ryanair-ep3 "How Ryanair Makes Money With €20 Flights"` (case 003; next case after it: "How Duolingo Makes Money From a Free App").
- The research prompt is already in `research/ryanair/PROMPT_deep_research.md`.

## Step 7 — Tests, commit, report, STOP
- Tests:
  - Drive client (mocked)
  - dispatch payloads
  - Telegram file → commit
  - script guards on uploaded files
  - the chunked render split points
  - concat (a short 3-scene sample)
  - RUNNER switch
- Run `pytest -q`, commit and push (no secrets).
- Write `handoff/REPORT_08_CLOUD.md`: every change in plain words, minutes per episode, and a **"Phone-only guide"** (10 lines max: the exact commands in order for one episode).
- Stop.
