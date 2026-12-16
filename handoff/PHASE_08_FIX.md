# PHASE_08_FIX — Finish the phone-only pipeline (missing pieces found by Claude)

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, installs, `wrangler` deploys, GitHub Actions workflows and secrets, Telegram bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Start with `git pull --rebase`: Claude pushed commit "Case #003 Ryanair…" (new files in `projects/ryanair-ep3/`, `research/ryanair/`, and euro support in `btb/captions/numbers.py` + a test).

Run the steps in order. After each step, check for errors and fix them before moving on.

## Step 1 — Read-only diagnosis first
Check and write in the report under "Diagnosis":
1. Is PHASE_08_CLOUD **Step 4d** implemented? Claude found **no workflow that runs on `push`**: the only triggers are `repository_dispatch` and `workflow_dispatch`, so pushes from Claude don't start anything.
2. Cloud `build` (`btb/cloud/runner.py`) only renders a preview. It never runs `script-import`, so a project with only `script_claude_v1.md` + `FACT_CHECK.md` would fail.
3. Cloud `research` saves `facts.json` in a different shape than `script_import` expects (check that both read `{"slug","topic","facts":[…]}`).
4. `/status` "Ready buffer" shows 1/3, but Costco and Spotify are both finished.
5. In the release pack and `/uploads`, check that Costco and Spotify are listed.

## Step 2 — Push triggers (Claude is the center)
Create `.github/workflows/claude_push.yml`, triggered on `push` to `main` with `paths`:
- `research/*/PROMPT_deep_research.md` → send that file to Jaqcus in Telegram as a document, with the caption "📚 New research prompt: paste into Gemini Deep Research, then Export to Docs".
- `projects/*/script_claude_v*.md`, `projects/*/FACT_CHECK.md`, `projects/*/scenes.json` → find the changed slug(s), then dispatch the cloud `build` for each one (same path as `/build`). Telegram: "✍️ Claude pushed Case #00N files → building preview".
- `projects/*/CASE.yaml` → `newcase` (create the Drive folders and project.json if missing).

Rules:
- Ignore commits whose message contains `[skip ci]` (the cloud's own commits).
- Never run on forks.
- Use minimal `permissions:`.

## Step 3 — Smarter cloud build
In `runner.py`, the `build` command must:
1. Run `script_import.import_claude_script(slug, run_chain=False)` if a `script_claude_v*.md` exists (this applies the `Approved:` line).
2. If `scenes.json` is missing, run the chain (scenes → imageprompts → package). **If `scenes.json` already exists (Claude wrote it), keep it as is.**
3. If `GEMINI_IMAGE_PACK.md` is missing, generate it.
4. Render the 720p preview (as now), plus a 30-frame contact sheet sent to Telegram.
5. Commit the generated small files back (`script.json`, `script.md`, `RECORD_ME.md`, `facts.json`, image prompts) with `[skip ci]`.
6. Then automatically start `autoimages` for the slug (the image sheet with ✅/🔁 comes to Telegram). Render still waits for Jaqcus's ✅.

## Step 4 — Counters
- Fix the Ready buffer so it counts every finished episode with a final video in Drive Review (Costco + Spotify → 2/3).
- Make sure `release/costco-ep1` and `release/spotify-ep2` exist, so `/uploads` lists both.

## Step 5 — Run Case #003 for real (cloud)
Dispatch the cloud `build` for `ryanair-ep3` (or let the new push trigger do it by touching `projects/ryanair-ep3/scenes.json` with a no-op commit). Check that Telegram gets:
1. the preview clip + contact sheet, then
2. the FLUX image sheet with buttons.

Stop there, because Jaqcus approves the images from his phone. Check the Ryanair logo approval flow works too (Wikidata → Commons, approve button).

## Step 6 — Tests, commit, report
- Tests: the push workflow path filters (unit-test the slug detection), build with existing scenes.json (no overwrite), import + approvals, and the buffer count.
- Run `pytest -q`, commit and push.
- Write `handoff/REPORT_08_FIX.md` with every change in plain words.
- Stop.
