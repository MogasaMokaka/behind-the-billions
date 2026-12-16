# REPORT POLISH 2 — Brand (Detective Buck), Visual Fixes & Karaoke Captions (Steps 9–12)

## 1. Summary
All 4 steps of `handoff/PHASE_POLISH_2.md` (Steps 9–12) are complete, visually verified on fresh `costco-pilot` renders, tested (**82/82 pytest passing**), committed, and pushed. Detective Buck is now wired across intros, outros, corner bugs, Shorts hooks, thumbnails, and exported channel assets (`out/brand/`); all pilot visual issues flagged by Claude are resolved; long videos now render fixed-position gold-highlighted karaoke captions with a soft dark backing; and fresh review sheets (`after_long.jpg`, `after_shorts.jpg`, `after_thumbs.jpg`, `after_karaoke.jpg`) are saved in `handoff/review_frames/`.

## 2. What was built
- **Step 9 — Detective Buck brand identity:**
  - Added `mascot` block (`Detective Buck`, `"Let's investigate."`, `"Case closed."`, `sheet_reference.png`) to [config/brand.yaml](config/brand.yaml).
  - Created [btb/brand_assets.py](btb/brand_assets.py) + `python -m btb brand-assets`: generates `assets/mascot/bug_head.png` (circular crop + white ring from `pose_neutral.png`), exports `out/brand/avatar_800.png`, `banner_2560x1440.png` (strictly inside the 1546x423 safe area), `telegram_avatar_640.png`, and `watermark_150.png`.
  - Built 2.5 s **Case-file intro** (navy background, Detective Buck slides in, red `"CASE #NNN"` rubber stamp + episode title + `ding` SFX) and 6.0 s **"Case closed" outro** (Detective Buck `pose_smug` + `"CASE CLOSED"` stamp + `"Next case:"` line, leaving the right 40% completely free for YouTube end screens), auto-injected cleanly into multi-section long videos via `inject_brand_bookends` in [btb/render/pipeline.py](btb/render/pipeline.py).
  - Added **corner bug** (top-right, ~7% width, 70% opacity, long videos only on non-mascot scenes, never on Shorts or intro/outro) in [btb/render/engine.py](btb/render/engine.py).
  - Added mascot coverage warnings (`< 25%` overall or any section without a mascot scene) in [btb/scenes.py](btb/scenes.py), Detective Buck head icon in the Shorts hook pill in [btb/shorts/pipeline.py](btb/shorts/pipeline.py), and `pose_shocked.png` default fallback in [btb/thumbs/compose.py](btb/thumbs/compose.py).
- **Step 10 — Pilot visual fixes:**
  - Updated [btb/shorts/pipeline.py](btb/shorts/pipeline.py): punchy ≤ 6-word `hook_text` (not raw first script words), added `validate_shorts_no_overlap` rejecting overlapping scene ranges or repeated key `fact_ids`, non-overlapping picking for full-length videos.
  - Updated [btb/render/scenes_draw.py](btb/render/scenes_draw.py) and [btb/charts/draw.py](btb/charts/draw.py): vertical mascot ≥ 30% of frame height (`0.36 * H`), Shorts counters finish within 0.6 s (`0.55 s`) and long counters ≤ 1.2 s (`1.15 s`), chart bars/data start drawing within 0.05 s (no empty initial frames), default compare colours set to `gold` (subject) vs `white` (competitor) — updated `costco-pilot` `sc008` so Walmart is neutral white instead of red — and `TitleScene` now blurs & dims background art behind section titles.
  - Updated [btb/captions/srt.py](btb/captions/srt.py) to prevent dangling articles/prepositions (`the`, `a`, `of`, `to`, `in`, etc.) at the end of long caption lines.
