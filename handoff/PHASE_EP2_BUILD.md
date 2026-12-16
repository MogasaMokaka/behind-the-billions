# PHASE_EP2_BUILD — Case #002 Spotify: import, scenes, voice, preview, image pack

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, scripts, Telegram bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on.

## Step 1 — Import (Claude already checked everything)
- Research: `research/spotify/Spotify_Economics_and_Artist_Payouts.docx` and the text version `spotify_research.txt`.
- Facts: `research/spotify/facts.json` (51 facts; F043–F051 were added by Claude and carry `"added_by": "claude"`). Import them into `projects/spotify-ep2/facts.json`.
- Script: `projects/spotify-ep2/script_claude_v1.md` (Claude, 1,278 words, 12 sections). Use it **100% verbatim**.
- Fact check: `projects/spotify-ep2/FACT_CHECK.md`. Apply the `Approved:` line (ranges allowed) → `verified: true, verified_by: "claude"`. Every other fact stays unverified and must not appear on screen.
- Case number 002, slug `spotify-ep2`, title "How Spotify Makes Money Paying Artists", next case (outro) "How Ryanair Makes Money With €20 Flights".
- **Currency rule:** everything on screen is in US dollars, converted with the same Fed rates the research used (1.1306 for 2025, 1.0820 for 2024, 1.0790 for Q3 2026, and the per-year rates in the research's Table 1 for older years). Small source line: "Source: Spotify 20-F (converted from €)".

## Step 2 — Visual plan (all of these are required, placed on the line that says them)
Text on screen stays plain (`btb/onscreen.py` rules), dollars only.

| # | Line (starts with) | Scene type | On screen | Facts |
|---|---|---|---|---|
| 1 | "Last year, Spotify paid" | bignumber | **$11B+** · "Paid to the music industry (2025)" | F025 |
| 2 | "Spotify brought in about nineteen" | bignumber | **$19.4B** · "All money coming in (2025)" | F002 |
| 3 | "About nine out of every ten" | compare | Premium **89%** vs Ads **11%** | F003, F004 |
| 4 | "Now follow one hundred dollars" → "about thirteen dollars is profit" | chart (stacked bar, or 3 bars) | **"Where $100 goes (2025)"**: Content & streaming **$68** · Running the company **$19** · Profit **$13** (profit bar gold) | F005, F046, F007 |
| 5 | "The music alone took" | bignumber | **"More than half"** · "of all money in went to music" | F025, F002 |
| 6 | "About three hundred and six million" | compare | Paying **306M** vs Free **499M** | F015, F016 |
| 7 | "In America, a single plan" | chart (step line) | **"US Premium price"**: $9.99 (before Jul 2023) → $10.99 (Jul 2023) → $11.99 (Jun 2024) → $12.99 (Feb 2026) | F034 |
| 8 | "Together, those losses came" | chart (bars) | **"Final profit or loss per year"** 2016–2025 in $ (losses red, 2024–2025 green) | F012 notes, F011, F008 |
| 9 | "Back in 2016, Spotify kept only" | compare | 2016 **$14** vs 2025 **$32** · "Kept per $100 after paying for content" | F043, F006 |
| 10 | "it spent more than a billion" | bignumber | **$1.1B** · "Spent buying podcast & audiobook companies" | F037 |
| 11 | "it had more than ten thousand staff" | bignumber | **10,151** · "Staff at end of 2022" | F047 |
| 12 | "It cut around two thousand" | bignumber | **~2,300** · "Jobs cut in 2023" | F048 |
| 13 | "Those costs fell from about thirty-one" | compare | 2022 **$31** vs 2025 **$19** · "Running costs per $100" | F045, F046 |
| 14 | "In 2024, Spotify made its first" | bignumber | **$1.2B** · "First full year of profit (2024)" | F011 |
| 15 | "In 2025, it roughly doubled" | bignumber | **$2.5B** · "Profit in 2025" | F008 |
| 16 | "Instead, it uses a pool." / "If your songs got one percent" | title + image | Title **"No fixed price per stream"**, then the pool image | F031 |
| 17 | "Right now, Spotify is holding" | bignumber | **$5.2B** · "Owed or not yet earned" | F024 |
| 18 | "Over those eight years, it collected" | compare | Losses **−$4.0B** (red) vs Spare cash **+$2.2B** (green) · "2016–2023" | F012, F013 |
| 19 | "Today it sits on almost eleven" | bignumber | **$10.7B** · "Cash & short-term savings" | F023 |
| 20 | "In 2025, about eighty artists" → "More than eighty-one thousand" | chart (horizontal bars, log scale, labels only) | **"Artists earning from Spotify (2025)"**: over $10M **80** · over $1M **1,540** · over $10k **81,100** | F029, F028, F026 |
| 21 | "Ten years ago, the artist ranked" | compare | 2015 **$350** vs 2025 **$7,300** · "The 100,000th artist" | F030 |
| 22 | "About twelve million artists" | bignumber | **"Under 1 in 100"** · "earn $10,000 a year" | F050, F026 |
| 23 | "a song needs at least one thousand" | bignumber | **1,000 streams** · "Minimum to earn anything" | F031 |
| 24 | "Just four groups supply" | bignumber | **72%** · "Label music from 4 groups" | F033 |
| 25 | "Look at Universal alone" | compare | Universal **$1.7B** vs Spotify **$2.5B** · "Profit in 2025" | F042, F008 |
| 26 | "Spotify brings in more than thirty" | chart (2 bars) | Spotify **$19.4B** vs Deezer **$0.6B** · "Money in, 2025" | F002, F039 |
| 27 | "Europe fined Apple almost two" | bignumber | **~$2B** · "EU fine on Apple (2024)" | F041 |
| 28 | "it announced about four hundred" | bignumber | **~400** · "More job cuts (Dec 2026)" | F036 |
| 29 | "Spotify now keeps about thirteen" | bignumber | **$13** · "Profit from every $100" | F007 |

Everything else: mascot scenes (max 2 in a row; the moods follow the line, e.g. shocked at the losses, smug at the turnaround, thinking at the pool, worried at the risks) and image scenes. Same caption and watermark rules as Case #001 (figures in captions, no underline, no burned-in watermark, captions never over Buck).

## Step 3 — Images + Gemini image pack (make this automatic for every episode)
1. Write 12 scene image prompts (IMG01–IMG12) plus 3 thumbnail objects and 3 thumbnail backgrounds for the lines that aren't data scenes. Ideas:
   - a phone showing a generic music app with sound waves (no logos)
   - a giant swimming pool filled with gold coins with music notes floating in it (the "pool")
   - a pipe pouring coins into the pool
   - a record-label tower with a vault
   - a songwriter's desk with sheet music
   - headphones on a pile of coins
   - an app-store gate
   - a rising price tag
   - a quiet office with empty desks (layoffs)
   - a cash cushion/mattress of bills
   - a podcast microphone on a stack of money
   - a crowd of tiny guitar silhouettes (millions of artists)

   The rules stay strict: no people, no detective, no text, no logos.
2. Generate `projects/spotify-ep2/GEMINI_IMAGE_PACK.md` in exactly the same format as `projects/costco-ep1/GEMINI_IMAGE_PACK.md` (one paste, "next" for each image, the file names listed). From now on, the image pack is created automatically for every episode.
3. Send the pack to Jaqcus in Telegram as a file.

## Step 4 — Voice, preview, thumbnail logo
1. Make the AI voice with the chosen voice and render `projects/spotify-ep2/out/spotify-ep2_preview.mp4` with dashed placeholders for the missing images.
2. Fetch the Spotify logo with the logo pipeline (Wikidata → Commons) and send it for approval in Telegram.
3. Thumbnail text plan for the final render: A = **"WHO GETS YOUR $12.99?"** (Buck thinking, pose_thinking), B = **"$11 BILLION… WHERE?"** (Buck shocked), C = **"SPOTIFY'S SECRET"** (Buck investigating).
4. Save a 30-frame contact sheet (frames from the middle of each scene) as `handoff/review_frames/ep2_preview.jpg`.

## Step 5 — Tests, commit, report, STOP
- Run `pytest -q`, commit and push (`git pull --rebase` first).
- Write `handoff/REPORT_EP2_BUILD.md` with every change in plain words and the scene counts by type.
- Back up the preview to `Drive/BehindTheBillions/Review/spotify-ep2/`.
- Stop. Jaqcus makes the images next.
