# Phase Caption Numbers Report — Figure Captions, Case #001 Re-render & Case #002 Prep

## 1. Changes in Plain Words

### Step 1 — Caption Number Display & TTS Expansion (`btb/captions/numbers.py`)
- Created [btb/captions/numbers.py](file:///C:/Users/mokaka/behind-the%20billions/btb/captions/numbers.py) with:
  - `display_tokens(words)`: groups consecutive spoken number words into a single caption figure token (preserving the first word's `start` and last word's `end` so the whole grouped figure lights up in gold together during karaoke). Examples: `one dollar fifty` → `$1.50`, `three cents` → `3¢`, `forty-two million` → `42 million`, `two hundred and forty-five million` → `245 million`, `three hundred and three billion dollars` → `$303 billion`, `sixty-nine percent` → `69%`, `eighty-four million` → `84 million`, `twenty-six days` → `26 days`, `thirty-three dollars an hour` → `$33 an hour`, `nineteen eighty-five` / `twenty twenty-four` → `1985` / `2024`, `one point five billion` → `1.5 billion`, `four thousand` → `4,000`, `six hundred and seventy thousand` → `670,000`.
  - Small numbers (< 10) used as normal words (`people pay for one`, `one more trick`, `the two of them`, `first`, `half`, `three times bigger`) stay untouched as words.
  - `speech_text(text)`: expands figure-written scripts (`$1.50`, `69%`, `3¢`, `$303 billion`) back into spoken words before TTS synthesis, so future scripts can be written either way.
- Wired `display_tokens()` into both `LongCaptions` and `ShortsCaptions` in [btb/captions/render.py](file:///C:/Users/mokaka/behind-the%20billions/btb/captions/render.py), and `speech_text()` into `synth_sentences_wav()` in [btb/audio/tts.py](file:///C:/Users/mokaka/behind-the%20billions/btb/audio/tts.py). Script text and TTS input remain unchanged.

### Step 2 — Re-rendered Case #001 (`costco-ep1`)
- Re-rendered `projects/costco-ep1/out/costco-ep1_final.mp4` (**1920×1080 @ 30 fps**, **485.23 s / 8m 05s**, **-14.14 LUFS**) with figure captions.
- Saved 12-frame midpoint contact sheet [handoff/review_frames/ep1_numbers.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep1_numbers.jpg) showing 12 distinct number captions (`$1.50`, `2026`, `$11.7 billion`, `42 million`, `$11`, `4,000`, `245 million`, `26 days`, `$93 billion`, `3¢`, `$300 billion`), all cleanly highlighted as unified gold tokens.
- Replaced the copy in `G:\My Drive\BehindTheBillions\Review\costco-ep1\` (8 files backed up) and sent `"Case #001 re-rendered with number captions ✅"` + `ep1_numbers.jpg` to Jaqcus in Telegram.

### Step 3 — Case #002 (Spotify) Prep & Per-Project `next_case`
- Updated `_next_case_title()` in [btb/brand_assets.py](file:///C:/Users/mokaka/behind-the%20billions/btb/brand_assets.py) to check per-project `packaging.json["next_case"]` **first** before global `config/next_case.yaml`, so older episodes never change their outro.
- Locked `projects/costco-ep1/packaging.json` `"next_case"` to `"How Spotify Makes Money Paying Artists"`.
- Set [config/next_case.yaml](file:///C:/Users/mokaka/behind-the%20billions/config/next_case.yaml) to `"How Ryanair Makes Money With €20 Flights"`.
- Created `projects/spotify-ep2/` (`project.json`, `packaging.json`, `state.json` — slug `spotify-ep2`, episode `2`, working title `"How Spotify Makes Money Paying Artists"`, `next_case`: `"How Ryanair Makes Money With €20 Flights"`) and `G:\My Drive\BehindTheBillions\Inbox\spotify-ep2\`. Did NOT import research yet (Jaqcus is running Deep Research now).

## 2. Test Results
- Added [tests/test_caption_numbers.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_caption_numbers.py) covering every required conversion example, every do-not-convert example, grouped token start/end timing, and `speech_text()`.
- Full test suite: **`pytest -q` → 110 passed, 0 failed**.

## 3. Stopped Here
All steps complete, tested, backed up to Google Drive Review, sent to Telegram, and pushed to `main`. Ready for Claude's review and Case #002 Deep Research.
