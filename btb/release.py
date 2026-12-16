"""Phase Telegram Release — Release pack builder, schedule.yaml manager, and Telegram channel poster.

Posts thumbnail + 60-75s teaser clip + YouTube link to the Telegram channel when each
scheduled YouTube episode goes live (runs on GitHub Actions every 30 min, even when PC is off).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from . import config as C

RELEASE_DIR = C.ROOT / "release"
SCHEDULE_PATH = RELEASE_DIR / "schedule.yaml"
EAT_TZ = timezone(timedelta(hours=3))  # Africa/Dar_es_Salaam (UTC+3, no DST)

MAX_THUMB_BYTES = 1_000_000      # 1 MB
MAX_TEASER_BYTES = 20_000_000    # 20 MB
MAX_CAPTION_CHARS = 900


def parse_eat_to_utc(date_str: str, time_str: str) -> str:
    """Convert `YYYY-MM-DD` + `HH:MM` in Africa/Dar_es_Salaam (UTC+3) to UTC ISO-8601 string."""
    dt_local = datetime.strptime(f"{date_str.strip()} {time_str.strip()}", "%Y-%m-%d %H:%M")
    dt_eat = dt_local.replace(tzinfo=EAT_TZ)
    return dt_eat.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(ts: str) -> datetime:
    s = str(ts or "").strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def format_utc_as_eat(ts: str) -> str:
    if not ts:
        return "—"
    try:
        dt = parse_utc(ts).astimezone(EAT_TZ)
        return dt.strftime("%Y-%m-%d %H:%M EAT")
    except Exception:
        return str(ts)


# -- Schedule YAML I/O -------------------------------------------------------

def load_schedule(schedule_path: Path | None = None) -> list[dict[str, Any]]:
    p = schedule_path or SCHEDULE_PATH
    if not p.is_file():
        return []
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return [x for x in (data.get("releases") or []) if isinstance(x, dict)]


def save_schedule(entries: list[dict[str, Any]], schedule_path: Path | None = None) -> Path:
    p = schedule_path or SCHEDULE_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        yaml.safe_dump({"releases": entries}, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return p


def upsert_schedule_entry(entry: dict[str, Any], schedule_path: Path | None = None) -> list[dict[str, Any]]:
    entries = load_schedule(schedule_path)
    slug = str(entry["slug"])
    for idx, cur in enumerate(entries):
        if str(cur.get("slug")) == slug:
            merged = dict(cur)
            merged.update(entry)
            entries[idx] = merged
            save_schedule(entries, schedule_path)
            return entries
    entries.append(entry)
    save_schedule(entries, schedule_path)
    return entries


def schedule_release(
    slug: str,
    youtube_url: str,
    date_str: str,
    time_str: str,
    *,
    schedule_path: Path | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Schedule an episode release using Africa/Dar_es_Salaam date/time."""
    url = youtube_url.strip()
    if not re.match(r"^https?://", url, flags=re.IGNORECASE):
        raise ValueError(f"Invalid YouTube URL: {url}")
    publish_utc = parse_eat_to_utc(date_str, time_str)

    # Read case number & title from project packaging/scenes if available
    pdir = (root or C.PROJECTS) / slug
    case_num = 1
    title = slug
    for fname in ("packaging.json", "scenes.json"):
        fp = pdir / fname
        if fp.is_file():
            try:
                d = json.loads(fp.read_text(encoding="utf-8"))
                if isinstance(d.get("episode"), int) and d["episode"] > 0:
                    case_num = d["episode"]
                if d.get("titles"):
                    title = str(d["titles"][0])
                elif d.get("title"):
                    title = str(d["title"])
                break
            except Exception:
                pass

    entry = {
        "slug": slug,
        "case": f"Case #{case_num:03d}",
        "title": title,
        "youtube_url": url,
        "publish_at": publish_utc,
        "status": "scheduled",
        "failures": 0,
    }
    upsert_schedule_entry(entry, schedule_path=schedule_path)
    return entry


def unrelease(slug: str, *, schedule_path: Path | None = None) -> bool:
    entries = load_schedule(schedule_path)
    new_entries = [e for e in entries if str(e.get("slug")) != slug]
    if len(new_entries) == len(entries):
        return False
    save_schedule(new_entries, schedule_path)
    return True


def is_entry_due(entry: dict[str, Any], now_utc: datetime | None = None) -> bool:
    """Strict release rules:
    1. Never post without a valid youtube_url.
    2. Never post before publish_at.
    3. Never post the same slug twice (status must be 'scheduled').
    """
    if str(entry.get("status", "")).strip().lower() != "scheduled":
        return False
    url = str(entry.get("youtube_url") or "").strip()
    if not re.match(r"^https?://", url, flags=re.IGNORECASE):
        return False
    pub_s = str(entry.get("publish_at") or "").strip()
    if not pub_s:
        return False
    try:
        pub_dt = parse_utc(pub_s)
    except Exception:
        return False
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now >= pub_dt


