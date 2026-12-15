# PHASE 05 — Shorts and thumbnails

**Read `PROJECT_BRIEF.md` first.** Full permission to run every step yourself without asking. Fix anything else you find broken and list every change in plain words in your report.

## Shorts (`btb/shorts/`)
1. **Pick moments**: use the `short_candidate` scenes plus the `shorts_pick.md` Gemini template to choose 3–4 clips of **30–45 s**, each one self-contained idea with a strong first line. Save `shorts.json` (scene ranges, hook text, end-card text).
2. **Re-render vertically** (1080x1920) from the same scenes — re-layout, don't just crop: mascot and charts reflowed for vertical, big text, safe zones (keep key content out of the bottom ~20% and right ~15% where TikTok/Shorts UI sits).
3. **Audio**: cut the matching parts of the final voice mix with tiny fades; no music clash.
4. **Captions**: the Shorts style from Phase 02 (2–4 words, gold highlight).
5. **Hook frame**: the first frame must be visually strong (no empty fade-in).
6. **End card** (last ~2 s): "Full breakdown on the channel" + mascot pointing.
7. Output `out/shorts/<slug>_short1.mp4` … plus `shorts_posting.md` with a caption + hashtags per Short and a reminder: **set the Related Video link in YouTube Studio to the long video**.
8. Bot: after the long render, offer "Make Shorts" and send each Short (they fit under 50 MB).

## Thumbnails (`btb/thumbs/`)
1. Compositor (Pillow), 1280x720: background image (from Jaqcus, `thumb_bg*.png`) or brand navy, mascot pose cutout, optional prop cutout, **2–4 words** in Montserrat ExtraBold with thick outline, optional arrow/highlight shape.
2. Make **3 variants** from the 3 concepts in `packaging.json`. Save `out/thumbs/thumb_A.png` etc.
3. Readability check: also export each at 320x180 into a contact sheet (`thumbs_small.png`) so Jaqcus can judge them at phone size.
4. Bot sends the contact sheet + the 3 thumbnails + the 3 best titles, with a reminder to run **A/B test titles & thumbnails** in YouTube Studio (desktop).

## Tests
- Short duration 30–45 s, vertical resolution, safe-zone check (caption boxes inside allowed area), thumbnail size and text fit (no text clipping).

## Gate
- `pytest` passes; Shorts + thumbnails generated for `costco-pilot`.
- Fix all errors, commit + push, write `handoff/REPORT_05.md`, continue to Phase 06.
