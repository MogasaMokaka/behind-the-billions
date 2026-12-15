"""Word timing with faster-whisper + script-to-heard alignment + mismatch report.

Rule (PROJECT_BRIEF.md section 5):
- Caption text ALWAYS comes from the script, never from speech recognition.
- faster-whisper is used ONLY for word timestamps.
- Unmatched script words get interpolated timings between neighbours.
- Any line with match ratio < 0.8 is flagged in build/mismatch.json.
"""
from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from pathlib import Path

from .. import config as C

_NORM_RE = re.compile(r"[^a-z0-9]+")
_NUM_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14", "fifteen": "15",
    "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20",
}


def tokenize_script(text: str) -> list[str]:
    """Split script text into display tokens (keeping punctuation attached for captions)."""
    return [w for w in text.strip().split() if w]


def normalize_word(word: str) -> str:
    """Lowercase alphanumeric form used only for matching."""
    w = _NORM_RE.sub("", word.lower())
    return _NUM_WORDS.get(w, w)


@lru_cache(maxsize=2)
def _load_whisper(model_name: str):
    from faster_whisper import WhisperModel
    return WhisperModel(model_name, device="cpu", compute_type="int8")


def transcribe_words(audio_path: Path | str, model_name: str | None = None) -> list[dict]:
    """Run faster-whisper on an audio file and return [{word, start, end}, ...]."""
    from ..audio import io as AIO
    name = model_name or C.brand()["alignment"]["whisper_model"]
    model = _load_whisper(name)
    # Decode with ffmpeg to 16 kHz mono float32 (avoids PyAV version incompatibilities in faster-whisper)
    audio_16k = AIO.load(audio_path, sr=16000)
    segments, _ = model.transcribe(audio_16k, language="en", word_timestamps=True, vad_filter=True)
    words: list[dict] = []
    for seg in segments:
        for w in (seg.words or []):
            tok = (w.word or "").strip()
            if tok:
                words.append({"word": tok, "start": float(w.start), "end": float(w.end)})
    return words


