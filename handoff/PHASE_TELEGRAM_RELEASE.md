# PHASE_TELEGRAM_RELEASE — Post each episode to the Telegram channel when it goes live on YouTube

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, scripts, installs, Telegram bot messages, GitHub Actions, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on.

## The plan
Jaqcus uploads and **schedules** videos himself in YouTube Studio (after 5+ are ready). When each one goes live, the Telegram channel automatically gets the **thumbnail + a teaser clip + the YouTube link**. The full video is never posted to the channel; views must go to YouTube. Posting must work even when the PC is off, so it runs on GitHub Actions (like the daily facts workflow).

## Step 1 — Release pack per episode
`btb release pack <slug>` creates `release/<slug>/`:
- `thumb.jpg`: the chosen thumbnail (default A; `--thumb B` to change), ≤ 1 MB.
- `teaser.mp4`: the first 60–75 s, cut at the end of a sentence, plus a 3 s end card ("Full case on YouTube 🔎" with Buck `pose_pointing`). 1280×720, H.264, AAC, `-movflags +faststart`, **≤ 20 MB**.
- `post.md`: caption ≤ 900 chars: case title, a 2-line hook from the script, 3 key figures (as figures, e.g. $1.50), "▶️ Watch the full case:" + `{youtube_url}`, and the hashtags #BehindTheBillions #CaseNNN.

Run it now for `costco-ep1` after its re-render finishes, and make it run automatically at the end of every final render from now on.

## Step 2 — Release schedule
Create `release/schedule.yaml` (committed to git). One entry per episode: `slug`, `case`, `title`, `youtube_url`, `publish_at` (stored in UTC, entered in Africa/Dar_es_Salaam time), `status` (`waiting_url | scheduled | posted`).

New Telegram bot commands (Jaqcus only):
- `/release <slug> <youtube_url> <YYYY-MM-DD> <HH:MM>`: time is Dar es Salaam time, the same time he set in YouTube Studio. It saves the entry, commits `release/<slug>/` and `schedule.yaml`, pushes, and replies with a preview of the exact channel post.
- `/releases`: lists all entries with status and post time.
- `/unrelease <slug>`: cancels.

Rules:
- Never post without a `youtube_url`.
- Never post before `publish_at`.
- Never post the same slug twice.

## Step 3 — GitHub Actions poster
`.github/workflows/release_poster.yml` runs every 30 minutes (and on manual dispatch). It reads `schedule.yaml`, and for each entry that is due and not posted, it posts to the channel (`TELEGRAM_CHANNEL_ID`, already in repo secrets for the daily facts; add it if missing):
1. `sendPhoto`: `thumb.jpg` with the caption from `post.md`.
2. `sendVideo`: `teaser.mp4` (supports_streaming).
3. Mark it `posted` with the time, commit and push (`[skip ci]`).

If a post fails, retry on the next run, and DM Jaqcus the error after 3 failures. Keep it small: only `release/` and `schedule.yaml` are needed in CI.

## Step 4 — Dry run first, then live
1. Add `RELEASE_DRY_RUN=true`: posts go to Jaqcus's private chat instead of the channel. Run the workflow once by hand with a fake `costco-ep1` entry due now, and check that the photo, caption, teaser and link all arrive.
2. Then set dry-run off, delete the fake entry, and leave `costco-ep1` as `waiting_url` (no YouTube link yet).

## Step 5 — Tests, commit, report, STOP
- Tests: schedule parsing (Dar es Salaam → UTC), never-before-time, never-without-URL, never-twice, teaser ≤ 20 MB, caption ≤ 900 chars.
- Run `pytest -q`, commit, and push (`git pull --rebase` first).
- Write `handoff/REPORT_TELEGRAM_RELEASE.md` with every change in plain words, plus a 5-line "How Jaqcus uses it" guide.
- Stop.
