# Start here (for Jaqcus)

## Run Queue A (setup → renderer → pilot)
Open a terminal in this folder, start agy, and say:

> Read handoff/QUEUE_A.md and do it.

That's it. agy runs Phases 00–02, fixes errors after each phase, and stops after the pilot.
If agy hits a cooldown, it writes `handoff/PROGRESS.md`. Later just say: **"Continue handoff/QUEUE_A.md from handoff/PROGRESS.md."**

## Then tell Claude "check"
Claude reads the REPORT files here and the code, and tells you what's good or what to fix.

## Record your voice for the pilot (optional but best)
After Phase 02, open `projects/costco-pilot/RECORD_ME.md`, record each section on your phone (M4A), put the files in `projects/costco-pilot/audio/` as `s01.m4a`, `s02.m4a`…, then tell agy:

> Run python -m btb pilot costco-pilot

## After the pilot is approved
> Read handoff/QUEUE_B.md and do it.

Before Queue B, have these ready in `.env` (agy creates the file):
- `GEMINI_API_KEY` — from Google AI Studio (free)
- `TELEGRAM_BOT_TOKEN` + `ADMIN_CHAT_ID` — make a new bot with @BotFather
- `CHANNEL_ID` — only for Phase 07 (create the Telegram channel, add the bot as admin)
