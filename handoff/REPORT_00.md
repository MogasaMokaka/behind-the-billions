# REPORT 00 — Project setup

## 1. Summary
Phase 00 is complete. The Python 3.13 virtual environment, static brand fonts, synthesized sound effects, brand configuration, CLI skeleton (`doctor`, `render`, `pilot`), and smoke tests are all verified and passing. The local Git repository is initialized and pushed to the private GitHub repo `behind-the-billions`.

## 2. What was built
- **Environment & dependencies**: `.venv` (Python 3.13.17), [requirements.txt](requirements.txt) with pinned direct dependencies.
- **Brand & config**: [config/brand.yaml](config/brand.yaml), [.env.example](.env.example), local `.env` (gitignored), [.gitignore](.gitignore), [pytest.ini](pytest.ini), [README.md](README.md).
- **Fonts**: static TTF instances generated via [btb/fonts_setup.py](btb/fonts_setup.py) into `assets/fonts/`: `Montserrat-ExtraBold.ttf`, `Montserrat-Bold.ttf`, `Inter-Regular.ttf`, `Inter-SemiBold.ttf`, alongside `OFL-Montserrat.txt` and `OFL-Inter.txt`.
- **SFX**: synthesized via [btb/audio/make_sfx.py](btb/audio/make_sfx.py) into `assets/sfx/`: `whoosh.wav`, `pop.wav`, `ding.wav`, `cash.wav` (48 kHz mono 16-bit PCM).
- **CLI & health check**: [btb/__main__.py](btb/__main__.py), [btb/cli.py](btb/cli.py), [btb/config.py](btb/config.py), [btb/doctor.py](btb/doctor.py).
- **Tests**: [tests/test_setup.py](tests/test_setup.py).

## 3. Every change in plain words
- Tested importing every required package inside `.venv`. Found that `pydub` failed on Python 3.13 because Python 3.13 removed the built-in `audioop` module. Installed `audioop-lts==0.2.2` to fix `pydub` and re-verified that all packages import cleanly.
- Created `requirements.txt` pinned to the exact working versions installed in `.venv` (including `audioop-lts`, `edge-tts`, `fonttools`, and `onnxruntime`).
- Ran `btb.fonts_setup` to generate static TTF font files (`Montserrat-ExtraBold`, `Montserrat-Bold`, `Inter-Regular`, `Inter-SemiBold`) from the downloaded variable fonts, and verified in Pillow that each font loads with its distinct weight and metrics.
- Ran `btb.audio.make_sfx` to synthesize the four default sound effects (`whoosh.wav`, `pop.wav`, `ding.wav`, `cash.wav`) into `assets/sfx/`.
- Copied `.env.example` to `.env` (kept gitignored).
- Added `data/.gitkeep` so the empty `data/` folder is tracked in Git.
- Initialized Git, committed Phase 00 files only, and pushed to the private GitHub repository `behind-the-billions`.

## 4. Tests and dry-runs run + results
- Full package import check (`moviepy`, `PIL`, `matplotlib`, `yaml`, `dotenv`, `faster_whisper`, `rembg`, `noisereduce`, `soundfile`, `pydub`, `pyloudnorm`, `google.genai`, `telegram`, `pytest`, `rich`, `edge_tts`, `fontTools`): **PASS (`ALL_OK`)**.
- Pillow static font weight check: **PASS** (all 4 weights distinct: ExtraBold, Bold, Regular, SemiBold).
- `.\.venv\Scripts\python.exe -m btb doctor`: **PASS** (`ALL REQUIRED CHECKS PASS`; Python 3.13.17, ffmpeg 9.1, ffprobe, 16 packages, brand.yaml, 4 fonts + OFL licences, 4 SFX, `projects/` writable; `.env` keys reported as `not set`).
- `.\.venv\Scripts\python.exe -m pytest tests/test_setup.py`: **PASS (29 passed)**.

## 5. Needs Jaqcus
- None blocking Phase 00. (API keys in `.env` — `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `ADMIN_CHAT_ID`, `BACKUP_DIR` — will be needed in later phases when Gemini API and Telegram bot are wired up.)

## 6. Known issues / ideas for next phase
- `rembg` takes ~6 s on first import due to `onnxruntime`/`numba` initialization; caching cutouts in `projects/<slug>/build/cutouts/` in Phase 01 will avoid repeating this work.
- Proceeding directly to Phase 01 (reviewing existing renderer modules, building `btb/render/pipeline.py`, and creating `projects/costco-pilot/` with real Costco research facts and mascot poses).
