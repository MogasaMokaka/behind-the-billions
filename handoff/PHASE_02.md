# PHASE 02 — Voice audio, captions, and the 60-second pilot

**Read `PROJECT_BRIEF.md` first.** Full permission to run every step yourself without asking. Fix anything else you find broken and list every change in plain words in your report.

## Goal
Real voice in, clean audio, perfectly timed captions whose text comes from the script, and a finished pilot for Jaqcus to watch.

## Tasks
1. **Audio cleanup** (`btb/audio/clean.py`): per section file (M4A/MP3/WAV): convert to 48 kHz mono WAV, high-pass ~80 Hz, noise reduction (noisereduce), gentle compression, trim long silences at start/end (keep natural pauses inside). Join sections in order into `build/voice.wav`.
2. **Final mix**: voice + SFX + optional music from `assets/music/` with sidechain ducking (ffmpeg `sidechaincompress` or equivalent), normalised to about -14 LUFS integrated, true peak below -1 dBTP.
3. **Word timing** (`btb/captions/align.py`): faster-whisper (`small.en`, CPU, int8, `word_timestamps=True`) on each section.
4. **Script alignment**: tokenise the **script** text; align script words to whisper words (difflib SequenceMatcher on normalised lowercase words, punctuation stripped). Matched script words take whisper timings; unmatched script words get interpolated timings between neighbours. **Displayed text is always the script.**
5. **Mismatch report**: per script line, match ratio; lines under 0.8 go into `build/mismatch.json` with section id, line number, script text and what was heard. Print them clearly.
6. **Scene timings**: write `build/timings.json` (start/end per scene from its aligned line) so the renderer uses real voice timing.
7. **Long-video captions**: 1 line, bottom centred, max ~42 chars per caption, split at natural phrase breaks, Montserrat Bold, white with black outline, never overlapping chart source text. Also export `out/<slug>.srt` from script text with aligned times.
8. **Shorts caption style** (built now, used in Phase 05): 2–4 words per caption, current word highlighted accent gold, big, positioned around 55–60% screen height. Add a function plus a test that renders a 5-second vertical sample.
9. **Pilot command**: `python -m btb pilot costco-pilot`:
   - uses real section audio from `projects/costco-pilot/audio/` if present (s01..sNN), otherwise falls back to TTS and names the output `_TTS`
   - runs clean → align → timings → render final 1080p with captions
   - outputs `out/costco-pilot_PILOT.mp4` and `out/costco-pilot.srt`
   - also writes `out/pilot_review.md`: a checklist (hook in 8 s? motion every 3–5 s? captions readable? audio clean? mascot looks right?) for Jaqcus and Claude.
10. **Recording guide for Jaqcus**: write `projects/costco-pilot/RECORD_ME.md` listing each section's exact script text, file name to save as (`s01.m4a`...), and tips (quiet room, phone 15–20 cm away, read once before recording, speak slightly slower).
11. **Tests**: alignment tests (exact match, skipped word, extra word, different wording → flagged), SRT format test, LUFS check on a mixed sample.

## Gate — END OF QUEUE A (stop here)
- `pytest` passes; `python -m btb pilot costco-pilot --dry-run` and a real run both succeed.
- Watch-check your own output for sync and caption errors; fix them.
- Commit + push, write `handoff/REPORT_02.md`.
- **Then STOP.** Do not start Phase 03. Jaqcus and Claude review the pilot first.
