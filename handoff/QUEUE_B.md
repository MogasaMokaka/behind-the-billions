# QUEUE B — Phases 03 → 07 (Gemini, Telegram bot, Shorts/thumbnails, full pipeline, channel)

**Only run this after Jaqcus has approved the pilot.** Read any `handoff/PILOT_FIXES.md` first if it exists and apply it before Phase 03.

1. Read `PROJECT_BRIEF.md` fully (it may have been updated since Queue A).
2. Run these phases **in order, without stopping between them**:
   - `handoff/PHASE_03.md`
   - `handoff/PHASE_04.md`
   - `handoff/PHASE_05.md`
   - `handoff/PHASE_06.md`
   - `handoff/PHASE_07.md`
3. After **each** phase: run that phase's tests and dry-runs, **find and fix every error before moving to the next phase**, then commit + push and write `handoff/REPORT_xx.md`.
4. Jaqcus gives you full permission to run every step yourself — installs, commands, scripts, git, sending/editing/deleting messages from his own bot and channel — without stopping to ask.
5. Fix anything else you find broken along the way directly, and list every change in plain words in the reports.
6. Missing keys or accounts: skip only that part, keep going, list it under "Needs Jaqcus".
7. If you run out of quota/cooldown mid-phase, write `handoff/PROGRESS.md` (phase, task, done, left) before stopping, and continue from it next run.
8. At the end write `handoff/REPORT_FINAL.md`.
