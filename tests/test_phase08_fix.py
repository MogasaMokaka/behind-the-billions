"""Tests for PHASE_08_FIX — Claude push triggers, smarter cloud build (no scenes.json overwrite),
FACT_CHECK approvals, GEMINI_IMAGE_PACK generation, and Ready buffer counter."""
from __future__ import annotations

import json
from pathlib import Path

from btb.cloud.push_trigger import classify_changed_paths, should_skip_commit
from btb.cloud.runner import count_ready_buffer, prepare_build_project


def test_push_trigger_path_filters_and_skip_ci():
    assert should_skip_commit("chore(cloud): build ryanair-ep3 [skip ci]")
    assert should_skip_commit("auto update [CI SKIP]")
    assert not should_skip_commit("Case #003 Ryanair script + scenes")

    changed = [
        "research/ryanair/PROMPT_deep_research.md",
        "projects/ryanair-ep3/script_claude_v1.md",
        "projects/ryanair-ep3/FACT_CHECK.md",
        "projects/ryanair-ep3/scenes.json",
        "projects/duolingo-ep4/CASE.yaml",
        "README.md",
    ]
    res = classify_changed_paths(changed)
    assert res["research_prompts"] == ["research/ryanair/PROMPT_deep_research.md"]
    assert res["build_slugs"] == ["ryanair-ep3"]  # deduplicated
    assert res["newcase_slugs"] == ["duolingo-ep4"]

    wf = Path(".github/workflows/claude_push.yml").read_text(encoding="utf-8")
    assert "pull_request_target" not in wf
    assert "contents: read" in wf
    assert "[skip ci]" in wf
    assert "MogasaMokaka/behind-the-billions" in wf


def test_prepare_build_preserves_existing_scenes_and_applies_approvals(tmp_path: Path):
    pdir = tmp_path / "projects" / "demo-ep3"
    pdir.mkdir(parents=True)

    (pdir / "facts.json").write_text(json.dumps({
        "slug": "demo-ep3",
        "topic": "Demo Airline",
        "facts": [
            {"id": "F001", "claim": "200M passengers", "value": 200, "verified": False},
            {"id": "F002", "claim": "Unapproved claim", "value": 10, "verified": False},
        ],
    }), encoding="utf-8")

    (pdir / "FACT_CHECK.md").write_text(
        "# Fact check\nVerdict: APPROVED\n\nApproved: F001\n",
        encoding="utf-8",
    )

    (pdir / "script_claude_v1.md").write_text(
        "# Case #003 — How Demo Flies Cheap\n"
        "Shape: myth-bust · Hook style: contrast\n\n"
        "## s01 — Hook\n"
        "Demo sells tickets for twenty euros. Yet it earns two billion a year.\n\n"
        "## s02 — The trick\n"
        "Extras pay for the whole plane.\n",
        encoding="utf-8",
    )

    sentinel_scenes = {
        "slug": "demo-ep3",
        "title": "CLAUDE_CUSTOM_SCENES_KEEP_ME",
        "scenes": [{"id": "sc001", "section": "s01", "line": "Demo sells tickets.", "type": "title", "text": "Demo"}],
    }
    (pdir / "scenes.json").write_text(json.dumps(sentinel_scenes), encoding="utf-8")

    (pdir / "image_prompts.md").write_text(
        "# Image Prompts\n\n### IMG01\nA bright blue cartoon jet on a navy runway.\n",
        encoding="utf-8",
    )

    res = prepare_build_project("demo-ep3", root=tmp_path)
    assert res["imported_script"] is True
    assert res["kept_existing_scenes"] is True
    assert res["ran_chain"] is False
    assert "F001" in res["claude_verified_facts"]
    assert "F002" not in res["claude_verified_facts"]

    # Existing scenes.json must NOT be overwritten
    after_scenes = json.loads((pdir / "scenes.json").read_text(encoding="utf-8"))
    assert after_scenes["title"] == "CLAUDE_CUSTOM_SCENES_KEEP_ME"

    # Script artifacts & FACT_CHECK approval written
    assert (pdir / "script.json").is_file()
    assert (pdir / "RECORD_ME.md").is_file()
    facts_after = json.loads((pdir / "facts.json").read_text(encoding="utf-8"))["facts"]
    assert facts_after[0]["verified"] is True
    assert facts_after[1]["verified"] is False


def test_ready_buffer_counts_costco_and_spotify():
    # Uses the real repo release/schedule.yaml (costco-ep1 + spotify-ep2 both waiting_url)
    assert count_ready_buffer(drive=None, root=Path(".")) >= 2
