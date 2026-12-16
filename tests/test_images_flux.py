"""Tests for PHASE_IMAGES_FLUX — neuron budget guard, fixed seed per episode,
file names & sizes, OCR redo logic (mocked), and priority rule (Gemini overrides FLUX)."""
from __future__ import annotations

import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

from btb import drive as DRV
from btb import images_auto as IA


def _make_sample_png_bytes(size: tuple[int, int] = (256, 144), color: tuple[int, int, int] = (20, 80, 140)) -> bytes:
    """Create a non-blank test PNG (gradient/shapes so std > 10)."""
    im = Image.new("RGB", size, color)
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, size[0] // 2, size[1] // 2], fill=(245, 183, 0))
    d.ellipse([size[0] // 2, size[1] // 3, size[0] - 10, size[1] - 10], fill=(34, 197, 94))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_neuron_budget_guard_present_in_worker():
    src = Path("cloud/worker/src/index.ts").read_text(encoding="utf-8")
    assert "DAILY_NEURON_SAFETY_CAP = 9000" in src
    assert "used + est > DAILY_NEURON_SAFETY_CAP" in src
    assert "status: 429" in src


def test_fixed_seed_per_episode():
    s1 = IA.episode_seed("spotify-ep2")
    s2 = IA.episode_seed("spotify-ep2")
    s3 = IA.episode_seed("costco-ep1")
    assert s1 == s2
    assert s1 != s3
    assert 0 <= s1 < 1_000_000_000


def test_ocr_redo_logic_and_sizes(tmp_path: Path):
    calls: list[dict] = []
    sample_bytes = _make_sample_png_bytes((320, 180))

    def fake_gen(prompt, *, model, width, height, steps, seed):
        calls.append({"seed": seed, "width": width, "height": height})
        return sample_bytes, {"neurons_est": 132, "neurons_used": 132 * len(calls), "neurons_limit": 9000}

    # First attempt triggers OCR (>= 3 letters), second attempt passes (0 letters)
    ocr_counts = iter([6, 0])
    item = {"filename": "IMG01.png", "label": "IMG01", "subdir": "images", "is_obj": False, "description": "a music phone"}
    dest = tmp_path / "IMG01.png"
    res = IA.generate_one_image(item, dest, seed=4242, generator_fn=fake_gen, ocr_fn=lambda _: next(ocr_counts))

    assert len(calls) == 2
    assert calls[0]["seed"] == 4242
    assert calls[1]["seed"] == 4242 + 101
    assert res["redone"] == "ocr(6 letters)"
    assert dest.is_file()
    with Image.open(dest) as out_im:
        assert out_im.size == (1920, 1080)


def test_priority_rule_gemini_inbox_overrides_flux(tmp_path: Path):
    proj_root = tmp_path / "projects"
    pdir = proj_root / "ep-prio"
    (pdir / "images").mkdir(parents=True)
    (pdir / "scenes.json").write_text(json.dumps({
        "slug": "ep-prio", "title": "Prio", "format": "long", "episode": 1,
        "sections": [{"id": "s01", "name": "Hook", "script": "Hi.", "audio": "audio/s01.m4a"}],
        "scenes": [{"id": "sc001", "section": "s01", "line": "Hi.", "type": "image", "assets": {"background": "images/IMG01.png"}}],
    }), encoding="utf-8")

    # 1. Existing FLUX image (blue)
    Image.new("RGB", (100, 56), (0, 0, 255)).save(pdir / "images" / "IMG01.png")

    # 2. Jaqcus drops Gemini image (red) into Drive Inbox and runs pullimages -> Gemini MUST replace FLUX
    fake_drive = tmp_path / "Drive"
    inbox = fake_drive / "Inbox" / "ep-prio"
    inbox.mkdir(parents=True)
    Image.new("RGB", (100, 56), (255, 0, 0)).save(inbox / "img01.png")

    DRV.pull_inbox_images("ep-prio", root=proj_root, backup_dir=fake_drive)
    with Image.open(pdir / "images" / "IMG01.png") as im:
        r, g, b = im.convert("RGB").getpixel((50, 28))
        assert r > 200 and b < 50, "Gemini Inbox image must override existing FLUX image"
