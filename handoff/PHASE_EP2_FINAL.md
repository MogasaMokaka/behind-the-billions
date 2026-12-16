# PHASE_EP2_FINAL — Case #002 Spotify: final render, thumbnails, release pack

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, scripts, Telegram bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on.

## Step 1 — Leftovers
1. **Logo button bug:** if not already fixed, fix `AttributeError: module 'btb.thumbs.logo' has no attribute 'set_logo_approved'` in the PC worker. Check every button callback the worker handles for the same kind of problem and add tests. Re-send the Spotify logo for approval and wait up to 10 minutes. If there's no answer, use the logo anyway and mark it as pending in the report.
2. **FLUX images:** use the FLUX set Jaqcus approved for `spotify-ep2`. Apply any redos he asked for (`thumb_bg_A`, `thumb_bg_C` and anything else he redid). If the 4-variant style test was started, finish it and send the sheet, but don't block this render on it. Keep the current images unless Jaqcus picked a variant.

## Step 2 — Small fixes from Claude's review of `ep2_preview.jpg`
1. Caption number display: "one hundred thousandth" must show as **100,000th** (ordinals: 1st, 2nd, 100,000th …). Add tests.
2. The "~2,300 Jobs cut in 2023" big number is red. **Red is only for money lost** (losses, negative profit). Make it gold. Add a rule plus a test: red only when the scene's fact is a loss or a negative money value.
3. Image scenes: real images with a gentle Ken Burns zoom, no dashed frames or IMGxx badges.

## Step 3 — Final render + thumbnails
1. Render `projects/spotify-ep2/out/spotify-ep2_final.mp4` at 1920×1080, 30 fps, −14 LUFS, with the same voice as Case #001.
2. Build thumbnails A/B/C (1280×720) with the template zones, the Spotify logo badge (≤18% width), and the phone-size check at 320×180:
   - A = **"WHO GETS YOUR $12.99?"**: Buck `pose_thinking`, object `thumb_obj_A` (headphones on coins)
   - B = **"$11 BILLION… WHERE?"**: Buck `pose_shocked`, object `thumb_obj_B` (coin pool)
   - C = **"SPOTIFY'S SECRET"**: Buck `pose_investigating`, object `thumb_obj_C` (magnifier over phone)
3. Save `handoff/review_frames/ep2_final.jpg` (30 frames from the middle of each scene) and `handoff/review_frames/ep2_thumbs.jpg`.
4. Run `btb release pack spotify-ep2` (default thumbnail A) and set its schedule entry to `waiting_url`.
5. Back up to `G:\My Drive\BehindTheBillions\Review\spotify-ep2\`. Send the thumbnails and a 60-second preview to Telegram.

## Step 4 — Tests, commit, report, STOP
- Run `pytest -q`, commit and push (`git pull --rebase` first).
- Write `handoff/REPORT_EP2_FINAL.md` with every change in plain words.
- Stop. No YouTube upload.
