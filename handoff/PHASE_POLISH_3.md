# PHASE POLISH 3 — Shorts re-layout, stronger intro/outro, thumbnails, Episode 1 prep

**Read `PROJECT_BRIEF.md` first.** Jaqcus gives you full permission to run every step yourself (installs, commands, scripts, git commit/push, editing your own settings) without stopping to ask. Fix anything else you find broken and list every change in plain words in the report.

Run the steps in order as one queue. After each step: tests + dry-run, **fix all errors before moving on**, `git pull --rebase`, commit, push. At the end write `handoff/REPORT_POLISH_3.md`. If you run out of quota, write `handoff/PROGRESS.md` first.

Context: Claude reviewed the new renders (`handoff/review_frames/after_*.jpg` + its own frame grabs). Big progress: karaoke captions, caption band, gold-vs-white compare, case intro/outro, corner bug and halo fix all work. What's left is below.

## Step 0 — Stop asking for permission (was skipped last run)
Configure your own project-level permission settings (the `settings.json` your approval prompt offers to persist to) so these run **without asking** inside `C:\Users\mokaka\behind-the billions`: `git *`, `gh *`, `python *`, `.venv\Scripts\python *`, `pytest *`, `ffmpeg *`, `ffprobe *`, `winget install *`, and file create/edit/move inside the project. Use broad prefix/wildcard rules, not exact commands. Keep asking only for: deleting files outside the project, system folders, `git push --force`. Report which file and rules you changed.

## Step 1 — True vertical layout for Shorts (no more 16:9 boxes)
Right now each long-form scene is squeezed into a small box in the middle of the Short, which crops text ("w Do The Stores F…", "0 Years Ago: ~7", "old Before Supplie…") and leaves big empty areas.
1. Give every scene type a real **vertical template** drawn at 1080x1920:
   - visual band = **10%–62%** of height, full width minus 5% side margins
   - `title`/pill text wraps to the band width (max 3 lines), never cropped
   - `chart`: redrawn in a tall aspect that fills the band (bars/lines large, labels ≥ 34 px)
   - `compare`: two boxes stacked, filling the band
   - `bignumber`: number ≥ 160 px tall, label under it
   - `mascot`/`image`: background image fills the band (cover-crop, centre-weighted), detective large (≥ 35% of frame height), overlapping the bottom edge of the band is fine as long as he stays above the caption band
2. Caption band (66–78%) and safe zones stay as they are (they work).
3. Test: every text layer's bbox is fully inside the frame and not cut (render text to its own layer and compare bbox vs. clip rect); no visual layer enters the caption band; empty-navy area in the top 62% < 25% for every sampled frame.

## Step 2 — Shorts hooks and first frame
1. Regenerate `projects/costco-pilot/shorts.json` with the **v1 `shorts_pick` prompt** (real Gemini call). `hook_text` must be a curiosity hook (e.g. "COSTCO'S $5.9B SECRET?"), not a scene title.
2. Fix the text sanitizer that drops symbols: "50.6 OF BUSINESS PROFIT" lost its `%`. Keep `% $ ? ! , .` in hooks, titles and captions.
3. If a Short starts on a `bignumber`/`counter`/`compare` scene, show the **final value from frame 0** (no count-up at the start of a Short).
4. Remove the faint leftover title ("The Costco Myth") drawn behind the first scene of the long video and Short 1.
5. **Final Shorts are 1080x1920.** The current files are 540x960 (preview). Make sure the final/bot path always renders 1080x1920; previews may stay smaller and must have `_preview` in the name.

## Step 3 — Intro and outro: bigger, merged, cinematic
1. Long video order: hook → **case-file intro** (this replaces the separate "How Costco Really Makes Money" title card, so the title doesn't appear twice).
2. Intro card: Detective Buck large on the left (`pose_investigating`), right side: a big red rubber-stamp **"CASE #001"** (≈ 22% of frame width, rotated −8°, slight ink texture, stamp-down scale animation 1.3→1.0 + `ding`), episode title in Montserrat ExtraBold ≥ 72 px (1080p), wrapped to 2 lines. No tiny text: "Let's investigate." is said in the script and appears in the karaoke caption, not as small print.
3. Outro: Buck `pose_smug` left, big red stamp **"CASE CLOSED"** (same style), "Next case:" + the **actual next topic title** (from the next item in `topics.json` / buffer, fallback "New case every week"), text ≥ 56 px, right 40% still clear for YouTube end-screen elements.

## Step 4 — No empty or half-drawn frames
1. Mascot/prop entrances finish within 0.4 s; never show an empty background for more than 0.25 s.
2. Line charts draw fully within 1.2 s (all points), then hold; label the last value.
3. Missing scene image: use the branded navy pattern + small "IMGxx missing" tag in **previews only**; final renders refuse when images are missing (list them) unless `--allow-missing-images`. Never the flat grey panel seen in the pilot.

## Step 5 — Karaoke spacing
Word positions are fixed (good), but gaps between words are too wide. Lay out each word with its real width + one normal space width of the font (measure " " with the same font/stroke), then centre the whole line. Visual check: spacing must look like the plain caption text.

## Step 6 — Thumbnails need one big object
1. Each thumbnail concept needs a big object: `projects/<slug>/thumbs_src/thumb_obj_A.png` (cutout prop) and/or `thumb_bg_A.png`. Add these to `image_prompts.md` as `THUMB_OBJ_A/B/C` and `THUMB_BG_A/B/C` prompts (from `packaging.json` `object` / `bg_prompt`) so Jaqcus makes them together with the scene images.
2. Layout: text top-left, Buck right (largest), object bottom-left/centre large. The arrow is only drawn when it points at the object or a number; otherwise no arrow.
3. Regenerate `costco-pilot` packaging with the **v1 `packaging` prompt**. Thumbnail text must not contradict the facts ("NO PROFIT?!" is wrong: Costco makes billions in profit).
4. Placeholder object (simple drawn shape) when the PNG is missing, in previews only.

## Step 7 — Re-render + review sheets
Re-render `costco-pilot`: long preview (TTS is fine), **final-size Shorts 1080x1920**, thumbnails. Save to `handoff/review_frames/`: `p3_long.jpg` (20 frames), `p3_shorts.jpg` (6 frames per Short), `p3_thumbs.jpg`, `p3_intro_outro.jpg` (frames at 25/50/90% of intro and outro).

## Step 8 — Prepare Episode 1 (stop before voice)
Using `projects/costco-ep1/` (Deep Research already imported):
1. Run `script` → `scenes` → `imageprompts` (incl. thumbnail prompts) → `package` with the v1 prompts (real Gemini calls, free tier; respect rate limits).
2. Check: readability report passes or ⚠️ items listed; every chart/bignumber/compare has `fact_ids`; ≤ 20 scene images; Shorts candidates marked.
3. Write `projects/costco-ep1/RECORD_ME.md` (section texts for voice) and leave `image_prompts.md` ready.
4. **Do not render.** Write `handoff/REPORT_POLISH_3.md` and stop: Claude reviews the script first, then Jaqcus ticks facts and records.
