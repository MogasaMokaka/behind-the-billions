"""Phase 05 — Vertical 9:16 Shorts generator (`btb/shorts/pipeline.py`).

- Picks 3-4 self-contained clips of 30-45 s (using `short_candidate` scenes +
  `shorts_pick.md` Gemini template or deterministic fallback).
- Re-renders vertically (1080x1920) from the same scenes (re-layout, not crop),
  respecting TikTok/Shorts safe zones (bottom ~20%, right ~15%).
- Strong hook frame at t=0 (bold hook pill, no empty fade-in).
- 2.0 s end card ("Full breakdown on the channel" + mascot pointing).
- Cuts matching voice audio with tiny fades (no music clash), overlays ShortsCaptions.
- Exports `out/shorts/<slug>_short1.mp4` ... + `out/shorts/shorts_posting.md`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from .. import config as C
from .. import media
from .. import scenes as S
from .. import timing as TM
from ..audio import io as AIO
from ..audio import mix as MIX
from ..captions import render as CAP_RENDER
from ..gemini import client as GC
from ..gemini import prompts as PR
from ..render import engine
from ..render.compose import place
from ..render.layers import mascot_image, navy_background
from ..render.motion import layer_motion
from ..render.text import fit_font, font, render_lines, render_text, wrap

MIN_SHORT_S = 30.0
MAX_SHORT_S = 45.0
END_CARD_S = 2.0
HOOK_BANNER_S = 2.2


def _scene_timing_map(proj: S.Project) -> tuple[list[dict], dict[str, dict]]:
    timings, _ = TM.compute_timings(proj.scenes, proj.build / "timings.json")
    by_id = {tm["id"]: tm for tm in timings}
    return timings, by_id


def _expand_to_duration(scenes: list[dict], timings: list[dict], start_idx: int,
                        target_min: float = MIN_SHORT_S - END_CARD_S,
                        target_max: float = MAX_SHORT_S - END_CARD_S) -> list[int]:
    """Build a contiguous list of scene indices starting near start_idx whose duration fits [target_min, target_max]."""
    n = len(scenes)
    if n == 0:
        return []
    a = max(0, min(start_idx, n - 1))
    b = a
    while b + 1 < n and (timings[b]["end"] - timings[a]["start"]) < target_min:
        b += 1
    # If we hit the end and it's still under target_min, expand backward
    while a > 0 and (timings[b]["end"] - timings[a]["start"]) < target_min:
        a -= 1
    # Trim from the end if we overshot target_max (keep at least 1 scene)
    while b > a and (timings[b]["end"] - timings[a]["start"]) > target_max:
        b -= 1
    return list(range(a, b + 1))


def validate_shorts_no_overlap(shorts: list[dict[str, Any]], scenes: list[dict[str, Any]] | None = None) -> list[str]:
    """Return errors if any two Shorts overlap in scene_ids or repeat the same key fact_ids."""
    errs: list[str] = []
    fact_by_scene = {
        sc["id"]: set(str(fid) for fid in (sc.get("fact_ids") or []) if str(fid).strip())
        for sc in (scenes or [])
        if isinstance(sc, dict) and sc.get("id")
    }
    seen_scenes: set[str] = set()
    seen_facts: set[str] = set()
    for sh in shorts:
        sid = sh.get("id", "short?")
        sids = set(sh.get("scene_ids") or [])
        overlap_sc = seen_scenes & sids
        if overlap_sc:
            errs.append(f"{sid} overlaps scene_ids with an earlier Short: {sorted(overlap_sc)}")
        seen_scenes |= sids
        sh_facts: set[str] = set()
        for sc_id in sids:
            sh_facts |= fact_by_scene.get(sc_id, set())
        overlap_f = seen_facts & sh_facts
        if overlap_f:
            errs.append(f"{sid} repeats key fact_ids from an earlier Short: {sorted(overlap_f)}")
        seen_facts |= sh_facts
    return errs


def _punchy_hook_from_scene(sc: dict[str, Any], part_idx: int) -> str:
    """Build a crisp <=6-word curiosity hook preserving %, $, ?, !, ,, . symbols."""
    from ..charts.draw import unit_affixes

    if sc.get("type") == "bignumber" and isinstance(sc.get("number"), dict):
        n = sc["number"]
        pre, suf = unit_affixes(str(n.get("unit", "")))
        prefix = n.get("prefix", pre)
        suffix = n.get("suffix", suf)
        val = f"{prefix}{n.get('value', '')}{suffix}"
        lbl = " ".join(str(n.get("label", "")).split()[:3])
        return f"{val} {lbl}?".strip().upper()
    if sc.get("type") == "chart" and isinstance(sc.get("chart"), dict) and sc["chart"].get("title"):
        return " ".join(str(sc["chart"]["title"]).split()[:5]).upper()
    if sc.get("type") == "compare" and isinstance(sc.get("compare"), dict) and sc["compare"].get("title"):
        return " ".join(str(sc["compare"]["title"]).split()[:5]).upper()
    if sc.get("text"):
        words = str(sc["text"]).split()[:5]
        return " ".join(words).upper()
    defaults = ["THE HIDDEN MONEY SECRET?", "WHERE THE PROFIT COMES FROM", "THE REAL BUSINESS MATH", "HOW THIS MODEL WINS"]
    return defaults[(part_idx - 1) % len(defaults)]


def _fallback_pick_shorts(proj: S.Project, timings: list[dict], count: int = 3) -> list[dict[str, Any]]:
    """Deterministically choose 3 self-contained 30-45 s windows (non-overlapping when duration >= 95s)."""
    n = len(proj.scenes)
    if n == 0:
        return []
    total_dur = timings[-1]["end"] if timings else 0.0
    non_overlap = total_dur >= 95.0

    cand_indices = [i for i, sc in enumerate(proj.scenes) if sc.get("short_candidate")]
    if not cand_indices:
        cand_indices = [0, max(0, n // 3), max(0, (2 * n) // 3)]

    shorts: list[dict[str, Any]] = []
    used_indices: set[int] = set()
    next_min_idx = 0

    for i in range(1, count + 1):
        # Pick earliest candidate >= next_min_idx
        if non_overlap:
            avail = [idx for idx in cand_indices if idx >= next_min_idx]
            st_idx = avail[0] if avail else next_min_idx
            if st_idx >= n:
                break
        else:
            step = max(1, len(cand_indices) // count)
            st_idx = cand_indices[min((i - 1) * step, len(cand_indices) - 1)]
            if st_idx in used_indices and st_idx + 1 < n:
                st_idx = min(n - 1, st_idx + 1)

        idxs = _expand_to_duration(proj.scenes, timings, st_idx)
        if non_overlap:
            idxs = [j for j in idxs if j >= next_min_idx]
            if not idxs:
                break
            next_min_idx = idxs[-1] + 1
        used_indices.add(st_idx)

        sc_list = [proj.scenes[j] for j in idxs]
        hook_txt = _punchy_hook_from_scene(sc_list[0], i)
        shorts.append({
            "id": f"short{i}",
            "title": f"{proj.data['title']} — Part {i}",
            "scene_ids": [sc["id"] for sc in sc_list],
            "hook_text": hook_txt,
            "end_card_text": "Full breakdown on the channel",
            "caption": sc_list[0]["line"],
            "hashtags": ["#business", "#economics", "#howcompaniesmakemoney", "#behindthebillions"],
        })
    return shorts


def pick_shorts(slug: str, dry_run: bool = False, root: Path | None = None,
                client: GC.GeminiClient | GC.DryRunClient | None = None) -> dict[str, Any]:
    """Select 3-4 Shorts (30-45 s each) and save `projects/<slug>/shorts.json`."""
    proj = S.load_project(slug, root=root)
    timings, by_id = _scene_timing_map(proj)
    id_to_idx = {sc["id"]: i for i, sc in enumerate(proj.scenes)}

    picked: list[dict[str, Any]] = []
    if not dry_run:
        try:
            cli = client or GC.get_client(dry_run=False)
            scenes_payload = [
                {
                    "id": sc["id"],
                    "section": sc["section"],
                    "line": sc["line"],
                    "short_candidate": bool(sc.get("short_candidate")),
                    "start": by_id[sc["id"]]["start"],
                    "end": by_id[sc["id"]]["end"],
                    "duration": round(by_id[sc["id"]]["end"] - by_id[sc["id"]]["start"], 2),
                }
                for sc in proj.scenes
            ]
            prompt = PR.render_template("shorts_pick", {
                "slug": slug,
                "title": proj.data["title"],
                "scenes_with_timings_json": json.dumps(scenes_payload, indent=2),
            })
            data, _ = cli.generate_json(prompt, step="shorts_pick")
            picked = data.get("shorts", []) or []
        except Exception:
            picked = []

    if not picked:
        picked = _fallback_pick_shorts(proj, timings, count=3)

    # Validate & normalize every Short so its duration (including 2s end card) is strictly 30-45 s
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(picked[:4], start=1):
        sids = [s for s in item.get("scene_ids", []) if s in id_to_idx]
        start_idx = id_to_idx[sids[0]] if sids else 0
        # Check if contiguous and within 28..43s (before adding 2s end card)
        if sids:
            a, b = id_to_idx[sids[0]], id_to_idx[sids[-1]]
            if a > b:
                a, b = b, a
            dur = timings[b]["end"] - timings[a]["start"]
            if (MIN_SHORT_S - END_CARD_S) <= dur <= (MAX_SHORT_S - END_CARD_S):
                idxs = list(range(a, b + 1))
            else:
                idxs = _expand_to_duration(proj.scenes, timings, start_idx)
        else:
            idxs = _expand_to_duration(proj.scenes, timings, start_idx)

        if not idxs:
            continue
        t_start = timings[idxs[0]]["start"]
        t_end = timings[idxs[-1]]["end"]
        body_dur = round(t_end - t_start, 3)
        # If the entire source project is shorter than 28s, pad end card so total >= 30s
        end_card = END_CARD_S if (body_dur + END_CARD_S) >= MIN_SHORT_S else round(MIN_SHORT_S - body_dur, 3)
        total_dur = round(min(MAX_SHORT_S, body_dur + end_card), 3)
        body_dur = round(total_dur - end_card, 3)
        t_end = round(t_start + body_dur, 3)

        normalized.append({
            "id": str(item.get("id") or f"short{idx}"),
            "title": str(item.get("title") or f"{proj.data['title']} — Short {idx}"),
            "scene_ids": [proj.scenes[j]["id"] for j in idxs],
            "start": t_start,
            "end": t_end,
            "body_duration": body_dur,
            "end_card_seconds": end_card,
            "duration": total_dur,
            "hook_text": str(item.get("hook_text") or "HOW IT REALLY WORKS").upper()[:36],
            "end_card_text": str(item.get("end_card_text") or "Full breakdown on the channel"),
            "caption": str(item.get("caption") or proj.scenes[idxs[0]]["line"]),
            "hashtags": list(item.get("hashtags") or ["#business", "#economics", "#behindthebillions"]),
        })

    doc = {"slug": slug, "title": proj.data["title"], "shorts": normalized}
    (proj.dir / "shorts.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return doc


def _build_hook_banner(text: str, W: int, H: int) -> Image.Image:
    """Bold top hook badge inside the vertical safe zone (9-17% H) with Detective Buck head icon."""
    from .. import brand_assets as BA

    max_w = int(W * 0.72)
    f = fit_font(text, "title", max_w - int(W * 0.11), int(W * 0.052), int(W * 0.028))
    txt_img = render_text(text, f, C.rgb("navy"), stroke=0)
    pad_x, pad_y = int(W * 0.028), int(H * 0.011)
    icon = None
    icon_gap = 0
    try:
        bp = BA.ensure_bug_head()
        ih = max(44, min(int(H * 0.062), txt_img.height + pad_y * 2))
        icon = Image.open(bp).convert("RGBA").resize((ih, ih), Image.LANCZOS)
        icon_gap = int(W * 0.018)
    except Exception:
        icon = None

    bw = txt_img.width + pad_x * 2 + (icon.width + icon_gap if icon else 0)
    bh = max(txt_img.height + pad_y * 2, (icon.height + 8 if icon else 0))
    card = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=int(bh * 0.45),
                        fill=C.rgb("gold") + (255,), outline=(0, 0, 0, 255), width=max(3, int(W * 0.005)))
    cur_x = pad_x
    if icon is not None:
        card.alpha_composite(icon, (cur_x, (bh - icon.height) // 2))
        cur_x += icon.width + icon_gap
    card.alpha_composite(txt_img, (cur_x, (bh - txt_img.height) // 2))
    return card


def _build_end_card(proj: S.Project, text: str, W: int, H: int) -> Image.Image:
    """Branded vertical end card with pointing mascot + call-to-action inside safe zones."""
    frame = navy_background(W, H)
    # Keep text cleanly in safe zone (x in [4%, 84%], y in [18%, 45%])
    safe_w = int(W * 0.76)
    f = font("title", int(W * 0.068))
    lines = wrap(text, f, safe_w)
    txt = render_lines(lines, f, C.rgb("white"), stroke=max(4, int(W * 0.007)), stroke_fill=(0, 0, 0), shadow=6)
    place(frame, txt, W * 0.44, H * 0.28)

    sub = render_text("BEHIND THE BILLIONS", font("title", int(W * 0.042)), C.rgb("gold"),
                      stroke=max(3, int(W * 0.005)), stroke_fill=(0, 0, 0))
    place(frame, sub, W * 0.44, H * 0.42)

    m_img, _ = mascot_image(proj, "mascot/pose_pointing.png")
    mh = int(H * 0.34)
    mw = int(m_img.width * mh / m_img.height)
    m_res = m_img.resize((mw, mh), Image.LANCZOS)
    place(frame, m_res, W * 0.44, H * 0.78, anchor="bottom")
    return frame


class ShortFrameSource:
    """Wraps vertical FrameSource with immediate hook banner (t=0) and end card."""

    def __init__(self, proj: S.Project, base_src: engine.FrameSource, body_dur: float,
                 total_dur: float, hook_text: str, end_card_text: str):
        self.W, self.H, self.fps = base_src.W, base_src.H, base_src.fps
        self.total = total_dur
        self.base_src = base_src
        self.body_dur = body_dur
        self.hook_banner = _build_hook_banner(hook_text, self.W, self.H)
        self.end_card = _build_end_card(proj, end_card_text, self.W, self.H)

    def frame(self, t: float) -> Image.Image:
        if t >= self.body_dur:
            return self.end_card.copy()
        img = self.base_src.frame(t)
        if t <= HOOK_BANNER_S:
            # Strong visual hook right on frame 0 in hook_band (2-9.5% H, above 10-62% visual band)
            place(img, self.hook_banner, self.W * 0.50, self.H * 0.056)
        return img


def _slice_audio_with_fades(voice: np.ndarray, start_s: float, dur_s: float,
                            sr: int = AIO.SR, fade_s: float = 0.04) -> np.ndarray:
    n_out = max(1, int(round(dur_s * sr)))
    a = max(0, int(round(start_s * sr)))
    b = min(len(voice), a + n_out)
    seg = np.zeros(n_out, dtype=np.float32)
    if b > a:
        chunk = voice[a:b].copy()
        fn = min(int(round(fade_s * sr)), len(chunk) // 2)
        if fn > 1:
            ramp = np.linspace(0.0, 1.0, fn, dtype=np.float32)
            chunk[:fn] *= ramp
            chunk[-fn:] *= ramp[::-1]
        seg[:len(chunk)] = chunk
    return seg


def _words_for_window(proj: S.Project, t_start: float, t_end: float,
                      sub_scenes: list[dict], sub_timings: list[dict]) -> list[dict]:
    words_path = proj.build / "aligned_words.json"
    if words_path.is_file():
        all_words = json.loads(words_path.read_text(encoding="utf-8"))
        shifted = []
        for w in all_words:
            if w["end"] >= t_start and w["start"] <= t_end:
                st = max(0.0, round(w["start"] - t_start, 3))
                en = max(st + 0.03, round(min(w["end"], t_end) - t_start, 3))
                shifted.append({"word": w["word"], "start": st, "end": en})
        if shifted:
            return shifted
    # Fallback: evenly distribute scene line words across each scene's shifted timing
    out: list[dict] = []
    for sc, tm in zip(sub_scenes, sub_timings):
        toks = [w for w in sc["line"].split() if w]
        if not toks:
            continue
        step = (tm["end"] - tm["start"]) / len(toks)
        for i, tok in enumerate(toks):
            st = round(tm["start"] + i * step, 3)
            en = round(tm["start"] + (i + 1) * step, 3)
            out.append({"word": tok, "start": st, "end": en})
    return out


def _write_posting_md(out_dir: Path, slug: str, title: str, results: list[dict[str, Any]]) -> Path:
    lines = [
        f"# Shorts Posting Guide — {title} (`{slug}`)",
        "",
        "> **IMPORTANT:** When uploading each Short in YouTube Studio, **set the Related Video link to the main long video**.",
        "",
    ]
    for r in results:
        tags = " ".join(r.get("hashtags", []))
        lines.extend([
            f"## {r['id']} — {r['title']} ({r['duration']:.1f}s)",
            f"- **File:** `{Path(r['output']).name}`",
            f"- **Hook:** {r['hook_text']}",
            f"- **Caption:** {r['caption']}",
            f"- **Hashtags:** {tags}",
            "",
        ])
    p = out_dir / "shorts_posting.md"
    p.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return p


def build_shorts_contact_sheet(short_paths: list[Path], out_path: Path,
                               timestamps: tuple[float, ...] = (1.0, 10.0, 20.0)) -> Path | None:
    """Extract frames at 1s, 10s, 20s of each Short and save a contact sheet (`shorts_check.png`)."""
    import subprocess
    from ..audio.io import ffmpeg_exe

    existing = [p for p in short_paths if p.is_file()]
    if not existing:
        return None
    cell_w, cell_h = 270, 480
    pad, lbl_h = 16, 28
    rows = len(existing)
    cols = len(timestamps)
    sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, rows * (cell_h + lbl_h) + (rows + 1) * pad), C.rgb("navy"))
    d = ImageDraw.Draw(sheet)
    lf = font("label_semibold", 18)

    for r, sp in enumerate(existing):
        for c, ts in enumerate(timestamps):
            tmp_png = out_path.parent / f"_frame_{r}_{c}.png"
            cmd = [ffmpeg_exe(), "-y", "-v", "error", "-ss", str(ts), "-i", str(sp),
                   "-frames:v", "1", "-vf", f"scale={cell_w}:{cell_h}", str(tmp_png)]
            subprocess.run(cmd, capture_output=True)
            x = pad + c * (cell_w + pad)
            y = pad + r * (cell_h + lbl_h + pad) + lbl_h
            d.text((x, y - lbl_h + 4), f"{sp.stem.split('_')[-1]} @ {ts:.0f}s", fill=C.rgb("gold"), font=lf)
            if tmp_png.is_file():
                with Image.open(tmp_png) as fim:
                    sheet.paste(fim.convert("RGB"), (x, y))
                tmp_png.unlink(missing_ok=True)
            d.rectangle([x - 1, y - 1, x + cell_w, y + cell_h], outline=C.rgb("gold"), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    return out_path


def generate_shorts(slug: str, dry_run: bool = False, preview: bool = False,
                    root: Path | None = None, quiet: bool = False, repick: bool = False) -> dict[str, Any]:
    """Pick and render 3-4 vertical Shorts (1080x1920) + shorts_posting.md."""
    proj = S.load_project(slug, root=root)
    shorts_file = proj.dir / "shorts.json"
    if not repick and shorts_file.is_file():
        doc = json.loads(shorts_file.read_text(encoding="utf-8"))
    else:
        doc = pick_shorts(slug, dry_run=dry_run, root=root)
    timings, by_id = _scene_timing_map(proj)
    scene_by_id = {sc["id"]: sc for sc in proj.scenes}

    out_dir = proj.out / "shorts"
    out_dir.mkdir(parents=True, exist_ok=True)

    b = C.brand()
    sv = b["video"]["short"]
    W, H = (sv["width"] // 2, sv["height"] // 2) if preview else (sv["width"], sv["height"])
    fps = int(sv["fps"])
    enc = b["encoding"]["preview" if preview else "final"]

    # Load voice audio if available (voice.wav preferred over mix.wav to avoid music clash)
    voice_arr = np.zeros(0, dtype=np.float32)
    if not dry_run:
        if (proj.build / "voice.wav").is_file():
            voice_arr = AIO.load(proj.build / "voice.wav", AIO.SR)
        elif (proj.build / "mix.wav").is_file():
            voice_arr = AIO.load(proj.build / "mix.wav", AIO.SR)

        # Clear stale Shorts MP4s for this mode before rendering the fresh set
        if not dry_run:
            for old_mp4 in out_dir.glob(f"{slug}_short*.mp4"):
                is_prev = "_preview" in old_mp4.stem
                if is_prev == preview:
                    old_mp4.unlink(missing_ok=True)

    results: list[dict[str, Any]] = []
    for item in doc["shorts"]:
        suffix = "_preview" if preview else ""
        out_file = out_dir / f"{slug}_{item['id']}{suffix}.mp4"
        sub_scenes = [dict(scene_by_id[sid]) for sid in item["scene_ids"] if sid in scene_by_id]
        # Step 4: opening scene of a Short is fully drawn from frame 0 (detective + compare/chart/bignumber)
        if sub_scenes:
            sub_scenes[0]["instant_final"] = True
            if sub_scenes[0].get("type") == "chart" and isinstance(sub_scenes[0].get("chart"), dict):
                sub_scenes[0]["chart"] = {**sub_scenes[0]["chart"], "instant_final": True}
        t0 = float(item["start"])
        body_dur = float(item["body_duration"])
        total_dur = float(item["duration"])

        sub_timings = []
        for sc in sub_scenes:
            tm = by_id[sc["id"]]
            st = max(0.0, round(tm["start"] - t0, 3))
            en = min(body_dur, round(tm["end"] - t0, 3))
            if en <= st:
                en = round(st + 0.5, 3)
            sub_timings.append({"id": sc["id"], "start": st, "end": en})

        entry = {
            **item,
            "resolution": [W, H],
            "fps": fps,
            "output": str(out_file),
        }

        if not dry_run:
            words = _words_for_window(proj, t0, t0 + body_dur, sub_scenes, sub_timings)
            caps = CAP_RENDER.ShortsCaptions(words, W, H)
            base_src = engine.FrameSource(proj, sub_scenes, sub_timings, W, H, fps, captions=caps)
            src = ShortFrameSource(proj, base_src, body_dur, total_dur, item["hook_text"], item["end_card_text"])

            seg_voice = _slice_audio_with_fades(voice_arr, t0, total_dur) if len(voice_arr) else None
            sfx_events = [(tm["start"], sc.get("sfx", "none")) for sc, tm in zip(sub_scenes, sub_timings)]
            sfx_events.append((body_dur, "ding"))
            mix_arr, _ = MIX.build_mix(total_dur, seg_voice, sfx_events, music_path=None)
            wav_tmp = proj.build / f"{item['id']}_mix.wav"
            AIO.save(wav_tmp, mix_arr)

            if not quiet:
                print(f"  Rendering {item['id']} ({W}x{H}, {total_dur:.1f}s) -> {out_file.name}")
            engine.encode(src, wav_tmp, out_file, preset=enc["preset"], crf=int(enc["crf"]),
                          duration=total_dur, quiet=quiet)
            entry["rendered_duration"] = round(media.duration(out_file), 3)

        results.append(entry)

    posting_md = _write_posting_md(out_dir, slug, proj.data["title"], results)
    check_sheet = None
    if not dry_run:
        check_sheet = build_shorts_contact_sheet([Path(r["output"]) for r in results], out_dir / "shorts_check.png")
    return {
        "slug": slug,
        "shorts": results,
        "posting_md": str(posting_md),
        "shorts_json": str(proj.dir / "shorts.json"),
        "contact_sheet": str(check_sheet) if check_sheet else "",
    }
