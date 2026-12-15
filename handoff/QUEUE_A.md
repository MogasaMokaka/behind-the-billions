# QUEUE A — Phases 00 → 02 (setup, renderer, pilot)

You are building the Behind the Billions video pipeline in this folder.

1. Read `PROJECT_BRIEF.md` fully. It is the source of truth.
2. Run these phases **in order, without stopping between them**:
   - `handoff/PHASE_00.md`
   - `handoff/PHASE_01.md`
   - `handoff/PHASE_02.md`
3. After **each** phase: run that phase's tests and dry-runs, **find and fix every error before moving to the next phase**, then commit + push and write `handoff/REPORT_xx.md` (format in the brief).
4. Jaqcus gives you full permission to run every step yourself — installs, commands, scripts, git commit/push, creating the private GitHub repo — without stopping to ask.
5. Fix anything else you find broken along the way directly, and list every change in plain words in the reports.
6. If something needs Jaqcus (a login, a key, an asset), skip only that part, keep going, and list it under "Needs Jaqcus".
7. **Stop after Phase 02** is done and `handoff/REPORT_02.md` is written. Do not start Phase 03 — Jaqcus will watch the pilot first.
8. If you run out of quota/cooldown mid-phase, before stopping write `handoff/PROGRESS.md`: which phase, which task you were on, what is done, what is left, so the next run continues from there.
