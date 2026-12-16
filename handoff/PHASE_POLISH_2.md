# PHASE POLISH 2 — brand (Detective Buck), visual fixes, karaoke captions

**Run this right after the current `PHASE_POLISH.md` queue finishes** (same rules: read `PROJECT_BRIEF.md` first; Jaqcus gives you full permission to run every step yourself — installs, commands, scripts, git commit/push — without stopping to ask; fix anything else you find broken and list every change in plain words).

Before starting: check `handoff/REPORT_POLISH.md` / `handoff/PROGRESS.md`. If Step 9 or Step 10 below were already done in the first queue, verify them, fix gaps, and move on (don't redo working code).

Run the steps in order as one queue. After each step: tests + dry-run, **fix all errors before moving on**, `git pull --rebase`, commit, push. At the end write `handoff/REPORT_POLISH_2.md`. If you run out of quota, write `handoff/PROGRESS.md` first.

## Step 0 — Stop asking for permission (do this first)
Jaqcus keeps getting "Run this command?" prompts. Configure **your own permission settings for this project** (your project-level settings file, e.g. the `settings.json` your approval prompt offers to persist to) so these run **without asking** inside `C:\Users\mokaka\behind-the billions`:
- `git` (add, commit, pull, push, status, diff, log, rebase, stash), `gh`
- `python`, `.venv\Scripts\python`, `pip` via `python -m pip`, `pytest`
- `ffmpeg`, `ffprobe`, `winget install`
- file create/edit/move inside the project folder
Use broad prefix/wildcard rules (e.g. `git *`, `python *`), not exact full commands. Keep asking only for: deleting files outside the project, anything touching system folders, and `git push --force`.
In the report, say exactly which file you changed and the rules you added, so Jaqcus can undo it.

## Step 9 — Brand identity: the detective everywhere (brief section 3b)
1. `config/brand.yaml`: add `mascot: {name: "Detective Buck", catchphrase_open: "Let's investigate.", catchphrase_close: "Case closed.", reference: assets/mascot/sheet_reference.png}`. Empty name = skip name in text.
2. **Case-file intro** (2–3 s, after the hook scene): navy background, detective slides in, red "CASE #NNN" rubber-stamp animation + episode title, `ding` SFX. Episode number from `data/tracking.csv` (next number) or `scenes.json` `episode`.
3. **Corner bug:** detective head cutout (make `assets/mascot/bug_head.png` from `pose_neutral.png`, circular crop, white ring), top-right, ~7% of frame width, 70% opacity, on every non-mascot scene in long videos; not on Shorts (UI clutter) and not during intro/outro.
4. **"Case closed" outro** (5–8 s): detective `pose_smug` + "CASE CLOSED" stamp + "Next case:" line from packaging; layout leaves the right 40% free for YouTube end-screen elements (1 video + subscribe).
5. **Coverage check:** validator warns if a section has no mascot scene or mascot scenes < 25% of all scenes; `scenes.md` prompt already asks for poses per emotion.
6. **Shorts:** small detective head in the hook pill for the first 2 s (end card already has him).
7. **Thumbnails:** assert detective bbox is the largest element; if a concept has no `mascot_pose`, default to `pose_shocked.png`.
8. **Channel assets:** export `out/brand/` → `avatar_800.png` (detective head on navy, circle-safe), `banner_2560x1440.png` (detective + "Behind the Billions" + "How companies really make money", inside the 1546x423 safe area), `telegram_avatar_640.png`, `watermark_150.png` (for YouTube Studio branding watermark).
9. Tests: intro/outro durations, bug placement/opacity, coverage warning, brand exports sizes.

## Step 10 — Visual fixes from Claude's review of the pilot videos
(see `handoff/review_frames/long_sheet.jpg` and `shorts_sheet.jpg`)
1. **Shorts hook:** the hook pill must use `shorts.json` `hook_text` (strong ≤6-word hook), never the first words of the script. Remove the faint duplicate title "ghost" behind the pill. First frame = a big visual (mascot large or the key number), never a mostly empty navy screen.
2. **Shorts fill the frame:** in the visual band, charts/compare/bignumber scale to ~90% of band width; mascot at least 30% of frame height. No large empty navy areas. Vertical compare = stacked boxes fully inside the band (caption band stays clear).
3. **Shorts counters:** bignumber/counter in Shorts finish counting within 0.6 s (no odd partial values like 6.2% / 15.3% on screen for long). Long videos: count-up ≤ 1.2 s.
4. **No overlapping Shorts:** validator rejects shorts whose scene ranges overlap or repeat the same key fact; the 3–4 Shorts must cover different facts.
5. **Compare colours:** red only means loss/decline. Our subject company = gold, competitor = white/neutral, growth = green. (Pilot shows Walmart in red, which reads as "bad".)
6. **Long captions:** break captions at punctuation/phrase boundaries (never leave "the", "a", "of" dangling at the end); add a soft dark rounded backing (≈45% opacity) behind captions so white text stays readable on the light warehouse floor.
7. **Title cards:** dim + slightly blur the background image behind section titles (or use a navy panel) so titles don't fight with busy art.
8. **Charts:** axes + first data visible within 0.3 s of the scene starting (no empty chart frames).
9. **End of long video:** replace the current "Behind the Billions / Subscribe" card with the Step 9 "Case closed" outro.
10. Re-render `costco-pilot` (TTS preview) + its Shorts and save fresh contact sheets to `handoff/review_frames/after_*.jpg` for Claude.

## Step 11 — Karaoke captions for long videos (word highlight)
Jaqcus wants the long-video caption to show the **whole line**, with the **word being spoken right now highlighted**, like the Shorts.
1. `config/brand.yaml` → `captions.long`: add `highlight: true`, `highlight_color: "#F5B700"` (brand gold), `spoken_color: "#FFFFFF"`, `upcoming_color: "#FFFFFF"`, `backing_opacity: 0.45`.
2. Layout each caption line **once** (word positions fixed for the whole line) so nothing shifts or jitters when the highlight moves. Only the colour of the current word changes (optional: a 2–3 px gold underline under the current word; no scaling that reflows the line).
3. Timing: from `build/aligned_words.json` mapped onto the **script text** (caption words are always the script words). The highlight switches at each word's start; between words keep the last word lit; on silence longer than 0.6 s keep the line with no highlight.
4. Keep everything from Step 10: 1 line, max ~42 chars, phrase-boundary breaks (no dangling "the/a/of"), soft dark rounded backing, ≥ 24 px clear of chart source text.
5. Numbers and units count as one word for highlighting ("$5.9", "billion"; "50.6%").
6. `.srt` export is unchanged (plain text).
7. If there are no word timings (TTS preview without alignment), fall back to even word timing inside each caption.
8. Tests: positions identical across frames of the same line; highlighted word index matches the aligned word at sample times; no caption box movement between frames. Render a 15-second sample to `projects/costco-pilot/out/karaoke_sample.mp4` and a contact sheet `handoff/review_frames/after_karaoke.jpg`.

## Step 12 — Brief + final check
1. Update `PROJECT_BRIEF.md` section 5 (Captions): long videos now use karaoke word highlight (gold) on a single line.
2. Re-render `costco-pilot` (TTS preview is fine) + its Shorts + thumbnails with everything from Steps 9–11, and save `handoff/review_frames/after_long.jpg` (16 frames), `after_shorts.jpg` (6 frames per Short) and `after_thumbs.jpg`.
3. `pytest` all green. Write `handoff/REPORT_POLISH_2.md`, then **stop** for Claude's review.
