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
