# Phase EP2 Build Report — Case #002 Spotify (`spotify-ep2`) Preview & Image Pack

## 1. Changes in Plain Words

### Step 1 — Import (Claude-Verified Facts & Verbatim Script)
- Imported all **51 Spotify facts** from `research/spotify/facts.json` into [projects/spotify-ep2/facts.json](file:///C:/Users/mokaka/behind-the%20billions/projects/spotify-ep2/facts.json) and copied `research/spotify/spotify_research.txt` → `projects/spotify-ep2/research.md`.
- Imported Claude's [script_claude_v1.md](file:///C:/Users/mokaka/behind-the%20billions/projects/spotify-ep2/script_claude_v1.md) **100% verbatim** (12 sections, 1,289 words) via `script_import.import_claude_script()`.
- Applied `FACT_CHECK.md` `Approved:` line → **37 facts** marked `verified: true, verified_by: "claude"`. All other facts remain unverified and are excluded from `scenes.json` (`GATES.find_unverified_facts == []`).
- Set Case #002 metadata: `episode: 2`, title `"How Spotify Makes Money Paying Artists"`, playlist `"Case Files"`, outro `next_case: "How Ryanair Makes Money With €20 Flights"`. All on-screen amounts are in US dollars converted with the research's Fed G.5A rates (`Source: Spotify 20-F (converted from €)`).

### Step 2 — Case #002 Visual Plan & Horizontal Log Bar Chart
- Added `HBarChart` (`kind: "hbar"`, supporting `log_scale: true`) to [btb/charts/draw.py](file:///C:/Users/mokaka/behind-the%20billions/btb/charts/draw.py) and registered `"hbar"` in [btb/scenes.py](file:///C:/Users/mokaka/behind-the%20billions/btb/scenes.py) for the wide-range `"Artists earning from Spotify (2025)"` chart (`80` / `1,540` / `81,100`).
- Built [projects/spotify-ep2/scenes.json](file:///C:/Users/mokaka/behind-the%20billions/projects/spotify-ep2/scenes.json) placing all **29 required data scenes** on their exact spoken lines:
  - **Total scenes:** **56**
  - **Scene counts by type:** `bignumber`: **16**, `image`: **15** (12 distinct `IMG01.png`–`IMG12.png`), `mascot`: **12** (max **2 consecutive**, real Detective Buck poses matching each mood), `compare`: **7**, `chart`: **5** (`Where $100 goes (2025)`, `US Premium price` line, `Final profit or loss per year` 2016–2025 red/green bars, `Artists earning from Spotify (2025)` log hbar, `Money in, 2025` Spotify vs Deezer), `title`: **1**.

### Step 3 — Automatic `GEMINI_IMAGE_PACK.md` (All Future Episodes)
- Added `write_gemini_image_pack(pdir)` to [btb/gemini/steps.py](file:///C:/Users/mokaka/behind-the%20billions/btb/gemini/steps.py) (runs automatically whenever thumbnail/image prompts are written) matching the exact single-paste format of `projects/costco-ep1/GEMINI_IMAGE_PACK.md` (12 scene images + 3 thumbnail objects + 3 thumbnail backgrounds, strictly `no people, no detective, no text, no logos`).
- Generated [projects/spotify-ep2/GEMINI_IMAGE_PACK.md](file:///C:/Users/mokaka/behind-the%20billions/projects/spotify-ep2/GEMINI_IMAGE_PACK.md) and sent it to Jaqcus in Telegram as a file.

### Step 4 — AI Voice Preview, Spotify Logo & 30-Frame Contact Sheet
- Rendered [projects/spotify-ep2/out/spotify-ep2_preview.mp4](file:///C:/Users/mokaka/behind-the%20billions/projects/spotify-ep2/out/spotify-ep2_preview.mp4): **1280×720 @ 30 fps**, **492.13 s (8m 12s)**, **-14.18 LUFS**, AI voice (`en-US-AndrewMultilingualNeural`, 143 sentence clips cached), figure captions (no underline, no Buck overlap), no watermark, dashed placeholders for missing images.
- Downloaded the official **Spotify Technology** logo (`Q60269744`, `P154`) via the Wikidata → Wikimedia Commons pipeline to `projects/spotify-ep2/assets/logo.png` and sent it to Jaqcus in Telegram with Approve/Reject buttons.
- Stored thumbnail plan in [projects/spotify-ep2/packaging.json](file:///C:/Users/mokaka/behind-the%20billions/projects/spotify-ep2/packaging.json): A = `"WHO GETS YOUR $12.99?"` (thinking), B = `"$11 BILLION... WHERE?"` (shocked), C = `"SPOTIFY'S SECRET"` (investigating).
- Saved 30-frame midpoint contact sheet [handoff/review_frames/ep2_preview.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep2_preview.jpg) and backed up the preview to `G:\My Drive\BehindTheBillions\Review\spotify-ep2\`.

## 2. Test Results
- Full test suite: **`pytest -q` → 117 passed, 0 failed**.

## 3. Stopped Here (Next for Jaqcus)
1. Tap **✅ Approve Spotify Logo** in Telegram.
2. Paste `GEMINI_IMAGE_PACK_spotify_ep2.md` (sent in Telegram) into the Gemini app to generate all 18 images, upload them to `G:\My Drive\BehindTheBillions\Inbox\spotify-ep2\`, and send `/pullimages spotify-ep2`.
