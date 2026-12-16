# REPORT POLISH — Fixes & Upgrades Before Episode 1 (Steps 1–8)

## 1. Summary
All 8 steps of `handoff/PHASE_POLISH.md` are complete, tested (**78/78 pytest passing**), committed, and pushed. Claude's final v1 prompts are installed and wired, monetization safety gates (no TTS in final renders + verified-facts gate) are enforced, Shorts captions sit cleanly in a dedicated 66–78% band with zero overlap, thumbnails support optional unaltered company logos, Gemini Deep Research imports directly (`costco-ep1`: 42 facts, 2 weak flagged), chapters/caption spacing/halo-free cutouts are verified visually, CI & git rebase hygiene are hardened, and `BACKUP_DIR` now supports `Review/` and `Published/` tiers.

## 2. What was built
- **Step 1 — Final prompts & new placeholders:** Copied all 9 templates from `handoff/prompts_v1/*.md` to `prompts/*.md`. Wired `{research_notes}` (full cleaned `research.md`, stripped of `[span_x]` markers, capped ~30k chars) and `{recent_hook_styles}` (last 4 projects by mtime) in [btb/gemini/steps.py](btb/gemini/steps.py). Preserved `structure` in `script.json`, `fact_ids` per scene, `use_logo` per thumbnail, and `chapters` in `packaging.json`. Updated dry-run fixtures in [btb/gemini/client.py](btb/gemini/client.py).
- **Step 2 — Monetization safety gates:** Created [btb/gates.py](btb/gates.py) and wired into [btb/render/pipeline.py](btb/render/pipeline.py), [btb/pilot.py](btb/pilot.py), [btb/gemini/steps.py](btb/gemini/steps.py), [btb/orchestrator.py](btb/orchestrator.py), [btb/bot/app.py](btb/bot/app.py), [btb/scenes.py](btb/scenes.py), and [btb/cli.py](btb/cli.py). Non-preview final renders refuse TTS unless `--allow-tts` (bot never offers TTS final). Final render, `package`, and `/published` refuse unverified scene `fact_ids` unless `--allow-unverified` (logged to `build/overrides.log`; bot sends ✅/✏️ buttons for exactly the missing facts). Numeric scenes without `fact_ids` trigger validator warnings.
- **Step 3 — Shorts caption band (fix overlap):** Added `layout.short` to [config/brand.yaml](config/brand.yaml) (`hook_band: 9–17%`, `visual_band: 18–62%`, `caption_band: 66–78%`, `safe_right: 85%`, `safe_bottom: 80%`). Updated `ShortsCaptions` in [btb/captions/render.py](btb/captions/render.py) with translucent navy pill (`radius=24`, ~55% opacity) and max 2 lines inside the band. Refactored all vertical scenes in [btb/render/scenes_draw.py](btb/render/scenes_draw.py) to composite strictly inside the framed 18–62% visual band. Re-rendered all 3 `costco-pilot` Shorts and generated `projects/costco-pilot/out/shorts/shorts_check.png`.
- **Step 4 — Company logo in thumbnails:** Updated [btb/thumbs/compose.py](btb/thumbs/compose.py) to load optional unaltered user-supplied `projects/<slug>/assets/logo.{png,svg}` (never auto-downloaded) inside a white rounded card (≤ 18% thumbnail width) in the bottom-left corner away from text and mascot.
- **Step 5 — Deep Research import:** Created [btb/research_import.py](btb/research_import.py) (`python -m btb research-import <slug> <file> [--topic "..."]` + bot `/import <slug>`), installed/pinned `python-docx==1.2.0`, cleaned Google Docs Markdown exports (`[span_N]`, backslash escapes, glued units), parsed both fenced and backtick-per-line JSON fact blocks, flagged weak/unconfirmed sources (`weak_source: true`, blocked from bot verification without replacement URL), and guarded `btb research`/`make` from overwriting `research_source == "deep_research"` unless `--force`. Imported `research/costco/costco_research.md` → `projects/costco-ep1/` (**42 facts, 2 flagged: `F013`, `F027`**).
- **Step 6 — Chapters, sources, caption spacing, cutout halo:** Added YouTube chapters (`0:00` start, ≥ 10 s merging short sections, ≥ 3 chapters) and `weak_source` exclusion to [btb/gemini/steps.py](btb/gemini/steps.py). Enforced ≥ 24 px gap between chart source text and `LongCaptions` in [btb/charts/draw.py](btb/charts/draw.py) and [btb/captions/render.py](btb/captions/render.py). Upgraded [btb/render/layers.py](btb/render/layers.py) `cutout()` with fast `scipy.ndimage.label` border-connected white-backdrop removal + `rembg` alpha matting + 1 px alpha erosion + white-fringe decontamination (`v3_` cache). Visually verified `pose_shocked` halo completely gone in `projects/costco-pilot/build/halo_check.png`.
- **Step 7 — CI & git hygiene:** Added [requirements-ci.txt](requirements-ci.txt), updated [.github/workflows/daily_channel.yml](.github/workflows/daily_channel.yml) (`concurrency`, `timeout-minutes: 5`, pip cache, `git pull --rebase` + retry), created [btb/git_sync.py](btb/git_sync.py) (auto-merges `data/facts_bank.json` conflicts by union of posted IDs), and added origin-behind check to [btb/doctor.py](btb/doctor.py).
- **Step 8 — Backup tiers:** Added `backup_review` (`BACKUP_DIR/Review/<slug>/` after final renders) and updated `backup_project` (moves `Review/<slug>/` → `Published/<slug>/` + adds scripts/research/audio/images on `/published`, never copying `.venv`/`.git`/`build/`) in [btb/orchestrator.py](btb/orchestrator.py) and [btb/render/pipeline.py](btb/render/pipeline.py).
- **Tests:** Created [tests/test_polish.py](tests/test_polish.py) covering all 8 steps.

