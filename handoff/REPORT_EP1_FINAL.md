# Phase EP1 Final Report — Case #001 (`costco-ep1`) 1080p Final Render & Thumbnails

## 1. Diagnosis — Why `/pullimages costco-ep1` Got No Reply (Step 1)
- **Root cause:** No `python -m btb bot` process was running on the PC at 09:11, so Telegram had no active listener to answer `/pullimages costco-ep1`.
- **Checks performed (read-only first):**
  - Process list: zero `btb bot` processes running.
  - Command registration: `/pullimages` was already registered in `btb/bot/app.py`.
  - `.env` config: all 6 keys present (`GEMINI_API_KEY`, `GEMINI_TEXT_MODEL`, `TELEGRAM_BOT_TOKEN`, `ADMIN_CHAT_ID`, `BACKUP_DIR`, `CHANNEL_ID`).
  - Google Drive Inbox: `G:\My Drive\BehindTheBillions\Inbox\costco-ep1\` was readable and contained all 18 PNGs (`img01.png`–`img12.png`, `thumb_bg_A/B/C.png`, `thumb_obj_A/B/C.png`).
- **Fixes applied:**
  - Updated `cmd_pullimages` in [btb/bot/app.py](file:///C:/Users/mokaka/behind-the%20billions/btb/bot/app.py) to also reply with the labeled confirmation contact sheet.
  - Created [start_bot.bat](file:///C:/Users/mokaka/behind-the%20billions/start_bot.bat) in the project root (double-click to run `.venv\Scripts\python.exe -u -m btb bot` with live logs in a persistent window).
  - Started the bot daemon and left it running.
  - *Optional Windows auto-start (for Jaqcus to do himself if desired):* press `Win+R`, type `shell:startup`, press Enter, and place a shortcut to `C:\Users\mokaka\behind-the billions\start_bot.bat` inside that Startup folder.

## 2. Changes in Plain Words (Steps 2–5)
- **Step 2 — Image Pull, Downscale & Cutout (`btb/drive.py`):**
  - Case-insensitive matching pulled all **18 images** (`img01`–`img12` → `projects/costco-ep1/images/IMG01.png`–`IMG12.png`, `thumb_bg_A/B/C` + `thumb_obj_A/B/C` → `projects/costco-ep1/thumbs_src/`), 0 unmatched, 0 missing.
  - Downscaled every pulled image to max **1920 px** wide before saving.
  - Ran `rembg` alpha-matting cutout on `thumb_obj_A/B/C.png` (clean edges, no white halo).
  - Sent the labeled confirmation contact sheet to Jaqcus in Telegram.
- **Step 3 — Caption Style (`btb/captions/render.py`, `PROJECT_BRIEF.md`):**
  - Removed the gold underline completely (no bar, box, or line under words).
  - Only the word being spoken right now is gold (`#F5B700`); every other word is white with the same dark outline/shadow.
- **Step 4 — Last Fixes from Claude's Review:**
  - **Caption vs. Buck separation:** `SceneRenderer._draw_mascot()` records Buck's exact bounding box (`mascot_box`), and `LongCaptions` shifts/shrinks the caption pill to the opposite side so there is always **≥ 40 px gap** from Buck (tested across every mascot scene in `costco-ep1`).
  - **Real Buck only:** `mascot_image()` in [btb/render/layers.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/layers.py) now raises `FileNotFoundError` if any pose file is missing instead of drawing the fallback tan-coat silhouette.
  - **Chart title renamed:** `"Kept from every $100 sold"` → **`"Left per $100 after paying for the goods"`** (values `$11`, `$24`, `$28` and spoken script unchanged).
  - **Real image scenes:** All 12 pulled images render full-frame with gentle Ken Burns zoom (no dashed frames or `IMGxx` badges).
  - **No burned-in watermark:** Added `watermark: {enabled: false}` in [config/brand.yaml](file:///C:/Users/mokaka/behind-the%20billions/config/brand.yaml), disabled corner bug in [btb/render/engine.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/engine.py), updated [PROJECT_BRIEF.md](file:///C:/Users/mokaka/behind-the%20billions/PROJECT_BRIEF.md), and added a pixel-exact top-right corner test.
- **Step 5 — Final 1080p Render, Costco Logo, 3 Thumbnails & Delivery:**
  - **Costco logo:** Used the already-approved official Wikidata `Q715583` (`P154` / Wikimedia Commons SVG, Public domain) logo, saved to `projects/costco-ep1/thumbs_src/logo_costco.png` with source & license in `projects/costco-ep1/thumbs_src/logo_source.txt`.
  - **3 Thumbnails (1280×720)** saved to `projects/costco-ep1/out/thumbs/thumb_{A,B,C}.png` + side-by-side & phone-size (320×180) contact sheet [handoff/review_frames/ep1_thumbs.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep1_thumbs.jpg):
    - **A:** `$1.50 FOREVER?` (`$1.50` gold, shocked Buck + white outline, tilted hot dog cutout, darkened blurred warehouse bg, Costco logo badge)
    - **B:** `THE REAL PROFIT` (`PROFIT` gold, smug Buck + white outline, tilted membership card cutout, darkened blurred checkout bg, Costco logo badge)
    - **C:** `COSTCO'S SECRET` (`SECRET` gold, investigating Buck + white outline, tilted cart+magnifier cutout, darkened blurred aisle bg, Costco logo badge)
  - **30-frame midpoint contact sheet:** [handoff/review_frames/ep1_final.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep1_final.jpg) — verified visually: zero watermark, zero caption underline, zero Buck overlap, 100% real Buck poses, all 12 real scene illustrations, all 3 charts + compare + big numbers + Case Closed outro crisp.
  - **Google Drive backup:** Backed up final 1080p video, thumbnails, and `packaging.json` to `G:\My Drive\BehindTheBillions\Review\costco-ep1\`.
  - **Telegram delivery:** Sent all 3 thumbnails + a 60-second low-res preview clip (0:00–1:00, 3.66 MB) to Jaqcus in Telegram with a note that the full 1080p MP4 is in Drive Review.

## 3. Final Render Stats
- **File:** `projects/costco-ep1/out/costco-ep1_final.mp4`
- **Resolution & FPS:** 1920×1080 @ 30 fps (H.264 `yuv420p`, AAC 192k 48 kHz)
- **Length:** **485.23 s (8 min 05 sec)** — clears the 8-minute mid-roll threshold
- **Loudness:** **-14.14 LUFS** integrated
- **File size:** **143.99 MB**
- **Voice:** `en-US-AndrewMultilingualNeural` (`-4%` rate, per-sentence pauses, gentle de-essing)

## 4. Test Results
- Added [tests/test_ep1_final.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_ep1_final.py) (no caption underline, ≥ 40 px caption-mascot gap across all EP1 mascot scenes, missing pose raises `FileNotFoundError`, pixel-exact no-watermark corner check).
- Full test suite: **`pytest -q` → 106 passed, 0 failed**.

## 5. Problems / Notes
- None blocking. All 106 tests pass, all 18 images are integrated, final 1080p MP4 and 3 thumbnails are backed up to Google Drive Review, and the Telegram bot is running.
- **STOPPED HERE — Do NOT upload to YouTube.** Ready for Claude's final review of `ep1_final.jpg` and `ep1_thumbs.jpg`.
