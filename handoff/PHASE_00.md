# PHASE 00 — Project setup

**Read `PROJECT_BRIEF.md` first.** Jaqcus gives you full permission to run every step yourself (installs, commands, scripts, git, creating the private GitHub repo) without stopping to ask. Fix anything else you find broken along the way, and list every change in plain words in your report.

## Goal
A clean, working Python project skeleton on Windows that every later phase builds on.

## Tasks
1. **Tools check**: confirm Python 3.11+ and git. Install ffmpeg if missing (`winget install Gyan.FFmpeg`), then make sure `ffmpeg -version` works in a fresh shell (fix PATH if needed).
2. **Venv**: create `.venv` in the project root. Always install with `.venv\Scripts\python -m pip install ...`.
3. **requirements.txt** (pin versions that install cleanly on Windows), at least:
   `moviepy`, `numpy`, `Pillow`, `matplotlib`, `pyyaml`, `python-dotenv`, `faster-whisper`, `rembg[cpu]` (or `rembg` + `onnxruntime`), `noisereduce`, `soundfile`, `pydub`, `pyloudnorm`, `google-genai`, `python-telegram-bot`, `pytest`, `rich`.
   Install them. If one fails on Windows, find a working alternative and note it.
4. **Folders**: create the layout from brief section 9 (with `.gitkeep` where empty).
5. **config/brand.yaml**: colours, fonts, resolutions, fps, caption styles, loudness target, from the brief.
6. **Fonts**: download Montserrat (ExtraBold + Bold) and Inter (Regular + SemiBold) TTFs from the google/fonts GitHub repo into `assets/fonts/`, keep their OFL licence files.
7. **SFX**: write `btb/audio/make_sfx.py` that synthesizes licence-free `whoosh.wav`, `pop.wav`, `ding.wav`, `cash.wav` with numpy into `assets/sfx/`. Run it.
8. **.env.example** with: `GEMINI_API_KEY=`, `GEMINI_TEXT_MODEL=`, `TELEGRAM_BOT_TOKEN=`, `ADMIN_CHAT_ID=`, `BACKUP_DIR=` (comments explain each). Create `.env` as a copy if it doesn't exist. `.gitignore` must cover `.env`, `.venv/`, `projects/*/build/`, `projects/*/out/`, large media, `__pycache__/`.
9. **CLI entry**: `btb/cli.py` runnable as `.venv\Scripts\python -m btb <command>` with stub commands `doctor`, `render`, `pilot` and a global `--dry-run` flag.
10. **`doctor` command**: checks Python, ffmpeg, fonts, SFX, brand.yaml, write access to projects/, and which .env keys are set (never prints secret values). Prints a clear pass/fail table.
11. **Tests**: `tests/test_setup.py` runs `doctor` in dry-run and asserts the folders, brand config, fonts and SFX exist.
12. **README.md**: short: what this is, how to install, how to run `doctor`.
13. **Git**: `git init` if needed, commit. Create a **private** GitHub repo `behind-the-billions` with `gh repo create behind-the-billions --private --source . --push`. If `gh` isn't logged in, commit locally and put it under "Needs Jaqcus".

## Gate (must pass before Phase 01)
- `python -m btb doctor` passes (keys may be "not set" — that's fine for now).
- `pytest` passes.
- Fix every error, then commit + push and write `handoff/REPORT_00.md` using the report format in the brief.
