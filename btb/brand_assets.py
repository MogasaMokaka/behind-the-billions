"""Phase Polish 2 Step 9 — Detective Buck brand identity: bug_head, intro/outro, channel assets."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from . import config as C
from . import tracking as TR
from .render import easing as E
from .render.compose import place
from .render.layers import cutout, mascot_image, navy_background
from .render.motion import layer_motion
from .render.text import fit_font, font, render_lines, render_text, wrap

BUG_HEAD_PATH = C.MASCOT_DIR / "bug_head.png"
INTRO_DURATION_S = 2.5
OUTRO_DURATION_S = 6.0


def _head_crop(im: Image.Image) -> Image.Image:
    """Crop the upper ~56% (hat + face) of a detective pose into a centered square."""
    w, h = im.size
    side = min(w, int(round(h * 0.58)))
    cx = w // 2
    x1 = max(0, cx - side // 2)
    y1 = 0
    return im.crop((x1, y1, min(w, x1 + side), min(h, y1 + side)))


def _circular_badge(head_rgba: Image.Image, size: int, ring_px: int = 8) -> Image.Image:
    """Place detective head inside a navy circle with a crisp white ring."""
    navy = C.rgb("navy")
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    # White outer ring + navy circle fill
    d.ellipse([0, 0, size - 1, size - 1], fill=(255, 255, 255, 255))
    d.ellipse([ring_px, ring_px, size - 1 - ring_px, size - 1 - ring_px], fill=navy + (255,))

    inner = size - ring_px * 2 - 4
    scale = (inner * 0.92) / max(1, max(head_rgba.width, head_rgba.height))
    h_res = head_rgba.resize(
        (max(1, int(round(head_rgba.width * scale))), max(1, int(round(head_rgba.height * scale)))),
        Image.LANCZOS,
    )
    # Clip head cleanly to the inner circle
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([ring_px, ring_px, size - 1 - ring_px, size - 1 - ring_px], fill=255)
    head_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    hx = (size - h_res.width) // 2
    hy = ring_px + max(2, (inner - h_res.height) // 2)
    head_layer.alpha_composite(h_res, (hx, hy))
    out.paste(head_layer, (0, 0), mask)
    return out


def ensure_bug_head(out_path: Path | None = None, size: int = 256) -> Path:
    """Create `assets/mascot/bug_head.png` from `pose_neutral.png` (circular crop + white ring)."""
    dest = out_path or BUG_HEAD_PATH
    if dest.is_file():
        return dest
    src = C.MASCOT_DIR / "pose_neutral.png"
    if not src.is_file():
        cands = sorted(C.MASCOT_DIR.glob("pose_*.png")) if C.MASCOT_DIR.is_dir() else []
        if not cands:
            raise FileNotFoundError("No mascot pose found in assets/mascot/")
        src = cands[0]
    cut, _ = cutout(src, C.ROOT / "data" / "cutouts")
    head = _head_crop(cut)
    badge = _circular_badge(head, size=size, ring_px=max(6, size // 28))
    dest.parent.mkdir(parents=True, exist_ok=True)
    badge.save(dest, format="PNG")
    return dest


def export_channel_brand_assets(out_dir: Path | None = None) -> dict[str, Path]:
    """Export avatar_800, banner_2560x1440, telegram_avatar_640, watermark_150 into `out/brand/`."""
    dest_dir = out_dir or (C.ROOT / "out" / "brand")
    dest_dir.mkdir(parents=True, exist_ok=True)

    src = C.MASCOT_DIR / "pose_smug.png"
    if not src.is_file():
        src = C.MASCOT_DIR / "pose_neutral.png"
    cut, _ = cutout(src, C.ROOT / "data" / "cutouts")
    head = _head_crop(cut)

    # 1. avatar_800.png (circle-safe navy + detective head)
    av_path = dest_dir / "avatar_800.png"
    av = Image.new("RGB", (800, 800), C.rgb("navy"))
    av_badge = _circular_badge(head, size=720, ring_px=18)
    av.paste(av_badge, (40, 40), av_badge)
    av.save(av_path, format="PNG")

    # 2. telegram_avatar_640.png
    tg_path = dest_dir / "telegram_avatar_640.png"
    av.resize((640, 640), Image.LANCZOS).save(tg_path, format="PNG")

    # 3. watermark_150.png (transparent circle badge for YouTube Studio)
    wm_path = dest_dir / "watermark_150.png"
    wm = _circular_badge(head, size=150, ring_px=6)
    wm.save(wm_path, format="PNG")

    # 4. banner_2560x1440.png (key content strictly inside centered 1546x423 safe area)
    bn_path = dest_dir / "banner_2560x1440.png"
    BW, BH = 2560, 1440
    banner = navy_background(BW, BH)
    d = ImageDraw.Draw(banner)
    # Safe area bounds: x in [507..2053], y in [508..931]
    sx1, sy1, sx2, sy2 = (BW - 1546) // 2, (BH - 423) // 2, (BW + 1546) // 2, (BH + 423) // 2
    d.rounded_rectangle([sx1 + 12, sy1 + 12, sx2 - 12, sy2 - 12], radius=28,
                        fill=C.rgb("navy_light"), outline=C.rgb("gold"), width=6)

    # Detective inside left side of safe area
    dh = 360
    dw = int(cut.width * dh / max(1, cut.height))
    det = cut.resize((dw, dh), Image.LANCZOS)
    banner.paste(det, (sx1 + 60, sy2 - 16 - dh), det)

    # Title + tagline inside safe area right of detective
    tx = sx1 + 60 + dw + 48
    t_img = render_text("BEHIND THE BILLIONS", font("title", 86), C.rgb("white"), stroke=6, stroke_fill=(0, 0, 0))
    banner.paste(t_img, (tx, sy1 + 92), t_img)
    sub_img = render_text("How companies really make money", font("title_bold", 48), C.rgb("gold"), stroke=3, stroke_fill=(0, 0, 0))
    banner.paste(sub_img, (tx, sy1 + 216), sub_img)
    m_name = str(C.brand().get("mascot", {}).get("name", "")).strip()
    if m_name:
        tag_img = render_text(f"Featuring {m_name}", font("label_semibold", 30), (210, 222, 238))
        banner.paste(tag_img, (tx, sy1 + 302), tag_img)

    banner.save(bn_path, format="PNG")
    ensure_bug_head()
    v2 = export_brand_kit_v2(dest_dir, head=head, cut=cut)
    return {
        "avatar_800": av_path,
        "banner_2560x1440": bn_path,
        "telegram_avatar_640": tg_path,
        "watermark_150": wm_path,
        "bug_head": BUG_HEAD_PATH,
        **v2,
    }


def _circle_safe_avatar(head: Image.Image, size: int) -> Image.Image:
    """Place Buck head fully inside central 80% circle on navy background (no white ring touching edge)."""
    img = Image.new("RGB", (size, size), C.rgb("navy"))
    inner = int(round(size * 0.72))
    scale = min(inner / max(1, head.width), inner / max(1, head.height))
    hw, hh = max(1, int(round(head.width * scale))), max(1, int(round(head.height * scale)))
    h_res = head.resize((hw, hh), Image.LANCZOS)
    img.paste(h_res, ((size - hw) // 2, (size - hh) // 2), h_res)
    return img


def export_brand_kit_v2(
    out_dir: Path | None = None,
    *,
    head: Image.Image | None = None,
    cut: Image.Image | None = None,
) -> dict[str, Path]:
    """Export Brand kit v2 (6 files) into `out/brand/` (keeps v1 files untouched)."""
    dest_dir = out_dir or (C.ROOT / "out" / "brand")
    dest_dir.mkdir(parents=True, exist_ok=True)
    if cut is None or head is None:
        src = C.MASCOT_DIR / "pose_smug.png"
        if not src.is_file():
            src = C.MASCOT_DIR / "pose_neutral.png"
        cut, _ = cutout(src, C.ROOT / "data" / "cutouts")
        head = _head_crop(cut)

    # 1. youtube_banner_2560x1440.png
    yt_bn = dest_dir / "youtube_banner_2560x1440.png"
    BW, BH = 2560, 1440
    banner = navy_background(BW, BH)
    d = ImageDraw.Draw(banner)
    sx1, sy1, sx2, sy2 = (BW - 1546) // 2, (BH - 423) // 2, (BW + 1546) // 2, (BH + 423) // 2

    # Decorative faint chart & magnifier doodles on left outside safe zone (desktop/TV)
    faint = (28, 58, 102)
    bars_x = 110
    for idx, bh in enumerate((90, 145, 210, 290)):
        bx = bars_x + idx * 72
        d.rounded_rectangle([bx, sy2 - bh, bx + 48, sy2], radius=8, outline=faint, width=4)
    d.ellipse([130, sy1 - 240, 310, sy1 - 60], outline=faint, width=8)
    d.line([285, sy1 - 85, 375, sy1 + 5], fill=faint, width=12)

    # Decorative larger Buck (pose_investigating) on right outside safe zone (desktop/TV)
    inv_src = C.MASCOT_DIR / "pose_investigating.png"
    if inv_src.is_file():
        inv_cut, _ = cutout(inv_src, C.ROOT / "data" / "cutouts")
        ih = 560
        iw = int(inv_cut.width * ih / max(1, inv_cut.height))
        inv_res = inv_cut.resize((iw, ih), Image.LANCZOS)
        banner.paste(inv_res, (sx2 + 40, sy2 - ih + 120), inv_res)

    # Safe area card (1546x423)
    d.rounded_rectangle([sx1 + 12, sy1 + 12, sx2 - 12, sy2 - 12], radius=28,
                        fill=C.rgb("navy_light"), outline=C.rgb("gold"), width=6)
    dh = 350
    dw = int(cut.width * dh / max(1, cut.height))
    det = cut.resize((dw, dh), Image.LANCZOS)
    banner.paste(det, (sx1 + 56, sy2 - 16 - dh), det)

    tx = sx1 + 56 + dw + 46
    t_img = render_text("BEHIND THE BILLIONS", font("title", 84), C.rgb("white"), stroke=6, stroke_fill=(0, 0, 0))
    banner.paste(t_img, (tx, sy1 + 66), t_img)
    sub_img = render_text("How companies really make money", font("title_bold", 46), C.rgb("gold"), stroke=3, stroke_fill=(0, 0, 0))
    banner.paste(sub_img, (tx, sy1 + 186), sub_img)
    wk_img = render_text("New case every week", font("label_semibold", 36), (225, 234, 246))
    banner.paste(wk_img, (tx, sy1 + 276), wk_img)
    banner.save(yt_bn, format="PNG")

    # 2. youtube_profile_800.png (circle-safe: face fully inside central 80%, no white ring touching edge)
    yt_prof = dest_dir / "youtube_profile_800.png"
    _circle_safe_avatar(head, 800).save(yt_prof, format="PNG")

    # 3. youtube_watermark_150.png (transparent PNG, Buck head)
    yt_wm = dest_dir / "youtube_watermark_150.png"
    wm = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
    ws = min(136 / max(1, head.width), 136 / max(1, head.height))
    wh_res = head.resize((max(1, int(head.width * ws)), max(1, int(head.height * ws))), Image.LANCZOS)
    wm.alpha_composite(wh_res, ((150 - wh_res.width) // 2, (150 - wh_res.height) // 2))
    wm.save(yt_wm, format="PNG")

    # 4 & 5. telegram_channel_640.png & telegram_bot_512.png
    tg_ch = dest_dir / "telegram_channel_640.png"
    _circle_safe_avatar(head, 640).save(tg_ch, format="PNG")
    tg_bot = dest_dir / "telegram_bot_512.png"
    _circle_safe_avatar(head, 512).save(tg_bot, format="PNG")

    # 6. thumbnail_template_1280x720.png (empty layout guide: text, Buck, object, logo corner)
    tt_path = dest_dir / "thumbnail_template_1280x720.png"
    tt = navy_background(1280, 720)
    td = ImageDraw.Draw(tt)
    zones = [
        ([40, 40, 760, 230], C.rgb("gold"), "TEXT ZONE (2-4 words, top-left)"),
        ([780, 40, 1240, 680], (34, 197, 94), "BUCK ZONE (right)"),
        ([40, 260, 560, 680], (255, 255, 255), "OBJECT ZONE (bottom-left)"),
        ([580, 520, 760, 680], (239, 68, 68), "LOGO CORNER"),
    ]
    zf = font("label_semibold", 24)
    for box, col, lbl in zones:
        td.rounded_rectangle(box, radius=18, outline=col, width=4)
        l_img = render_text(lbl, zf, col)
        tt.paste(l_img, (box[0] + 18, box[1] + 18), l_img)
    tt.save(tt_path, format="PNG")

    return {
        "youtube_banner_2560x1440": yt_bn,
        "youtube_profile_800": yt_prof,
        "youtube_watermark_150": yt_wm,
        "telegram_channel_640": tg_ch,
        "telegram_bot_512": tg_bot,
        "thumbnail_template_1280x720": tt_path,
    }


def next_episode_number(proj) -> int:
    ep = proj.data.get("episode")
    if isinstance(ep, int) and ep > 0:
        return ep
    try:
        return len(TR.read_rows()) + 1
    except Exception:
        return 1


def _rubber_stamp(label: str, target_w: int, s: float, angle: float = -8.0) -> Image.Image:
    """Create a big red rubber-stamp image (~target_w wide, rotated -8 deg, subtle ink texture)."""
    import numpy as np

    red = C.rgb("red")
    # Pick font size so stamp width hits ~target_w
    sz = max(36, int(round(78 * s)))
    f = font("title", sz)
    txt = render_text(label, f, red, stroke=0)
    pad_x, pad_y = int(round(26 * s)), int(round(16 * s))
    sw, sh = txt.width + pad_x * 2, txt.height + pad_y * 2
    stamp = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    bw = max(6, int(round(10 * s)))
    sd.rounded_rectangle([bw // 2, bw // 2, sw - bw // 2 - 1, sh - bw // 2 - 1],
                         radius=int(round(16 * s)), outline=red + (245,), width=bw)
    stamp.alpha_composite(txt, (pad_x, pad_y))

    # Subtle deterministic ink-texture grain (rubber-stamp look)
    rng = np.random.default_rng(42)
    arr = np.asarray(stamp).copy()
    speckle = rng.random((sh, sw)) < 0.08
    arr[speckle, 3] = (arr[speckle, 3] * 0.55).astype(np.uint8)
    stamp = Image.fromarray(arr)

    # Scale to target_w before rotation
    if stamp.width > 0 and target_w > 0:
        sc = target_w / stamp.width
        stamp = stamp.resize((max(1, int(round(stamp.width * sc))), max(1, int(round(stamp.height * sc)))), Image.LANCZOS)
    return stamp.rotate(angle, expand=True, resample=Image.BICUBIC)


def _next_case_title(proj) -> str:
    """Pick actual next topic title: per-project packaging.json['next_case'] FIRST (so old episodes
    never change), then config/next_case.yaml, then unused data/topics.json. Never folder names or tests."""
    # 1. Per-project packaging.json explicit next_case (locks old episodes)
    pkg_p = proj.dir / "packaging.json"
    if pkg_p.is_file():
        try:
            pkg = json.loads(pkg_p.read_text(encoding="utf-8"))
            if pkg.get("next_case"):
                return str(pkg["next_case"]).strip()
        except Exception:
            pass
    # 2. Global config/next_case.yaml
    nc_p = C.CONFIG_DIR / "next_case.yaml"
    if nc_p.is_file():
        try:
            import yaml
            nc = yaml.safe_load(nc_p.read_text(encoding="utf-8")) or {}
            if nc.get("title"):
                return str(nc["title"]).strip()
        except Exception:
            pass
    # 3. First unused item in data/topics.json (excluding current slug and test projects)
    tp = C.ROOT / "data" / "topics.json"
    if tp.is_file():
        try:
            td = json.loads(tp.read_text(encoding="utf-8"))
            for t in td.get("topics", []):
                tslug = str(t.get("slug") or "")
                if tslug != proj.slug and t.get("title") and "test" not in tslug.lower() and "pilot" not in tslug.lower():
                    return str(t["title"]).strip()
        except Exception:
            pass
    return "New case every week"


def draw_case_intro_frame(proj, W: int, H: int, t: float, dur: float = INTRO_DURATION_S) -> Image.Image:
    """Render 2-3 s cinematic Case-file intro: Buck left, big red CASE #NNN stamp (-8 deg), >=72px title, no tiny text."""
    s = H / 1080.0
    frame = navy_background(W, H)

    # Detective Buck large on the left (finishes entrance within 0.35s)
    m_img, _ = mascot_image(proj, "mascot/pose_investigating.png")
    mh = int(H * 0.86)
    mw = int(m_img.width * mh / max(1, m_img.height))
    m_res = m_img.resize((mw, mh), Image.LANCZOS)
    xf_m = layer_motion("slide_in_left", min(t * 1.5, dur), W, H, delay=0.0, idle_float=True)
    place(frame, m_res, W * 0.22, H * 1.02, xf_m, anchor="bottom")

    # Right side: big red rubber-stamp CASE #NNN (~26% of frame width, rotated -8 deg, scale 1.3 -> 1.0)
    ep = next_episode_number(proj)
    stamp = _rubber_stamp(f"CASE #{ep:03d}", target_w=int(round(W * 0.26)), s=s, angle=-8.0)
    p = E.ease_out_cubic(min(1.0, max(0.0, t - 0.10) / 0.28))
    sc = 1.30 - 0.30 * p
    st_s = stamp.resize((max(1, int(stamp.width * sc)), max(1, int(stamp.height * sc))), Image.BILINEAR)
    place(frame, st_s, W * 0.67, H * 0.24)

    # Episode title in Montserrat ExtraBold: auto-shrink font to fit cleanly within 2 lines (never cut words)
    title = str(proj.data.get("title") or proj.slug)
    max_tw = int(W * 0.52)
    tf = font("title", int(round(86 * s)))
    tlines = wrap(title, tf, max_tw)
    for sz in (86, 78, 72, 66, 60, 54, 48):
        cand_f = font("title", int(round(sz * s)))
        cand_lines = wrap(title, cand_f, max_tw)
        if len(cand_lines) <= 2:
            tf, tlines = cand_f, cand_lines
            break
    else:
        tf = font("title", int(round(46 * s)))
        tlines = wrap(title, tf, max_tw)
    t_img = render_lines(tlines, tf, C.rgb("white"), stroke=int(round(5 * s)), stroke_fill=(0, 0, 0),
                         shadow=int(round(6 * s)), align="left")
    frame.paste(t_img, (int(W * 0.44), int(H * 0.45)), t_img)
    return frame


