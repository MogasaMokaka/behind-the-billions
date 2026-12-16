# PHASE EP1 FIX — captions back, plain on-screen text, real charts, Episode 1 visual plan

**Read `PROJECT_BRIEF.md` first.** Jaqcus gives you full permission to run every step yourself (installs, commands, scripts, git commit/push, bot messages) without stopping to ask. Fix anything else you find broken and list every change in plain words. Run as one queue; after each step: tests + dry-run, **fix all errors before moving on**, `git pull --rebase`, commit, push. Write `handoff/REPORT_EP1_FIX.md`. If you run out of quota, write `handoff/PROGRESS.md` first.

Claude reviewed `projects/costco-ep1/out/costco-ep1_preview_TTS.mp4` (30 frames) and `scenes.json`. Problems found:
- **No captions at all** in the EP1 preview (karaoke captions missing in every frame).
- Scene mix is weak: 56 mascot, 22 big numbers, 11 image, **3 charts, 0 compare**. The 10-year fee series (F045–F054) was added but **never used**.
- On-screen text uses jargon and exact decimals: "GAAP Operating Income", "Gold Star", "SKUs", "Accounts Payable vs Inventory", "ex-Fees", "Gross Margin", "FY2026", "303.2", "84.1", "92.3", "25.9 days", "116.9%", "$2,143/sq ft".
- Bugs: `$1.50` shows as `$1.5`; `3.0` with prefix `$` and suffix `¢` renders "$3¢"; outro says **"Next case: Costco Pilot"** (a test project); intro title truncated ("Stuff" cut).
- Missing-image scenes are almost empty frames, so previews can't be judged.

## Step 0 — Jaqcus's decisions (do these first)
Jaqcus decided: **no human voice and no human fact-check.** AI does the voice; Claude does the fact check. Google Drive for Desktop is now installed.

### 0a — AI narrator voice ("Buck's voice") as the standard
1. `config/brand.yaml` → `voice: {mode: ai, engine: edge-tts, name: "", rate: "-4%", pitch: "+0Hz", section_pause_s: 0.6, sentence_pause_s: 0.25}`. With `mode: ai`, final renders use the AI voice **without** `--allow-tts` (the TTS gate only applies when `mode: human`). Output names drop `_TTS` in AI mode.
2. Voice quality: synthesize **per sentence** with natural pauses (sentence + section pauses above), normalise loudness, light de-essing, same voice every episode. Numbers are spoken from the script text as written (Claude writes them in words already).
3. Pick the voice: render the same 20-second sample (s01 + start of s03 of Costco) with 4 free edge-tts voices — `en-US-AndrewMultilingualNeural`, `en-US-BrianMultilingualNeural`, `en-US-GuyNeural`, `en-GB-RyanNeural` — save `handoff/voice_samples/<voice>.mp3` and send all 4 to Jaqcus in Telegram with buttons. Until he picks, use `en-US-AndrewMultilingualNeural`. Store the pick in `voice.name`.
4. Also test whether the **free-tier Gemini API TTS** works with our key (no billing). If it does, add it as engine `gemini-tts` and include 2 samples in the comparison. If it needs billing, skip it (strict $0).
5. Captions/alignment keep working: align on the AI audio exactly like human audio (script text stays the caption text).
6. Bot: no voice-recording step in AI mode.

