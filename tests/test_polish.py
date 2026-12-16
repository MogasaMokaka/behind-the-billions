"""Phase Polish tests — Steps 1 through 8."""
from __future__ import annotations

import json
import re
from pathlib import Path

from btb.gemini import prompts as PR
from btb.gemini import steps as GSTEPS


def test_step1_all_final_prompts_render_with_zero_leftover_placeholders():
    sample_values = {
        "count": 5,
        "existing_facts": "- Costco: $5.91B fees",
        "existing_topics": "- costco-pilot",
        "recent_hook_styles": "- costco-pilot: hook_style=paradox, structure=mystery-reveal",
        "topic": "How Costco makes money",
        "research_summary": "Costco earns half its profit from membership fees.",
        "research_notes": "# Research\nDetailed SEC 10-K notes.",
        "facts_json": '[{"id": "F01", "claim": "Fees", "value": 5.91, "unit": "$B"}]',
        "slug": "costco-ep1",
        "title": "How Costco Makes Money",
        "sections_json": '[{"id": "s01", "name": "Hook", "script": "Short hook."}]',
        "mascot_poses": "mascot/pose_smug.png, mascot/pose_shocked.png",
        "style_suffix": "flat 2D cartoon, not photorealistic",
        "cutout_suffix": "flat 2D cartoon cutout on white, not photorealistic",
        "needed_images_json": '[{"filename": "IMG01.png", "scene_ids": ["sc001"]}]',
        "script_summary": "A clear educational breakdown of Costco.",
        "scenes_with_timings_json": '[{"id": "sc001", "start": 0.0, "end": 4.0, "line": "Hi"}]',
        "section_id": "s01",
        "section_name": "Hook",
        "original_script": "Long complex sentence.",
        "problems": "- Too long",
    }
    templates = PR.list_templates()
    assert len(templates) >= 9
    for name in templates:
        rendered = PR.render_template(name, sample_values)
        leftover = re.findall(r"\{[a-z_]+\}", rendered)
        assert not leftover, f"Template {name}.md has unresolved placeholders: {leftover}"


def test_step1_dry_run_make_preserves_new_fields_and_recent_styles(tmp_path: Path):
    GSTEPS.run_make("demo-p1", "How Spotify makes money", dry_run=True, root=tmp_path)
    pdir = tmp_path / "demo-p1"
    script_doc = json.loads((pdir / "script.json").read_text(encoding="utf-8"))
    assert script_doc.get("structure") == "mystery-reveal"
    assert script_doc.get("hook_style") == "cost-breakdown"

    scenes_doc = json.loads((pdir / "scenes.json").read_text(encoding="utf-8"))
    fact_scenes = [sc for sc in scenes_doc["scenes"] if sc.get("fact_ids")]
    assert len(fact_scenes) >= 4

    pkg_doc = json.loads((pdir / "packaging.json").read_text(encoding="utf-8"))
    assert any(th.get("use_logo") is True for th in pkg_doc["thumbnails"])
    assert isinstance(pkg_doc.get("chapters"), list) and len(pkg_doc["chapters"]) >= 3

    recent = GSTEPS._recent_hook_styles(root=tmp_path)
    assert "demo-p1" in recent
    assert "mystery-reveal" in recent

    cleaned = GSTEPS._clean_research_notes("Hello [span_1](start_span)world[span_1](end_span)!")
    assert "[span_" not in cleaned
    assert "Hello world!" == cleaned
