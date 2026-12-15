# PHASE 04 — Telegram control bot

**Read `PROJECT_BRIEF.md` first.** Full permission to run every step yourself without asking, including sending, editing and deleting messages from Jaqcus's own bot. Fix anything else you find broken and list every change in plain words in your report.

## Goal
Jaqcus runs the whole weekly flow from Telegram on his phone.

## Rules
- python-telegram-bot (async). Token and `ADMIN_CHAT_ID` from `.env`. **Only** the admin chat may use it; everyone else is ignored silently.
- Telegram limits: bots can **download** files up to 20 MB and **upload** up to 50 MB. Tell Jaqcus if a file is too big; send previews compressed under 50 MB (720p or lower) and keep full-quality files on disk.
- State per project saved to `projects/<slug>/state.json` so the bot survives restarts and resumes where it stopped.

## Flow
1. `/new` → runs `topics`, shows 5 ideas as inline buttons (+ "more ideas"). Tap → slug created, `make` runs, progress messages.
2. **Script check**: sends the script section by section, plus the numbers list from `facts.json` with sources. Buttons per fact: ✅ verified / ✏️ needs fix. Button "Approve script" (or "Regenerate section").
3. **Images**: sends `image_prompts.md` as text chunks (numbered). Jaqcus generates them in the Gemini app and sends them back **as files** with names `IMG01.png`… (or in the caption). Bot saves them to `images/`, ticks off received ones, and lists what's still missing. `/skipimages` renders with placeholders for the missing ones.
4. **Voice**: sends each section's text with its file name (`s01.m4a`…). Jaqcus sends audio **as files** (not voice notes; if a voice note arrives, accept it but warn about quality). Bot saves to `audio/`.
5. **Mismatch loop**: after all sections arrive, run cleanup + alignment. For each flagged line: "Section s03, line 4 doesn't match. Script: … Heard: … — Re-record s03 / Accept". Re-recorded file replaces the old one and alignment re-runs.
6. **Render**: renders the final video. Sends a compressed preview, the `.srt`, title options and description. Full file path on disk is included in the message.
7. Commands: `/status`, `/projects`, `/resume <slug>`, `/cancel`, `/help`.
8. Long jobs run in a background worker so the bot stays responsive; errors are caught and sent to Jaqcus in plain words with the step that failed.

## Run
- `python -m btb bot` starts it. Add a `run_bot.ps1` that activates the venv and restarts the bot if it crashes.
- `--dry-run`: uses a fake Telegram layer + fake Gemini client and walks the whole flow with fixture files (no real messages).

## Tests
- Admin-only filter, file size guard, state save/resume, the image filename mapper, a full dry-run conversation.

## Gate
- `pytest` passes; the dry-run conversation completes.
- If `TELEGRAM_BOT_TOKEN` and `ADMIN_CHAT_ID` are set: start the bot, send Jaqcus one "Behind the Billions bot is online ✅" message, then stop it. If missing, list under "Needs Jaqcus".
- Fix all errors, commit + push, write `handoff/REPORT_04.md`, continue to Phase 05.
