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

## Step 4 — Leftovers from Claude's render review
1. **Shorts frame 0:** Short 2 opens on an empty "How Much Each Store Keeps Per Sale" panel. Compare/chart scenes must be fully drawn at t = 0 when they open a Short. Detective must be fully on screen at t = 0 (no slide-in at the start of a Short).
2. **Shorts vertical charts:** bars still sit small in the lower-left of the band with empty space above. Scale the chart to fill the band (bars ≥ 60% of band height at the max value).
3. Delete the stale `projects/costco-pilot/out/shorts/costco-pilot_short3.mp4` (540x960 leftover from an older run). The pipeline must clear old Shorts files before writing a new set.
4. **Case-file intro:** the stamp is still small (~10% width) and the title text is small. Stamp ≈ 22% of frame width, title ≥ 72 px at 1080p, as specified.
5. **Thumbnail placeholder object** (when `thumb_obj_X.png` is missing): no clipped text inside the box, and the arrow must not overlap it. Previews only.

## Step 5 — Check and stop
1. `pytest` green.
2. Render `costco-ep1` as a **TTS preview** (images missing is fine in preview) so Claude can check pacing: `projects/costco-ep1/out/costco-ep1_preview_TTS.mp4` + `handoff/review_frames/ep1_long.jpg` (24 frames).
3. Send Jaqcus in Telegram: the fact list from `FACT_CHECK.md` with ✅ buttons, and `image_prompts.md`.
4. Write `handoff/REPORT_EP1.md` and **stop** (Jaqcus records voice next).
