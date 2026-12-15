# REPORT 02 — Voice audio, captions, and the 60-second pilot

## 1. Summary
Phase 02 (and Queue A) is complete. Voice cleanup (`btb/audio/clean.py`), `faster-whisper` word alignment with script-locked captions and mismatch reporting (`btb/captions/align.py`), long-video and Shorts caption renderers + `.srt` export (`btb/captions/render.py`, `btb/captions/srt.py`), the `pilot` CLI command (`btb/pilot.py`), and Jaqcus's recording guide (`projects/costco-pilot/RECORD_ME.md`) are all built, tested (44/44 passing), and verified on a full 1080p pilot render (`projects/costco-pilot/out/costco-pilot_PILOT_TTS.mp4`).

## 2. What was built
- **Voice cleanup**: [btb/audio/clean.py](btb/audio/clean.py) — 48 kHz mono conversion, 80 Hz 4th-order Butterworth high-pass, `noisereduce` stationary noise reduction, gentle vocal compression, start/end silence trimming, and ordered section joining into `build/voice.wav`.
- **Word timing & alignment**: [btb/captions/align.py](btb/captions/align.py) — `faster-whisper` (`small.en`, CPU, `int8`, `word_timestamps=True`), `difflib.SequenceMatcher` alignment of script tokens to heard words (including small number-word normalization), linear interpolation for unmatched words, `build/mismatch.json` for lines < 0.8 match ratio, and `build/timings.json` + `build/aligned_words.json`.
- **Captions & SRT**: [btb/captions/srt.py](btb/captions/srt.py) (balanced natural phrase chunking <= 42 chars, abbreviation-safe splitting, 2–4 word Shorts chunking, `.srt` export) and [btb/captions/render.py](btb/captions/render.py) (`LongCaptions` 1-line bottom overlay, `ShortsCaptions` 2–4 word mid-screen overlay with accent-gold active word highlight, and `render_shorts_caption_sample`).
- **Pilot pipeline**: [btb/pilot.py](btb/pilot.py) — `python -m btb pilot <slug> [--preview] [--force-tts] [--dry-run]`, automatically uses real section audio in `projects/<slug>/audio/` if present or falls back to TTS placeholder (`_TTS`), runs clean → align → captions → 1080p render, exports `<slug>.srt`, and writes `out/pilot_review.md`.
- **Recording guide**: [projects/costco-pilot/RECORD_ME.md](projects/costco-pilot/RECORD_ME.md) — exact script per section (`s01.m4a`–`s04.m4a`) and recording tips.
- **Tests**: [tests/test_phase02.py](tests/test_phase02.py) — exact/skipped/extra/mismatched alignment tests, SRT format & max-chars test, audio cleanup + -14 LUFS / < -1 dBTP mix check, 5-second vertical Shorts caption sample render test, and pilot dry-run test.

## 3. Every change in plain words
- Built `btb/audio/clean.py` to clean each recorded (or TTS) section with 80 Hz high-pass, noise reduction, gentle compression, and edge silence trimming, then join sections into `build/voice.wav`.
- Built `btb/captions/align.py` so `faster-whisper` only supplies timestamps while every displayed caption word comes strictly from the script; unmatched words are interpolated and lines under 0.8 match ratio are written to `build/mismatch.json` and printed clearly.
- Fixed a PyAV compatibility crash in `faster-whisper` (`av==19.1.0` removed the `metadata_errors` keyword argument in `av.open`) by decoding audio to 16 kHz mono float32 via `ffmpeg` (`btb.audio.io.load`) before passing the array directly to `WhisperModel.transcribe`.
- Built `btb/captions/srt.py` and `btb/captions/render.py` for 1-line long-video captions (Montserrat Bold, white with black outline, bottom-centred cleanly below chart source text) and 2–4 word mid-screen Shorts captions (Montserrat ExtraBold, active word highlighted in accent gold).
- During frame and `.srt` inspection of the first 1080p pilot render, spotted two caption-chunking issues (splitting on `"U.S."` and leaving 1-word orphan lines like `"Costco."` or `"fees."`). Improved `chunk_long_captions` to ignore abbreviations like `"U.S."` and balance two-line splits, then re-rendered the 1080p pilot.
- Implemented `btb/pilot.py` and wrote `projects/costco-pilot/RECORD_ME.md` so Jaqcus can record the 4 sections and re-run `python -m btb pilot costco-pilot` anytime.

## 4. Tests and dry-runs run + results
- `.\.venv\Scripts\python.exe -m pytest`: **PASS (44 passed in 10.95 s)** — all Phase 00, Phase 01, and Phase 02 tests (including 5-second vertical Shorts caption sample MP4 and -14 LUFS / < -1 dBTP audio mix check).
- `.\.venv\Scripts\python.exe -m btb pilot costco-pilot --dry-run`: **PASS** (14 scenes, plans `costco-pilot_PILOT_TTS.mp4`, `costco-pilot.srt`, `plan.json`).
- `.\.venv\Scripts\python.exe -m btb pilot costco-pilot`: **PASS** — produced:
  - `projects/costco-pilot/out/costco-pilot_PILOT_TTS.mp4` (1920x1080, 30 fps, H.264 `yuv420p`, AAC 179 kbps, 54.17 s, -14.13 LUFS, -1.3 dBTP, 0 black segments, 0 alignment mismatches, hook 4.76 s).
  - `projects/costco-pilot/out/costco-pilot.srt` (30 balanced 1-line captions, <= 42 chars each, 100% script text).
  - `projects/costco-pilot/out/pilot_review.md`.

## 5. Needs Jaqcus
- Watch `projects/costco-pilot/out/costco-pilot_PILOT_TTS.mp4` and review `projects/costco-pilot/out/pilot_review.md` with Claude before starting Phase 03.
- Optional (for real-voice pilot): record `s01.m4a`–`s04.m4a` following `projects/costco-pilot/RECORD_ME.md`, drop them in `projects/costco-pilot/audio/`, and run `.\.venv\Scripts\python.exe -m btb pilot costco-pilot` to generate `costco-pilot_PILOT.mp4` with your real voice.
- Optional: drop a royalty-free background music track into `assets/music/` to test automatic voice-ducked background music in the final mix.

## 6. Known issues / ideas for next phase
- Queue A stops here per `handoff/QUEUE_A.md` and `handoff/RESUME_A.md`. Phase 03 has not been started.
- In a later phase, adding a quick CLI flag to re-burn captions without re-running `faster-whisper` could speed up caption-tweaking iterations.
