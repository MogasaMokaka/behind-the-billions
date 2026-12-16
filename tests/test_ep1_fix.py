"""Tests for PHASE_EP1_FIX — AI voice mode, Claude fact approvals, Drive inbox-by-order, Brand kit v2,
captions in every render, onscreen plain text & rounding, number formatter, next_case, test-project exclusion,
and dashed preview placeholders."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from PIL import Image

from btb import brand_assets as BA
from btb import config as C
from btb import drive as DRV
from btb import gates as GATES
from btb import onscreen as ON
from btb import script_import as SI
from btb import tracking as TR
from btb.render import engine as ENG
from btb.render import layers as LAY
from btb.render import pipeline as PIPE
from btb.render import text as RT


def test_step0a_ai_voice_config_and_gate(tmp_path: Path):
    C.brand.cache_clear()
    vc = C.voice_config()
    assert vc["mode"] == "ai"
    assert vc["engine"] == "edge-tts"
    assert vc["name"] == "en-US-AndrewMultilingualNeural"

    # In AI mode, TTS gate allows final render without --allow-tts
    class DummyProj:
        dir = tmp_path
        sections = [{"id": "s01", "audio": "audio/s01.m4a"}]
        slug = "demo"
        out = tmp_path / "out"

    GATES.check_tts_gate(DummyProj(), preview=False, allow_tts=False, voice_mode="ai")
    # In human mode, TTS gate still blocks missing audio
    try:
        GATES.check_tts_gate(DummyProj(), preview=False, allow_tts=False, voice_mode="human")
        assert False, "Expected SafetyGateError in human mode"
    except GATES.SafetyGateError:
        pass

    # Output path drops _TTS in AI mode
    out_p = PIPE._output_path(DummyProj(), preview=True, is_tts=True, out_path=None)
    assert out_p.name == "demo_preview.mp4"


def test_step0b_claude_fact_approvals_skip_weak_sources(tmp_path: Path):
    pdir = tmp_path / "ep-fc"
    pdir.mkdir(parents=True)
    (pdir / "facts.json").write_text(json.dumps({
        "slug": "ep-fc",
        "facts": [
            {"id": "F001", "claim": "Revenue", "verified": False, "weak_source": False, "status": "confirmed"},
            {"id": "F013", "claim": "Weak", "verified": False, "weak_source": True, "status": "confirmed"},
            {"id": "F027", "claim": "Unconfirmed", "verified": False, "weak_source": False, "status": "unconfirmed"},
            {"id": "F045", "claim": "Fee 2017", "verified": False, "weak_source": False, "status": "confirmed"},
            {"id": "F046", "claim": "Fee 2018", "verified": False, "weak_source": False, "status": "confirmed"},
        ],
    }), encoding="utf-8")
    (pdir / "FACT_CHECK.md").write_text("# Fact check\nApproved: F001, F013, F027, F045-F046\n", encoding="utf-8")

    applied = SI.apply_claude_fact_approvals(pdir)
    assert set(applied) == {"F001", "F045", "F046"}
    facts = {f["id"]: f for f in json.loads((pdir / "facts.json").read_text(encoding="utf-8"))["facts"]}
    assert facts["F001"]["verified"] is True and facts["F001"]["verified_by"] == "claude"
    assert facts["F013"]["verified"] is False
    assert facts["F027"]["verified"] is False


def test_step0d_inbox_pull_by_creation_order_and_brand_kit_v2(tmp_path: Path):
    fake_drive = tmp_path / "Drive"
    proj_root = tmp_path / "projects"
    pdir = proj_root / "ep-ord"
    pdir.mkdir(parents=True)
    (pdir / "scenes.json").write_text(json.dumps({
        "slug": "ep-ord", "title": "Order Test", "format": "long", "episode": 1,
        "sections": [{"id": "s01", "name": "Hook", "script": "Hi.", "audio": "audio/s01.m4a"}],
        "scenes": [
            {"id": "sc001", "section": "s01", "line": "Hi.", "type": "image", "assets": {"background": "images/IMG01.png"}},
            {"id": "sc002", "section": "s01", "line": "There.", "type": "image", "assets": {"background": "images/IMG02.png"}},
        ],
    }), encoding="utf-8")

    inbox = fake_drive / "Inbox" / "ep-ord"
    inbox.mkdir(parents=True)
    # Two random-named Gemini downloads
    f1 = inbox / "Gemini_Generated_Image_aaa.png"
    f2 = inbox / "Gemini_Generated_Image_bbb.png"
    Image.new("RGB", (64, 36), (200, 50, 50)).save(f1)
    time.sleep(0.05)
    Image.new("RGB", (64, 36), (50, 200, 50)).save(f2)

    res = DRV.pull_inbox_images("ep-ord", root=proj_root, backup_dir=fake_drive)
    assert res["ok"] is True
    assert "images/IMG01.png" in res["copied"]
    assert "images/IMG02.png" in res["copied"]
    assert res["contact_sheet"] and Path(res["contact_sheet"]).is_file()

    # Brand kit v2 exports all 6 files
    v2 = BA.export_brand_kit_v2(tmp_path / "brand_v2")
    assert len(v2) == 6
    for p in v2.values():
        assert p.is_file()


def test_step1_captions_drawn_in_tts_preview(tmp_path: Path):
    from btb import scenes as S
    from btb.captions import render as CAP_RENDER

    pdir = tmp_path / "ep-cap"
    pdir.mkdir(parents=True)
    (pdir / "scenes.json").write_text(json.dumps({
        "slug": "ep-cap", "title": "Cap Test", "format": "long", "episode": 1,
        "sections": [{"id": "s01", "name": "Hook", "script": "Costco sells a hot dog for one dollar fifty.", "audio": "audio/s01.m4a"}],
        "scenes": [
            {"id": "sc001", "section": "s01", "line": "Costco sells a hot dog for one dollar fifty.", "type": "mascot",
             "assets": {"mascot": "mascot/pose_smug.png"}},
        ],
    }), encoding="utf-8")
    proj = S.load_project("ep-cap", root=tmp_path)
    timings = [{"id": "sc001", "start": 0.0, "end": 3.0}]
    words = PIPE._even_words_from_scenes(proj.scenes, timings)
    assert len(words) == 9
    caps = CAP_RENDER.LongCaptions(words, 1280, 720)
    src_with = ENG.FrameSource(proj, proj.scenes, timings, 1280, 720, 30, captions=caps)
    src_none = ENG.FrameSource(proj, proj.scenes, timings, 1280, 720, 30, captions=None)
    # Sample 3 frames and verify caption pixels are drawn in the bottom band (82%-98% H)
    for t in (0.5, 1.4, 2.2):
        a = np.asarray(src_with.frame(t))
        b = np.asarray(src_none.frame(t))
        band_diff = np.abs(a[int(720 * 0.80):, :, :].astype(int) - b[int(720 * 0.80):, :, :].astype(int)).sum()
        assert band_diff > 5000, f"Expected caption box drawn at t={t}"


def test_step2_step4_step5_onscreen_formatter_next_case_and_placeholder(tmp_path: Path):
    # Step 2 + Step 4.1: rounding & currency/cents formatting
    assert RT.fmt_number(1.5, 1, "$", "") == "$1.50"
    assert RT.fmt_number(3.0, 0, "$", "¢") == "3¢"
    assert ON.format_onscreen_number(303.2, "$", "B") == "$303B"
    assert ON.format_onscreen_number(84.1, "", "M") == "84M"
    assert ON.format_onscreen_number(92.3, "", "%") == "92%"
    assert ON.format_onscreen_number(25.9) == "26"
    assert ON.format_onscreen_number(2143, "$", "") == "$2,100"
    assert ON.format_onscreen_number(116.9, "", "%") == "117%"

    txt, _ = ON.clean_onscreen_text("GAAP Operating Income FY2026")
    assert "GAAP" not in txt and "FY2026" not in txt and "2026" in txt

    # Step 4.2 + 4.3: next_case from config/next_case.yaml + test projects excluded
    assert C.is_test_project("costco-pilot") is True
    assert C.is_test_project("costco-gemini-test") is True
    assert C.is_test_project("costco-ep1") is False
    buf_slugs = [b["slug"] for b in TR.get_buffer()]
    assert "costco-pilot" not in buf_slugs and "costco-gemini-test" not in buf_slugs

    class DummyProj:
        slug = "costco-ep1"
        dir = C.PROJECTS / "costco-ep1"

    nc = BA._next_case_title(DummyProj())
    assert "Pilot" not in nc and "Spotify" in nc

    # Step 5: Dashed review placeholder renders visual description cleanly
    ph = LAY.placeholder_card(1280, 720, "IMG01", "A giant warehouse aisle with towering pallets")
    assert ph.size == (1280, 720)
