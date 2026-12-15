"""Phase 01 tests: scene validation, timing, charts, dry-run, and tiny 3-scene render."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from btb import media
from btb import scenes as S
from btb import timing as TM
from btb.charts.draw import make_chart
from btb.render.pipeline import render_project


def _good_project_data() -> dict:
    return {
        "slug": "mini-test",
        "format": "long",
        "title": "Mini Test Video",
        "sections": [
            {"id": "s01", "name": "Hook", "script": "Hello world. This is a quick test."},
        ],
        "scenes": [
            {
                "id": "sc001",
                "section": "s01",
                "line": "Hello world.",
                "type": "title",
                "text": "Hello World",
                "subtitle": "Smoke test",
                "motion": "pop",
                "sfx": "whoosh",
            },
            {
                "id": "sc002",
                "section": "s01",
                "line": "Numbers go up fast.",
                "type": "bignumber",
                "number": {"value": 42, "unit": "%", "label": "Growth", "source": "Test"},
                "motion": "bounce",
                "sfx": "ding",
            },
            {
                "id": "sc003",
                "section": "s01",
                "line": "Compare two bars here.",
                "type": "chart",
                "chart": {
                    "kind": "bar",
                    "title": "Revenue",
                    "labels": ["2024", "2025"],
                    "values": [4.2, 5.9],
                    "unit": "$B",
                    "source": "Annual report",
                },
                "motion": "none",
                "sfx": "pop",
            },
        ],
    }


def test_validate_good_and_costco_pilot():
    assert S.validate(_good_project_data()) == []
    proj = S.load_project("costco-pilot")
    assert len(proj.scenes) >= 12
    used_types = {sc["type"] for sc in proj.scenes}
    assert used_types == S.SCENE_TYPES
    assert proj.missing_assets == []


def test_validate_broken_scene_lists():
    bad = _good_project_data()
    bad["scenes"][0]["type"] = "hologram"
    bad["scenes"][0]["motion"] = "backflip"
    bad["scenes"][0]["sfx"] = "explosion"
    bad["scenes"][0]["section"] = "s99"
    bad["scenes"][2]["chart"]["source"] = ""
    bad["scenes"][2]["chart"]["values"] = [1.0]
    errs = S.validate(bad)
    joined = "\n".join(errs)
    assert "type 'hologram' unknown" in joined
    assert "motion 'backflip' unknown" in joined
    assert "sfx 'explosion' unknown" in joined
    assert "section 's99' does not exist" in joined
    assert "source is required" in joined
    assert "differ in length" in joined


def test_missing_assets_do_not_fail(tmp_path: Path):
    data = _good_project_data()
    data["scenes"].append({
        "id": "sc004",
        "section": "s01",
        "line": "Missing background still renders.",
        "type": "image",
        "assets": {"background": "images/does_not_exist.png"},
        "motion": "kenburns_in",
        "sfx": "none",
    })
    pdir = tmp_path / "missing-test"
    pdir.mkdir()
    (pdir / "scenes.json").write_text(json.dumps(data), encoding="utf-8")
    proj = S.load_project("missing-test", root=tmp_path)
    assert len(proj.missing_assets) == 1
    assert "does_not_exist.png" in proj.missing_assets[0]
    p = S.write_missing(proj)
    assert p.exists()
    assert "does_not_exist.png" in p.read_text(encoding="utf-8")


def test_timing_estimate_and_real(tmp_path: Path):
    scenes = [
        {"id": "sc001", "line": "Hi."},  # < 1.5s -> clamped to 1.5s
        {"id": "sc002", "line": " ".join(["word"] * 15)},  # 15 words at 150 wpm = 6.0s
    ]
    t_est, src = TM.compute_timings(scenes)
    assert src == "estimate"
    assert t_est[0]["start"] == 0.0
    assert t_est[0]["end"] == pytest.approx(1.5, abs=0.01)
    assert t_est[1]["start"] == pytest.approx(1.5, abs=0.01)
    assert t_est[1]["end"] == pytest.approx(7.5, abs=0.01)

    tfile = tmp_path / "timings.json"
    TM.write_timings(tfile, [
        {"id": "sc001", "start": 0.0, "end": 2.4},
        {"id": "sc002", "start": 2.4, "end": 5.8},
    ])
    t_real, src2 = TM.compute_timings(scenes, tfile)
    assert src2 == "timings.json"
    assert t_real[0]["end"] == pytest.approx(2.4, abs=0.01)
    assert t_real[1]["end"] == pytest.approx(5.8, abs=0.01)


def test_all_chart_kinds_render():
    specs = [
        {"kind": "bar", "title": "Bar", "labels": ["A", "B"], "values": [1, 2], "unit": "$B", "source": "Test"},
        {"kind": "line", "title": "Line", "labels": ["A", "B", "C"], "values": [1, 3, 2], "unit": "%", "source": "Test"},
        {"kind": "counter", "title": "Count", "value": 99.5, "unit": "%", "label": "Score", "source": "Test"},
        {
            "kind": "bar_race",
            "title": "Race",
            "labels": ["X", "Y"],
            "frames": [{"label": "2024", "values": [10, 20]}, {"label": "2025", "values": [30, 15]}],
            "unit": "$B",
            "source": "Test",
        },
    ]
    for sp in specs:
        ch = make_chart(sp, 320, 180, 3.0)
        for t in (0.0, 1.5, 3.0):
            im = ch.frame(t)
            assert im.size == (320, 180)
            assert im.mode == "RGB"


def test_dry_run_writes_plan_only():
    plan = render_project("costco-pilot", preview=True, dry_run=True, quiet=True)
    assert plan["scene_count"] == 14
    assert plan["hook_seconds"] <= 8.0
    plan_file = Path("projects/costco-pilot/build/plan.json")
    assert plan_file.exists()


def test_tiny_three_scene_render(tmp_path: Path):
    data = _good_project_data()
    pdir = tmp_path / "mini-test"
    pdir.mkdir()
    (pdir / "scenes.json").write_text(json.dumps(data), encoding="utf-8")

    res = render_project(
        "mini-test",
        preview=True,
        dry_run=False,
        size=(320, 180),
        fps=10,
        root=tmp_path,
        quiet=True,
        use_tts=False,
    )
    out = Path(res["output"])
    assert out.exists() and out.stat().st_size > 5000
    info = media.video_info(out)
    assert info["width"] == 320 and info["height"] == 180
    assert info["vcodec"] == "h264"
    assert info["pix_fmt"] == "yuv420p"
    assert info["acodec"] == "aac"
    expected_dur = res["total_seconds"]
    assert abs(info["duration"] - expected_dur) <= 0.3
    assert media.black_segments(out) == []
