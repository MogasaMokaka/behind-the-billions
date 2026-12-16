"""Monetization safety gates (Phase Polish Step 2).

1. No TTS in final renders: refuses non-preview final renders when any section
   audio is missing unless `--allow-tts` is explicitly passed.
2. Verified-facts gate: refuses final render, `package`, and `/published` when
   any `fact_ids` referenced by scenes is not `verified: true`, unless
   `--allow-unverified` is passed (logged to `build/overrides.log`).
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class SafetyGateError(RuntimeError):
    """Raised when a monetization or factual safety gate blocks an operation."""

    def __init__(
        self,
        message: str,
        *,
        missing_audio: list[str] | None = None,
        unverified_facts: list[dict[str, Any]] | None = None,
    ):
        super().__init__(message)
        self.missing_audio = list(missing_audio or [])
        self.unverified_facts = list(unverified_facts or [])


def log_override(proj_dir: Path, gate: str, step: str, detail: str) -> Path:
    bdir = proj_dir / "build"
    bdir.mkdir(parents=True, exist_ok=True)
    log_path = bdir / "overrides.log"
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    line = f"{ts}\tgate={gate}\tstep={step}\tdetail={detail}\n"
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(line)
    return log_path


def missing_section_audio(proj) -> list[str]:
    """Return missing section audio filenames (e.g. ['s01.m4a', 's02.m4a'])."""
    missing: list[str] = []
    for sec in proj.sections:
        sid = sec.get("id", "s??")
        rel = sec.get("audio") or f"audio/{sid}.m4a"
        p = proj.dir / rel
        if p.is_file():
            continue
        # Also accept any uploaded extension for this section (e.g. s01.mp3 / s01.wav / s01.ogg)
        aud_dir = proj.dir / "audio"
        if aud_dir.is_dir() and any(aud_dir.glob(f"{sid}.*")):
            continue
        missing.append(Path(rel).name)
    return missing


def check_tts_gate(
    proj,
    *,
    preview: bool,
    allow_tts: bool = False,
    dry_run: bool = False,
    use_tts: bool = True,
    step: str = "render",
    voice_mode: str | None = None,
) -> None:
    """Block final (non-preview) renders when real section audio is missing (human voice mode only)."""
    from . import config as C
    mode = (voice_mode or C.voice_mode()).strip().lower()
    if mode == "ai":
        return
    if preview or dry_run or not use_tts:
        return
    # If build/voice.wav exists AND no section audio is missing, real voice is present
    missing = missing_section_audio(proj)
    if not missing:
        return
    if allow_tts:
        log_override(proj.dir, "allow_tts", step, f"missing_audio={','.join(missing)}")
        return
    raise SafetyGateError(
        f"Refusing final {step} with TTS voice — real voice recordings are required for published videos.\n"
        f"Missing section audio in {proj.dir / 'audio'}: {', '.join(missing)}\n"
        f"Record those sections, use `--preview` for a draft, or pass `--allow-tts` to override.",
        missing_audio=missing,
    )


def _load_facts_list(proj_dir: Path) -> list[dict[str, Any]]:
    fp = proj_dir / "facts.json"
    if not fp.is_file():
        return []
    try:
        raw = json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(raw, list):
        return [f for f in raw if isinstance(f, dict)]
    if isinstance(raw, dict):
        return [f for f in raw.get("facts", []) if isinstance(f, dict)]
    return []


def referenced_fact_ids(proj_dir: Path) -> list[str]:
    sp = proj_dir / "scenes.json"
    if not sp.is_file():
        return []
    try:
        data = json.loads(sp.read_text(encoding="utf-8"))
    except Exception:
        return []
    seen: list[str] = []
    for sc in data.get("scenes", []):
        for fid in sc.get("fact_ids") or []:
            s = str(fid).strip()
            if s and s not in seen:
                seen.append(s)
    return seen


def find_unverified_facts(proj_dir: Path) -> list[dict[str, Any]]:
    """Return every fact referenced in scenes.json that is not verified: true."""
    ref_ids = referenced_fact_ids(proj_dir)
    if not ref_ids:
        return []
    facts = _load_facts_list(proj_dir)
    by_id = {str(f.get("id", "")).strip().upper(): f for f in facts if f.get("id")}
    unverified: list[dict[str, Any]] = []
    for fid in ref_ids:
        f = by_id.get(fid.upper())
        if f is None:
            unverified.append({"id": fid, "claim": "(missing from facts.json)", "verified": False})
        elif f.get("verified") is not True:
            unverified.append(f)
    return unverified


def check_facts_gate(
    proj_dir: Path,
    *,
    step: str,
    allow_unverified: bool = False,
    dry_run: bool = False,
    preview: bool = False,
) -> None:
    """Block final render, package, or published when any referenced scene fact is unverified."""
    if dry_run or preview:
        return
    unverified = find_unverified_facts(proj_dir)
    if not unverified:
        return
    ids_str = ", ".join(str(f.get("id", "?")) for f in unverified)
    if allow_unverified:
        log_override(proj_dir, "allow_unverified", step, f"fact_ids={ids_str}")
        return
    lines = [
        f"Refusing {step}: {len(unverified)} fact(s) used in scenes.json are NOT verified:",
    ]
    for f in unverified:
        val = f"{f.get('value', '')} {f.get('unit', '')}".strip()
        lines.append(f"  - {f.get('id')}: {f.get('claim', '')}" + (f" ({val})" if val else ""))
    lines.append("Verify them with `python -m btb facts <slug> --verify FACT_ID` (or in Telegram), or pass `--allow-unverified`.")
    raise SafetyGateError("\n".join(lines), unverified_facts=unverified)


def check_missing_images_gate(
    proj,
    *,
    preview: bool,
    allow_missing_images: bool = False,
    dry_run: bool = False,
    step: str = "render",
) -> None:
    """Block final (non-preview) renders when scene images are missing, unless --allow-missing-images."""
    if preview or dry_run:
        return
    missing_imgs: list[str] = []
    for line in getattr(proj, "missing_assets", []) or []:
        parts = line.split("\t")
        if len(parts) >= 3:
            role, rel = parts[1], parts[2]
            if role != "mascot" and not rel.startswith("mascot/"):
                missing_imgs.append(rel)
    missing_imgs = sorted(set(missing_imgs))
    if not missing_imgs:
        return
    if allow_missing_images:
        log_override(proj.dir, "allow_missing_images", step, f"missing={','.join(missing_imgs)}")
        return
    raise SafetyGateError(
        f"Refusing final {step}: {len(missing_imgs)} scene image(s) are missing: {', '.join(missing_imgs)}\n"
        f"Generate them from image_prompts.md, use `--preview` for a draft, or pass `--allow-missing-images` to override."
    )


def scene_fact_warnings(scenes: list[dict[str, Any]]) -> list[str]:
    """Warn when a chart, bignumber, or compare scene has no `fact_ids`."""
    warns: list[str] = []
    for sc in scenes:
        t = sc.get("type")
        if t in ("chart", "bignumber", "compare"):
            fids = sc.get("fact_ids")
            if not isinstance(fids, list) or not [x for x in fids if str(x).strip()]:
                warns.append(f"scene {sc.get('id', '?')} ({t}) has no fact_ids")
    return warns
