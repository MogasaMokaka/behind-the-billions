# Behind the Billions — video pipeline

Turns a topic into a finished 16:9 YouTube video (plus Shorts, captions, thumbnails, titles and
description) for the **Behind the Billions** channel. See `PROJECT_BRIEF.md` for the full spec.

## Install (Windows, PowerShell)

```powershell
cd "C:\Users\mokaka\behind-the billions"
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m btb.fonts_setup        # makes static font files from the downloaded variable fonts
.venv\Scripts\python -m btb.audio.make_sfx     # writes default sound effects to assets\sfx
copy .env.example .env                         # then fill in keys when needed
```

ffmpeg must be on PATH (`winget install Gyan.FFmpeg`).

## Check the setup

```powershell
.venv\Scripts\python -m btb doctor
```

Prints a pass/fail table (Python, ffmpeg, packages, fonts, SFX, brand config, folders, which
`.env` keys are set — values are never printed).

## Commands

| Command | What it does |
|---|---|
| `python -m btb doctor` | environment check |
| `python -m btb render <slug> [--preview] [--dry-run]` | render `projects/<slug>/scenes.json` |
| `python -m btb pilot <slug> [--dry-run]` | clean voice → align captions → final render |

`--dry-run` validates and plans only: it never renders, sends Telegram messages or calls paid APIs.

## Tests

```powershell
.venv\Scripts\python -m pytest
```