def draw_case_outro_frame(proj, W: int, H: int, t: float, dur: float = OUTRO_DURATION_S) -> Image.Image:
    """Render 5-8 s cinematic 'Case closed' outro: Buck left, big red stamp, >=56px Next case, right 40% clear."""
    s = H / 1080.0
    frame = navy_background(W, H)

    # Detective Buck pose_smug large on left (strictly inside left 60%)
    m_img, _ = mascot_image(proj, "mascot/pose_smug.png")
    mh = int(H * 0.74)
    mw = int(m_img.width * mh / max(1, m_img.height))
    m_res = m_img.resize((mw, mh), Image.LANCZOS)
    xf_m = layer_motion("slide_in_left", min(t * 1.5, dur), W, H, delay=0.0, idle_float=True)
    place(frame, m_res, W * 0.16, H * 1.02, xf_m, anchor="bottom")

    # Big red rubber-stamp CASE #NNN CLOSED (~22% frame width, rotated -8 deg, strictly x < 0.58*W)
    ep = next_episode_number(proj)
    stamp = _rubber_stamp(f"CASE #{ep:03d} CLOSED", target_w=int(round(W * 0.24)), s=s, angle=-8.0)
    p = E.ease_out_cubic(min(1.0, t / 0.30))
    sc = 1.30 - 0.30 * p
    st_s = stamp.resize((max(1, int(stamp.width * sc)), max(1, int(stamp.height * sc))), Image.BILINEAR)
    place(frame, st_s, W * 0.41, H * 0.22)

    # "Next case:" + actual next topic title (>= 56 px at 1080p, strictly inside left 60%)
    next_title = _next_case_title(proj)
    lbl = render_text("Next case:", font("title", int(round(56 * s))), C.rgb("gold"),
                      stroke=int(round(4 * s)), stroke_fill=(0, 0, 0))
    frame.paste(lbl, (int(W * 0.29), int(H * 0.39)), lbl)

    nf = font("title_bold", int(round(56 * s)))
    nlines = wrap(next_title, nf, int(W * 0.29))[:3]
    n_img = render_lines(nlines, nf, C.rgb("white"), stroke=int(round(4 * s)), stroke_fill=(0, 0, 0), align="left")
    frame.paste(n_img, (int(W * 0.29), int(H * 0.48)), n_img)

    # Right 40% (x >= 0.60 * W) stays completely clear for YouTube end-screen elements
    return frame


