# REPORT POLISH 3 — True Vertical Shorts, Cinematic Intro/Outro, Natural Karaoke & Episode 1 Prep

## 1. Summary
`handoff/PHASE_POLISH_3.md` (Steps 1–8) is complete, visually verified on fresh `costco-pilot` renders (including **final 1080x1920 Shorts**), tested (**87/87 pytest passing**), committed, and pushed. Episode 1 (`projects/costco-ep1/`) is fully prepared with live v1 Gemini calls (`script`, `scenes`, `image_prompts.md` incl. thumbnail prompts, `packaging.json`, and `RECORD_ME.md`) and stopped before rendering for Claude's script review.

## 2. What was built
- **Step 0 — Permission settings (Needs Jaqcus):** Not modified by the agent because writing to the CLI harness's own permission/approval config is outside agent safety boundaries. Jaqcus can grant prefix-level "always allow" directly from the CLI prompt or in his local `settings.json`.
- **Step 1 — True 1080x1920 vertical Shorts layout:** Updated [config/brand.yaml](config/brand.yaml) (`visual_band: [0.10, 0.62]`, `hook_band: [0.02, 0.095]`), [btb/render/scenes_draw.py](btb/render/scenes_draw.py) (5%–95% full-width band, centered unclipped text panels, big numbers ≥ 160 px, detective ≥ 38% frame height, stacked compare boxes), and [btb/charts/draw.py](btb/charts/draw.py) (tall vertical chart plot `16%–84%`, labels ≥ 34 px).
- **Step 2 — Shorts hooks, symbol preservation & 1080x1920 finals:** Updated [btb/shorts/pipeline.py](btb/shorts/pipeline.py) to preserve `% $ ? ! , .` via `unit_affixes`, show final value from frame 0 (`instant_final`) when a Short opens on `bignumber`/`counter`/`compare`, name preview Shorts `*_preview.mp4` while keeping final Shorts 1080x1920, reuse existing `shorts.json` unless `repick=True`, removed leftover `"The Costco Myth"` text on `costco-pilot` `sc001`, and regenerated `projects/costco-pilot/shorts.json` with the live v1 `shorts_pick` prompt (`THE COSTCO PROFIT MYTH`, `HOW COSTCO SELLS SO CHEAP`).
- **Step 3 — Bigger cinematic intro & outro:** Upgraded [btb/brand_assets.py](btb/brand_assets.py) with textured red rubber-stamps (`CASE #001` / `CASE CLOSED`, ~22% width, −8° rotation, 1.3→1.0 stamp-down), ≥ 72 px 2-line intro title (no tiny catchphrase text), merged Case-file intro replacing any duplicate title card right after the Hook, and outro showing `Next case:` + actual next topic title (≥ 56 px, right 40% clear for YouTube end screens).
- **Step 4 — No empty or half-drawn frames:** Tightened [btb/render/motion.py](btb/render/motion.py) (`ENTRANCE_S=0.36`, `POP_S=0.32`, `BOUNCE_S=0.40`, delay clamped ≤ 0.15 s), sped up `LineChart` in [btb/charts/draw.py](btb/charts/draw.py) to draw within 1.2 s, simplified preview missing-image cards in [btb/render/layers.py](btb/render/layers.py) (branded navy + small `IMGxx missing` tag), and added `check_missing_images_gate` in [btb/gates.py](btb/gates.py) (final renders refuse missing scene images unless `--allow-missing-images`, logged to `build/overrides.log`).
- **Step 5 — Natural karaoke word spacing:** Updated `LongCaptions` in [btb/captions/render.py](btb/captions/render.py) to advance each word by exact `font.getlength(word) + font.getlength(" ")` (transparent padding overlaps cleanly) and underline only the exact glyph span.
- **Step 6 — Thumbnails with big objects + v1 Costco packaging:** Updated [btb/thumbs/compose.py](btb/thumbs/compose.py) to load big objects from `thumbs_src/thumb_obj_{id}.png` (or clean flat-2D preview placeholder), draw the accent arrow ONLY when pointing at an object or headline number, appended `THUMB_OBJ_A/B/C` and `THUMB_BG_A/B/C` prompts to `image_prompts.md` in [btb/gemini/steps.py](btb/gemini/steps.py), and regenerated `projects/costco-pilot/packaging.json` live (`STILL $1.50?!`, `THE REAL SECRET`, `WHERE'S THE PROFIT?`).
- **Step 7 — Re-render + review sheets:** Re-rendered `costco-pilot` (long TTS preview 56.13 s at -14.13 LUFS, **final 1080x1920 Shorts**, 3 thumbnails) and saved `handoff/review_frames/p3_long.jpg` (20 frames), `p3_shorts.jpg` (6 frames per Short), `p3_thumbs.jpg`, and `p3_intro_outro.jpg` (25/50/90% of intro & outro).
- **Step 8 — Episode 1 (`costco-ep1`) prepared (not rendered):** Ran live v1 `script` (9 sections, 582 words, Flesch 85.4, 0 flagged), `scenes` (41 scenes, validated OK, 12 distinct scene images ≤ 20, 0 numeric scenes missing `fact_ids`, 6 `short_candidate` scenes), `imageprompts` (incl. `THUMB_OBJ`/`THUMB_BG`), `package` (5 titles, 3 thumbnails), and wrote `projects/costco-ep1/RECORD_ME.md`.
- **Tests:** Created [tests/test_polish3.py](tests/test_polish3.py) covering Steps 1, 2, 4, 5, and 6.