### 0b — Claude does the fact check
1. Facts get `verified_by: "claude"` + `verified_at` when Claude approves them. The verified-facts gate accepts `verified: true` from either Jaqcus or Claude. Weak-source and unconfirmed facts can never be verified automatically.
2. **Claude has reviewed Episode 1 and approves** these facts (sources are Costco's FY2026 results/10-K or SEC filings, or reputable news quoting Costco): F001, F002, F003, F005, F006, F007, F008, F009, F011, F012, F017, F019, F020, F021, F022, F024, F025, F026, F028, F030, F031, F034, F036, F037, F039, F043, F044, F045–F054. Mark them `verified: true, verified_by: "claude"`. Leave all others unverified (F013, F023, F027, F032, F033, F041, F042 stay out of the video).
3. Bot: no fact-check step for Jaqcus; it only reports "Facts checked by Claude ✅ (n)".
4. Future episodes: when Claude saves `script_claude_vN.md` it also saves `FACT_CHECK.md` with an `Approved:` line listing fact IDs; `script-import` applies those approvals.

### 0c — Google Drive
Drive for Desktop is installed now: detect the path (e.g. `G:\My Drive`), create `BehindTheBillions/` with `Inbox/ Review/ Published/ Archive/ Assets/`, set `BACKUP_DIR` in `.env`, copy `assets/` (mascot, brand exports) to `Assets/`, and run the backup tests live once.

### 0d — Images via Google Drive + brand kit v2
1. **Image inbox by order:** Jaqcus makes scene images in the Gemini app (phone or PC) and uploads them to `Drive/BehindTheBillions/Inbox/<slug>/`. Gemini downloads have random names, so `btb images pull <slug>` / `/pullimages <slug>` maps files **by name if they match `IMGxx`, otherwise by creation time order (oldest = IMG01)**, then sends Jaqcus a contact sheet in Telegram ("IMG01 = …") to confirm or swap with buttons. Also accept `THUMB_OBJ_A…` / `THUMB_BG_A…` the same way (after scene images).
2. Every scene/thumbnail image prompt must say: **no detective, no people, no text, no logos** — Detective Buck is only ever added from the approved poses in `assets/mascot/`, so he looks identical in every video.
3. **Brand kit v2** in `out/brand/` (keep v1 files too):
   - `youtube_banner_2560x1440.png`: keep all text + Buck inside the 1546x423 safe area; add "New case every week" under the tagline; in the wider desktop/TV area outside the safe zone, add a larger Buck (`pose_investigating`, decorative) on the right and faint chart/magnifier doodles on the left (nothing important outside the safe area).
   - `youtube_profile_800.png` (Buck head, circle-safe: face fully inside the central 80% circle, no white ring touching the edge).
   - `youtube_watermark_150.png` (transparent PNG, Buck head).
   - `telegram_channel_640.png` and `telegram_bot_512.png` (Buck head on navy, circle-safe).
   - `thumbnail_template_1280x720.png` (empty layout guide: text zone, Buck zone, object zone, logo corner).
   - Copy all of them to `Drive/BehindTheBillions/Assets/brand/` and send them to Jaqcus in Telegram as files with a 1-line "where to upload" note for each (YouTube Studio → Customization → Branding; Telegram channel → Edit → photo; @BotFather → /setuserpic).

## Step 1 — Captions in every render
Karaoke captions must appear in **all** renders (preview, TTS, real voice). If there are no aligned words, use even word timing per scene line. Add a test that renders 3 sample frames of a TTS preview and asserts a caption box is drawn.

## Step 2 — Plain on-screen text (enforced, not just prompted)
1. New `btb/onscreen.py` used by the `scenes` step **and** at render time:
   - numbers: max 3 significant digits and no more than 1 decimal (303.2 → 303, 84.1 → 84, 92.3 → 92, 25.9 → 26, 2,143 → 2,100, 116.9 → 117); currency keeps cents when they matter ($1.50 stays $1.50; never "$1.5").
   - unit combos: never `$` + `¢` together (3¢); "B/M/%" suffixes clean.
   - jargon map on labels/titles (extend `config/jargon.yaml`): GAAP operating income → "Profit from running the business"; gross margin → "Kept from each sale"; SKUs → "items"; accounts payable → "money owed to suppliers"; ex-fees → "without card fees"; Gold Star → "basic card"; FY2026 → "2026"; inventory days → "days on the shelf"; retention → "still there after 1 year".
   - labels ≤ 5 words, titles ≤ 6 words.
2. Validator fails the `scenes` step if any label breaks these rules (then auto-fix with the map + rounding; anything left → ⚠️).

## Step 3 — Episode 1 visual plan (use exactly these data scenes)
Rebuild `projects/costco-ep1/scenes.json`, keeping Claude's script words unchanged. These data scenes are **required**, placed on the line that mentions them; Gemini/mascot/image scenes fill the rest. Max 2 mascot scenes in a row. Each data scene lists its `fact_ids`.

| Section | Scene | On-screen (exact) | Facts |
|---|---|---|---|
| s01 | bignumber | **$1.50** · "Hot dog + soda" | F031 |
| s03 | bignumber | **$303B** · "All money coming in (2026)" | F001 |
| s03 | chart bar (10 years, last bar gold) | "Membership fees per year" 2017→2026, $2.9B…$5.9B | F045–F054 |
| s03 | bignumber | **$11.7B** · "Profit from running the business" | F005 |
| s03 | compare | "10 years ago" **69%** vs "2026" **51%** · title "Profit that comes from card fees" | F043, F007 |
| s04 | bignumber | **$65** · "Basic card, per year" | F022 |
| s04 | bignumber | **84M** · "People paying for a card" | F017 |
| s04 | bignumber | **92%** · "Sign up again (US & Canada)" | F021 |
| s04 | bignumber | **42M** · "Executive members" | F019 |
| s04 | bignumber | **75%** · "Sales from Executive members" | F020 |
| s05 | chart bar (Costco gold, others white) | "Kept from every $100 sold": Costco $11, Walmart $24, Target $28 | F009, F011, F012 |
| s05 | bignumber | **$5.8B** · "Profit from the stores alone" | F008 |
| s06 | bignumber | **Under 4,000** · "Items per warehouse" | F024 |
| s06 | bignumber | **$2,100** · "Sold per square foot, per year" | F030 |
| s06 | bignumber | **$100B** · "Kirkland sales a year" | F028 |
| s06 | bignumber | **11%** · "Sales from gas" | F034 |
| s07 | bignumber | **Since 1985** · "Still $1.50" | F044 |
| s07 | bignumber | **245M** · "Hot dog combos a year" | F031 |
| s07 | bignumber | **670,000** · "Every single day" | F031 (derived ÷365) |
| s08 | bignumber | **26 days** · "Time on the shelf" | F025 (derived) |
| s08 | title | "Suppliers fund the shelves" | F026 |
| s09 | bignumber | **$33/hr** · "Average US hourly pay" | F036 |
| s09 | bignumber | **94%** · "Still there after 1 year" | F037 |
| s10 | chart bar (Costco gold) | "Sales in one year": Sam's Club $93B, Costco $297B | F039, F002 |
| s11 | title | "What could go wrong?" (+ mascot worried) | — |
| s12 | bignumber | **3¢** · "Kept from every $1 you spend" | F006, F002 (derived) |
| s12 | title | "Two engines" | — |

## Step 4 — Bugs
1. Number formatter: `$1.50` keeps two decimals; "3¢" renders as `3¢` (no `$`).
2. Outro "Next case": take it from `config/next_case.yaml` (create it: `title: "How Spotify Makes Money Paying Artists"`), else the first unused item in the latest `topics.json`. **Never** use project folder names, and never test projects.
3. Mark `projects/costco-pilot` and `projects/costco-gemini-test` as test projects (`project.json: {"test": true}`); exclude them from episode numbering, next-case, recent hook styles, buffer and stats.
4. Intro title: shrink font to fit within 2 lines (never cut words).

## Step 5 — Reviewable previews when images are missing
Missing scene image in a **preview**: draw a dashed rounded frame filling the image area with the image description text (from `scenes.json` `visual`) in large readable type + the `IMGxx` name. Final renders still refuse missing images.

## Step 6 — Re-render + stop
Re-render EP1 with the AI voice (missing images shown as review frames) as `costco-ep1_preview.mp4`. Save `handoff/review_frames/ep1_fix.jpg`: 30 frames sampled at the **middle** of scenes (not scene starts, so counters are finished). Write the report and stop.