- **Step 11 — Karaoke captions for long videos:**
  - Added `highlight`, `highlight_color`, `spoken_color`, `upcoming_color`, and `backing_opacity: 0.45` to `captions.long` in [config/brand.yaml](config/brand.yaml).
  - Upgraded `LongCaptions` in [btb/captions/render.py](btb/captions/render.py): lays out each line **once** with fixed word positions (zero jitter), highlights the currently spoken word in brand gold with a 3 px underline on a soft dark rounded backing (~45% opacity), clears highlight on silence > 0.6 s, falls back to even word timing when unaligned, shifts timestamps cleanly around the injected Case-file intro, and keeps ≥ 24 px clear of chart source text.
  - Rendered 15-second sample `projects/costco-pilot/out/karaoke_sample.mp4` and `handoff/review_frames/after_karaoke.jpg`.
- **Step 12 — Brief, renders & review sheets:**
  - Synced [PROJECT_BRIEF.md](PROJECT_BRIEF.md) Section 5 with the karaoke long-video captions and 66–78% Shorts caption band.
  - Re-rendered `costco-pilot` (720p TTS preview, 58.63 s, -14.13 LUFS), all 3 Shorts, and all 3 thumbnails, and saved `handoff/review_frames/after_long.jpg` (16 frames), `after_shorts.jpg` (18 frames: 6 per Short), and `after_thumbs.jpg`.
- **Tests:** Created [tests/test_polish2.py](tests/test_polish2.py) covering Steps 9, 10, and 11.

## 3. Every change in plain words
- Built Detective Buck's complete visual identity: `bug_head.png`, channel avatar/banner/watermark exports in `out/brand/`, animated 2.5 s Case-file intro with red `CASE #001` stamp, 6.0 s `CASE CLOSED` outro with right 40% clear for YouTube end screens, top-right corner bug on non-mascot long scenes, and Detective Buck icon inside Shorts hook pills.
- Fixed every visual issue from Claude's review: faster counters (≤ 0.6 s Shorts, ≤ 1.2 s long), immediate chart bars, neutral white competitor compare bars instead of red, blurred/dimmed title card backgrounds, no dangling articles on caption lines, and non-overlapping Shorts validation.
- Upgraded long-video captions to fixed-position karaoke gold word highlight on a translucent dark backing pill, visually verified with zero jitter.
- Re-rendered `costco-pilot` (long preview, 3 Shorts, 3 thumbnails) and saved fresh before/after review sheets in `handoff/review_frames/`.

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (82 passed)**.
- `.venv\Scripts\python -m btb brand-assets`: **PASS** (`out/brand/avatar_800.png`, `banner_2560x1440.png`, `telegram_avatar_640.png`, `watermark_150.png`, `assets/mascot/bug_head.png`).
- `costco-pilot` renders + review sheets:
  - `projects/costco-pilot/out/costco-pilot_PILOT_preview_TTS.mp4` (58.63 s, -14.13 LUFS, 0 alignment mismatches) → `handoff/review_frames/after_long.jpg` (16 frames, visually verified).
  - `projects/costco-pilot/out/shorts/costco-pilot_short1..3.mp4` → `handoff/review_frames/after_shorts.jpg` (18 frames, visually verified).
  - `projects/costco-pilot/out/thumbs/thumb_A..C.png` → `handoff/review_frames/after_thumbs.jpg`.
  - `projects/costco-pilot/out/karaoke_sample.mp4` → `handoff/review_frames/after_karaoke.jpg` (visually verified).

## 5. Needs Jaqcus
- Upload the exported brand assets in `out/brand/` (`avatar_800.png`, `banner_2560x1440.png`, `watermark_150.png`, `telegram_avatar_640.png`) to YouTube Studio and your Telegram channel whenever ready.
- Review `handoff/review_frames/after_long.jpg`, `after_shorts.jpg`, `after_thumbs.jpg`, and `after_karaoke.jpg` with Claude.

## 6. Known issues / next
- Stopping here per `handoff/PHASE_POLISH_2.md` for Claude's review before Phase 08 or Episode 1 production.