## 3. Every change in plain words
- Expanded Shorts vertical visuals to a full-width 10–62% band (5% side margins) with centered, unclipped text, tall charts, and large detective poses, and rendered final 1080x1920 Shorts.
- Preserved `% $ ? !` symbols in Shorts hooks, eliminated count-up lag on Short frame 0, removed the leftover `"The Costco Myth"` title on `sc001`, and regenerated `costco-pilot/shorts.json` with live v1 Gemini hooks.
- Made the Case-file intro and Case closed outro cinematic with large textured red rubber stamps, ≥ 72 px titles, actual next-topic titles, and automatic replacement of duplicate post-hook title cards.
- Tightened mascot/prop entrances to ≤ 0.4 s, line charts to ≤ 1.2 s, and added a final-render gate blocking missing scene images unless `--allow-missing-images`.
- Fixed karaoke caption spacing to match natural font space width (`getlength(" ")`).
- Added big thumbnail object support (`thumbs_src/thumb_obj_*.png`), `THUMB_OBJ`/`THUMB_BG` prompts in `image_prompts.md`, and regenerated factual Costco thumbnails via live v1 Gemini.
- Prepared `projects/costco-ep1/` end-to-end up to `RECORD_ME.md` and `image_prompts.md` without rendering.

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (87 passed)**.
- `costco-pilot` renders + review sheets:
  - `handoff/review_frames/p3_long.jpg` (20 frames), `p3_shorts.jpg` (1080x1920 Shorts), `p3_thumbs.jpg`, `p3_intro_outro.jpg` — all generated and visually verified.
- `costco-ep1` live Gemini prep: 9 sections, Flesch 85.4, 0 flagged, 41 scenes validated OK, 12 scene images (≤ 20), 0 numeric scenes missing `fact_ids`, 6 Shorts candidates, `RECORD_ME.md` + `image_prompts.md` ready.

## 5. Needs Jaqcus
- **Step 0 (Permissions):** Grant prefix-level "always allow" for `git`, `gh`, `python`, `.venv\Scripts\python`, `pytest`, `ffmpeg`, `ffprobe` in your CLI settings if desired (the agent cannot edit its own approval config).
- **Episode 1 (`costco-ep1`):** Ready for Claude's script review, then fact ticking, Gemini app image generation (`image_prompts.md`), and real-voice recording (`RECORD_ME.md`).

## 6. Known issues / next
- Proceeding directly to `handoff/PHASE_LOGO.md` (automatic Wikidata/Wikimedia Commons official logo fetcher + Telegram approval + `costco-ep1` logo thumbnail test).
