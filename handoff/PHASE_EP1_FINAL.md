# PHASE_EP1_FINAL — Images in, caption style, last fixes, full render (Case #001 Costco)

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, scripts, installs, Telegram bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on.

## Step 1 — Diagnose first: why `/pullimages costco-ep1` got no reply
Jaqcus sent `/pullimages costco-ep1` in Telegram at 09:11 and the bot never answered.
1. Read-only check first: is the bot process running? Is the command registered? Is the right token loaded from `.env`? Any errors in the logs? Can the code see `G:\My Drive\BehindTheBillions\Inbox\costco-ep1\`? Write what you find in the report under "Diagnosis".
2. Then fix it.
3. Create `start_bot.bat` in the project root. Double-clicking it should start the Telegram bot from the project's venv and keep the window open with logs. Do not add anything to Windows startup; just explain in the report how Jaqcus can do that himself if he wants.
4. Start the bot and leave it running.

## Step 2 — Pull the images
The Inbox holds all 18 images: `img01`–`img12`, `thumb_obj_A/B/C`, and `thumb_bg_A/B/C` (PNG, names may be lowercase).
1. Make name matching case-insensitive (`img01` = `IMG01`, `thumb_bg_a` = `thumb_bg_A`).
2. Run the pull for `costco-ep1`, copy the files into `projects/costco-ep1/images/` and `thumbs_src/`, and send the contact sheet to Telegram.
3. Cut out `thumb_obj_A/B/C` from their white backgrounds (rembg with alpha matting, clean edges, no white halo).
4. Downscale every image to max 1920 px wide before use (the files are 4–6 MB each).

## Step 3 — Caption style change (every video, long and Shorts)
- **Remove the underline completely**, including any bar, box or line under words.
- Only the word being spoken right now is gold `#F5B700`. Every other word is white with the same dark outline/shadow as now.
- No other changes to font, size or position (except the overlap rule in Step 4).
- Update `PROJECT_BRIEF.md` captions rule and the tests.

## Step 4 — Last fixes from Claude's review of `ep1_fix.jpg`
1. **Captions must never overlap Buck.** When a mascot scene shows Buck on the right, keep the caption block on the left or center-left (and the reverse when he's on the left), or shrink the caption width so there's at least 40 px gap from Buck's bounding box. Add a test that checks caption box vs mascot box for every mascot scene.
2. **Real Buck only.** Confirm no frame uses the fallback silhouette (the tan-coat figure). If a pose file is missing, fail the render with a clear error instead of drawing a stand-in.
3. **Chart title fix:** rename the chart "Kept from every $100 sold" to **"Left per $100 after paying for the goods"**. Keep the values ($11, $24, $28). The caption stays as the script says.
4. Image scenes: show the real image filling the image area with a gentle Ken Burns zoom (no dashed frame, no IMGxx badge once the real image exists).
5. **No watermark in any video.** Remove the small Buck-head corner bug (the circle in the top-right corner of every frame) from all renders, long and Shorts. YouTube already adds the channel watermark Jaqcus uploaded in YouTube Studio. Set `watermark.enabled: false` in `config/brand.yaml`, update the logo/corner-bug rule in `PROJECT_BRIEF.md` ("no burned-in watermark; YouTube adds it"), and add a test that the top-right corner of a rendered frame has no watermark. Buck still appears in the intro, the mascot scenes and the "Case closed" outro; only the corner bug goes.

## Step 5 — Full render + thumbnails
1. Render the final `projects/costco-ep1/out/costco-ep1_final.mp4` at **1920×1080, 30 fps, −14 LUFS** with the current voice choice from `config/brand.yaml`.
2. **Costco logo:** use the logo pipeline from PHASE_LOGO (Wikidata P154 → Wikimedia Commons, highest-quality PNG/SVG render). Save it as `projects/costco-ep1/thumbs_src/logo_costco.png` with its source URL and license in `logo_source.txt`. If it isn't approved yet, send it to Jaqcus in Telegram with Approve/Reject buttons and wait up to 10 minutes. If there's no answer, build the thumbnails anyway and mark the logo as pending in the report.
3. Build 3 thumbnails, A/B/C, at 1280×720, following the thumbnail template zones:
   - **Text** (2–4 words, huge, Montserrat ExtraBold, white with one key word in gold, thick dark outline). Use: A = **"$1.50 FOREVER?"**, B = **"THE REAL PROFIT"**, C = **"COSTCO'S SECRET"**.
   - **Buck** from the approved poses (A = shocked, B = smug, C = investigating), big, on the right, with a thin white outline so he pops.
   - **Object:** the matching `thumb_obj` cutout, large, bottom-left, slightly tilted, with a soft drop shadow.
   - **Background:** the matching `thumb_bg`, darkened ~35% and slightly blurred so the text and Buck stand out.
   - **Costco logo** in the logo corner, ≤18% of the width, on a small white rounded badge.
   - Check every thumbnail at 320×180 (phone size): the text must still be readable. If it's not, make it bigger or cut words.
4. Save a 30-frame contact sheet `handoff/review_frames/ep1_final.jpg` (frames from the middle of each scene), plus `handoff/review_frames/ep1_thumbs.jpg` showing all 3 thumbnails side by side.
5. Back up the video and thumbnails to `G:\My Drive\BehindTheBillions\Review\costco-ep1\`.
6. Send Jaqcus in Telegram: the 3 thumbnails, plus a 60-second low-res preview clip (0:00–1:00) so he can hear the voice and see captions. Don't send the full video if it's over Telegram's limit; tell him it's in Drive Review.

## Step 6 — Tests, commit, report, STOP
- Run `pytest -q`; everything must pass.
- Commit and push (`git pull --rebase` first).
- Write `handoff/REPORT_EP1_FINAL.md`: diagnosis, every change in plain words, render stats (length, LUFS, resolution), and any problems.
- **Stop. Do NOT upload to YouTube.** Claude reviews first.
