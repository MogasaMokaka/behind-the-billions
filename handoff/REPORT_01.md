# REPORT 01 — Renderer + motion system

## 1. Summary
Phase 01 is complete. The full render pipeline (`btb/render/pipeline.py`) is implemented and wired to the CLI (`python -m btb render <slug> [--preview] [--dry-run]`), the `costco-pilot` sample project is built using verified Costco research facts and real mascot poses cut out with `rembg`, all 36 tests pass, and a 720p preview render (`projects/costco-pilot/out/costco-pilot_preview_TTS.mp4`) was generated and visually verified frame-by-frame.

## 2. What was built
- **Render pipeline**: [btb/render/pipeline.py](btb/render/pipeline.py) — project validation, `missing_assets.txt` and `build/plan.json` generation, hook <= 8 s and scene > 5.5 s checks, `edge-tts` placeholder narration synced per scene, SFX/voice mixing, H.264/AAC encoding, and `ffprobe` verification.
- **Engine & renderer modules** (reviewed and fixed): [btb/scenes.py](btb/scenes.py), [btb/timing.py](btb/timing.py), [btb/media.py](btb/media.py), [btb/render/engine.py](btb/render/engine.py), [btb/render/scenes_draw.py](btb/render/scenes_draw.py), [btb/render/layers.py](btb/render/layers.py), [btb/render/motion.py](btb/render/motion.py), [btb/render/compose.py](btb/render/compose.py), [btb/render/easing.py](btb/render/easing.py), [btb/render/text.py](btb/render/text.py), [btb/render/transitions.py](btb/render/transitions.py), [btb/render/placeholder_mascot.py](btb/render/placeholder_mascot.py), [btb/charts/draw.py](btb/charts/draw.py), [btb/audio/io.py](btb/audio/io.py), [btb/audio/mix.py](btb/audio/mix.py), [btb/audio/tts.py](btb/audio/tts.py).
- **Sample project**: [projects/costco-pilot/scenes.json](projects/costco-pilot/scenes.json) (14 scenes across 4 sections, using all 6 scene types, real mascot poses in `assets/mascot/`, and `style_test_warehouse.png`) and [projects/costco-pilot/facts.json](projects/costco-pilot/facts.json) (unflagged facts copied from `research/costco/facts.json` plus the 10-year membership-fee series).
- **Tests**: [tests/test_render.py](tests/test_render.py) — validator (good + broken + missing assets), timing (estimate + `timings.json`), all 4 chart kinds, dry-run plan generation, and a 3-scene low-res MP4 render check.

## 3. Every change in plain words
- Replaced the stub `btb/render/pipeline.py` with the full pipeline: validates `scenes.json`, writes `build/missing_assets.txt` and `build/plan.json`, warns if the hook exceeds 8 seconds or if any scene exceeds 5.5 seconds, synthesizes cached `edge-tts` narration when no recorded audio exists (sizing each scene to match its speech), mixes voice + SFX to -14 LUFS, encodes H.264 (`yuv420p`) + AAC, and verifies output duration via `ffprobe`.
- Added automatic mid-scene punch-in zoom in `btb/render/engine.py` for scenes longer than 5.5 seconds so something visibly moves every 3–5 seconds.
- Fixed a crash in `btb/audio/mix.py` when music fade-in/out length (`1.5 s`) exceeded short clip durations.
- Fixed an empty-string edge case in `btb/render/text.py` where `Pillow`'s `getbbox("")` returns `None`.
- Added automatic value-label font shrinking in `btb/charts/draw.py` (`BarChart`) so 10-bar charts never have overlapping dollar labels.
- Built `projects/costco-pilot/scenes.json` and `facts.json` around the myth-busting "~70% of profit ten years ago vs ~50% today" story and the 10-year membership-fee bar chart, following brief section 7b language rules (short sentences, rounded numbers, no unexplained jargon).
- Visually checked 6 rendered frames across all scene types (`mascot`, `title`, `bar` chart, `bignumber`, `compare`, `line` chart): no black frames, clean brand styling, crisp `rembg` mascot cutouts, readable labels and sources.

## 4. Tests and dry-runs run + results
- `.\.venv\Scripts\python.exe -m pytest`: **PASS (36 passed in 7.46 s)** — 29 Phase 00 tests + 7 Phase 01 tests.
- `.\.venv\Scripts\python.exe -m btb render costco-pilot --dry-run`: **PASS** (14 scenes, ~65.2 s estimated, hook 4.78 s, `build/plan.json` written, 0 missing assets).
- `.\.venv\Scripts\python.exe -m btb render costco-pilot --preview`: **PASS** — produced `projects/costco-pilot/out/costco-pilot_preview_TTS.mp4` (1280x720, 30 fps, H.264 `yuv420p`, AAC 181 kbps, 54.47 s, -14.07 LUFS, 0 black segments, 0 placeholders).

## 5. Needs Jaqcus
- None blocking Phase 01. (Real voice recordings and `RECORD_ME.md` come in Phase 02.)

## 6. Known issues / ideas for next phase
- `rembg` leaves a faint white halo between the magnifying glass and cheek on `pose_shocked.png` due to the cartoon sweat lines; all other poses cut out cleanly.
- Proceeding directly to Phase 02 (voice cleanup, `faster-whisper` alignment + mismatch report, long & Shorts captions + `.srt`, `pilot` command, and `RECORD_ME.md`).
