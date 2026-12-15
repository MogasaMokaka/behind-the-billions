# RESUME QUEUE A — continue from where the last run stopped

You are continuing the Behind the Billions build. The last run stopped mid-way (quota). Read in this order:
1. `PROJECT_BRIEF.md`
2. `handoff/PROGRESS.md` (what exists and what is missing)
3. `handoff/QUEUE_A.md` and the phase files it lists

Jaqcus gives you full permission to run every step yourself (installs, commands, scripts, git commit/push, creating the private GitHub repo) without stopping to ask. Fix anything else you find broken and list every change in plain words in the reports.

## Do this, in order, without stopping between steps

### Step 1 — Finish Phase 00 properly
- Verify every package imports inside `.venv` (`.venv\Scripts\python -c "import moviepy, PIL, matplotlib, yaml, dotenv, faster_whisper, rembg, noisereduce, soundfile, pydub, pyloudnorm, google.genai, telegram, pytest, rich"`). Install anything missing with `.venv\Scripts\python -m pip install ...`.
- Create/refresh `requirements.txt` with the exact working versions (`pip freeze` filtered to direct dependencies).
- Run `make_sfx` so `assets/sfx/` has whoosh/pop/ding/cash.
- Make sure the variable fonts render the right weights (ExtraBold/Bold/Regular); if not, download the static TTFs.
- Copy `.env.example` → `.env` if missing.
- `git init`, commit Phase 00 files only, `gh repo create behind-the-billions --private --source . --push` (if gh not logged in → local commit + "Needs Jaqcus").
- Run the Phase 00 gate (`python -m btb doctor`, `pytest`), fix every error, write `handoff/REPORT_00.md`.

### Step 2 — Finish Phase 01
- Review every Phase 01 file that already exists (listed in PROGRESS.md) before writing new code; fix bugs you find instead of rewriting from scratch.
- For the `costco-pilot` sample project, use REAL numbers from `research/costco/facts.json` (read `research/costco/REVIEW_by_Claude.md` first: use only facts it doesn't flag; build the pilot around the "fees used to be ~70% of operating income, now ~50%" story and the 10-year membership-fee chart). Copy the facts you use into `projects/costco-pilot/facts.json`. Use the REAL mascot poses in `assets/mascot/` (pose_*.png, white backgrounds → cut out with rembg) instead of placeholder_mascot, and `assets/mascot/style_test_warehouse.png` as a background. The pilot script must follow the language rules in brief section 7b (simple words, short sentences, rounded numbers, no unexplained jargon).
- Write the real `btb/render/pipeline.py` (replace the stub) and everything else still missing from `handoff/PHASE_01.md` (sample `projects/costco-pilot/`, tests, CLI wiring).
- Run the Phase 01 gate, fix every error, commit + push, write `handoff/REPORT_01.md`.

### Step 3 — Phase 02
- Do `handoff/PHASE_02.md` in full, run its gate, fix every error, commit + push, write `handoff/REPORT_02.md`.
- **Stop after Phase 02.** Do not start Phase 03.

## If you run out of quota again
Before stopping, overwrite `handoff/PROGRESS.md` with: current step, what is done, what is left, any half-written files. Commit what works first.
