"""`python -m btb pilot <slug>`: clean audio -> align -> captions -> final pilot + review checklist."""
from __future__ import annotations

import json
from pathlib import Path

from . import config as C
from . import gates as GATES
from . import scenes as S
from .audio import clean as CLEAN
from .audio import tts as TTS
from .captions import align as ALIGN
from .captions import render as CAP_RENDER
from .captions import srt as SRT
from .render import pipeline as PIPE


def _real_section_files(proj: S.Project) -> list[tuple[str, Path]] | None:
    files: list[tuple[str, Path]] = []
    for sec in proj.sections:
        rel = sec.get("audio")
        if not rel:
            return None
        p = proj.dir / rel
        if not p.is_file():
            return None
        files.append((sec["id"], p))
    return files if files else None


def _tts_section_files(proj: S.Project) -> list[tuple[str, Path]]:
    tts_dir = proj.build / "tts_sections"
    files: list[tuple[str, Path]] = []
    for sec in proj.sections:
        # Join the exact scene lines in this section so TTS matches the scenes verbatim
        lines = [sc["line"] for sc in proj.scenes if sc["section"] == sec["id"]]
        text = " ".join(lines) if lines else sec["script"]
        mp3 = TTS.synth(text, tts_dir)
        files.append((sec["id"], mp3))
    return files


