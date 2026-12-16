# Phase EP1 Report — Episode 1 (`costco-ep1`) Ready for Recording & Review

## 1. What Was Built & Changed

### Step 0 — Permissions
- **Skipped modifying Antigravity's own permission/settings config** per platform safety rules (never self-modify harness permission/approval state). No code or harness files were modified for Step 0.

### Step 1 — Episode 1 (`costco-ep1`) Facts & Claude Script Import
- Added **12 new facts** to [projects/costco-ep1/facts.json](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/facts.json) (all `verified: false`, `weak_source: false`, backed by primary SEC EDGAR 10-K filings / reputable press from `research/costco/costco_research.md`):
  - **F043**: FY2017 membership fees % of operating income (`69.4%`, `$2,853M / $4,111M`, FY2018 Form 10-K comparative table).
  - **F044**: `$1.50` food-court hot dog + soda combo unchanged since 1985 (NPR / The Public's Radio & CFO Dive quoting Costco executives).
  - **F045–F054**: Full 10-year annual membership fee series FY2017–FY2026 (`$2.85B` → `$5.91B`) with SEC EDGAR Form 10-K URLs for every year.
- Ran live `python -m btb script-import costco-ep1` against Claude's [script_claude_v1.md](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/script_claude_v1.md):
  - **12 sections** (`s01`–`s12`), **1,325 words**, **Flesch Reading Ease 87.0**, **0 flagged sections**, **0 rounding issues**.
  - Generated [script.json](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/script.json) (`"source": "claude"`), [RECORD_ME.md](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/RECORD_ME.md) (`s01.m4a`–`s12.m4a`), [scenes.json](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/scenes.json) (**92 scenes**, **12 distinct scene images** [well within the ≤ 20 budget], **3 fact-backed charts**), [image_prompts.md](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/image_prompts.md) (12 scene images + 3 thumbnail sets), and [packaging.json](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/packaging.json) (5 titles, 3 thumbnails, 0 thumbnail-script mismatches, full SEC EDGAR sources + educational disclaimer).
  - Preserved the already-approved official Costco logo in `projects/costco-ep1/assets/logo.png` + `logo_source.json` (used by Thumbnail Concept B, `"use_logo": true`).

### Step 2 — New Standard Claude Script-Import Workflow
- Added [btb/script_import.py](file:///C:/Users/mokaka/behind-the%20billions/btb/script_import.py): `find_latest_claude_script`, `parse_claude_script`, `check_rounding_issues`, `write_record_me`, `parse_fact_check_md`, and `import_claude_script`.
- Added CLI `python -m btb script-import <slug>` (and `--force` on `btb script`) in [btb/cli.py](file:///C:/Users/mokaka/behind-the%20billions/btb/cli.py).
- Locked `run_script()` in [btb/gemini/steps.py](file:///C:/Users/mokaka/behind-the%20billions/btb/gemini/steps.py) so Gemini will not overwrite an imported Claude script (`source == "claude"`) unless `--force` is explicitly passed; added rounding/length guardrails for backup Gemini scripts.
- Added Telegram `/usescript <slug>`, updated `/import` reply with an `⚡ Use Gemini backup script` button, and wired `_send_script_check` in [btb/bot/app.py](file:///C:/Users/mokaka/behind-the%20billions/btb/bot/app.py) to prefer `FACT_CHECK.md` when present.
- Updated [PROJECT_BRIEF.md](file:///C:/Users/mokaka/behind-the%20billions/PROJECT_BRIEF.md) and [README.md](file:///C:/Users/mokaka/behind-the%20billions/README.md) to document the new standard flow.

### Step 3 — Thumbnail ↔ Script Consistency Check
- Added `_thumbnail_script_mismatches()` in [btb/gemini/steps.py](file:///C:/Users/mokaka/behind-the%20billions/btb/gemini/steps.py) and wired a 1-retry check into `run_package()` (with `thumbnail_warnings` fallback if a mismatch persists). Verified 0 mismatches on `costco-ep1` (Concept A's `$1.50` hot dog is in the script; Concept B uses the approved Costco logo).

### Step 4 — Leftover Fixes from Render Review + Render Bugfix
- **Shorts frame 0 instant draw**: `instant_final=True` honored in [btb/render/scenes_draw.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/scenes_draw.py) (`_draw_mascot`, `CompareScene`), [btb/charts/draw.py](file:///C:/Users/mokaka/behind-the%20billions/btb/charts/draw.py) (`BarChart`), and [btb/shorts/pipeline.py](file:///C:/Users/mokaka/behind-the%20billions/btb/shorts/pipeline.py) (`sub_scenes[0]`).
- **Taller vertical charts**: Expanded vertical `self.plot` in [btb/charts/draw.py](file:///C:/Users/mokaka/behind-the%20billions/btb/charts/draw.py) to `(0.04*W, 0.13*H, 0.96*W, 0.88*H)`.
- **Clear stale Shorts**: [btb/shorts/pipeline.py](file:///C:/Users/mokaka/behind-the%20billions/btb/shorts/pipeline.py) deletes stale `<slug>_short*.mp4` files before writing a new set; deleted stale `projects/costco-pilot/out/shorts/costco-pilot_short3.mp4`.
- **Larger Case-file intro stamp & title**: Enlarged `CASE #NNN` stamp (`0.26*W`) and title (`86*s` / `74*s`) in [btb/brand_assets.py](file:///C:/Users/mokaka/behind-the%20billions/btb/brand_assets.py).
- **Unclipped thumbnail placeholder & non-overlapping arrow**: Wrapped placeholder object text with `render_lines` and guarded arrow (`obj_right_x < 550`) in [btb/thumbs/compose.py](file:///C:/Users/mokaka/behind-the%20billions/btb/thumbs/compose.py).
- **Crop-box negative-offset fix (caught during EP1 render)**: Clamped `box=(x0, y0, x1, y1)` in `MascotScene.frame` and `ImageScene.frame` in [btb/render/scenes_draw.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/scenes_draw.py) so crossfade overshoot never triggers Pillow's `ValueError: box offset can't be negative`.

## 2. Test Results
- Added [tests/test_ep1.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_ep1.py) covering Claude script-import versioning & lock, rounding & `FACT_CHECK.md` parsing, thumbnail-script mismatch detection, and Step 4 (`CompareScene` `instant_final`, `draw_case_intro_frame`, and thumbnail placeholder wrapping).
- Full test suite: **`pytest -q` → 94 passed, 0 failed**.

## 3. Preview Render & Visual Inspection
- Rendered [projects/costco-ep1/out/costco-ep1_preview_TTS.mp4](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/out/costco-ep1_preview_TTS.mp4): **431.20s (7m 11s)**, 1280×720 @ 30 fps, **-14.11 LUFS**, 92 scenes.
- Saved 24-frame contact sheet: [handoff/review_frames/ep1_long.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep1_long.jpg).
- Visual check:
  - `CASE #001` stamp is bold, legible, and well-proportioned; all 7 mascot poses have clean halo-free cutouts; charts (`Annual Sales Comparison`) and gold `big_number` slides are sharp and readable.
  - **2 tiny visual notes for Claude's next polish pass (non-blocking):**
    1. Intro title `"How Costco Makes Money Selling Cheap Stuff"` wrapped onto 2 lines and truncated `"Stuff"` (`draw_case_intro_frame` title box height / line limit).
    2. `big_number` for `$1.50` renders as `$1.5` because `fmt_number` strips trailing decimal zeros on currency values.

## 4. Telegram Delivery (Ready for Jaqcus)
- Sent to `ADMIN_CHAT_ID` via `@BehindBillionsBot`:
  1. All **28 `FACT_CHECK.md` rows** with inline `✅ Verified` / `✏️ Needs fix` buttons (wired to `fact_ok:costco-ep1:<FID>`).
  2. Full `image_prompts.md` (chunked messages + `.md` file attachment).
  3. `RECORD_ME.md` (`s01.m4a`–`s12.m4a`) as a `.md` file attachment.

## 5. Files Changed / Added
- Code: `btb/script_import.py`, `btb/gemini/steps.py`, `btb/cli.py`, `btb/bot/app.py`, `btb/render/scenes_draw.py`, `btb/shorts/pipeline.py`, `btb/charts/draw.py`, `btb/brand_assets.py`, `btb/thumbs/compose.py`
- Tests: `tests/test_ep1.py`
- Docs & Reports: `PROJECT_BRIEF.md`, `README.md`, `handoff/REPORT_EP1.md`, `handoff/review_frames/ep1_long.jpg`
- Episode 1 project: `projects/costco-ep1/{facts.json, script.json, script.md, RECORD_ME.md, scenes.json, image_prompts.md, packaging.json, out/costco-ep1_preview_TTS.mp4}`
- Cleanup: deleted stale `projects/costco-pilot/out/shorts/costco-pilot_short3.mp4`

## 6. Next Action (STOP HERE)
**Stopped as instructed.** Ready for Jaqcus to:
1. Tap `✅ Verified` on the 28 fact-check messages in Telegram (checking `F013` and `F027` closely).
2. Generate the 12 scene images (+ optional thumbnail images) from `image_prompts.md` and send them in Telegram.
3. Record `s01.m4a`–`s12.m4a` in real voice from `RECORD_ME.md` and send them as Files in Telegram.
