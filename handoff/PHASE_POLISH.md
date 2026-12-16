# PHASE POLISH — fixes and upgrades before Episode 1

**Read `PROJECT_BRIEF.md` and `handoff/REVIEW_QUEUE_B.md` first.** Jaqcus gives you full permission to run every step yourself (installs, commands, scripts, git commit/push, editing workflows) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report.

Run the steps below **in order as one queue**. After each step: run its tests + a dry-run, **fix all errors before moving on**, commit (after `git pull --rebase`) and push. At the end write `handoff/REPORT_POLISH.md` (brief's report format). If you run out of quota, write `handoff/PROGRESS.md` first.

## Step 1 — Final prompts + new placeholders
1. Wire new placeholders before installing the prompts:
   - `run_script`: `{research_notes}` = full `research.md` (strip `[span_x]` markers, cap ~30,000 chars), `{recent_hook_styles}` = `hook_style`/`structure` of the last 4 projects (by mtime), or "(none yet)".
   - `run_topics`: `{recent_hook_styles}` same source.
   - Save `structure` from the script response into `script.json` next to `hook_style`.
2. Keep new optional output fields: `fact_ids` per scene (normalizer must not drop it), `use_logo` per thumbnail, `chapters` in packaging.
3. Copy `handoff/prompts_v1/*.md` over `prompts/*.md`.
4. Test: render every template with realistic values and assert **no `{placeholder}` token is left** (regex `\{[a-z_]+\}`), and that each step's validator still accepts the dry-run fixtures (update fixtures for new fields).

## Step 2 — Safety gates (monetization)
1. **No TTS in final renders:** non-preview `render`/`pilot`/bot final render refuses when any section audio is missing (clear message listing missing `sNN.m4a`), unless `--allow-tts`. Output names keep `_TTS` when allowed. Bot never offers a TTS final.
2. **Verified-facts gate:** final render, `package` and `/published` check every `fact_ids` used in scenes; if any is not `verified: true`, stop with the list (bot shows ✅ buttons for exactly those facts). Override `--allow-unverified` (logged in `build/overrides.log`). Scenes with chart/bignumber/compare but no `fact_ids` → validator warning.
3. Tests for both gates.

## Step 3 — Shorts caption band (fix overlap)
1. Define a vertical layout in `config/brand.yaml` `layout.short`:
   - hook pill: top band 9–17% height
   - **visual band: 18–62%** (mascot, charts, images are fitted/scaled into this band only; never drawn below 62%)
   - **caption band: 66–78%**, caption centre `y_ratio: 0.72`
   - bottom 20% and right 15% stay clear (platform UI).
2. Update `ShortsCaptions` (and `caption_box`) to use the caption band; captions get a subtle translucent navy pill behind them (radius 24 px, ~55% opacity) for readability; max 2 lines inside the band; shrink font before ever leaving the band.
3. Re-layout vertical scene rendering so no visual element enters the caption band.
4. Tests: for sampled frames of each `costco-pilot` Short, caption box ⊂ caption band, and no visual layer bbox overlaps the caption band. Re-render the 3 pilot Shorts and save a contact sheet `out/shorts/shorts_check.png` (frames at 1 s, 10 s, 20 s of each).

## Step 4 — Company logo in thumbnails
1. Optional file `projects/<slug>/assets/logo.png` (or `.svg` converted with cairosvg). Jaqcus supplies it from the company's official press/brand page; **never auto-download**.
2. `btb/thumbs/compose.py`: when a concept has `use_logo: true` and the file exists, place the logo **unaltered** (no recolour, no distortion, keep aspect, keep clear space) inside a white rounded card, max 18% of thumbnail width, in a corner away from the text; the detective stays the largest element.
3. If `use_logo` but no file → render without logo and print a note.
4. Tests: logo bbox ≤ 18% width, doesn't overlap the text box or mascot face area.

## Step 5 — Deep Research import
1. New command `python -m btb research-import <slug> <file> [--topic "..."]` accepting `.md`, `.txt`, `.docx` (python-docx) and bot upload (`/import <slug>` then send the file).
2. Save original to `projects/<slug>/research_deep.<ext>`; write cleaned `research.md` (remove `[span_N](start_span)` markers, unescape `\$ \- \. \_`, fix `$303,154million(` style glue).
3. Parse the JSON facts block (Claude's Deep Research format: `id, claim, value, unit, period, source_title, source_url, source_type, confidence, status`) → map into `facts.json` (`year`←`period`, `source`←`source_title`, keep `confidence`, `source_type`), all `verified: false`. Flag weak sources (blog, medium.com, scribd, wikipedia, reddit, cheapism, unknown domains) as `weak_source: true`; weak-source facts can't be verified in the bot without a replacement URL.
4. `research_meta.json`: summary = the report's executive summary; `research_source: "deep_research"`.
5. `btb research` and `make` must **not overwrite** when `research_source == "deep_research"` (skip research, continue with script) unless `--force`.
6. Import the existing Costco research as a test: `research/costco/costco_research.md` → `projects/costco-ep1/` (no Gemini calls), check 42 facts mapped, 2 flagged weak/unconfirmed as in `research/costco/REVIEW_by_Claude.md`.

## Step 6 — Chapters, sources, captions spacing, halo
1. Packaging: append **chapters** to the description from real section start times (first `0:00`, ≥3 chapters, each ≥10 s; merge short sections) using `chapters` titles.
2. Sources list in descriptions excludes `weak_source` facts.
3. Long-form: reserve a bottom caption band; chart source text sits ≥24 px above the caption box. Test it.
4. Cutouts: rembg with alpha matting + 1–2 px alpha erosion + white-fringe decontamination for all mascot/prop cutouts; regenerate cached cutouts; verify `pose_shocked` halo is gone (save a before/after crop to `build/halo_check.png`).

## Step 7 — CI and git hygiene
1. `daily_channel.yml`: add `concurrency: {group: daily-channel, cancel-in-progress: false}`, `timeout-minutes: 5`, `actions/setup-python` pip cache with a tiny `requirements-ci.txt` (pillow, numpy, PyYAML, python-dotenv, python-telegram-bot), and `git pull --rebase` before `git push` (retry once).
2. Every local command that commits (orchestrator, bot `/published`, channel bank refresh) runs `git pull --rebase --autostash` first; on conflict in `data/facts_bank.json`, merge by union of posted IDs.
3. `doctor` warns if local `main` is behind `origin/main`.

## Step 8 — Backup
1. After every final render: copy `out/` (video, Shorts, thumbnails, srt, packaging.json) to `BACKUP_DIR/Review/<slug>/`.
2. On `/published`: move that folder to `BACKUP_DIR/Published/<slug>/` and add script.md, facts.json, research.md, audio/, images/.
3. Never copy `.venv`, `.git`, `build/`. Skip with a warning if `BACKUP_DIR` is unset. Tests with a temp dir.

## Step 9 — Brand identity: the detective everywhere (brief section 3b)
1. `config/brand.yaml`: add `mascot: {name: "Detective Buck", catchphrase_open: "Let's investigate.", catchphrase_close: "Case closed.", reference: assets/mascot/sheet_reference.png}`. Empty name = skip name in text.
2. **Case-file intro** (2–3 s, after the hook scene): navy background, detective slides in, red "CASE #NNN" rubber-stamp animation + episode title, `ding` SFX. Episode number from `data/tracking.csv` (next number) or `scenes.json` `episode`.
3. **Corner bug:** detective head cutout (make `assets/mascot/bug_head.png` from `pose_neutral.png`, circular crop, white ring), top-right, ~7% of frame width, 70% opacity, on every non-mascot scene in long videos; not on Shorts (UI clutter) and not during intro/outro.
4. **"Case closed" outro** (5–8 s): detective `pose_smug` + "CASE CLOSED" stamp + "Next case:" line from packaging; layout leaves the right 40% free for YouTube end-screen elements (1 video + subscribe).
5. **Coverage check:** validator warns if a section has no mascot scene or mascot scenes < 25% of all scenes; `scenes.md` prompt already asks for poses per emotion.
6. **Shorts:** small detective head in the hook pill for the first 2 s (end card already has him).
7. **Thumbnails:** assert detective bbox is the largest element; if a concept has no `mascot_pose`, default to `pose_shocked.png`.
8. **Channel assets:** export `out/brand/` → `avatar_800.png` (detective head on navy, circle-safe), `banner_2560x1440.png` (detective + "Behind the Billions" + "How companies really make money", inside the 1546x423 safe area), `telegram_avatar_640.png`, `watermark_150.png` (for YouTube Studio branding watermark).
9. Tests: intro/outro durations, bug placement/opacity, coverage warning, brand exports sizes.

## Step 10 — Visual fixes from Claude's review of the pilot videos
(see `handoff/review_frames/long_sheet.jpg` and `shorts_sheet.jpg`)
1. **Shorts hook:** the hook pill must use `shorts.json` `hook_text` (strong ≤6-word hook), never the first words of the script. Remove the faint duplicate title "ghost" behind the pill. First frame = a big visual (mascot large or the key number), never a mostly empty navy screen.
2. **Shorts fill the frame:** in the visual band, charts/compare/bignumber scale to ~90% of band width; mascot at least 30% of frame height. No large empty navy areas. Vertical compare = stacked boxes fully inside the band (caption band stays clear).
3. **Shorts counters:** bignumber/counter in Shorts finish counting within 0.6 s (no odd partial values like 6.2% / 15.3% on screen for long). Long videos: count-up ≤ 1.2 s.
4. **No overlapping Shorts:** validator rejects shorts whose scene ranges overlap or repeat the same key fact; the 3–4 Shorts must cover different facts.
5. **Compare colours:** red only means loss/decline. Our subject company = gold, competitor = white/neutral, growth = green. (Pilot shows Walmart in red, which reads as "bad".)
6. **Long captions:** break captions at punctuation/phrase boundaries (never leave "the", "a", "of" dangling at the end); add a soft dark rounded backing (≈45% opacity) behind captions so white text stays readable on the light warehouse floor.
7. **Title cards:** dim + slightly blur the background image behind section titles (or use a navy panel) so titles don't fight with busy art.
8. **Charts:** axes + first data visible within 0.3 s of the scene starting (no empty chart frames).
9. **End of long video:** replace the current "Behind the Billions / Subscribe" card with the Step 9 "Case closed" outro.
10. Re-render `costco-pilot` (TTS preview) + its Shorts and save fresh contact sheets to `handoff/review_frames/after_*.jpg` for Claude.

## Gate
- `pytest` all green; dry-run `make` → render → shorts → thumbs on a demo project.
- Real (non-dry) check on `costco-pilot`: Shorts contact sheet + halo check + one thumbnail with a placeholder logo saved.
- `handoff/REPORT_POLISH.md` written. **Stop** — Phase 08 is planned separately.