## 3. Every change in plain words
- Installed Claude's final v1 prompts and wired full Deep Research notes + recent hook/structure history so episodes stay varied and rich.
- Locked down monetization safety: final renders refuse TTS unless explicitly overridden, and unverified scene facts block final render, `package`, and `/published`.
- Fixed the Shorts caption overlap by giving visuals a framed 18–62% band and captions a dedicated 66–78% translucent navy pill band, verified visually on `costco-pilot`.
- Added optional unaltered company logo cards in thumbnails (user-supplied only) and verified zero overlap with text or mascot.
- Built `research-import` for `.md`/`.txt`/`.docx` Gemini Pro Deep Research exports and imported Costco's 42 facts into `projects/costco-ep1/`.
- Added automatic YouTube chapters, excluded weak sources from descriptions, verified ≥ 24 px chart-to-caption spacing, and eliminated the `pose_shocked` white cutout halo.
- Hardened the daily GitHub Actions workflow and added automatic `facts_bank.json` union-merge on rebase conflicts.
- Split `BACKUP_DIR` into `Review/<slug>/` (on final render) and `Published/<slug>/` (on `/published`).

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (78 passed)**.
- Dry-run `make` → `render` → `shorts` → `thumbs` on `demo-polish`: **PASS**.
- Real `costco-pilot` checks:
  - `projects/costco-pilot/out/shorts/shorts_check.png`: visually verified (zero visual/caption overlap).
  - `projects/costco-pilot/build/halo_check.png`: visually verified (white halo completely gone).
  - `projects/costco-pilot/out/thumbs/thumb_logo_check.png`: generated (`logo_box=[56, 563, 286, 678]`, ≤ 18% width, no overlap).
- Real Deep Research import: `projects/costco-ep1/` (**42 facts, 2 weak/unconfirmed: `F013`, `F027`**).

## 5. Needs Jaqcus
- None blocking for Phase Polish. Set `BACKUP_DIR=` in `.env` whenever ready to enable automatic `Review/` and `Published/` Drive backups.

## 6. Known issues / next
- Proceeding directly to `handoff/PHASE_POLISH_2.md` (Steps 9–12: Detective Buck brand identity, pilot visual fixes, karaoke long-video captions, and `after_*.jpg` review sheets).
