# REPORT LOGO — Automatic Official Company Logo Fetcher & Approval Gate

## 1. Summary
`handoff/PHASE_LOGO.md` (Steps 1–4) is complete, tested (**90/90 pytest passing**, zero warnings), live-verified on `costco-ep1` (downloaded official Costco logo from Wikidata `Q715583` / `P154` → Wikimedia Commons, rendered thumbnails, visually verified `handoff/review_frames/logo_thumbs.jpg`), committed, and pushed.

## 2. What was built
- **Logo fetcher (`btb/thumbs/logo.py`):** [btb/thumbs/logo.py](btb/thumbs/logo.py) — searches Wikidata (`wbsearchentities`) with proper `User-Agent: BehindTheBillions/1.0 (contact: Jaqcus)`, scores business entities (returns top 3 candidates when ambiguous), reads `P154` (logo image) or `P8972` (small logo), queries Wikimedia Commons `imageinfo` for direct URL + 1024 px PNG `thumburl` + licence/trademark metadata, converts SVG → 1024 px transparent PNG (`cairosvg` with Wikimedia Commons server-rendered PNG fallback), preserves the original file (`logo_orig.*`), and saves `projects/<slug>/assets/logo.png` + `logo_source.json` (`approved: false` by default). Never scrapes random image sites or Google Images.
- **CLI & `make` integration:** Added `python -m btb logo <slug> "<Company name>" [--approve] [--dry-run]` to [btb/cli.py](btb/cli.py), and wired automatic logo fetching into `run_make` in [btb/gemini/steps.py](btb/gemini/steps.py) when `packaging.json` has any `use_logo: true`.
- **Telegram approval gate:** Added `/logo <slug> [company]` and inline callbacks (`logo_ok:`, `logo_no:`, `logo_pick:`) to [btb/bot/app.py](btb/bot/app.py) so Jaqcus previews the downloaded logo + Commons source/licence and taps `✅ Use` / `❌ Don't use` (or picks from top 3 when ambiguous). Updated `_load_company_logo` in [btb/thumbs/compose.py](btb/thumbs/compose.py) to require `approved: true` in `logo_source.json` before rendering an auto-downloaded logo.
- **Thumbnail rules & Brief:** Kept unaltered logo inside a white rounded card (≤ 18% thumbnail width, corner away from text, Detective Buck largest). Updated [PROJECT_BRIEF.md](PROJECT_BRIEF.md) Section 7 with the new official Wikidata/Commons logo policy.
- **Tests:** Created [tests/test_logo.py](tests/test_logo.py) (network mocked) testing Costco `P154` fetch + transparent PNG + `logo_source.json`, ambiguous `"Delta"` returning top 3 candidates, missing `P154`/`P8972` asking for a file, unapproved logo blocked from thumbnails, and approved logo passing ≤ 18% width and zero-overlap checks.

## 3. Every change in plain words
- Built `btb/thumbs/logo.py` to automatically fetch official company logos from Wikidata (`P154`/`P8972`) and Wikimedia Commons with a compliant `User-Agent`, saving both the original file and a 1024 px transparent PNG alongside `logo_source.json`.
- Wired `/logo <slug> [company]` and `✅ Use` / `❌ Don't use` approval buttons into the Telegram bot and gated `btb/thumbs/compose.py` so auto-downloaded logos only appear on thumbnails after approval.
- Updated `PROJECT_BRIEF.md` Section 7 to reflect the new official Wikidata/Commons + Telegram approval workflow.
- Ran live `python -m btb logo costco-ep1 "Costco" --approve`, rendered `costco-ep1` thumbnails, and saved `handoff/review_frames/logo_thumbs.jpg`.

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (90 passed)**.
- Live run: `.venv\Scripts\python -m btb logo costco-ep1 "Costco" --approve` → **PASS** (`Q715583`, `P154`, saved `projects/costco-ep1/assets/logo.png` + `logo_source.json`).
- Thumbnail render: `costco-ep1` `thumb_B` rendered with official unaltered Costco logo (`logo_box=[56, 578, 286, 678]`, width = 230 px ≤ 18% of 1280 px, zero overlap with text or Detective Buck) and saved to `handoff/review_frames/logo_thumbs.jpg` (visually verified).

## 5. Needs Jaqcus
- Review `handoff/review_frames/logo_thumbs.jpg` with Claude. No manual logo hunting needed for major companies going forward — `/logo <slug> "<Company>"` fetches and previews the official Wikimedia file for 1-tap approval.

## 6. Known issues / next
- All polish queues (`PHASE_POLISH.md`, `PHASE_POLISH_2.md`, `PHASE_POLISH_3.md`, and `PHASE_LOGO.md`) are complete and ready for Claude's review before Episode 1 voice recording or Phase 08.