def format_releases_list(schedule_path: Path | None = None) -> str:
    entries = load_schedule(schedule_path)
    if not entries:
        return "No releases in release/schedule.yaml yet."
    lines = ["📅 Telegram Channel Release Schedule:"]
    for e in entries:
        st = e.get("status", "waiting_url")
        icon = {"posted": "✅", "scheduled": "⏰", "waiting_url": "⏳"}.get(st, "•")
        when = format_utc_as_eat(str(e.get("publish_at") or ""))
        lines.append(f"{icon} {e.get('slug')} ({e.get('case', '')}) — {st} | {when}")
    return "\n".join(lines)


# -- Release Pack Builder (Step 1) -------------------------------------------

def _pick_teaser_cut_seconds(pdir: Path, video_dur: float) -> float:
    """Pick a clean sentence/scene end between 60 and 75 seconds from build/plan.json."""
    plan_p = pdir / "build" / "plan.json"
    if plan_p.is_file():
        try:
            plan = json.loads(plan_p.read_text(encoding="utf-8"))
            # Account for 2.5s case_intro shift after hook
            cands = [float(sc["end"]) + 2.5 for sc in plan.get("scenes", []) if 60.0 <= float(sc["end"]) + 2.5 <= 75.0]
            if cands:
                return min(video_dur, cands[0])
            cands_raw = [float(sc["end"]) for sc in plan.get("scenes", []) if 60.0 <= float(sc["end"]) <= 75.0]
            if cands_raw:
                return min(video_dur, cands_raw[0])
        except Exception:
            pass
    return min(video_dur, 65.0)


def _render_teaser_endcard_png(out_png: Path, W: int = 1280, H: int = 720) -> Path:
    """Render 1280x720 end card: 'Full case on YouTube 🔎' with Buck pose_pointing."""
    from PIL import Image
    from .render.layers import cutout, navy_background
    from .render.text import font, render_lines, render_text, wrap

    frame = navy_background(W, H)
    pose = C.MASCOT_DIR / "pose_pointing.png"
    if pose.is_file():
        buck, _ = cutout(pose, C.ROOT / "data" / "cutouts")
        bh = int(H * 0.82)
        bw = int(buck.width * bh / max(1, buck.height))
        b_res = buck.resize((bw, bh), Image.LANCZOS)
        frame.paste(b_res, (W - bw - 60, H - bh + 20), b_res)

    tf = font("title", 76)
    lines = wrap("Full case on YouTube", tf, int(W * 0.54))
    t_img = render_lines(lines, tf, C.rgb("gold"), stroke=6, stroke_fill=(0, 0, 0), shadow=6, align="left")
    frame.paste(t_img, (72, int(H * 0.28)), t_img)
    sub = render_text("Watch now — link above!", font("title_bold", 40), C.rgb("white"), stroke=3, stroke_fill=(0, 0, 0))
    frame.paste(sub, (72, int(H * 0.28) + t_img.height + 28), sub)
    frame.save(out_png, format="PNG")
    return out_png


