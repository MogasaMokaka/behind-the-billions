# PHASE EP1 — Episode 1 script swap + pipeline fixes from Claude's review

**Read `PROJECT_BRIEF.md` first.** Jaqcus gives you full permission to run every step yourself (installs, commands, scripts, git commit/push, bot messages) without stopping to ask. Fix anything else you find broken and list every change in plain words. Run as one queue; after each step: tests + dry-run, **fix all errors before moving on**, `git pull --rebase`, commit, push. Write `handoff/REPORT_EP1.md` at the end. If you run out of quota, write `handoff/PROGRESS.md` first.

## Why
The Gemini script for `costco-ep1` came out at **568 words (~3.9 min)**. We need 8+ minutes (mid-roll ads start at 8 min). It also said exact decimals ("50.55 percent", "$303.15 billion") instead of rounded numbers, and the "float" section contradicted itself. Claude wrote the Episode 1 script by hand: `projects/costco-ep1/script_claude_v1.md` (12 sections, 1,311 words, ≈ 9 min, every sentence ≤ 20 words) + `projects/costco-ep1/FACT_CHECK.md`.

## Step 1 — Install Claude's script for Episode 1
1. Do Step 2 below first if needed, then load Claude's `script_claude_v1.md` with the new `script-import` path (no Gemini rewriting; checks report only).
2. Add two facts to `facts.json` (both `verified: false`):
   - **F043**: membership fees as % of operating income in FY2017 (≈ 69%; fees ≈ $2.85B, operating income ≈ $4.11B) — get both values from Costco's FY2017 Form 10-K on SEC EDGAR and link it.
   - **F044**: $1.50 hot dog + soda price unchanged since 1985 — link an official Costco statement or reputable news quoting Costco.
3. Regenerate `scenes.json` (v1 scenes prompt) from the new sections, then `imageprompts` (≤ 20 scene images + THUMB prompts) and `package`. The 10-year fee chart and the fees-vs-operating-profit chart must use fact IDs (add the yearly membership-fee values FY2017–FY2026 as facts F045–F054 from the 10-Ks if they are not there yet).
4. Rewrite `RECORD_ME.md` from the new script (12 sections, file names `s01.m4a`…`s12.m4a`).
5. Thumbnails must match the script: concept A ("STILL $1.50?!" hot dog) is now valid because the script covers the hot dog. Keep B with the approved Costco logo.

## Step 2 — New standard workflow: Claude writes the script
Jaqcus decided the standard flow is: **Gemini Deep Research → Claude writes the script → pipeline makes everything else.** Build it so this is the normal path and the Gemini script is only a backup.
1. **Claude script file:** Claude saves `projects/<slug>/script_claude_vN.md` (format: `# title`, a `Shape:` line, then `## sNN — Name` sections) directly into the project folder. Highest `vN` wins.
2. `python -m btb script-import <slug>` (+ bot command `/usescript <slug>`): parses the newest `script_claude_v*.md` into `script.json` (`source: "claude"`, `hook_style`/`structure` from the `Shape:` line), runs the plain-language + length + rounding checks (report only, no Gemini rewrite), writes `RECORD_ME.md`, then continues the chain: `scenes` → `imageprompts` → `package`.
3. **Lock:** `script`/`make` never overwrite a `source: "claude"` script unless `--force`.
4. **Bot flow change:** after `/import` (Deep Research) the bot replies: "Research imported ✅ ({n} facts). Next: ask Claude to write the script for `<slug>`, then send `/usescript <slug>`." It also offers a "⚡ Use Gemini backup script" button for when Claude isn't available.
5. Add `FACT_CHECK.md` support: if Claude's folder has it, the bot sends that table with ✅ buttons instead of the raw facts list.
6. **Backup Gemini script must still be good** (only used when Claude isn't available): two-pass generation (outline with word targets per section → write each section), length check 1,300–1,900 words, hook ≤ 22 words, ≥ 8 sections (expand shortest sections, max 2 retries, then ⚠️), rounding check (numbers with > 1 decimal or > 3 significant digits go to `rewrite_plain` with "round this number for speaking"), and one "list contradictions" pass shown as ⚠️.
7. Update `PROJECT_BRIEF.md` + `README.md` weekly workflow with this flow.

## Step 3 — Thumbnail ↔ script consistency
`package` rejects a thumbnail concept whose object or text refers to something the script never mentions (simple keyword overlap check against the script, e.g. "hot dog", "$1.50"); regenerate that concept once, else ⚠️.

## Step 4 — Leftovers from Claude's render review (long video only)
1. **Case-file intro:** the stamp is still small (~10% width) and the title text is small. Stamp ≈ 22% of frame width, title ≥ 72 px at 1080p, as specified.
2. **Thumbnail placeholder object** (when `thumb_obj_X.png` is missing): no clipped text inside the box, and the arrow must not overlap it. Previews only.

## Step 5 — Pause Shorts
Jaqcus decided: **long videos first, Shorts later.** Add `shorts: {enabled: false}` to `config/brand.yaml`. When disabled: the orchestrator skips the Shorts stage, the bot doesn't offer "Make Shorts", `shorts_candidate` marking stays (cheap, useful later). Keep all Shorts code and tests; nothing deleted. Delete the stale `projects/costco-pilot/out/shorts/costco-pilot_short3.mp4`. Open items for later (don't do now): Shorts frame-0 empty compare panel, small vertical charts.

