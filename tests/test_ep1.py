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


def test_step5_shorts_paused_in_brand_and_orchestrator(tmp_path: Path):
    from btb import config as C
    from btb import orchestrator as ORCH

    C.brand.cache_clear()
    assert C.shorts_enabled() is False

    res = ORCH.run_pipeline("ep-paused", topic="How Costco makes money", dry_run=True, root=tmp_path, quiet=True)
    assert "shorts_done" not in res["executed"]
    assert "thumbs_done" in res["executed"]


def test_step6_case_titles_length_format_and_packaging(tmp_path: Path):
    # Short hook title
    t1 = GSTEPS.format_case_title("How Is Costco This Cheap?", episode=1)
    assert t1 == "How Is Costco This Cheap? | Case #001"
    assert len(t1) <= 70

    # Very long hook title -> shortened cleanly, NEVER drops | Case #012
    long_hook = "This Is an Extremely Long YouTube Hook Title About How Giant Warehouse Retailers Secretly Print Billions Every Single Year"
    t2 = GSTEPS.format_case_title(long_hook, episode=12, max_len=70)
    assert t2.endswith(" | Case #012")
    assert len(t2) <= 70

    # Idempotent if already tagged
    assert GSTEPS.format_case_title(t1, episode=1) == t1

    # Description opener
    opener = GSTEPS.case_description_first_line("How Costco Makes Money", episode=1)
    assert opener == "Case #001 of Behind the Billions — Detective Buck investigates how Costco Makes Money."

    # run_package wires episode, playlist, titles, opener
    pdir = tmp_path / "ep-case"
    pdir.mkdir(parents=True)
    (pdir / "script.json").write_text(json.dumps({
        "slug": "ep-case",
        "title": "How Costco Makes Money",
        "topic": "How Costco Makes Money",
        "sections": [{"id": "s01", "name": "Hook", "script": "Costco sells a hot dog for one dollar fifty."}],
    }), encoding="utf-8")
    (pdir / "facts.json").write_text(json.dumps({"slug": "ep-case", "facts": []}), encoding="utf-8")
    pkg = GSTEPS.run_package("ep-case", dry_run=True, root=tmp_path, allow_unverified=True)
    assert pkg["playlist"] == "Case Files"
    assert isinstance(pkg["episode"], int) and pkg["episode"] >= 1
    assert all(f" | Case #{pkg['episode']:03d}" in t and len(t) <= 70 for t in pkg["titles"])
    assert pkg["description"].startswith(f"Case #{pkg['episode']:03d} of Behind the Billions")


def test_step7_google_drive_inbox_pull_archive_move_and_clean(tmp_path: Path):
    from btb import drive as DRV
    from btb import orchestrator as ORCH
    from btb.bot import state as ST

    fake_drive = tmp_path / "FakeDrive" / "BehindTheBillions"
    proj_root = tmp_path / "projects"
    pdir = proj_root / "ep-drive"
    pdir.mkdir(parents=True)

    # Minimal project with scenes expecting IMG01.png, packaging, heavy folders, and build cache
    (pdir / "scenes.json").write_text(json.dumps({
        "slug": "ep-drive",
        "title": "Drive Test",
        "format": "long",
        "episode": 1,
        "sections": [{"id": "s01", "name": "Hook", "script": "Test.", "audio": "audio/s01.m4a"}],
        "scenes": [{"id": "sc001", "section": "s01", "line": "Test.", "type": "image", "assets": {"background": "images/IMG01.png"}}],
    }), encoding="utf-8")
    (pdir / "packaging.json").write_text(json.dumps({
        "titles": ["Test | Case #001"],
        "thumbnails": [{"id": "A", "mascot_pose": "mascot/pose_smug.png", "object": "card", "text": "TEST"}],
    }), encoding="utf-8")
    (pdir / "RECORD_ME.md").write_text("# Record\n", encoding="utf-8")
    (pdir / "facts.json").write_text(json.dumps({"slug": "ep-drive", "facts": []}), encoding="utf-8")

    # 1. Drive layout + Inbox image pull
    layout = DRV.ensure_drive_layout(fake_drive)
    assert set(layout.keys()) == {"Inbox", "Review", "Published", "Archive", "Assets"}
    inbox = fake_drive / "Inbox" / "ep-drive"
    inbox.mkdir(parents=True)
    (inbox / "img01.png").write_bytes(b"PNG1")
    (inbox / "thumb_obj_a.png").write_bytes(b"PNG2")
    (inbox / "mystery_pic.png").write_bytes(b"PNG3")

    pulled = DRV.pull_inbox_images("ep-drive", root=proj_root, backup_dir=fake_drive, map_by_order=False)
    assert pulled["ok"] is True
    assert "images/IMG01.png" in pulled["copied"]
    assert "thumbs_src/thumb_obj_A.png" in pulled["copied"]
    assert pulled["unmatched"] == ["mystery_pic.png"]
    assert (pdir / "images" / "IMG01.png").is_file()
    assert (pdir / "thumbs_src" / "thumb_obj_A.png").is_file()

    # 2. Archive = MOVE heavy files to Published/<slug>/, delete build/, keep text files locally
    (pdir / "out").mkdir()
    (pdir / "out" / "ep-drive.mp4").write_bytes(b"VIDEO")
    (pdir / "audio").mkdir()
    (pdir / "audio" / "s01.m4a").write_bytes(b"AUDIO")
    (pdir / "build").mkdir(exist_ok=True)
    (pdir / "build" / "cache.bin").write_bytes(b"CACHE")

    ST.mark_stage("ep-drive", "published", root=proj_root)
    bkp = ORCH.backup_project("ep-drive", root=proj_root, backup_dir=fake_drive)
    assert bkp["ok"] is True
    assert bkp["files_moved"] >= 4
    # Heavy folders moved OFF local PC, build/ deleted
    assert not (pdir / "out").exists()
    assert not (pdir / "audio").exists()
    assert not (pdir / "images").exists()
    assert not (pdir / "build").exists()
    # Small text files STAY in repo
    assert (pdir / "scenes.json").is_file()
    assert (pdir / "RECORD_ME.md").is_file()
    # Heavy files EXIST on Drive Published/<slug>/
    pub = fake_drive / "Published" / "ep-drive"
    assert (pub / "out" / "ep-drive.mp4").is_file()
    assert (pub / "audio" / "s01.m4a").is_file()
    assert (pub / "images" / "IMG01.png").is_file()

    # 3. clean_all_published clears any remaining build/ cache on published projects
    (pdir / "build").mkdir(exist_ok=True)
    (pdir / "build" / "tmp.dat").write_bytes(b"123456")
    msg = ORCH.clean_all_published(root=proj_root, confirmed=True)
    assert "ep-drive" in msg
    assert not (pdir / "build").exists()


