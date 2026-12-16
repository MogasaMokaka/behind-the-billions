# PHASE_EP2_POLISH — 2 fixes in Case #002, then re-render

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, scripts, Telegram bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report.

Run the steps in order. After each step, check for errors and fix them before moving on.

## Fix 1 — Price captions (bug)
The caption shows "Since February 2026, it costs **12 99.**". It must show **$12.99**.
1. Spoken prices like "nine ninety-nine", "twelve ninety-nine" and "four ninety-nine" (a number of dollars followed by a two-digit cents number, often after "costs", "cost", "price", "pay" or "plan") become **$9.99 / $12.99 / $4.99**.
2. Also fix TTS: the voice must still say "twelve ninety-nine".
3. Check every other caption in spotify-ep2 and costco-ep1 for the same issue (e.g. "one fifty hot dog" → $1.50 already works; keep it).
4. Add tests.

## Fix 2 — Put each image on the line it was made for
Several images sit on the wrong lines. For example:
- the price-tag arrow (IMG08) is on "Yet the free side brings…"
- the songwriter's desk (IMG05) is on "It goes to the record label"
- the podcast mic (IMG11) is on "more of each dollar"
- the headphones on coins (IMG06) is on "turned the numbers into dollars"

Re-place the image scenes so each image matches its meaning:
- **IMG08** (price tag + arrow) → the price-rise lines in s04
- **IMG04** (label tower + vault) → "It goes to the record label or distributor"
- **IMG05** (songwriter's desk) → "to the songwriters' publishers" / the songwriters' court fight in s11
- **IMG11** (podcast mic on money) → the podcast spending spree in s05
- **IMG10** (cash stack) → the "cash cushion" in s08
- **IMG09** (empty office) → the 2023 job cuts / the December 2026 cuts
- **IMG07** (padlocked gate) → the app-store lines in s11
- **IMG12** (crowd of guitars) → "About twelve million artists…"
- **IMG02 / IMG03** (coin pool / pipe) → the pool explanation in s07 and "Think of Spotify as a pipe"
- **IMG01 / IMG06** → anywhere generic about listening or the app

Keep all 29 data scenes where they are. Also remove the thin white vertical line that appears at the left edge of the "Profit in 2025" compare scene (looks like a transition artifact).

## Then
- Re-render `spotify-ep2_final.mp4` (1080p, −14 LUFS).
- Update `handoff/review_frames/ep2_final.jpg`.
- Replace the copy in Drive Review.
- Set thumbnail **A** as the default in the release pack.
- Run `pytest -q`, commit and push.
- Write `handoff/REPORT_EP2_POLISH.md`.
- Stop.