## Step 6 — Episode numbers in titles ("cases")
1. Every long video gets an episode number = case number (`scenes.json` `episode`, next number from `data/tracking.csv`; Costco = 1).
2. YouTube title format: **`<hook title> | Case #001`** (hook words first because mobile cuts long titles; total ≤ 70 chars; shorten the hook title if needed, never drop the case tag).
3. Description first line: `Case #001 of Behind the Billions — Detective Buck investigates how Costco makes money.`; add a "Case Files" playlist note in `packaging.json` (`playlist: "Case Files"`).
4. The case-file intro and outro already show the number: make sure they use the same episode number.
5. Tests for title length + format.

## Step 7 — Use Google Drive (5 TB) for storage, keep the PC light
Jaqcus's PC has little space; his Google Drive has 5 TB.
1. Detect Google Drive for Desktop (e.g. `G:\My Drive`); if it's not installed, put "Install Google Drive for Desktop, Stream files mode" under Needs Jaqcus and skip this step's live parts.
2. Folder layout on Drive: `BehindTheBillions/Inbox/`, `Review/`, `Published/`, `Archive/` (raw audio + images + research), `Assets/` (mascot, music, brand exports copy).
3. Set `BACKUP_DIR` in `.env` to `<Drive>\BehindTheBillions` (code, `.venv`, `.git` stay on `C:`).
4. **Archive = move, not copy:** after `/published`, move the project's heavy files (final renders, audio, images, Shorts, thumbnails) to `Published/<slug>/`, delete `build/` caches locally, keep only small text files (`scenes.json`, `script*.md`, `facts.json`, `packaging.json`, `RECORD_ME.md`) in the repo so the project can be rebuilt.
5. Images Jaqcus makes in the Gemini app can be dropped into `Drive/BehindTheBillions/Inbox/<slug>/`; `btb images pull <slug>` (and the bot) copy them into the project with the right `IMGxx.png` names (match by filename, else ask in Telegram).
6. `doctor` shows free space on C: and warns under 20 GB; `btb clean --all-published` frees space.
7. Test with a temp folder standing in for Drive.

## Step 8 — Check and stop
1. `pytest` green.
2. Render `costco-ep1` as a **TTS preview** (images missing is fine in preview) so Claude can check pacing: `projects/costco-ep1/out/costco-ep1_preview_TTS.mp4` + `handoff/review_frames/ep1_long.jpg` (24 frames).
3. Send Jaqcus in Telegram: the new episode title (with `| Case #001`), the fact list from `FACT_CHECK.md` with ✅ buttons, and `image_prompts.md`.
4. Write `handoff/REPORT_EP1.md` and **stop** (Jaqcus records voice next).
