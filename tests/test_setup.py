"""Phase 00 smoke tests: project layout, brand config, fonts, SFX, doctor."""
from __future__ import annotations

import wave

import pytest

from btb import config as C
from btb import doctor
from btb.cli import build_parser, main

LAYOUT = [
    "config", "assets/fonts", "assets/sfx", "assets/music", "assets/mascot", "prompts",
    "btb/render", "btb/audio", "btb/captions", "btb/charts", "btb/gemini", "btb/bot",
    "btb/shorts", "btb/thumbs", "projects", "data", "tests",
]


@pytest.mark.parametrize("d", LAYOUT)
def test_folders_exist(d):
    assert (C.ROOT / d).is_dir(), d


def test_brand_config():
    b = C.brand()
    assert b["colors"]["navy"].upper() == "#0B1F3A"
    assert b["colors"]["green"].upper() == "#22C55E"
    assert b["colors"]["red"].upper() == "#EF4444"
    assert b["colors"]["gold"].upper() == "#F5B700"
    assert b["video"]["long"] == {"width": 1920, "height": 1080, "fps": 30}
    assert b["video"]["short"] == {"width": 1080, "height": 1920, "fps": 30}
    assert b["audio"]["loudness_lufs"] == -14.0


def test_fonts_exist_and_load():
    from PIL import ImageFont
    for key in ("title", "title_bold", "label", "label_semibold"):
        p = C.font_path(key)
        assert p.exists(), p
        ImageFont.truetype(str(p), 40)
    assert (C.FONTS_DIR / "OFL-Montserrat.txt").exists()
    assert (C.FONTS_DIR / "OFL-Inter.txt").exists()


@pytest.mark.parametrize("name", C.SFX_NAMES)
def test_sfx_exist(name):
    p = C.SFX_DIR / f"{name}.wav"
    assert p.exists()
    with wave.open(str(p)) as w:
        assert w.getframerate() == 48000
        assert w.getnframes() > 1000


def test_env_example_has_keys():
    text = (C.ROOT / ".env.example").read_text(encoding="utf-8")
    for k in C.ENV_KEYS:
        assert f"{k}=" in text


def test_gitignore_covers_secrets():
    text = (C.ROOT / ".gitignore").read_text(encoding="utf-8")
    for pat in (".env", ".venv/", "projects/*/build/", "projects/*/out/", "__pycache__/"):
        assert pat in text


def test_doctor_dry_run_passes(capsys):
    assert doctor.run(dry_run=True) is True
    out = capsys.readouterr().out
    assert "ALL REQUIRED CHECKS PASS" in out


def test_doctor_never_prints_secrets(monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "SUPERSECRET123")
    doctor.run(dry_run=True)
    assert "SUPERSECRET123" not in capsys.readouterr().out


def test_cli_parses_dry_run_both_positions():
    p = build_parser()
    assert p.parse_args(["--dry-run", "doctor"]).dry_run is True
    assert p.parse_args(["doctor", "--dry-run"]).dry_run is True
    assert p.parse_args(["doctor"]).dry_run is False


def test_cli_doctor_exit_code():
    assert main(["--dry-run", "doctor"]) == 0