def write_review_checklist(proj: S.Project, plan: dict, align_res: dict,
                           is_tts: bool, srt_path: Path) -> Path:
    """Write out/pilot_review.md for Jaqcus and Claude."""
    out_file = Path(plan["output"])
    mismatches = align_res.get("mismatches", [])
    audio_info = plan.get("audio_info", {})
    hook_s = plan.get("hook_seconds", 0.0)
    max_scene = max((sc["duration"] for sc in plan.get("scenes", [])), default=0.0)

    lines = [
        f"# Pilot Review Checklist — `{proj.slug}`",
        "",
        f"- **Video file**: `{out_file.name}`",
        f"- **Subtitles**: `{srt_path.name}`",
        f"- **Audio source**: {'TTS placeholder (record real voice using RECORD_ME.md)' if is_tts else 'Real recorded voice'}",
        f"- **Resolution / FPS**: {plan['resolution'][0]}x{plan['resolution'][1]} @ {plan['fps']} fps",
        f"- **Duration**: {plan.get('rendered_duration', plan.get('total_seconds', 0)):.2f} s",
        f"- **Hook length**: {hook_s:.2f} s (target <= 8.0 s)",
        f"- **Longest scene**: {max_scene:.2f} s (scenes > 5.5 s get auto mid-scene punch-in zoom)",
        f"- **Audio loudness**: {audio_info.get('lufs')} LUFS | True peak: {audio_info.get('true_peak_db')} dBTP",
        f"- **Script alignment mismatches (< 0.8)**: {len(mismatches)}",
        "",
        "## Watch-Check Checklist (Jaqcus & Claude)",
        f"- [{'x' if hook_s <= 8.0 else ' '}] Hook lands in the first 8 seconds ({hook_s:.1f} s)",
        "- [ ] Something changes on screen every 3-5 seconds (no static slideshow feel)",
        "- [ ] Captions are 1 line, readable, in sync with voice, and never overlap chart source text",
        "- [ ] Audio is clean, well-balanced with SFX, and comfortable volume (-14 LUFS)",
        "- [ ] Mascot cutouts look clean and animate naturally",
        "- [ ] Numbers and chart labels are clear, rounded on screen, and match `facts.json`",
        "",
        "## Scene Breakdown",
        "| Scene | Section | Type | Start | End | Dur |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    for sc in plan.get("scenes", []):
        lines.append(
            f"| {sc['id']} | {sc['section']} | {sc['type']} | {sc['start']:.2f}s | {sc['end']:.2f}s | {sc['duration']:.2f}s |"
        )
    if mismatches:
        lines.extend(["", "## Alignment Mismatches (Consider Re-recording)"])
        for m in mismatches:
            lines.append(
                f"- **Line {m['line_number']}** (`{m['section_id']}` / `{m['scene_id']}`, ratio {m['match_ratio']}): "
                f"script: \"{m['script']}\" | heard: \"{m['heard']}\""
            )

    review_path = proj.out / "pilot_review.md"
    review_path.parent.mkdir(parents=True, exist_ok=True)
    review_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return review_path


def run_pilot(slug: str, dry_run: bool = False, preview: bool = False, force_tts: bool = False,
              root: Path | None = None, quiet: bool = False, allow_tts: bool = False,
              allow_unverified: bool = False) -> dict:
    """Run the full Phase 02 pilot pipeline: clean -> align -> captions -> render -> review."""
    proj = S.load_project(slug, root=root)
    proj.build.mkdir(parents=True, exist_ok=True)
    proj.out.mkdir(parents=True, exist_ok=True)

    real_files = None if force_tts else _real_section_files(proj)
    is_tts = real_files is None

    parts = [proj.slug, "PILOT"]
    if preview:
        parts.append("preview")
    if is_tts:
        parts.append("TTS")
    out_video = proj.out / ("_".join(parts) + ".mp4")
    srt_path = proj.out / f"{proj.slug}.srt"

    if dry_run:
        _, _, plan = PIPE.prepare(slug, preview=preview, force_tts=is_tts, out_path=out_video, root=root)
        plan["pilot"] = True
        plan["srt"] = str(srt_path)
        plan["review"] = str(proj.out / "pilot_review.md")
        if not quiet:
            print(f"[pilot dry-run] {slug}: audio={'TTS placeholder' if is_tts else 'real sections'}")
            print(f"  Planned video: {out_video}")
            print(f"  Planned SRT:   {srt_path}")
            print(f"  Planned plan:  {proj.build / 'plan.json'}")
        return plan

    if is_tts:
        GATES.check_tts_gate(proj, preview=preview, allow_tts=allow_tts, dry_run=dry_run, step="pilot")
    GATES.check_facts_gate(proj.dir, step="pilot", allow_unverified=allow_unverified, dry_run=dry_run, preview=preview)

    if not quiet:
        print(f"Pilot: {slug} ({'TTS placeholder' if is_tts else 'real voice recordings'})")

    # 1. Gather section audio (real or TTS placeholder)
    section_files = real_files if real_files is not None else _tts_section_files(proj)

    # 2. Clean each section and join into build/voice.wav
    if not quiet:
        print("  1/4 Cleaning and joining section audio...")
    _, section_metas = CLEAN.clean_and_join_sections(section_files, proj.build)

    # 3. Align script words to audio with faster-whisper -> timings.json + mismatch.json
    if not quiet:
        print("  2/4 Aligning script words with faster-whisper...")
    align_res = ALIGN.align_project(proj, section_metas)
    mismatches = align_res["mismatches"]
    if mismatches and not quiet:
        print(f"  WARNING: {len(mismatches)} script line(s) had match ratio < {C.brand()['alignment']['mismatch_threshold']}:")
        for m in mismatches:
            print(f"    - Line {m['line_number']} ({m['section_id']}/{m['scene_id']}, ratio={m['match_ratio']}): "
                  f"script={m['script']!r} | heard={m['heard']!r}")
    elif not quiet:
        print("  Alignment clean: 0 mismatched lines.")

    # 4. Export .srt and prepare caption overlay renderer
    if not quiet:
        print("  3/4 Writing SRT and rendering video with burned-in captions...")
    SRT.write_srt(align_res["words"], srt_path)
    fmt = proj.data.get("format", "long")
    W, H, _, _, _ = PIPE._resolve_video_settings(fmt, preview, None, None)
    caps = CAP_RENDER.LongCaptions(align_res["words"], W, H)

    # 5. Render video using cleaned build/voice.wav + aligned build/timings.json + captions
    plan = PIPE.render_project(
        slug,
        preview=preview,
        dry_run=False,
        force_tts=False,  # use build/voice.wav we just created
        out_path=out_video,
        captions=caps,
        root=root,
        quiet=quiet,
        allow_tts=allow_tts,
        allow_unverified=allow_unverified,
    )

    # 6. Write pilot_review.md
    if not quiet:
        print("  4/4 Writing pilot_review.md...")
    review_path = write_review_checklist(proj, plan, align_res, is_tts=is_tts, srt_path=srt_path)
    plan["srt"] = str(srt_path)
    plan["review"] = str(review_path)
    plan["mismatches"] = mismatches
    (proj.build / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

    if not quiet:
        print(f"Pilot complete!\n  Video:  {out_video}\n  SRT:    {srt_path}\n  Review: {review_path}")
    return plan