def inject_brand_bookends(
    proj,
    scenes: list[dict],
    timings: list[dict],
    voice,
    captions=None,
    sr: int = 48000,
) -> tuple[list[dict], list[dict], Any]:
    """For multi-section long videos: hook -> Case-file intro (replaces duplicate title card) ... -> Case closed outro."""
    import numpy as np

    if proj.data.get("format", "long") != "long" or len(proj.sections) < 2 or not scenes:
        return scenes, timings, voice
    if any(sc.get("type") == "case_intro" for sc in scenes):
        return scenes, timings, voice

    first_sid = proj.sections[0]["id"]
    hook_last_idx = -1
    for i, sc in enumerate(scenes):
        if sc.get("section") == first_sid:
            hook_last_idx = i

    new_scenes = list(scenes)
    new_timings = [dict(tm) for tm in timings]
    new_voice = voice

    # 1. Replace duplicate title card right after Hook if present, else insert 2.5s Case-file intro
    if 0 <= hook_last_idx < len(new_scenes):
        nxt_idx = hook_last_idx + 1
        # Check if the last scene of Hook or first scene of section 2 is a title card -> replace it in place!
        if new_scenes[hook_last_idx].get("type") == "title" and hook_last_idx > 0:
            new_scenes[hook_last_idx] = {
                "id": "sc_case_intro",
                "section": first_sid,
                "line": new_scenes[hook_last_idx].get("line", ""),
                "type": "case_intro",
                "motion": "none",
                "sfx": "ding",
                "transition": "cut",
            }
        elif nxt_idx < len(new_scenes) and new_scenes[nxt_idx].get("type") == "title":
            new_scenes[nxt_idx] = {
                "id": "sc_case_intro",
                "section": new_scenes[nxt_idx].get("section", first_sid),
                "line": new_scenes[nxt_idx].get("line", ""),
                "type": "case_intro",
                "motion": "none",
                "sfx": "ding",
                "transition": "cut",
            }
        elif nxt_idx < len(new_scenes):
            split_t = float(new_timings[hook_last_idx]["end"])
            intro_dur = INTRO_DURATION_S
            intro_sc = {
                "id": "sc_case_intro",
                "section": first_sid,
                "line": "",
                "type": "case_intro",
                "motion": "none",
                "sfx": "ding",
                "transition": "cut",
            }
            intro_tm = {"id": "sc_case_intro", "start": round(split_t, 3), "end": round(split_t + intro_dur, 3)}
            new_scenes.insert(nxt_idx, intro_sc)
            shifted = [dict(tm) for tm in new_timings[:nxt_idx]] + [intro_tm]
            for tm in new_timings[nxt_idx:]:
                shifted.append({
                    "id": tm["id"],
                    "start": round(float(tm["start"]) + intro_dur, 3),
                    "end": round(float(tm["end"]) + intro_dur, 3),
                })
            new_timings = shifted
            if new_voice is not None and len(new_voice) > 0:
                idx_samp = min(len(new_voice), max(0, int(round(split_t * sr))))
                gap = np.zeros(int(round(intro_dur * sr)), dtype=np.float32)
                new_voice = np.concatenate([new_voice[:idx_samp], gap, new_voice[idx_samp:]])
            if captions is not None and hasattr(captions, "shift_after"):
                captions.shift_after(split_t, intro_dur)

    # 2. Replace trailing subscribe/outro title card or append 6.0s Case-closed outro
    last_sc = new_scenes[-1]
    last_txt = (str(last_sc.get("text", "")) + " " + str(last_sc.get("line", ""))).lower()
    is_old_outro = last_sc.get("type") == "title" and any(k in last_txt for k in ("subscribe", "behind the billions"))
    if is_old_outro:
        st_t = float(new_timings[-1]["start"])
        new_scenes[-1] = {
            "id": "sc_case_outro",
            "section": last_sc.get("section", proj.sections[-1]["id"]),
            "line": last_sc.get("line", ""),
            "type": "case_outro",
            "motion": "none",
            "sfx": "ding",
            "transition": "cut",
        }
        new_timings[-1] = {"id": "sc_case_outro", "start": round(st_t, 3), "end": round(max(float(new_timings[-1]["end"]), st_t + OUTRO_DURATION_S), 3)}
    else:
        end_t = float(new_timings[-1]["end"])
        new_scenes.append({
            "id": "sc_case_outro",
            "section": proj.sections[-1]["id"],
            "line": "",
            "type": "case_outro",
            "motion": "none",
            "sfx": "ding",
            "transition": "cut",
        })
        new_timings.append({"id": "sc_case_outro", "start": round(end_t, 3), "end": round(end_t + OUTRO_DURATION_S, 3)})

    return new_scenes, new_timings, new_voice
