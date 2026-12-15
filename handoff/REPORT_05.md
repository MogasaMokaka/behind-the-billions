# REPORT 05 — Shorts and thumbnails

## 1. Summary
Phase 05 is complete. The vertical 9:16 Shorts generator (`btb/shorts/pipeline.py`), safe-zone-hardened `ShortsCaptions` (`btb/captions/render.py`), and Pillow 1280x720 thumbnail compositor + 320x180 contact sheet (`btb/thumbs/compose.py`) are all built, tested (59/59 passing), wired into the CLI and Telegram bot, and verified with full renders on `costco-pilot` (3 vertical 1080x1920 Shorts + 3 thumbnails + contact sheet).

## 2. What was built
- **Vertical Shorts pipeline**: [btb/shorts/pipeline.py](btb/shorts/pipeline.py) — picks 3–4 self-contained 30–45 s clips using `short_candidate` scenes + `prompts/shorts_pick.md` (with deterministic fallback), saves `projects/<slug>/shorts.json`, re-renders vertically at 1080x1920 @ 30 fps (full vertical re-layout via `FrameSource`, never cropped), renders an immediate bold hook banner on frame 0 (no empty fade-in), slices matching `build/voice.wav` with 40 ms fades + SFX (no music clash), overlays gold-highlighted `ShortsCaptions`, appends a 2.0 s branded end card (`"Full breakdown on the channel"` + `pose_pointing.png`), and writes `out/shorts/shorts_posting.md` with captions, hashtags, and the YouTube Studio Related Video link reminder.
- **Shorts safe-zone hardening**: [btb/captions/render.py](btb/captions/render.py) — updated `ShortsCaptions` so caption bounding boxes stay strictly within `x in [4%, 84%]` and `y in [10%, 80%]` (clearing TikTok/Shorts bottom ~20% and right ~15% UI overlays) and added `caption_box(t)` for automated verification.
- **Thumbnail compositor**: [btb/thumbs/compose.py](btb/thumbs/compose.py) — generates 3 variants (`thumb_A.png`, `thumb_B.png`, `thumb_C.png`) at 1280x720 using `packaging.json` concepts (or smart defaults from `scenes.json`), supporting custom `thumb_bg_*.png` or a flat-2D navy starburst background, mascot pose cutout, optional prop cutout, bold accent arrow, and dynamically fitted 2–4 word Montserrat ExtraBold headlines with thick black outline (zero clipping), plus a 320x180 phone-size contact sheet (`thumbs_small.png`).
- **CLI & Bot wiring**: Added `python -m btb shorts <slug> [--preview] [--dry-run]` and `python -m btb thumbs <slug>` in [btb/cli.py](btb/cli.py), hooked to the "Make Shorts" and "Make Thumbnails" inline buttons in [btb/bot/app.py](btb/bot/app.py).
- **Tests**: [tests/test_phase05.py](tests/test_phase05.py) — verifies 30–45 s duration bounds, 1080x1920 vertical resolution, safe-zone caption bounding boxes, 1280x720 thumbnail sizes, contact sheet generation, and zero text clipping.

## 3. Every change in plain words
- Adjusted `ShortsCaptions` horizontally so captions never drift into the right-hand 15% TikTok/Shorts button column (`x <= 0.84*W`).
- Built `btb/shorts/pipeline.py` to pick 3–4 clips of 30–45 seconds, re-render scenes natively in 9:16 vertical layout with an instant hook pill on frame 0 and a pointing-mascot end card, and export `shorts_posting.md`.
- Built `btb/thumbs/compose.py` to generate 3 crisp 1280x720 cartoon thumbnails and a 320x180 phone-size contact sheet (`thumbs_small.png`), visually verified with zero text clipping.
- Generated all 3 vertical Shorts (`32.2s`, `31.5s`, `30.8s`) and all 3 thumbnails + contact sheet for `costco-pilot`.

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (59 passed)**.
- `.venv\Scripts\python -m btb thumbs costco-pilot`: **PASS** — generated `thumb_A.png`, `thumb_B.png`, `thumb_C.png` (1280x720) and `thumbs_small.png` (visually verified).
- `.venv\Scripts\python -m btb shorts costco-pilot --dry-run`: **PASS** (3 clips, 30–45 s, 1080x1920).
- `.venv\Scripts\python -m btb shorts costco-pilot`: **PASS** — rendered:
  - `projects/costco-pilot/out/shorts/costco-pilot_short1.mp4` (1080x1920, 32.2 s)
  - `projects/costco-pilot/out/shorts/costco-pilot_short2.mp4` (1080x1920, 31.5 s)
  - `projects/costco-pilot/out/shorts/costco-pilot_short3.mp4` (1080x1920, 30.8 s)
  - `projects/costco-pilot/out/shorts/shorts_posting.md`

## 5. Needs Jaqcus
- Review `projects/costco-pilot/out/thumbs/thumbs_small.png` and the 3 vertical Shorts in `projects/costco-pilot/out/shorts/`.
- When uploading Shorts in YouTube Studio, remember to set the **Related Video** link to the main long video, and run **A/B test titles & thumbnails** on desktop Studio.

## 6. Known issues / ideas for next phase
- Notice in `thumb_A.png` that `pose_shocked.png` still has the faint white `rembg` halo between the magnifying glass and cheek (already flagged in `handoff/NOTES_FOR_CLAUDE.md` Section 1 for cleanup).
- Rendering 3 full 1080x1920 Shorts took ~8 minutes on CPU (~2.6 min each); `--preview` renders at half-res much faster for quick checks.
