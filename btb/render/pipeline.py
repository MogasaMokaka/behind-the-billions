"""Render pipeline: validate scenes.json -> plan -> audio -> frames -> H.264/AAC MP4."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import config as C
from .. import gates as GATES
from .. import media
from .. import scenes as S
from .. import timing as TM
from ..audio import io as AIO
from ..audio import mix as MIX
from ..audio import tts as TTS
from . import engine


def _section_audio_paths(proj: S.Project) -> list[Path] | None:
    """Return ordered section audio files if every section has an existing audio file."""
    paths: list[Path] = []
    for sec in proj.sections:
        rel = sec.get("audio")
        if not rel:
            return None
        p = proj.dir / rel
        if not p.is_file():
            return None
        paths.append(p)
    return paths if paths else None


def _hook_duration(proj: S.Project, timings: list[dict]) -> float:
    if not proj.sections or not timings:
        return 0.0
    first_sid = proj.sections[0]["id"]
    hook_ends = [tm["end"] for sc, tm in zip(proj.scenes, timings) if sc.get("section") == first_sid]
    return max(hook_ends) if hook_ends else 0.0


def _resolve_video_settings(fmt: str, preview: bool, size: tuple[int, int] | None, fps: int | None) -> tuple[int, int, int, str, int]:
    b = C.brand()
    if fmt == "short":
        v = b["video"]["short"]
        w, h = (v["width"] // 2, v["height"] // 2) if preview else (v["width"], v["height"])
        f = v["fps"]
    elif preview:
        v = b["video"]["preview"]
        w, h, f = v["width"], v["height"], v["fps"]
    else:
        v = b["video"]["long"]
        w, h, f = v["width"], v["height"], v["fps"]
    if size is not None:
        w, h = size
    if fps is not None:
        f = fps
    enc = b["encoding"]["preview" if preview else "final"]
    return w, h, f, enc["preset"], int(enc["crf"])


def _output_path(proj: S.Project, preview: bool, is_tts: bool, out_path: Path | None) -> Path:
    if out_path is not None:
        return Path(out_path)
    parts = [proj.slug]
    if preview:
        parts.append("preview")
    if is_tts and C.voice_mode() != "ai":
        parts.append("TTS")
    return proj.out / ("_".join(parts) + ".mp4")


def _build_plan(proj: S.Project, timings: list[dict], timing_source: str, audio_mode: str,
                preview: bool, W: int, H: int, fps: int, out_file: Path) -> dict:
    b = C.brand()
    warnings: list[str] = []
    hook_max = float(b["timing"].get("hook_max_seconds", 8))
    hook_dur = _hook_duration(proj, timings)
    if hook_dur > hook_max:
        warnings.append(f"Hook section lasts {hook_dur:.1f}s (target <= {hook_max:.0f}s)")
    long_scenes = [tm["id"] for tm in timings if (tm["end"] - tm["start"]) > 5.5]
    if long_scenes:
        warnings.append(f"Scenes > 5.5s (auto mid-scene zoom applied): {', '.join(long_scenes)}")
    if proj.missing_assets:
        warnings.append(f"{len(proj.missing_assets)} missing asset(s) will render as branded placeholders")
    warnings.extend(S.validate_warnings(proj.data))

    total = round(timings[-1]["end"], 3) if timings else 0.0
    plan = {
        "slug": proj.slug,
        "title": proj.data["title"],
        "format": proj.data.get("format", "long"),
        "preview": preview,
        "resolution": [W, H],
        "fps": fps,
        "audio_mode": audio_mode,
        "timing_source": timing_source,
        "total_seconds": total,
        "hook_seconds": round(hook_dur, 3),
        "scene_count": len(proj.scenes),
        "missing_assets": list(proj.missing_assets),
        "warnings": warnings,
        "output": str(out_file),
        "scenes": [
            {
                "id": sc["id"],
                "section": sc["section"],
                "type": sc["type"],
                "motion": sc.get("motion", "none"),
                "sfx": sc.get("sfx", "none"),
                "start": tm["start"],
                "end": tm["end"],
                "duration": round(tm["end"] - tm["start"], 3),
            }
            for sc, tm in zip(proj.scenes, timings)
        ],
    }
    return plan


def prepare(slug: str, preview: bool = False, force_tts: bool = False, out_path: Path | None = None,
            size: tuple[int, int] | None = None, fps: int | None = None,
            root: Path | None = None) -> tuple[S.Project, list[dict], dict]:
    """Validate project, write missing_assets.txt and build/plan.json."""
    proj = S.load_project(slug, root=root)
    proj.build.mkdir(parents=True, exist_ok=True)
    S.write_missing(proj)

    timings, timing_source = TM.compute_timings(proj.scenes, proj.build / "timings.json")
    voice_wav = proj.build / "voice.wav"
    sec_audio = _section_audio_paths(proj)

    if not force_tts and voice_wav.is_file():
        audio_mode = "voice"
    elif not force_tts and sec_audio is not None:
        audio_mode = "sections"
    else:
        audio_mode = "tts"

    is_tts = audio_mode == "tts"
    fmt = proj.data.get("format", "long")
    W, H, out_fps, _, _ = _resolve_video_settings(fmt, preview, size, fps)
    out_file = _output_path(proj, preview, is_tts, out_path)
    plan = _build_plan(proj, timings, timing_source, audio_mode, preview, W, H, out_fps, out_file)
    (proj.build / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return proj, timings, plan


def build_tts_timeline(proj: S.Project, sr: int = AIO.SR) -> tuple[np.ndarray, list[dict]]:
    """Synthesize AI narration per scene (per-sentence + section pauses) and build a synced timeline."""
    vc = C.voice_config()
    min_s = float(C.brand()["timing"]["min_scene_seconds"])
    sec_pause = float(vc.get("section_pause_s", 0.6))
    lead = 0.10
    tail = 0.18
    clips: list[np.ndarray] = []
    timings: list[dict] = []
    t = 0.0
    tts_dir = proj.build / "tts"
    prev_sec: str | None = None
    for sc in proj.scenes:
        cur_sec = sc.get("section")
        if prev_sec is not None and cur_sec != prev_sec and sec_pause > 0:
            t += sec_pause
        wav = TTS.synth_sentences_wav(sc["line"], tts_dir, sr=sr)
        dur = max(min_s, len(wav) / sr + lead + tail)
        timings.append({"id": sc["id"], "start": round(t, 3), "end": round(t + dur, 3)})
        clips.append(wav)
        t += dur
        prev_sec = cur_sec
    total_n = int(round(t * sr))
    voice = np.zeros(total_n, dtype=np.float32)
    for tm, wav in zip(timings, clips):
        MIX.place(voice, wav, tm["start"] + lead, 1.0, sr)
    return voice, timings


def _even_words_from_scenes(render_scenes: list[dict], timings: list[dict]) -> list[dict]:
    """Build even word-level timestamps from scene lines when aligned_words.json is unavailable."""
    words: list[dict] = []
    for sc, tm in zip(render_scenes, timings):
        if sc.get("type") in ("case_intro", "case_outro"):
            continue
        line = str(sc.get("line") or "").strip()
        if not line:
            continue
        toks = line.split()
        if not toks:
            continue
        s0 = float(tm["start"]) + 0.08
        s1 = max(s0 + 0.15, float(tm["end"]) - 0.10)
        step = (s1 - s0) / len(toks)
        for idx, tok in enumerate(toks):
            words.append({
                "word": tok,
                "start": round(s0 + idx * step, 3),
                "end": round(s0 + (idx + 1) * step, 3),
            })
    return words


def _load_voice_audio(proj: S.Project, audio_mode: str, sr: int = AIO.SR) -> np.ndarray:
    if audio_mode == "voice":
        return AIO.load(proj.build / "voice.wav", sr)
    sec_paths = _section_audio_paths(proj) or []
    parts = [AIO.load(p, sr) for p in sec_paths]
    if not parts:
        return np.zeros(0, dtype=np.float32)
    gap = np.zeros(int(sr * 0.25), dtype=np.float32)
    out: list[np.ndarray] = []
    for i, p in enumerate(parts):
        if i > 0:
            out.append(gap)
        out.append(p)
    return np.concatenate(out)


def render_project(slug: str, preview: bool = False, dry_run: bool = False, force_tts: bool = False,
                   out_path: Path | None = None, captions=None, size: tuple[int, int] | None = None,
                   fps: int | None = None, root: Path | None = None, quiet: bool = False,
                   use_tts: bool = True, allow_tts: bool = False,
                   allow_unverified: bool = False, allow_missing_images: bool = False) -> dict:
    """Validate, plan, and (unless dry_run) render a project's scenes.json to MP4."""
    proj, timings, plan = prepare(slug, preview=preview, force_tts=force_tts, out_path=out_path,
                                  size=size, fps=fps, root=root)

    if not quiet:
        print(f"Project: {proj.slug} ({plan['scene_count']} scenes, ~{plan['total_seconds']:.1f}s)")
        print(f"  Format: {plan['format']} {plan['resolution'][0]}x{plan['resolution'][1]} @ {plan['fps']} fps"
              f" | audio: {plan['audio_mode']} | timing: {plan['timing_source']}")
        print(f"  Output: {plan['output']}")
        for w in plan["warnings"]:
            print(f"  WARNING: {w}")

    if dry_run:
        if not quiet:
            print(f"Dry-run complete. Plan saved to {proj.build / 'plan.json'}")
        return plan

    # Safety gates before any non-preview final render
    if plan["audio_mode"] == "tts" or force_tts:
        GATES.check_tts_gate(proj, preview=preview, allow_tts=allow_tts, dry_run=dry_run, use_tts=use_tts, step="render")
    GATES.check_facts_gate(proj.dir, step="render", allow_unverified=allow_unverified, dry_run=dry_run, preview=preview)
    if use_tts:
        GATES.check_missing_images_gate(proj, preview=preview, allow_missing_images=allow_missing_images, dry_run=dry_run, step="render")

    fmt = proj.data.get("format", "long")
    W, H, out_fps, preset, crf = _resolve_video_settings(fmt, preview, size, fps)
    audio_mode = plan["audio_mode"]
    out_file = Path(plan["output"])

    if audio_mode == "tts":
        if use_tts:
            if not quiet:
                print("  Synthesizing placeholder TTS narration...")
            voice, timings = build_tts_timeline(proj)
            plan = _build_plan(proj, timings, "tts", audio_mode, preview, W, H, out_fps, out_file)
            (proj.build / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        else:
            voice = np.zeros(0, dtype=np.float32)
    else:
        voice = _load_voice_audio(proj, audio_mode)

    from .. import brand_assets as BA
    render_scenes, timings, voice = BA.inject_brand_bookends(proj, proj.scenes, timings, voice, captions=captions, sr=AIO.SR)

    # Step 1 (PHASE_EP1_FIX): Karaoke captions in EVERY render (preview, AI voice, real voice)
    if captions is None:
        from ..captions import render as CAP_RENDER
        words_path = proj.build / "aligned_words.json"
        cap_words: list[dict] = []
        if words_path.is_file():
            try:
                cap_words = json.loads(words_path.read_text(encoding="utf-8"))
            except Exception:
                cap_words = []
        if not cap_words:
            cap_words = _even_words_from_scenes(render_scenes, timings)
        if cap_words:
            if fmt == "short":
                captions = CAP_RENDER.ShortsCaptions(cap_words, W, H)
            else:
                captions = CAP_RENDER.LongCaptions(cap_words, W, H)

    total_dur = max(timings[-1]["end"] if timings else 0.0, len(voice) / AIO.SR if len(voice) else 0.0)
    if timings and total_dur > timings[-1]["end"]:
        timings[-1]["end"] = round(total_dur, 3)

    sfx_events = [(tm["start"], sc.get("sfx", "none")) for sc, tm in zip(render_scenes, timings)]
    mix_arr, audio_info = MIX.build_mix(total_dur, voice if len(voice) else None, sfx_events)
    mix_wav = proj.build / "mix.wav"
    AIO.save(mix_wav, mix_arr)

    if not quiet:
        print(f"  Rendering {total_dur:.1f}s ({int(round(total_dur * out_fps))} frames)...")
    src = engine.FrameSource(proj, render_scenes, timings, W, H, out_fps, captions=captions)
    rendered = engine.encode(src, mix_wav, out_file, preset=preset, crf=crf, duration=total_dur, quiet=quiet)

    rendered_dur = round(media.duration(rendered), 3)
    plan["total_seconds"] = round(total_dur, 3)
    plan["rendered_duration"] = rendered_dur
    plan["audio_info"] = audio_info
    plan["placeholders_used"] = sorted(src.placeholders)
    (proj.build / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

    if not preview:
        try:
            from .. import orchestrator
            bkp = orchestrator.backup_review(proj.slug, root=root)
            plan["review_backup"] = bkp
        except Exception:
            pass
        try:
            from .. import release as REL
            rpack = REL.build_release_pack(proj.slug, root=root)
            plan["release_pack"] = rpack
        except Exception:
            pass

    if not quiet:
        print(f"  Done: {rendered} ({rendered_dur:.2f}s, {audio_info.get('lufs')} LUFS)")
    return plan
