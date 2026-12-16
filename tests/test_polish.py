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


def test_step2_tts_gate_blocks_final_and_allows_preview_or_override(tmp_path: Path, monkeypatch):
    import pytest
    from btb import config as C
    from btb import gates as GATES
    from btb import scenes as S
    from btb.render import pipeline as PIPE

    monkeypatch.setattr(C, "voice_mode", lambda: "human")

    GSTEPS.run_make("gate-tts", "How Spotify makes money", dry_run=True, root=tmp_path)
    proj = S.load_project("gate-tts", root=tmp_path)

    # Final render without section audio must raise SafetyGateError listing missing files
    with pytest.raises(GATES.SafetyGateError) as exc_info:
        PIPE.render_project("gate-tts", preview=False, dry_run=False, root=tmp_path, quiet=True)
    assert "s01.m4a" in str(exc_info.value)
    assert "s01.m4a" in exc_info.value.missing_audio

    # Preview is allowed (check_tts_gate returns cleanly)
    GATES.check_tts_gate(proj, preview=True, allow_tts=False, dry_run=False)

    # Override logs to build/overrides.log
    GATES.check_tts_gate(proj, preview=False, allow_tts=True, dry_run=False, step="render")
    ov_log = (tmp_path / "gate-tts" / "build" / "overrides.log").read_text(encoding="utf-8")
    assert "gate=allow_tts" in ov_log


def test_step2_verified_facts_gate_blocks_package_render_published_and_warns(tmp_path: Path):
    import pytest
    from btb import gates as GATES
    from btb import orchestrator as ORCH
    from btb import scenes as S

    GSTEPS.run_make("gate-facts", "How Spotify makes money", dry_run=True, root=tmp_path)
    pdir = tmp_path / "gate-facts"

    # Unverified facts block non-dry-run package and published
    with pytest.raises(GATES.SafetyGateError) as exc_pkg:
        GATES.check_facts_gate(pdir, step="package", allow_unverified=False, dry_run=False)
    assert len(exc_pkg.value.unverified_facts) >= 4

    with pytest.raises(GATES.SafetyGateError):
        ORCH.mark_published("gate-facts", "https://youtu.be/test", root=tmp_path, dry_run=False, csv_path=tmp_path / "t.csv")

    # Override logs to build/overrides.log
    GATES.check_facts_gate(pdir, step="package", allow_unverified=True, dry_run=False)
    assert "gate=allow_unverified" in (pdir / "build" / "overrides.log").read_text(encoding="utf-8")

    # Verifying all referenced facts clears the gate
    for fid in GATES.referenced_fact_ids(pdir):
        GSTEPS.verify_fact("gate-facts", fid, verified=True, root=tmp_path)
    GATES.check_facts_gate(pdir, step="render", allow_unverified=False, dry_run=False)

    # Scene without fact_ids produces validator warning
    sc_data = json.loads((pdir / "scenes.json").read_text(encoding="utf-8"))
    for sc in sc_data["scenes"]:
        if sc["type"] == "chart":
            sc.pop("fact_ids", None)
            break
    warns = S.validate_warnings(sc_data)
    assert any("has no fact_ids" in w for w in warns)


def test_step3_shorts_caption_band_and_zero_visual_overlap():
    from btb import config as C
    from btb import scenes as S
    from btb.captions.render import ShortsCaptions
    from btb.render.scenes_draw import make_renderer

    W, H = 1080, 1920
    lay = C.brand()["layout"]["short"]
    vis_top, vis_bot = int(round(H * lay["visual_band"][0])), int(round(H * lay["visual_band"][1]))
    cap_top, cap_bot = int(round(H * lay["caption_band"][0])), int(round(H * lay["caption_band"][1]))
    safe_r = int(round(W * lay["safe_right"]))

    # Test captions stay strictly inside caption_band (66-78%) even with long words
    words = [
        {"word": "Membership", "start": 0.0, "end": 0.5},
        {"word": "fees", "start": 0.5, "end": 0.9},
        {"word": "generate", "start": 0.9, "end": 1.4},
        {"word": "billions", "start": 1.4, "end": 2.0},
    ]
    caps = ShortsCaptions(words, W, H)
    for t in (0.1, 0.6, 1.1, 1.6):
        box = caps.caption_box(t)
        assert box is not None
        cx1, cy1, cx2, cy2 = box
        assert 0 <= cx1 < cx2 <= safe_r, f"Caption box X {cx1}..{cx2} exceeds safe_right {safe_r}"
        assert cap_top <= cy1 < cy2 <= cap_bot, f"Caption box Y {cy1}..{cy2} outside caption_band {cap_top}..{cap_bot}"

    # Verify every scene in costco-pilot renders strictly inside visual_band (18-62%) -> zero overlap with caption_band
    proj = S.load_project("costco-pilot")
    for sc in proj.scenes:
        r = make_renderer(proj, sc, W, H, 3.5)
        vx1, vy1, vx2, vy2 = r.visual_bbox
        assert vis_top <= vy1 < vy2 <= vis_bot, f"Scene {sc['id']} visual_bbox Y {vy1}..{vy2} outside {vis_top}..{vis_bot}"
        assert vy2 < cap_top, f"Scene {sc['id']} visual layer overlaps caption band!"
        im = r.frame(1.0)
        assert im.size == (W, H)


