# PHASE 01 — Renderer + motion system (no real voice yet)

**Read `PROJECT_BRIEF.md` first.** Full permission to run every step yourself without asking. Fix anything else you find broken and list every change in plain words in your report.

## Goal
Turn a `scenes.json` into a good-looking 1080p video with layered motion, animated charts, SFX and placeholder audio. This is the core engine; quality matters more than speed.

## Tasks
1. **Scene list loader + validator** (`btb/scenes.py`): load `projects/<slug>/scenes.json` (format in brief section 8), validate with clear error messages (missing fields, unknown scene type/motion/sfx). Missing image files do NOT fail: they become branded placeholder cards and get listed in `build/missing_assets.txt`.
2. **Timing**: each scene gets start/end times. For this phase, use `build/timings.json` if present, else estimate at 150 words/min from `line`. Minimum scene 1.5 s.
3. **Layer compositor** (`btb/render/`):
   - background layer (image or solid brand navy)
   - prop/illustration layer
   - mascot layer: run rembg once on images marked as mascot/cutout and cache the PNG cutouts in `build/cutouts/`
   - text layer (titles, big numbers) in brand fonts
   - motion presets from the brief applied per layer with easing (ease-out for entrances, ease-in-out for pans). Mascot gets a subtle idle `float` while on screen.
   - short (0.25–0.4 s) transitions between scenes (quick slide or zoom-punch, not slow cross-fades)
4. **Scene types**: `mascot`, `image`, `chart`, `bignumber` (counts up to the value), `compare` (two values side by side, green vs red), `title`.
5. **Charts** (`btb/charts/`): `bar` (bars grow), `line` (line draws), `counter`, `bar_race` (simple). Brand colours on navy, Inter labels, value labels, small source text bottom-left. Render each chart as its own clip at 30 fps.
6. **SFX**: place the scene's `sfx` at its start; volume balanced so it doesn't overpower the voice.
7. **Audio placeholder**: if no section audio exists, make temporary narration with `edge-tts` (install it) so timing and feel can be judged. Mark these runs as "TTS placeholder" in the output name.
8. **Encoding**: H.264, yuv420p, AAC 192k. `--preview` = 720p, `-preset veryfast`; final = 1080p, `-preset medium`, CRF ~20.
9. **Sample project**: create `projects/costco-pilot/scenes.json` for a ~60-second mini "How Costco Makes Money" with 12–16 scenes using every scene type at least once, plausible clearly labelled sample numbers (mark them `UNVERIFIED` in `facts.json`), and placeholder images where real ones don't exist yet.
10. **CLI**: `python -m btb render <slug> [--preview] [--dry-run]`. Dry-run validates, computes timings, writes the render plan to `build/plan.json`, renders nothing.
11. **Tests**: validator tests (good + broken scene lists), a timing test, and a tiny 3-scene render test at low resolution that checks the output file exists and has the right duration (±0.3 s).

## Gate (must pass before Phase 02)
- `pytest` passes.
- `python -m btb render costco-pilot --dry-run` works, then a real `--preview` render produces `projects/costco-pilot/out/costco-pilot_preview_TTS.mp4`.
- Sanity check the render yourself: no black frames, nothing off-screen, text readable, motion every 3–5 s, audio in sync. Fix what you find.
- Commit + push, write `handoff/REPORT_01.md`.
