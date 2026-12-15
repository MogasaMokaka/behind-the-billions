# PROGRESS — written by Claude after agy hit its quota (Mon 14 Dec 2026)

agy stopped mid-way through Queue A (third-party model quota reached). It did not write a report.
State found in the folder:

## Phase 00 — mostly built, NOT finished
Done:
- `.venv` created (install status unknown — verify every package in requirements imports)
- folders, `config/brand.yaml`, `.env.example`, `.gitignore`, `pytest.ini`, `README.md`
- fonts downloaded: `assets/fonts/Inter-VF.ttf`, `Montserrat-VF.ttf` (+ OFL files) — these are VARIABLE fonts; make sure ExtraBold/Bold weights actually render (Pillow needs `font.set_variation_by_name(...)` or use static TTFs)
- `btb/cli.py`, `btb/__main__.py`, `btb/config.py`, `btb/doctor.py`, `btb/fonts_setup.py`, `tests/test_setup.py`
- `btb/audio/make_sfx.py` written

Missing:
- **no `requirements.txt`** in the project root (check; create it with pinned working versions)
- **SFX not generated**: `assets/sfx/` is empty → run make_sfx
- **no `.env`** (copy from `.env.example`)
- **no git repo** (`.git` missing) → nothing committed, no GitHub repo
- `doctor` + `pytest` gate not confirmed
- no `handoff/REPORT_00.md`

## Phase 01 — partly written, untested
Exists: `btb/scenes.py`, `btb/timing.py`, `btb/media.py`, `btb/pilot.py` (stub),
`btb/charts/draw.py`, `btb/render/{compose,easing,engine,layers,motion,placeholder_mascot,scenes_draw,text,transitions}.py`,
`btb/audio/{io,mix,tts}.py`.
- `btb/render/pipeline.py` is still the 227-byte STUB — agy was about to write the real pipeline (prepare step, TTS timeline, renderer, ffprobe duration helper, plan.json, output naming, mid-scene punch-in zoom for scenes > 5.5 s, hook ≤ 8 s warning).
- No sample project yet (`projects/costco-pilot/` missing).
- No Phase 01 tests yet.

## Phase 02 — not started
