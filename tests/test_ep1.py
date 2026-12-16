"""Phase EP1 tests — Claude script-import, lock, FACT_CHECK.md parser, thumbnail-script consistency, Step 4 fixes."""
from __future__ import annotations

import json
from pathlib import Path

from btb import script_import as SI
from btb.gemini import steps as GSTEPS


def test_step2_claude_script_import_highest_version_and_lock(tmp_path: Path):
    pdir = tmp_path / "ep-demo"
    pdir.mkdir(parents=True)
    (pdir / "facts.json").write_text(json.dumps({"slug": "ep-demo", "topic": "How Costco works", "facts": []}), encoding="utf-8")

    # Write v1 and v2 -> highest vN (v2) must win
    (pdir / "script_claude_v1.md").write_text("# Old Title\nShape: pivot\n\n## s01 — Hook\nOld hook.\n", encoding="utf-8")
    (pdir / "script_claude_v2.md").write_text(
        "# Case #001 — How Costco Works\n"
        "Shape: myth-bust · Hook style: myth-bust\n\n"
        "## s01 — Hook\nCostco sells a hot dog for one dollar fifty. That is only half the story.\n\n"
        "## s02 — The card\nMembers pay sixty-five dollars a year. Almost everyone signs up again.\n",
        encoding="utf-8",
    )

    res = SI.import_claude_script("ep-demo", root=tmp_path, run_chain=False)
    assert res["source_file"] == "script_claude_v2.md"
    assert res["title"] == "How Costco Works"
    assert res["sections_count"] == 2
    assert (pdir / "RECORD_ME.md").is_file()

    sdoc = json.loads((pdir / "script.json").read_text(encoding="utf-8"))
    assert sdoc["source"] == "claude"
    assert sdoc["structure"] == "myth-bust"
    assert sdoc["hook_style"] == "myth-bust"

    # Lock: run_script must NOT overwrite source=="claude" unless force=True
    after = GSTEPS.run_script("ep-demo", dry_run=True, root=tmp_path, force=False)
    assert after["source"] == "claude"
    assert after["title"] == "How Costco Works"


def test_step2_rounding_check_and_fact_check_parser(tmp_path: Path):
    issues = SI.check_rounding_issues([
        {"id": "s01", "script": "Membership fees were 50.55 percent of 303,154 million dollars."},
        {"id": "s02", "script": "The hot dog costs $1.50 and chicken is $4.99."},
    ])
    assert any("50.55" in i for i in issues)
    assert any("303,154" in i for i in issues)
    assert not any("1.50" in i or "4.99" in i for i in issues)

    # Parse actual costco-ep1 FACT_CHECK.md
    from btb import config as C
    rows = SI.parse_fact_check_md(C.PROJECTS / "costco-ep1")
    assert len(rows) >= 20
    assert any("F043" in r["fact_ids"] for r in rows)
    assert any("F044" in r["fact_ids"] for r in rows)


def test_step3_thumbnail_script_consistency():
    thumbs = [
        {"id": "A", "text": "$1.50 HOT DOG", "object": "cartoon hot dog", "pose": "point"},
        {"id": "B", "text": "$4.99 CHICKEN", "object": "rotisserie chicken", "pose": "thinking"},
    ]
    # Script mentions hot dog + $1.50, but NOT chicken / $4.99
    script = "Costco sells a hot dog and a soda for one dollar fifty. That is the hook."
    mm = GSTEPS._thumbnail_script_mismatches(thumbs, script)
    assert any("chicken" in m.lower() or "4.99" in m for m in mm)
    assert not any("hot dog" in m.lower() or "1.50" in m for m in mm)

    # Script mentions both -> zero mismatches
    script2 = script + " And the rotisserie chicken is four ninety-nine."
    assert GSTEPS._thumbnail_script_mismatches(thumbs, script2) == []


def test_step4_shorts_instant_final_and_intro_and_placeholder(tmp_path: Path):
    from types import SimpleNamespace
    from PIL import Image
    from btb.render.scenes_draw import CompareScene
    from btb import brand_assets as BA
    from btb.thumbs import compose as TC

    from btb import config as C
    proj = SimpleNamespace(
        slug="ep-demo",
        dir=tmp_path,
        title="Costco",
        build=tmp_path / "build",
        data={"episode": 1},
        resolve_asset=lambda rel: (C.ROOT / "assets" / rel) if rel else None,
    )

    # 1. CompareScene at frame t=0 with instant_final=True draws immediately (no blank frame)
    scene = CompareScene(
        proj,
        {"type": "compare", "instant_final": True, "compare": {"left": {"label": "A", "value": 1.50, "unit": "$"}, "right": {"label": "B", "value": 65.0, "unit": "$"}}},
        1080,
        1920,
        2.0,
    )
    img0 = scene.frame(0.0)
    assert img0.size == (1080, 1920)
    assert img0.getextrema() != ((0, 0), (0, 0), (0, 0))

    # 2. Case-file intro stamp renders cleanly at 1920x1080
    intro_frame = BA.draw_case_intro_frame(proj, 1920, 1080, t=1.2)
    assert intro_frame.size == (1920, 1080)

    # 3. Thumbnail placeholder object wraps cleanly without error
    out_p = tmp_path / "thumb_a.png"
    TC.compose_thumbnail(
        proj,
        {"id": "A", "text": "HOW THEY WIN", "object": "giant red Costco membership card glowing", "pose": "point"},
        out_p,
    )
    assert out_p.is_file()
    with Image.open(out_p) as im:
        assert im.size == (1280, 720)