def align_words(script_tokens: list[str], heard_words: list[dict],
                total_duration: float) -> list[dict]:
    """Align script display tokens to whisper heard_words using SequenceMatcher.

    Returns a list of dicts (same length as script_tokens):
    [{"word": script_tok, "start": float, "end": float, "matched": bool}, ...]
    """
    n = len(script_tokens)
    if n == 0:
        return []
    total_duration = max(total_duration, 0.1)
    s_norm = [normalize_word(w) for w in script_tokens]
    h_norm = [normalize_word(h["word"]) for h in heard_words]

    matched_times: list[tuple[float, float] | None] = [None] * n
    if heard_words:
        sm = difflib.SequenceMatcher(None, s_norm, h_norm, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    hw = heard_words[j1 + k]
                    st = max(0.0, float(hw["start"]))
                    en = max(st + 0.02, float(hw["end"]))
                    matched_times[i1 + k] = (st, en)

    # Interpolate any unmatched gaps linearly between nearest matched neighbours
    out: list[dict] = []
    idx = 0
    while idx < n:
        if matched_times[idx] is not None:
            st, en = matched_times[idx]  # type: ignore[misc]
            out.append({"word": script_tokens[idx], "start": round(st, 3), "end": round(en, 3), "matched": True})
            idx += 1
            continue
        # find contiguous unmatched run [idx, end_idx)
        end_idx = idx
        while end_idx < n and matched_times[end_idx] is None:
            end_idx += 1
        t_left = out[-1]["end"] if out else 0.0
        t_right = matched_times[end_idx][0] if end_idx < n else total_duration  # type: ignore[index]
        if t_right <= t_left:
            t_right = max(t_left + 0.05 * (end_idx - idx), min(total_duration, t_left + 0.2 * (end_idx - idx)))
        count = end_idx - idx
        step = (t_right - t_left) / count
        for k in range(count):
            st = t_left + k * step
            en = t_left + (k + 1) * step
            out.append({
                "word": script_tokens[idx + k],
                "start": round(st, 3),
                "end": round(max(en, st + 0.02), 3),
                "matched": False,
            })
        idx = end_idx

    # Ensure strictly monotonic non-overlapping times
    for i in range(1, len(out)):
        if out[i]["start"] < out[i - 1]["end"]:
            out[i]["start"] = out[i - 1]["end"]
        if out[i]["end"] <= out[i]["start"]:
            out[i]["end"] = round(out[i]["start"] + 0.02, 3)
    return out


def align_section_lines(section_id: str, lines: list[tuple[str, str]], heard_words: list[dict],
                        section_duration: float, offset_s: float = 0.0,
                        threshold: float | None = None,
                        line_start_index: int = 1) -> tuple[list[dict], list[dict], list[dict]]:
    """Align all scene lines belonging to one section against that section's whisper words.

    lines: [(scene_id, line_text), ...]
    Returns (global_words, scene_timings, mismatches).
    """
    thr = float(C.brand()["alignment"]["mismatch_threshold"] if threshold is None else threshold)
    all_tokens: list[str] = []
    spans: list[tuple[str, str, int, int]] = []
    for sc_id, text in lines:
        toks = tokenize_script(text)
        a = len(all_tokens)
        all_tokens.extend(toks)
        spans.append((sc_id, text, a, len(all_tokens)))

    aligned = align_words(all_tokens, heard_words, section_duration)

    global_words: list[dict] = []
    scene_timings: list[dict] = []
    mismatches: list[dict] = []

    for idx, (sc_id, text, a, b) in enumerate(spans):
        chunk = aligned[a:b]
        if chunk:
            st = chunk[0]["start"] + offset_s
            en = chunk[-1]["end"] + offset_s
            matched = sum(1 for w in chunk if w["matched"])
            ratio = matched / len(chunk)
        else:
            st = offset_s
            en = offset_s + 0.1
            ratio = 1.0

        for w in chunk:
            global_words.append({
                "word": w["word"],
                "start": round(w["start"] + offset_s, 3),
                "end": round(w["end"] + offset_s, 3),
                "matched": w["matched"],
                "scene_id": sc_id,
                "section_id": section_id,
            })

        scene_timings.append({
            "id": sc_id,
            "start": round(st, 3),
            "end": round(en, 3),
        })

        if ratio < thr:
            local_st = chunk[0]["start"] if chunk else 0.0
            local_en = chunk[-1]["end"] if chunk else section_duration
            heard_in_win = [
                h["word"] for h in heard_words
                if h["end"] >= local_st - 0.15 and h["start"] <= local_en + 0.15
            ]
            mismatches.append({
                "section_id": section_id,
                "scene_id": sc_id,
                "line_number": line_start_index + idx,
                "match_ratio": round(ratio, 3),
                "script": text,
                "heard": " ".join(heard_in_win),
            })

    return global_words, scene_timings, mismatches


def align_project(proj, section_metas: list[dict], model_name: str | None = None,
                  transcriber=None) -> dict:
    """Align every section of a project, write timings.json, aligned_words.json, mismatch.json."""
    transcribe_fn = transcriber or (lambda p: transcribe_words(p, model_name=model_name))
    all_words: list[dict] = []
    raw_timings: list[dict] = []
    all_mismatches: list[dict] = []
    line_num = 1

    for meta in section_metas:
        sid = meta["id"]
        sec_scenes = [(sc["id"], sc["line"]) for sc in proj.scenes if sc["section"] == sid]
        heard = transcribe_fn(Path(meta["wav"]))
        g_words, s_timings, mismatches = align_section_lines(
            sid,
            sec_scenes,
            heard,
            section_duration=float(meta["duration"]),
            offset_s=float(meta["start"]),
            line_start_index=line_num,
        )
        all_words.extend(g_words)
        raw_timings.extend(s_timings)
        all_mismatches.extend(mismatches)
        line_num += len(sec_scenes)

    # Make scene timings contiguous from 0.0 to total audio end
    total_end = float(section_metas[-1]["end"]) if section_metas else 0.0
    contiguous: list[dict] = []
    for i, tm in enumerate(raw_timings):
        st = 0.0 if i == 0 else contiguous[-1]["end"]
        if i + 1 < len(raw_timings):
            en = max(st + 0.2, float(raw_timings[i + 1]["start"]))
        else:
            en = max(st + 0.2, total_end, float(tm["end"]))
        contiguous.append({"id": tm["id"], "start": round(st, 3), "end": round(en, 3)})

    proj.build.mkdir(parents=True, exist_ok=True)
    timings_path = proj.build / "timings.json"
    timings_path.write_text(
        json.dumps({"scenes": contiguous, "total": contiguous[-1]["end"] if contiguous else 0.0}, indent=2),
        encoding="utf-8",
    )
    words_path = proj.build / "aligned_words.json"
    words_path.write_text(json.dumps(all_words, indent=2), encoding="utf-8")

    mismatch_path = proj.build / "mismatch.json"
    mismatch_path.write_text(json.dumps(all_mismatches, indent=2), encoding="utf-8")

    return {
        "words": all_words,
        "timings": contiguous,
        "mismatches": all_mismatches,
        "timings_path": str(timings_path),
        "words_path": str(words_path),
        "mismatch_path": str(mismatch_path),
    }
