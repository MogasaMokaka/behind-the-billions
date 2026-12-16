"""Phase 03 tests — Gemini text layer, prompt templates, plain-language checker, dry-run make."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from btb import scenes as S
from btb.gemini import client as GC
from btb.gemini import plain as PL
from btb.gemini import prompts as PR
from btb.gemini import steps as ST


def test_all_prompt_templates_exist_and_render():
    required = ["topics", "research", "script", "scenes", "image_prompts", "packaging", "shorts_pick", "rewrite_plain"]
    found = set(PR.list_templates())
    for name in required:
        assert name in found, f"Missing prompt template: {name}.md"
        raw = PR.load_template(name)
        assert len(raw) > 100
        rendered = PR.render_template(name, {"topic": "How LEGO makes money", "slug": "lego-test"})
        assert isinstance(rendered, str) and len(rendered) > 50


def test_prompts_include_section5_youtube_guardrails():
    guardrail_phrases = ("investment advice", "investing advice", "financial advice", "finance advice", "stock picks", "price target", "business education only")
    for name in ("topics", "research", "script", "packaging"):
        txt = PR.load_template(name).lower()
        assert any(p in txt for p in guardrail_phrases), f"{name}.md missing no-investment-advice guardrail"
    scenes_txt = PR.load_template("scenes").lower()
    assert "slideshow" in scenes_txt
    assert "not photorealistic" in PR.load_template("image_prompts").lower() or "photorealistic" in PR.load_template("image_prompts").lower()


def test_parse_json_response_handles_fences_and_errors():
    assert GC.parse_json_response('```json\n{"a": 1}\n```') == {"a": 1}
    assert GC.parse_json_response('Here you go:\n{"b": "ok"}\nThanks!') == {"b": "ok"}
    with pytest.raises(ValueError):
        GC.parse_json_response("not json at all")
    with pytest.raises(ValueError):
        GC.parse_json_response("[1, 2, 3]")


def test_model_picker_avoids_blocked_2_5_flash():
    assert GC._pick_model_from_list(["models/gemini-2.5-flash", "models/gemini-3.5-flash-lite"]) == "gemini-3.5-flash-lite"
    assert GC._pick_model_from_list(["models/gemini-2.5-flash"]) == GC.DEFAULT_TEXT_MODEL
    assert GC.DEFAULT_TEXT_MODEL == "gemini-3.5-flash-lite"


def test_plain_language_checker_flags_long_sentences_and_jargon():
    bad = (
        "This company achieves extraordinary operating income and high gross margin while improving EBITDA "
        "across every single international market where customers buy lots of SKUs every week without ever stopping."
    )
    res = PL.check_text(bad)
    assert not res["ok"]
    assert len(res["long_sentences"]) >= 1
    jargon_terms = {j["term"] for j in res["jargon"]}
    assert "operating income" in jargon_terms
    assert "gross margin" in jargon_terms

    good = "Costco sells food for almost no profit. Most of its profit comes from yearly member cards. You pay to walk in the door."
    res_good = PL.check_text(good)
    assert res_good["ok"], f"Expected plain text to pass, got: {res_good['problems']}"
    assert res_good["flesch"] >= 60.0


def test_dry_run_make_end_to_end_and_scene_validation(tmp_path: Path):
    res = ST.run_make("demo-topic", "How Spotify makes money", dry_run=True, root=tmp_path)
    pdir = tmp_path / "demo-topic"

    assert res["facts_count"] >= 5
    assert res["scenes_count"] >= 5
    assert (pdir / "research.md").is_file()
    assert (pdir / "facts.json").is_file()
    assert (pdir / "script.json").is_file()
    assert (pdir / "script.md").is_file()
    assert (pdir / "scenes.json").is_file()
    assert (pdir / "image_prompts.md").is_file()
    assert (pdir / "packaging.json").is_file()

    # Validate scenes.json with Phase 01 validator
    proj = S.load_project("demo-topic", root=tmp_path)
    assert len(proj.scenes) == res["scenes_count"]
    assert any(sc.get("short_candidate") for sc in proj.scenes)

    # Check script.md readability summary
    script_md = (pdir / "script.md").read_text(encoding="utf-8")
    assert "Readability Summary" in script_md

    # Check image prompts include style suffix
    img_md = (pdir / "image_prompts.md").read_text(encoding="utf-8")
    assert "IMG01.png" in img_md
    assert "not photorealistic" in img_md.lower()

    # Check packaging includes Sources and educational disclaimer
    pkg = json.loads((pdir / "packaging.json").read_text(encoding="utf-8"))
    assert "Sources:" in pkg["description"]
    assert "not financial or investment advice" in pkg["description"].lower()

    # Fact verification helper
    f = ST.verify_fact("demo-topic", "F01", verified=True, root=tmp_path)
    assert f["verified"] is True
    reloaded = ST.load_facts("demo-topic", root=tmp_path)
    assert any(item["id"] == "F01" and item["verified"] is True for item in reloaded["facts"])


def test_dry_run_topics(tmp_path: Path):
    out = tmp_path / "topics.json"
    data = ST.run_topics(dry_run=True, out_path=out, root=tmp_path)
    assert out.is_file()
    assert len(data["topics"]) == 5