def _build_teaser_mp4(src_video: Path, out_mp4: Path, cut_s: float) -> Path:
    """Cut 0..cut_s + 3s end card -> 1280x720 H.264 AAC +faststart, strictly <= 20 MB."""
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    td = Path(tempfile.mkdtemp())
    end_png = _render_teaser_endcard_png(td / "endcard.png", 1280, 720)
    part1 = td / "part1.mp4"
    part2 = td / "part2.mp4"

    # Encode clip (0..cut_s) + 3s endcard at matching 1280x720 30fps 48kHz mono AAC
    for crf in (23, 27, 31):
        subprocess.run(
            [
                exe, "-y", "-ss", "0", "-t", f"{cut_s:.3f}", "-i", str(src_video),
                "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "1",
                str(part1),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                exe, "-y", "-loop", "1", "-t", "3.0", "-i", str(end_png),
                "-f", "lavfi", "-t", "3.0", "-i", "anullsrc=r=48000:cl=mono",
                "-vf", "fps=30",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "1",
                "-shortest", str(part2),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        concat_txt = td / "concat.txt"
        concat_txt.write_text(f"file '{part1.as_posix()}'\nfile '{part2.as_posix()}'\n", encoding="utf-8")
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                exe, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-c", "copy", "-movflags", "+faststart", str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if out_mp4.stat().st_size <= MAX_TEASER_BYTES:
            return out_mp4
    return out_mp4


def _build_post_md(pdir: Path, slug: str, case_num: int, title: str) -> str:
    """Build release/<slug>/post.md caption <= 900 chars with hook, 3 figures, {youtube_url}, hashtags."""
    from .captions.numbers import display_tokens

    # 2-line hook from script.json s01
    hook_text = ""
    sp = pdir / "script.json"
    if sp.is_file():
        sdoc = json.loads(sp.read_text(encoding="utf-8"))
        secs = sdoc.get("sections", [])
        if secs:
            raw_hook = str(secs[0].get("script", "")).strip()
            toks = display_tokens([{"word": w, "start": 0.0, "end": 0.1} for w in raw_hook.split()])
            hook_text = " ".join(t["word"] for t in toks)

    # 3 key figures from scenes.json bignumber scenes
    figures: list[str] = []
    scp = pdir / "scenes.json"
    if scp.is_file():
        sc_doc = json.loads(scp.read_text(encoding="utf-8"))
        for sc in sc_doc.get("scenes", []):
            if sc.get("type") == "bignumber" and isinstance(sc.get("number"), dict):
                n = sc["number"]
                disp = str(n.get("display") or "").strip()
                if not disp:
                    from .render.text import fmt_number
                    val = float(n.get("value", 0))
                    dec = int(n.get("decimals", 0 if val.is_integer() else 1))
                    disp = fmt_number(val, dec, str(n.get("prefix", "")), str(n.get("suffix", "")))
                lbl = str(n.get("label") or "").strip()
                if disp and lbl:
                    figures.append(f"• {disp} — {lbl}")
                if len(figures) >= 3:
                    break

    lines = [
        f"🔎 {title}",
        "",
    ]
    if hook_text:
        lines.append(hook_text)
        lines.append("")
    if figures:
        lines.extend(figures)
        lines.append("")
    lines.append("▶️ Watch the full case: {youtube_url}")
    lines.append("")
    lines.append(f"#BehindTheBillions #Case{case_num:03d}")

    caption = "\n".join(lines).strip()
    if len(caption) > MAX_CAPTION_CHARS:
        caption = caption[: MAX_CAPTION_CHARS - 3].rstrip() + "..."
    return caption + "\n"


def build_release_pack(
    slug: str,
    *,
    thumb: str = "A",
    root: Path | None = None,
    release_root: Path | None = None,
    schedule_path: Path | None = None,
) -> dict[str, Any]:
    """Create release/<slug>/{thumb.jpg, teaser.mp4, post.md} and ensure waiting_url entry in schedule.yaml."""
    from PIL import Image
    from . import media

    pdir = (root or C.PROJECTS) / slug
    if not pdir.is_dir():
        raise FileNotFoundError(f"Project folder not found: {pdir}")

    rel_dir = (release_root or RELEASE_DIR) / slug
    rel_dir.mkdir(parents=True, exist_ok=True)

    # 1. thumb.jpg (<= 1 MB)
    tid = thumb.strip().upper()
    thumb_src = pdir / "out" / "thumbs" / f"thumb_{tid}.png"
    if not thumb_src.is_file():
        cands = sorted((pdir / "out" / "thumbs").glob("thumb_*.png")) if (pdir / "out" / "thumbs").is_dir() else []
        if not cands:
            raise FileNotFoundError(f"No thumbnail PNG found in {pdir / 'out' / 'thumbs'}")
        thumb_src = cands[0]
    thumb_out = rel_dir / "thumb.jpg"
    with Image.open(thumb_src) as im:
        rgb = im.convert("RGB")
        for q in (90, 82, 72):
            rgb.save(thumb_out, format="JPEG", quality=q, optimize=True)
            if thumb_out.stat().st_size <= MAX_THUMB_BYTES:
                break

    # 2. teaser.mp4 (60-75s + 3s endcard, 1280x720, <= 20 MB)
    vid_cands = [
        pdir / "out" / f"{slug}_final.mp4",
        pdir / "out" / f"{slug}.mp4",
        pdir / "out" / f"{slug}_preview.mp4",
    ]
    src_vid = next((v for v in vid_cands if v.is_file()), None)
    if src_vid is None:
        raise FileNotFoundError(f"No rendered video found in {pdir / 'out'}")
    vdur = media.duration(src_vid)
    cut_s = _pick_teaser_cut_seconds(pdir, vdur)
    teaser_out = _build_teaser_mp4(src_vid, rel_dir / "teaser.mp4", cut_s)

    # 3. post.md (<= 900 chars)
    case_num = 1
    title = slug
    for fname in ("packaging.json", "scenes.json"):
        fp = pdir / fname
        if fp.is_file():
            d = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(d.get("episode"), int) and d["episode"] > 0:
                case_num = d["episode"]
            if d.get("titles"):
                title = str(d["titles"][0])
            elif d.get("title"):
                title = str(d["title"])
            break

    post_text = _build_post_md(pdir, slug, case_num, title)
    post_out = rel_dir / "post.md"
    post_out.write_text(post_text, encoding="utf-8")

    # Ensure entry exists in schedule.yaml (keep existing status if already scheduled/posted)
    existing = next((e for e in load_schedule(schedule_path) if str(e.get("slug")) == slug), None)
    if existing is None:
        upsert_schedule_entry({
            "slug": slug,
            "case": f"Case #{case_num:03d}",
            "title": title,
            "youtube_url": "",
            "publish_at": "",
            "status": "waiting_url",
            "failures": 0,
        }, schedule_path=schedule_path)

    return {
        "slug": slug,
        "release_dir": str(rel_dir),
        "thumb": str(thumb_out),
        "thumb_bytes": thumb_out.stat().st_size,
        "teaser": str(teaser_out),
        "teaser_bytes": teaser_out.stat().st_size,
        "teaser_cut_s": round(cut_s, 2),
        "post": str(post_out),
        "caption_chars": len(post_text.strip()),
    }


# -- Channel Poster (Step 3, lightweight for GitHub Actions) -----------------

def render_post_caption(slug: str, youtube_url: str, release_root: Path | None = None) -> str:
    p = (release_root or RELEASE_DIR) / slug / "post.md"
    if not p.is_file():
        return f"▶️ Watch the full case: {youtube_url}"
    txt = p.read_text(encoding="utf-8").replace("{youtube_url}", youtube_url).strip()
    return txt[:MAX_CAPTION_CHARS]


async def _send_release_to_telegram(
    token: str,
    chat_id: int | str,
    thumb_path: Path,
    teaser_path: Path,
    caption: str,
) -> None:
    from telegram import Bot
    async with Bot(token=token) as bot:
        with open(thumb_path, "rb") as tf:
            await bot.send_photo(chat_id=chat_id, photo=tf, caption=caption)
        with open(teaser_path, "rb") as vf:
            await bot.send_video(chat_id=chat_id, video=vf, supports_streaming=True)


async def _dm_admin_error(token: str, admin_chat_id: int | str, text: str) -> None:
    from telegram import Bot
    async with Bot(token=token) as bot:
        await bot.send_message(chat_id=admin_chat_id, text=text)


def post_due_releases(
    *,
    dry_run: bool | None = None,
    schedule_path: Path | None = None,
    release_root: Path | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Check schedule.yaml and post every due entry to Telegram channel (or ADMIN_CHAT_ID if dry-run)."""
    C.load_env()
    if dry_run is None:
        dry_run = os.environ.get("RELEASE_DRY_RUN", "").strip().lower() in ("1", "true", "yes")

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    channel_id = (os.environ.get("TELEGRAM_CHANNEL_ID", "") or os.environ.get("CHANNEL_ID", "")).strip()
    admin_id = os.environ.get("ADMIN_CHAT_ID", "").strip()
    target_chat = admin_id if dry_run else channel_id

    entries = load_schedule(schedule_path)
    now = now_utc or datetime.now(timezone.utc)
    posted: list[str] = []
    failed: list[str] = []
    changed = False

    for entry in entries:
        if not is_entry_due(entry, now_utc=now):
            continue
        slug = str(entry["slug"])
        rdir = (release_root or RELEASE_DIR) / slug
        thumb_p = rdir / "thumb.jpg"
        teaser_p = rdir / "teaser.mp4"
        caption = render_post_caption(slug, str(entry["youtube_url"]), release_root=release_root)
        if dry_run:
            caption = f"[DRY RUN]\n{caption}"[:MAX_CAPTION_CHARS]

        try:
            if not token or not target_chat:
                raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or target chat/channel ID")
            if not thumb_p.is_file() or not teaser_p.is_file():
                raise FileNotFoundError(f"Release pack incomplete in {rdir}")
            asyncio.run(_send_release_to_telegram(token, int(target_chat) if target_chat.lstrip('-').isdigit() else target_chat, thumb_p, teaser_p, caption))
            if not dry_run:
                entry["status"] = "posted"
                entry["posted_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
                entry["failures"] = 0
                changed = True
            posted.append(slug)
        except Exception as exc:
            fails = int(entry.get("failures", 0) or 0) + 1
            entry["failures"] = fails
            entry["last_error"] = str(exc)[:300]
            changed = True
            failed.append(slug)
            if fails >= 3 and token and admin_id:
                try:
                    asyncio.run(_dm_admin_error(token, int(admin_id), f"⚠️ Release post failed {fails}x for '{slug}': {exc}"))
                except Exception:
                    pass

    if changed:
        save_schedule(entries, schedule_path)

    return {
        "dry_run": dry_run,
        "posted": posted,
        "failed": failed,
        "message": f"Release poster ({'DRY RUN' if dry_run else 'LIVE'}): posted={posted}, failed={failed}",
    }