def test_step4_company_logo_in_thumbnail_bounds_and_no_overlap(tmp_path: Path):
    from PIL import Image, ImageDraw
    from btb.thumbs import compose as THUMBS

    GSTEPS.run_make("logo-demo", "How Costco makes money", dry_run=True, root=tmp_path)
    pdir = tmp_path / "logo-demo"

    # Without logo file -> renders cleanly with logo_box=None
    res_no = THUMBS.generate_thumbnails("logo-demo", root=tmp_path)
    assert res_no["variants"][0]["logo_box"] is None

    # Create a clean placeholder logo in projects/logo-demo/assets/logo.png
    assets_dir = pdir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    logo = Image.new("RGBA", (320, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(logo)
    d.rounded_rectangle([4, 4, 315, 115], radius=16, fill=(227, 24, 55, 255))
    logo.save(assets_dir / "logo.png")

    res = THUMBS.generate_thumbnails("logo-demo", root=tmp_path)
    var_a = res["variants"][0]  # use_logo=True
    assert var_a["logo_box"] is not None
    lx1, ly1, lx2, ly2 = var_a["logo_box"]
    tx1, ty1, tx2, ty2 = var_a["text_box"]
    mx1, my1, mx2, my2 = var_a["mascot_box"]

    # Logo width <= 18% of 1280px (230px)
    assert (lx2 - lx1) <= int(1280 * 0.18) + 1
    # No overlap with text box
    assert not (lx1 < tx2 and lx2 > tx1 and ly1 < ty2 and ly2 > ty1), f"Logo {var_a['logo_box']} overlaps text {var_a['text_box']}"
    # No overlap with mascot face/body box
    assert not (lx1 < mx2 and lx2 > mx1 and ly1 < my2 and ly2 > my1), f"Logo {var_a['logo_box']} overlaps mascot {var_a['mascot_box']}"
    # Detective stays larger than logo
    assert (mx2 - mx1) * (my2 - my1) > (lx2 - lx1) * (ly2 - ly1)


def test_step5_deep_research_import_costco_and_no_overwrite(tmp_path: Path):
    from btb import config as C
    from btb import research_import as RI

    src = C.ROOT / "research" / "costco" / "costco_research.md"
    assert src.is_file()
    res = RI.import_deep_research("costco-ep1", src, root=tmp_path)
    assert res["facts_count"] == 42
    assert res["weak_source_count"] == 2
    assert set(res["weak_fact_ids"]) == {"F013", "F027"}

    pdir = tmp_path / "costco-ep1"
    assert (pdir / "research_deep.md").is_file()
    cleaned = (pdir / "research.md").read_text(encoding="utf-8")
    assert "[span_" not in cleaned
    meta = json.loads((pdir / "research_meta.json").read_text(encoding="utf-8"))
    assert meta["research_source"] == "deep_research"
    assert "303.15" in meta["summary"]

    # btb research must NOT overwrite imported deep_research unless force=True
    doc_after = GSTEPS.run_research("costco-ep1", "How Costco makes money", dry_run=True, root=tmp_path, force=False)
    assert len(doc_after["facts"]) == 42
    assert doc_after.get("research_source") == "deep_research"


def test_step6_chapters_weak_source_exclusion_and_long_caption_spacing(tmp_path: Path):
    from btb.captions.render import LongCaptions
    from btb.charts.draw import make_chart

    GSTEPS.run_make("chap-demo", "How Spotify makes money", dry_run=True, root=tmp_path)
    pdir = tmp_path / "chap-demo"

    # Inject a weak_source fact into facts.json and verify packaging excludes it from Sources
    fdoc = json.loads((pdir / "facts.json").read_text(encoding="utf-8"))
    fdoc["facts"].append({
        "id": "F99",
        "claim": "Blog rumor",
        "value": 99,
        "unit": "%",
        "year": "2026",
        "source": "Random Medium Blog",
        "source_url": "https://medium.com/@someone/rumor",
        "weak_source": True,
        "verified": False,
    })
    (pdir / "facts.json").write_text(json.dumps(fdoc, indent=2), encoding="utf-8")

    # Re-run package in dry-run -> description should have Chapters starting at 0:00 and exclude Medium blog
    pkg = GSTEPS.run_package("chap-demo", dry_run=True, root=tmp_path)
    desc = pkg["description"]
    assert "Chapters:\n0:00 " in desc
    assert "medium.com" not in desc.lower()

    # Long-form chart source text must sit >= 24 px above LongCaptions caption box
    W, H = 1920, 1080
    ch = make_chart({
        "kind": "bar", "title": "Fees", "labels": ["2024", "2025", "2026"],
        "values": [4.8, 5.3, 5.9], "unit": "$B", "source": "Costco FY2026 10-K",
    }, W, H, 4.0)
    ch.frame(2.0)
    assert ch.source_box is not None
    src_bottom = ch.source_box[3]

    caps = LongCaptions([{"word": "Costco", "start": 0.0, "end": 1.0}, {"word": "fees", "start": 1.0, "end": 2.0}], W, H)
    cbox = caps.caption_box(0.5)
    assert cbox is not None
    cap_top = cbox[1]
    assert cap_top - src_bottom >= 24, f"Chart source bottom ({src_bottom}) too close to caption top ({cap_top})"


def test_step7_ci_workflow_hygiene_and_bank_union_merge():
    import yaml
    from btb import config as C
    from btb import git_sync

    wf = C.ROOT / ".github" / "workflows" / "daily_channel.yml"
    data = yaml.safe_load(wf.read_text(encoding="utf-8"))
    assert data["concurrency"]["group"] == "daily-channel"
    assert data["concurrency"]["cancel-in-progress"] is False
    job = data["jobs"]["post-daily-fact"]
    assert job["timeout-minutes"] == 5
    assert (C.ROOT / "requirements-ci.txt").is_file()
    wf_txt = wf.read_text(encoding="utf-8")
    assert "requirements-ci.txt" in wf_txt
    assert "git pull --rebase" in wf_txt

    # Union merge of facts_bank.json never un-posts a posted fact
    local = {"facts": [
        {"id": "BF1", "posted": True, "posted_at": "2026-12-15T15:00:00Z", "verified": True},
        {"id": "BF2", "posted": False, "verified": True},
        {"id": "BF3", "posted": False, "verified": True},
    ]}
    remote = {"facts": [
        {"id": "BF1", "posted": False, "verified": True},
        {"id": "BF2", "posted": True, "posted_at": "2026-12-16T15:00:00Z", "verified": True},
    ]}
    merged = git_sync.merge_facts_bank_dicts(local, remote)
    by_id = {f["id"]: f for f in merged["facts"]}
    assert set(by_id.keys()) == {"BF1", "BF2", "BF3"}
    assert by_id["BF1"]["posted"] is True
    assert by_id["BF2"]["posted"] is True
    assert by_id["BF3"]["posted"] is False


def test_step8_review_then_published_backup_tiers(tmp_path: Path):
    from btb import orchestrator as ORCH

    proj_root = tmp_path / "projects"
    backup_root = tmp_path / "drive_backup"
    csv_path = tmp_path / "tracking.csv"

    ORCH.run_pipeline("bkp-demo", topic="How IKEA makes money", dry_run=True, root=proj_root, quiet=True)
    pdir = proj_root / "bkp-demo"
    (pdir / "audio").mkdir(exist_ok=True)
    (pdir / "audio" / "s01.m4a").write_bytes(b"fake-audio")
    (pdir / "images").mkdir(exist_ok=True)
    (pdir / "images" / "IMG01.png").write_bytes(b"fake-img")

    # 1. After final render -> Review/<slug>/ has out/ + packaging.json, NO build/
    rev = ORCH.backup_review("bkp-demo", root=proj_root, backup_dir=backup_root)
    assert rev["ok"] is True
    assert (backup_root / "Review" / "bkp-demo" / "packaging.json").is_file()
    assert (backup_root / "Review" / "bkp-demo" / "out" / "thumbs" / "thumbs_small.png").is_file()
    assert not (backup_root / "Review" / "bkp-demo" / "build").exists()

    # 2. On /published -> Review/<slug>/ moved to Published/<slug>/ + raw sources added
    pub = ORCH.mark_published("bkp-demo", "https://youtu.be/xyz", root=proj_root, dry_run=True,
                              csv_path=csv_path, backup_dir=backup_root)
    assert pub["backup"]["ok"] is True
    assert not (backup_root / "Review" / "bkp-demo").exists()
    pub_dir = backup_root / "Published" / "bkp-demo"
    assert (pub_dir / "script.md").is_file()
    assert (pub_dir / "facts.json").is_file()
    assert (pub_dir / "research.md").is_file()
    assert (pub_dir / "audio" / "s01.m4a").is_file()
    assert (pub_dir / "images" / "IMG01.png").is_file()
    assert not (pub_dir / "build").exists()
    assert not (pub_dir / ".git").exists()
    assert not (pub_dir / ".venv").exists()

    # 3. Unset BACKUP_DIR skips cleanly with warning
    skipped = ORCH.backup_review("bkp-demo", root=proj_root, backup_dir=Path(""))
    assert skipped["skipped"] is True
