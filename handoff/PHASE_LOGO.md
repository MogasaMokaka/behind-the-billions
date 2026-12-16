# PHASE LOGO — automatic company logo download for thumbnails

**Run right after `PHASE_POLISH_3.md` finishes** (or after its Step 6 if you're still in it). Read `PROJECT_BRIEF.md` first. Jaqcus gives you full permission to run every step yourself (installs, commands, scripts, git commit/push, sending/editing/deleting messages from his bot) without stopping to ask. Fix anything else you find broken and list every change in plain words. After each step: tests + dry-run, fix all errors, `git pull --rebase`, commit, push. Write `handoff/REPORT_LOGO.md` at the end.

Jaqcus decided: when the video is about a company, the pipeline **downloads the official logo automatically** and uses it in thumbnails (replaces the old "never auto-download" rule).

## Step 1 — Logo fetcher
1. New command `python -m btb logo <slug> "<Company name>"` (also runs automatically inside `make` when `packaging.json` has any `use_logo: true`).
2. Source order (official files only):
   a. **Wikidata → Wikimedia Commons**: search the company on Wikidata (`wbsearchentities`), pick the business entity (instance of company/business), read property **P154 (logo image)**, download the file from Commons (prefer SVG). Use a proper `User-Agent` (e.g. `BehindTheBillions/1.0 (contact: Jaqcus)`), as Wikimedia requires.
   b. If no P154: try P8972 (small logo) or stop and ask Jaqcus in Telegram for a file (`/logo <slug>` + send PNG/SVG).
   c. Never scrape random image sites, Google Images, or fan-made logos.
3. Convert SVG → PNG with `cairosvg` (transparent background, 1024 px on the long side). Keep the original file too.
4. Save to `projects/<slug>/assets/logo.png` + `logo_source.json` (company, Wikidata ID, Commons file URL, licence/trademark note from the Commons page, download date).
5. If several matches exist (e.g. "Delta" airline vs faucet company), use the topic text to pick; if still unsure, send Jaqcus the top 3 options in Telegram with buttons.

## Step 2 — Approve in Telegram
After download, the bot sends the logo preview + source line with ✅ Use / ❌ Don't use. Thumbnails only include the logo after ✅ (stored in `logo_source.json` as `approved: true`).

## Step 3 — Thumbnail rules (keep)
- Logo **unaltered**: no recolour, no stretching, no cropping, no effects; keep its clear space.
- Placed on a small white rounded card, **max 18% of thumbnail width**, corner away from the text; Detective Buck always stays the biggest element.
- Never arrange it so it looks like the company made or sponsors the video (no "official" wording, no company colours taking over the whole thumbnail).
- Logos only in thumbnails and, optionally, a small "subject" tag in the case-file intro. Not watermarked across the video.

## Step 4 — Brief + tests
1. Update `PROJECT_BRIEF.md` (content/safety rules): "Company logos: downloaded automatically from Wikidata/Wikimedia Commons (official logo files) and approved by Jaqcus in Telegram; used unaltered, small and secondary, for identification only."
2. Tests (network calls mocked): Costco → Wikidata entity found → P154 file → PNG saved with transparent background; ambiguous name → asks; no P154 → asks for a file; thumbnail with approved logo passes the size/overlap checks.
3. Real run: `python -m btb logo costco-ep1 "Costco"`, then render thumbnails for `costco-ep1` with `use_logo: true` on one concept, save `handoff/review_frames/logo_thumbs.jpg`.
