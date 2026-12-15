"""Phase 02 tests: alignment, mismatch report, SRT format, audio cleanup + LUFS, Shorts captions, pilot dry-run."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest

from btb import media
from btb.audio import clean as CLEAN
from btb.audio import io as AIO
from btb.audio import mix as MIX
from btb.captions import align as ALIGN
from btb.captions import render as CAP_RENDER
from btb.captions import srt as SRT
from btb.pilot import run_pilot


def _heard(words: list[str], step: float = 0.4, start: float = 0.2) -> list[dict]:
    return [
        {"word": w, "start": round(start + i * step, 3), "end": round(start + (i + 1) * step - 0.05, 3)}
        for i, w in enumerate(words)
    ]


def test_align_exact_match():
    script = ["Costco", "makes", "billions", "every", "year."]
    heard = _heard(["Costco", "makes", "billions", "every", "year"])
    aligned = ALIGN.align_words(script, heard, total_duration=3.0)
    assert len(aligned) == len(script)
    assert [w["word"] for w in aligned] == script
    assert all(w["matched"] for w in aligned)
    assert aligned[0]["start"] == pytest.approx(0.2, abs=0.01)
    assert aligned[-1]["end"] == pytest.approx(2.15, abs=0.01)


def test_align_skipped_word_interpolated():
    script = ["Costco", "really", "makes", "billions."]
    heard = [
        {"word": "Costco", "start": 0.0, "end": 0.5},
        {"word": "makes", "start": 1.1, "end": 1.5},
        {"word": "billions", "start": 1.6, "end": 2.0},
    ]
    aligned = ALIGN.align_words(script, heard, total_duration=2.2)
    assert [w["word"] for w in aligned] == script
    assert aligned[1]["matched"] is False
    assert aligned[1]["start"] == pytest.approx(0.5, abs=0.02)
    assert aligned[1]["end"] == pytest.approx(1.1, abs=0.02)


def test_align_extra_spoken_word_keeps_script_text():
    script = ["Costco", "makes", "billions."]
    heard = _heard(["um", "Costco", "basically", "makes", "billions"])
    aligned = ALIGN.align_words(script, heard, total_duration=2.5)
    assert [w["word"] for w in aligned] == script
    assert all(w["matched"] for w in aligned)


def test_align_different_wording_flagged_as_mismatch():
    lines = [
        ("sc001", "Costco makes billions from fees."),
        ("sc002", "The stores earn almost five billion dollars."),
    ]
    heard = _heard(["Costco", "makes", "billions", "from", "fees", "something", "completely", "unrelated", "here"])
    words, timings, mismatches = ALIGN.align_section_lines(
        "s01", lines, heard, section_duration=4.5, offset_s=0.0, threshold=0.8, line_start_index=1
    )
    assert len(timings) == 2
    assert len(mismatches) == 1
    assert mismatches[0]["scene_id"] == "sc002"
    assert mismatches[0]["line_number"] == 2
    assert mismatches[0]["match_ratio"] < 0.8
    # Displayed words still come strictly from the script
    assert "completely" not in [w["word"] for w in words]


def test_srt_format_and_max_chars(tmp_path: Path):
    words = [
        {"word": "Costco", "start": 0.1, "end": 0.5, "scene_id": "sc001"},
        {"word": "keeps", "start": 0.5, "end": 0.8, "scene_id": "sc001"},
        {"word": "just", "start": 0.8, "end": 1.1, "scene_id": "sc001"},
        {"word": "11", "start": 1.1, "end": 1.4, "scene_id": "sc001"},
        {"word": "cents", "start": 1.4, "end": 1.8, "scene_id": "sc001"},
        {"word": "per", "start": 1.8, "end": 2.0, "scene_id": "sc001"},
        {"word": "dollar.", "start": 2.0, "end": 2.4, "scene_id": "sc001"},
    ]
    srt_file = SRT.write_srt(words, tmp_path / "test.srt", max_chars=42)
    text = srt_file.read_text(encoding="utf-8")
    assert text.startswith("1\n")
    assert re.search(r"\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}", text)
    assert "Costco keeps just 11 cents per dollar." in text
    for block in text.strip().split("\n\n"):
        lines = block.splitlines()
        assert len(lines) == 3
        assert len(lines[2]) <= 42


def test_audio_clean_and_mix_lufs(tmp_path: Path):
    sr = AIO.SR
    dur = 3.0
    t = np.arange(int(sr * dur)) / sr
    # Speech-like modulated tone + 40 Hz rumble + tiny noise
    rng = np.random.default_rng(42)
    env = 0.5 + 0.5 * np.sin(2 * np.pi * 2.5 * t)
    voice_raw = (0.15 * np.sin(2 * np.pi * 220 * t) * env + 0.08 * np.sin(2 * np.pi * 40 * t)
                 + 0.005 * rng.standard_normal(len(t))).astype(np.float32)
    raw_wav = tmp_path / "s01.wav"
    AIO.save(raw_wav, voice_raw, sr)

    voice_wav, metas = CLEAN.clean_and_join_sections([("s01", raw_wav)], tmp_path / "build", sr=sr)
    assert voice_wav.exists()
    assert len(metas) == 1 and metas[0]["duration"] > 1.0

    cleaned = AIO.load(voice_wav, sr)
    mix, info = MIX.build_mix(len(cleaned) / sr, cleaned, [(0.0, "whoosh"), (1.5, "pop")], sr=sr)
    assert info["lufs"] is not None
    assert -15.5 <= info["lufs"] <= -12.5
    assert info["true_peak_db"] < -1.0


def test_shorts_caption_vertical_sample(tmp_path: Path):
    out = tmp_path / "shorts_caps.mp4"
    # Render 5-second vertical 9:16 sample (360x640 @ 15 fps for fast test execution)
    CAP_RENDER.render_shorts_caption_sample(out, W=360, H=640, fps=15, duration=5.0)
    assert out.exists() and out.stat().st_size > 5000
    info = media.video_info(out)
    assert info["width"] == 360 and info["height"] == 640
    assert abs(info["duration"] - 5.0) <= 0.3


def test_pilot_dry_run():
    plan = run_pilot("costco-pilot", dry_run=True, quiet=True)
    assert plan["pilot"] is True
    assert plan["scene_count"] == 14
    assert plan["srt"].endswith("costco-pilot.srt")
