# PHASE_CAPTION_NUMBERS — Show figures in captions, not words (+ re-render Case #001, prep Case #002)

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, scripts, installs, Telegram bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on.

## Goal
The voice can still say numbers in words, but captions must show **figures**. Examples (spoken → caption):

| Spoken words | Caption shows |
|---|---|
| one dollar fifty | $1.50 |
| three cents | 3¢ |
| forty-two million | 42 million |
| two hundred and forty-five million | 245 million |
| three hundred and three billion dollars | $303 billion |
| sixty-nine percent | 69% |
| eighty-four million | 84 million |
| twenty-six days | 26 days |
| thirty-three dollars an hour | $33 an hour |
| nineteen eighty-five / twenty twenty-four | 1985 / 2024 |
| one point five billion | 1.5 billion |

**Do not convert** small numbers used as normal words: "people pay for **one**", "**one** more trick", "the **two** of them", "**first**", "**half**", "**three times** bigger" stays words. Rule: convert only when the number is 10 or more, OR is followed by a unit or scale word (dollar(s), cent(s), percent, thousand, million, billion, trillion, day(s), hour(s), year(s), store(s), member(s), item(s)), OR is a year.

## Step 1 — Caption number display
1. Create `btb/captions/numbers.py` with `display_tokens(words)`: it groups consecutive spoken words that form one number phrase into **one caption token** with display text (e.g. 3 words "forty-two million" → token "42 million"), and keeps the start time of its first word and the end time of its last word.
2. Karaoke: the whole grouped token turns gold while any of its words is being spoken.
3. Use it for long-form and Shorts captions. The script text and the TTS input stay unchanged.
4. Also support future scripts that already contain figures (e.g. "$1.50", "42 million", "69%"): captions show them as written, and the TTS step expands them to spoken words before synthesis (a `speech_text()` helper), so either style of script works.
5. Tests: every example in the table above, every "do not convert" example, and one timing test (grouped token start/end).

## Step 2 — Re-render Case #001
1. Re-render `projects/costco-ep1/out/costco-ep1_final.mp4` (1920×1080, 30 fps, −14 LUFS). Nothing else changes.
2. Save `handoff/review_frames/ep1_numbers.jpg`: 12 frames, each in the middle of a caption that contains a number.
3. Replace the copy in `G:\My Drive\BehindTheBillions\Review\costco-ep1\` and send Jaqcus in Telegram: "Case #001 re-rendered with number captions ✅", plus the 12-frame sheet.

## Step 3 — Prep Case #002 (Spotify)
1. Create the project `projects/spotify-ep2/` with slug `spotify-ep2`, case number 002, and working title "How Spotify Makes Money Paying Artists".
2. Create `G:\My Drive\BehindTheBillions\Inbox\spotify-ep2\`.
3. Set `config/next_case.yaml` for the Case #002 outro to `"How Ryanair Makes Money With €20 Flights"`. Case #001's outro keeps Spotify. Store the next-case title per project so old episodes never change.
4. Do NOT import research yet; Jaqcus is running Deep Research now.

## Step 4 — Tests, commit, report, STOP
- `pytest -q`: everything must pass.
- Commit and push (`git pull --rebase` first).
- Write `handoff/REPORT_CAPTION_NUMBERS.md` with every change in plain words.
- Stop.
