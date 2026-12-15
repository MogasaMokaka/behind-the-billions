# PHASE 07 — Behind the Billions Telegram channel (daily facts)

**Read `PROJECT_BRIEF.md` first.** Full permission to run every step yourself without asking, including posting, editing and deleting messages in Jaqcus's channel. Fix anything else you find broken and list every change in plain words in your report.

## Goal
A public Telegram channel that posts one "company money fact" per day plus every new video, fully automated.

## Tasks
1. `.env`: add `CHANNEL_ID=` (Jaqcus creates the channel and adds the bot as admin).
2. **Fact bank**: build `data/facts_bank.json` from all projects' **verified** facts (`facts.json` where `verified: true`). Each post: one surprising fact, one-line explanation, source link, and a small branded card image (1080x1080, Pillow, brand colours, mascot corner badge).
3. **Generator**: when the bank runs low (< 14 unposted), use Gemini to draft new facts from research on upcoming topics, **marked unverified**, and send them to Jaqcus in the control bot for ✅ approval before they can be posted. Never post unverified facts.
4. **Scheduler**: posts once a day at a configurable time (default 18:00 Africa/Dar_es_Salaam). Use Windows Task Scheduler (create the task via PowerShell) or a GitHub Actions workflow if the bank lives in the repo — pick the more reliable option for a PC that isn't always on, explain the choice in the report.
5. **New video posts**: `/published` (Phase 06) also posts the video link + thumbnail + 1-line hook to the channel.
6. **Dry-run**: prints the posts and saves the card images without sending.

## Tests
- Never posts unverified facts, no duplicate posts, card image size, scheduler config.

## Gate — END OF QUEUE B
- `pytest` passes; dry-run produces 3 sample posts.
- If `CHANNEL_ID` is set: post one test message, then delete it. Otherwise list under "Needs Jaqcus".
- Fix all errors, commit + push, write `handoff/REPORT_07.md`.
- Finally write `handoff/REPORT_FINAL.md`: what works end to end, how Jaqcus runs a week, and every open issue.
