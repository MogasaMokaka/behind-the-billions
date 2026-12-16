# Phase EP1 Fix Report — Captions, Plain On-Screen Text, Charts, AI Voice & Drive Live

## 1. What Was Built & Fixed

### Step 0a — AI Narrator Voice ("Buck's Voice") as Standard
- Added `voice:` config to [config/brand.yaml](file:///C:/Users/mokaka/behind-the%20billions/config/brand.yaml) (`mode: ai`, `engine: edge-tts`, `name: en-US-AndrewMultilingualNeural`, `rate: -4%`, `pitch: +0Hz`, `section_pause_s: 0.6`, `sentence_pause_s: 0.25`) and `voice_config()` / `voice_mode()` helpers in [btb/config.py](file:///C:/Users/mokaka/behind-the%20billions/btb/config.py).
- Upgraded [btb/audio/tts.py](file:///C:/Users/mokaka/behind-the%20billions/btb/audio/tts.py) with `split_sentences()`, `synth_sentences_wav()` (per-sentence synthesis with natural sentence + section pauses), gentle de-essing (6–8.5 kHz bandpass attenuation), loudness normalization, and `generate_voice_samples()`.
- Updated [btb/gates.py](file:///C:/Users/mokaka/behind-the%20billions/btb/gates.py) (TTS gate only blocks when `voice.mode == "human"`), [btb/render/pipeline.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/pipeline.py) (drops `_TTS` from output filename in AI mode), and [btb/bot/app.py](file:///C:/Users/mokaka/behind-the%20billions/btb/bot/app.py) (skips voice-recording step in AI mode + handles `voice_pick:<voice>` callback to save Jaqcus's choice in `config/brand.yaml`).
- **4 Voice Samples generated & sent to Telegram with pick buttons:**
  - `handoff/voice_samples/en-US-AndrewMultilingualNeural.mp3` (active default until Jaqcus picks)
  - `handoff/voice_samples/en-US-BrianMultilingualNeural.mp3`
  - `handoff/voice_samples/en-US-GuyNeural.mp3`
  - `handoff/voice_samples/en-GB-RyanNeural.mp3`
- **Free-tier Gemini API TTS test:** Tested `gemini-2.5-flash-preview-tts` with `speechConfig` — returned `400 INVALID_ARGUMENT (Unknown name "speechConfig")` on our free-tier endpoint. Skipped per strict $0 rule.

### Step 0b — Claude Fact Check
- Marked all **37 Claude-approved facts** (`F001, F002, F003, F005, F006, F007, F008, F009, F011, F012, F017, F019, F020, F021, F022, F024, F025, F026, F028, F030, F031, F034, F036, F037, F039, F043, F044, F045–F054`) as `verified: true, verified_by: "claude", verified_at: "2026-12-16"` in [projects/costco-ep1/facts.json](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/facts.json). All 17 remaining facts (`F013`, `F023`, `F027`, etc.) remain `verified: false` and are excluded from the video (`GATES.find_unverified_facts` = `[]`).
- Added `apply_claude_fact_approvals()` in [btb/script_import.py](file:///C:/Users/mokaka/behind-the%20billions/btb/script_import.py) to parse `Approved:` lines (including ranges like `F045-F054`) in future `FACT_CHECK.md` files, never auto-verifying `weak_source` or `unconfirmed` facts.
- Updated [btb/bot/app.py](file:///C:/Users/mokaka/behind-the%20billions/btb/bot/app.py) to report `"Facts checked by Claude ✅ ({n})"` instead of sending per-fact buttons to Jaqcus.

### Step 0c — Google Drive Live Setup
- Detected Google Drive for Desktop mounted at **`G:\My Drive`**.
- Created `G:\My Drive\BehindTheBillions\{Inbox, Review, Published, Archive, Assets}`.
- Set `BACKUP_DIR=G:\My Drive\BehindTheBillions` in `.env` (existing secrets untouched).
- Copied `assets/mascot` and Brand kit exports into `G:\My Drive\BehindTheBillions\Assets\`.
- Ran live `orchestrator.backup_review("costco-ep1")` → **7 review files backed up** to `G:\My Drive\BehindTheBillions\Review\costco-ep1`.

### Step 0d — Drive Image Inbox by Order + Prompt Rules + Brand Kit v2
- Updated `pull_inbox_images()` in [btb/drive.py](file:///C:/Users/mokaka/behind-the%20billions/btb/drive.py) to match `IMGxx` / `thumb_*` names first, then map random-named Gemini downloads by creation/mtime order (oldest = next `IMGxx`, then `thumb_obj_A..` / `thumb_bg_A..`), and build a labeled confirmation contact sheet (`build/inbox_confirm.jpg`).
- Enforced **`no detective, no people, no text, no logos`** in [config/brand.yaml](file:///C:/Users/mokaka/behind-the%20billions/config/brand.yaml) (`image_style.suffix` & `cutout_suffix`), [prompts/image_prompts.md](file:///C:/Users/mokaka/behind-the%20billions/prompts/image_prompts.md), and [projects/costco-ep1/image_prompts.md](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/image_prompts.md).
- Built `export_brand_kit_v2()` in [btb/brand_assets.py](file:///C:/Users/mokaka/behind-the%20billions/btb/brand_assets.py) (keeping all v1 files intact), exported all 6 v2 files to `out/brand/`, copied to `G:\My Drive\BehindTheBillions\Assets\brand\`, and sent all 6 to Jaqcus in Telegram as files with 1-line upload instructions:
  - `youtube_banner_2560x1440.png`, `youtube_profile_800.png`, `youtube_watermark_150.png`, `telegram_channel_640.png`, `telegram_bot_512.png`, `thumbnail_template_1280x720.png`.

### Step 1 — Captions in Every Render
- Updated [btb/render/pipeline.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/pipeline.py) so `render_project()` always attaches `LongCaptions` (or `ShortsCaptions`) even when `captions=None`, falling back to `_even_words_from_scenes()` when `aligned_words.json` is absent. Added pixel-diff assertion test across 3 sample frames in [tests/test_ep1_fix.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_ep1_fix.py).

### Step 2 — Plain On-Screen Text (`btb/onscreen.py`)
- Extended [config/jargon.yaml](file:///C:/Users/mokaka/behind-the%20billions/config/jargon.yaml) with an `onscreen:` replacement map and created [btb/onscreen.py](file:///C:/Users/mokaka/behind-the%20billions/btb/onscreen.py) enforcing rounding (`303.2→303`, `84.1→84`, `92.3→92`, `25.9→26`, `2143→2,100`, `116.9→117`), `$1.50` cents preservation, `3¢` unit hygiene, jargon replacement, and word limits. Wired into `run_scenes()` and render-time draw classes.

### Step 3 — Episode 1 Visual Plan
- Rebuilt [projects/costco-ep1/scenes.json](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/scenes.json) keeping Claude's 12-section script **100% verbatim**:
  - **59 scenes total**: 20 `bignumber`, 17 `image` (12 distinct `IMG01.png`–`IMG12.png`), 15 `mascot` (**max 2 consecutive**), 3 `chart` (including the **10-year Membership fees per year** bar chart `F045–F054`), 3 `title`, 1 `compare` (`69%` vs `51%`, `F043, F007`).
  - All 27 required data scenes placed on their exact lines with `fact_ids` and 0 onscreen warnings.

### Step 4 & Step 5 — Bug Fixes & Dashed Preview Placeholders
- Fixed [btb/render/text.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/text.py) (`fmt_number`: `$1.50` stays `$1.50`, `3¢` drops `$`) and `BigNumberScene` in [btb/render/scenes_draw.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/scenes_draw.py) (supports exact display strings like `"Under 4,000"`, `"Since 1985"`, `"26 days"`, `"$33/hr"`, `"3¢"`).
- Created [config/next_case.yaml](file:///C:/Users/mokaka/behind-the%20billions/config/next_case.yaml) (`title: "How Spotify Makes Money Paying Artists"`) and updated `_next_case_title()` in [btb/brand_assets.py](file:///C:/Users/mokaka/behind-the%20billions/btb/brand_assets.py) (never uses folder names or test projects).
- Marked `projects/costco-pilot/project.json` and `projects/costco-gemini-test/project.json` with `{"test": true}`, added `C.is_test_project()`, and excluded test projects from buffer/stats/tracking in [btb/tracking.py](file:///C:/Users/mokaka/behind-the%20billions/btb/tracking.py).
- Fixed `draw_case_intro_frame()` in [btb/brand_assets.py](file:///C:/Users/mokaka/behind-the%20billions/btb/brand_assets.py) to auto-shrink title font to fit cleanly within 2 lines without cutting words.
- Upgraded `placeholder_card()` in [btb/render/layers.py](file:///C:/Users/mokaka/behind-the%20billions/btb/render/layers.py) to draw a dashed gold rounded frame filling the image area with large readable visual description text + `IMGxx` badge.

## 2. Test Results
- Added [tests/test_ep1_fix.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_ep1_fix.py) covering Steps 0a, 0b, 0d, 1, 2, 4, and 5.
- Full test suite: **`pytest -q` → 102 passed, 0 failed**.

## 3. Preview Render & 30-Frame Midpoint Review
- Rendered [projects/costco-ep1/out/costco-ep1_preview.mp4](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/out/costco-ep1_preview.mp4): **485.23s (8m 05s)**, 1280×720 @ 30 fps, **-14.14 LUFS**, AI voice (`en-US-AndrewMultilingualNeural`), karaoke captions on every frame.
- Saved 30-frame midpoint contact sheet: [handoff/review_frames/ep1_fix.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep1_fix.jpg).
- Visual check highlights:
  - Karaoke captions (white + gold active highlight) visible and cleanly positioned across all 30 frames.
  - All 3 bar charts (`Membership fees per year` 2017–2026, `Kept from every $100 sold`, `Sales in one year`), `$1.50`, `$5.8B`, `84M`, `42M`, `245M`, `26 days`, `$33/hr`, `Suppliers fund the shelves`, dashed `IMGxx` review frames, and `CASE #001 CLOSED` + `Next case: How Spotify Makes Money Paying Artists` outro render sharply.
  - **Mascot pose filename fix applied:** Noticed `pose_point.png`, `pose_wave.png`, and `pose_skeptical.png` fell back to the placeholder silhouette in the contact sheet; immediately updated `projects/costco-ep1/scenes.json` to the exact approved filenames (`pose_pointing.png`, `pose_waving.png`, `pose_confused.png`) so the final 1080p render uses 100% real Detective Buck poses.

## 4. Needs Jaqcus (STOP HERE)
**Stopped as instructed.**
1. Listen to the 4 voice samples in Telegram and tap your favorite (`✅ Pick ...`) — using `en-US-AndrewMultilingualNeural` until picked.
2. Upload the 6 Brand Kit v2 files sent in Telegram (also in `G:\My Drive\BehindTheBillions\Assets\brand\`) to YouTube Studio, Telegram channel, and `@BotFather`.
3. Generate the 12 scene images (`IMG01.png`–`IMG12.png`) from [projects/costco-ep1/image_prompts.md](file:///C:/Users/mokaka/behind-the%20billions/projects/costco-ep1/image_prompts.md), drop them into `G:\My Drive\BehindTheBillions\Inbox\costco-ep1\`, and run `/pullimages costco-ep1`.
