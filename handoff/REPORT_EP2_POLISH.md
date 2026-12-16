# REPORT — PHASE_EP2_POLISH (Case #002: Spotify)

**Status:** Complete — Re-rendered, verified, backed up to Drive Review, release pack updated (Thumb A default), committed, and pushed.

## 1. Fix 1 — Price Captions & TTS (`btb/captions/numbers.py`)
- **Caption bug fixed:** Extended spoken-price detection in `display_tokens()` from `$1–$9` to `$1–$99` (with price-cue awareness so `"costs nineteen ninety-nine"` becomes `"$19.99"` while years like `"nineteen eighty-five"` / `"twenty twenty-four"` remain `1985` / `2024`).
  - `"Since February 2026, it costs twelve ninety-nine."` → `"Since February 2026, it costs $12.99."`
  - `"nine ninety-nine"` → `"$9.99"`, `"four ninety-nine"` → `"$4.99"`, `"one fifty hot dog"` → `"$1.50"`.
- **TTS speech expansion:** Updated `speech_text()` so `.99` prices (`$12.99`, `$9.99`, `$4.99`) expand to natural spoken words (`"twelve ninety-nine"`, `"nine ninety-nine"`, `"four ninety-nine"`) while `$1.50` remains `"one dollar fifty"` and already-worded scripts stay unchanged.
- **Full caption audit:** Checked every scene caption across both `spotify-ep2` and `costco-ep1`; `sc015` (`12 99.`) was the only price bug.
- **Tests:** Added `test_spoken_prices_dollars_and_cents` in `tests/test_caption_numbers.py`.

## 2. Fix 2 — Image Placement & White Edge Artifact (`projects/spotify-ep2/`)
- **Remapped all 12 FLUX illustrations onto their matching lines** in `projects/spotify-ep2/scenes.json` (expanded from 56 to 62 scenes; all 29 data scenes preserved intact; all 12 section scripts verified word-for-word):
  - `IMG08` (price tag + arrow) → `"That makes Premium the real engine. And lately, Spotify has been pushing the price up."` (`s04`)
  - `IMG04` (record-label tower + vault) → `"It goes to the record label or distributor,"` (`s07`) and `"The record labels."` (`s10`)
  - `IMG05` (songwriter's desk) → `"and to the songwriters' publishers..."` (`s07`) and the songwriters' court fight (`s11`)
  - `IMG11` (podcast mic on money) → `"Then it went on a spending spree."` (`s05`); replaced old `IMG11` on `"more of each dollar"` (`s06`) with Detective Buck (`mascot/pose_pointing.png`)
  - `IMG10` (cash cushion) → cash cushion explanation (`s08`)
  - `IMG09` (empty office) → 2023 job cuts (`s06`) and `"Even now, Spotify is still cutting."` (`s11`)
  - `IMG07` (padlocked gate) → app-store lines (`s11`)
  - `IMG12` (crowd of guitars) → `"About twelve million artists have music on Spotify."` (`s09`)
  - `IMG02` / `IMG03` (coin pool / pipe) → pool explanation (`s07`), `"Think of Spotify as a pipe."` (`s07`), fake streams in the pool (`s11`), and verdict pool (`s12`)
  - `IMG01` / `IMG06` (music app / headphones on coins) → generic listening/app & monthly fee lines (`s02`, `s03`, `s04`, `s12`)
- **Removed white vertical edge line:** Root cause was `projects/spotify-ep2/images/IMG04.png` having a solid white `(255,255,255)` background that slid in at the scene boundary. Replaced the white sky in `IMG04.png` with deep navy `#0B1426` (`1,641,007` pixels); verified the `Profit in 2025` compare scene and surrounding frames in `handoff/review_frames/ep2_final.jpg` are completely clean.

## 3. Re-render, Drive Review, Release Pack & Tests
- **Final 1080p render:** `projects/spotify-ep2/out/spotify-ep2_final.mp4` — `492.30s` (8m 12s, 14,769 frames, `1920x1080 @ 30 fps`, `-14.18 LUFS`, `120.32 MB`).
- **Contact sheet:** Updated and visually inspected `handoff/review_frames/ep2_final.jpg`.
- **Google Drive Review:** Replaced 7 files in `G:\My Drive\BehindTheBillions\Review\spotify-ep2\`.
- **Release pack:** Rebuilt `release/spotify-ep2/` with Thumbnail **A** as default (`thumb.jpg` 124 KB, `teaser.mp4` 4.47 MB, `post.md` 390 chars).
- **Tests:** `pytest -q` → **125 passed, 0 failed**.
