"""Tests for PHASE_EP2_FINAL — logo callback bugfix & worker callback audit,
caption ordinals (100,000th, 21st, 10th; first stays word), and red-only-for-losses rule."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from btb import onscreen as ON
from btb import worker as WKR
from btb.captions.numbers import display_tokens


def _render_str(sentence: str) -> str:
    words = [{"word": w, "start": i * 0.2, "end": (i + 1) * 0.2} for i, w in enumerate(sentence.split())]
    return " ".join(w["word"] for w in display_tokens(words))


def test_step1_worker_callbacks_logo_and_flux(tmp_path: Path):
    pdir = tmp_path / "ep-cb"
    (pdir / "assets").mkdir(parents=True)
    (pdir / "assets" / "logo_source.json").write_text(json.dumps({"company": "Spotify", "approved": False}), encoding="utf-8")

    # logo_ok / logo_no must NOT raise AttributeError
    st1, msg1 = WKR.execute_job({"id": 1, "command": "callback", "args": "logo_ok:ep-cb"}, root=tmp_path, send_media=False)
    assert st1 == "done" and "approved" in msg1
    assert json.loads((pdir / "assets" / "logo_source.json").read_text(encoding="utf-8"))["approved"] is True

    st2, msg2 = WKR.execute_job({"id": 2, "command": "callback", "args": "logo_no:ep-cb"}, root=tmp_path, send_media=False)
    assert st2 == "done" and "rejected" in msg2
    assert json.loads((pdir / "assets" / "logo_source.json").read_text(encoding="utf-8"))["approved"] is False

    # flux_use_all handles uppercase .PNG extensions cleanly
    fdir = pdir / "images_flux"
    fdir.mkdir()
    Image.new("RGB", (32, 18), (10, 20, 30)).save(fdir / "IMG01.png")
    Image.new("RGB", (32, 32), (10, 20, 30)).save(fdir / "thumb_obj_A.PNG")
    st3, _ = WKR.execute_job({"id": 3, "command": "callback", "args": "flux_use_all:ep-cb"}, root=tmp_path, send_media=False)
    assert st3 == "done"
    assert (pdir / "images" / "IMG01.png").is_file()
    assert (pdir / "thumbs_src" / "thumb_obj_A.png").is_file()

    # flux_note returns clean instructions
    st4, msg4 = WKR.execute_job({"id": 4, "command": "callback", "args": "flux_note:ep-cb"}, root=tmp_path, send_media=False)
    assert st4 == "done" and "/reimage" in msg4


def test_step2_caption_ordinals():
    assert _render_str("the artist ranked one hundred thousandth made about three hundred and fifty dollars.") == "the artist ranked 100,000th made about $350."
    assert _render_str("one thousandth") == "1,000th"
    assert _render_str("twenty-first") == "21st"
    assert _render_str("twenty-second") == "22nd"
    assert _render_str("twenty-third") == "23rd"
    assert _render_str("tenth") == "10th"
    # Small ordinal stays word
    assert _render_str("made its first full year of profit") == "made its first full year of profit"


def test_step2_red_only_for_money_losses():
    job_cut = {"type": "bignumber", "number": {"value": 2300, "display": "~2,300", "label": "Jobs cut in 2023", "color": "red"}}
    ON.sanitize_scene_onscreen(job_cut)
    assert job_cut["number"]["color"] == "gold"

    neg_loss = {"type": "bignumber", "number": {"value": -4.0, "display": "-$4.0B", "label": "Cumulative losses", "color": "red"}}
    ON.sanitize_scene_onscreen(neg_loss)
    assert neg_loss["number"]["color"] == "red"
