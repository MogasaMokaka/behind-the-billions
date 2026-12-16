"""Cloud job runner executed inside GitHub Actions (`python -m btb cloud-job`).

Reuses the exact same `btb` pipeline modules as the PC worker, swapping local Drive
folder access for `btb.cloud.drive_api.DriveClient` and reporting status back to the
Cloudflare Worker (`/pc/done`) and Telegram.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from .. import config as C
from .chunk_render import concat_chunks, render_chunk, split_scene_ranges, upscale_image_lanczos
from .drive_api import DriveAuthExpiredError, DriveClient
from .upload_kit import build_upload_kit, format_ready_message


def next_case_number(root: Path | None = None) -> int:
    """Return the next free episode/case number by scanning projects/*/scenes.json and metadata."""
    base = Path(root) if root else C.ROOT
    proj_root = base / "projects"
    highest = 0
    if proj_root.is_dir():
        for d in proj_root.iterdir():
            if not d.is_dir():
                continue
            for fn in ("scenes.json", "project.json"):
                fp = d / fn
                if fp.is_file():
                    try:
                        obj = json.loads(fp.read_text(encoding="utf-8"))
                        ep = int(obj.get("episode") or 0)
                        if ep > highest:
                            highest = ep
                    except Exception:
                        pass
            m = re.search(r"ep(\d+)$", d.name)
            if m:
                highest = max(highest, int(m.group(1)))
    return highest + 1


def create_new_case(slug: str, title: str, *, drive: DriveClient | None = None, root: Path | None = None) -> dict[str, Any]:
    """Create a new case project directory, project.json, and Drive Work/Inbox folders."""
    base = Path(root) if root else C.ROOT
    clean_slug = re.sub(r"[^a-z0-9-]+", "-", slug.lower().strip()).strip("-")
    if not clean_slug:
        raise ValueError("Invalid slug")
    ep_num = next_case_number(base)
    proj_dir = base / "projects" / clean_slug
    for sub in ("audio", "images", "thumbs_src", "assets", "build", "out"):
        (proj_dir / sub).mkdir(parents=True, exist_ok=True)
    meta = {
        "slug": clean_slug,
        "episode": ep_num,
        "case": f"Case #{ep_num:03d}",
        "title": title.strip().strip('"').strip("'"),
        "format": "long",
        "status": "new",
    }
    (proj_dir / "project.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    drive_folders: list[str] = []
    if drive and drive.is_configured():
        drive.find_or_create_folder(["Work", clean_slug])
        drive.find_or_create_folder(["Inbox", clean_slug])
        drive_folders = [f"BehindTheBillions/Work/{clean_slug}", f"BehindTheBillions/Inbox/{clean_slug}"]

    return {**meta, "project_dir": str(proj_dir), "drive_folders": drive_folders}


def validate_uploaded_script(md_text: str) -> tuple[bool, list[str]]:
    """Run script guards (word count, structure, rounding/number hygiene) on an uploaded .md script."""
    issues: list[str] = []
    words = re.findall(r"\b[\w'-]+\b", md_text)
    wc = len(words)
    if wc < 150:
        issues.append(f"Script too short ({wc} words; expected >= 150 for a full episode or >= 150 for a section draft).")
    if wc > 3200:
        issues.append(f"Script too long ({wc} words; target <= 2,200 words for ~8-12 min episode).")
    sections = re.findall(r"^#{1,3}\s+.+", md_text, flags=re.MULTILINE)
    if len(sections) < 3:
        issues.append(f"Found only {len(sections)} section heading(s); expected at least 3 markdown headings.")
    # Guard against unrounded long decimals like $19.4328 billion
    long_dec = re.findall(r"\$?\d+\.\d{3,}", md_text)
    if long_dec:
        issues.append(f"Overly precise decimals found ({', '.join(long_dec[:4])}) — round to 1-2 decimals for spoken narration.")
    # Guard against investment advice phrases
    if re.search(r"\b(buy this stock|sell this stock|strong buy|price target|financial advice)\b", md_text, flags=re.IGNORECASE):
        issues.append("Possible investment-advice phrasing detected (strictly business education only).")
    return (len(issues) == 0), issues


def _send_tg_message(text: str, reply_markup: dict[str, Any] | None = None) -> None:
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("ADMIN_CHAT_ID", "").strip() or os.environ.get("OWNER_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    import urllib.request
    payload: dict[str, Any] = {"chat_id": int(chat_id), "text": text[:4000]}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20):
            pass
    except Exception:
        pass


async def _send_tg_media(photo_paths: list[tuple[Path, str]] | None = None, video_path: tuple[Path, str] | None = None) -> None:
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("ADMIN_CHAT_ID", "").strip() or os.environ.get("OWNER_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    from telegram import Bot
    async with Bot(token=token) as bot:
        for p, cap in (photo_paths or []):
            if p.is_file():
                with open(p, "rb") as f:
                    await bot.send_photo(chat_id=int(chat_id), photo=f, caption=cap[:1024])
        if video_path and video_path[0].is_file():
            with open(video_path[0], "rb") as f:
                await bot.send_video(chat_id=int(chat_id), video=f, caption=video_path[1][:1024])


def _report_worker_done(job_id: int, status: str, result_text: str) -> None:
    if job_id <= 0:
        return
    C.load_env()
    base = os.environ.get("CLOUD_WORKER_URL", "").strip().rstrip("/")
    key = os.environ.get("PC_WORKER_KEY", "").strip()
    if not base or not key:
        return
    from ..worker import pc_done
    try:
        pc_done(base, key, job_id, status, result_text)
    except Exception:
        pass


def _extract_facts_from_text(raw_text: str) -> list[dict[str, Any]]:
    """Extract JSON facts array from a Google Doc export (or parse bulleted facts as fallback)."""
    # Try fenced JSON block first
    for m in re.finditer(r"```(?:json)?\s*([\s\S]*?)```", raw_text):
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, list) and obj:
                return obj
            if isinstance(obj, dict) and isinstance(obj.get("facts"), list):
                return obj["facts"]
        except Exception:
            continue
    # Try raw JSON array
    m = re.search(r"(\[\s*\{[\s\S]*?\}\s*\])", raw_text)
    if m:
        try:
            arr = json.loads(m.group(1))
            if isinstance(arr, list):
                return arr
        except Exception:
            pass
    # Fallback: extract numbered/bulleted lines with numbers
    facts: list[dict[str, Any]] = []
    for line in raw_text.splitlines():
        s = line.strip().lstrip("-*• ").strip()
        if len(s) > 20 and re.search(r"\d", s):
            facts.append({
                "id": f"F{len(facts) + 1:03d}",
                "claim": s[:240],
                "source": "Imported Google Doc",
                "verified": False,
            })
            if len(facts) >= 50:
                break
    return facts


def run_cloud_job(
    command: str,
    slug: str = "",
    args: str = "",
    job_id: int = 0,
    *,
    root: Path | None = None,
) -> tuple[str, str]:
    """Execute a single cloud job inside GitHub Actions."""
    base = Path(root) if root else C.ROOT
    cmd = command.strip().lower()
    t0 = time.time()
    drive = DriveClient()

    try:
        if cmd == "dry_run_drive":
            assets = drive.list_files(["Assets"])
            tmp = base / "build" / "_drive_test.txt"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            payload = f"btb-cloud-drive-ok-{int(time.time())}"
            tmp.write_text(payload, encoding="utf-8")
            up = drive.upload_file(tmp, ["Work", "_cloud_test"], "drive_test.txt")
            back = base / "build" / "_drive_test_back.txt"
            drive.download_file(up["id"], back)
            assert back.read_text(encoding="utf-8") == payload, "Round-trip content mismatch"
            msg = f"✅ Drive API cloud test passed! Assets/ has {len(assets)} item(s); upload+download round-trip OK."
            _report_worker_done(job_id, "done", msg)
            return "done", msg

        if cmd == "newcase":
            title = args.strip() or slug.replace("-", " ").title()
            info = create_new_case(slug, title, drive=drive, root=base)
            msg = (
                f"✅ Created {info['case']} ({info['slug']})\n"
                f"Title: {info['title']}\n"
                f"Drive folders: {', '.join(info['drive_folders']) or '(local only)'}"
            )
            _send_tg_message(msg, reply_markup={"inline_keyboard": [[{"text": f"📄 Import research for {info['slug']}", "callback_data": f"hint_research:{info['slug']}"}]]})
            _report_worker_done(job_id, "done", msg)
            return "done", msg

        if cmd == "research":
            doc_link = args.strip()
            if not slug or not doc_link:
                return "failed", "Usage: /research <slug> <Google Doc link>"
            raw_text = drive.export_google_doc(doc_link)
            company = slug.split("-")[0]
            res_dir = base / "research" / company
            res_dir.mkdir(parents=True, exist_ok=True)
            (res_dir / "research.md").write_text(raw_text, encoding="utf-8")
            facts = _extract_facts_from_text(raw_text)
            proj_dir = base / "projects" / slug
            proj_dir.mkdir(parents=True, exist_ok=True)
            (proj_dir / "facts.json").write_text(json.dumps({"slug": slug, "facts": facts}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            msg = f"✅ {len(facts)} facts imported for '{slug}' (saved to research/{company}/research.md and projects/{slug}/facts.json)."
            _send_tg_message(msg)
            _report_worker_done(job_id, "done", msg)
            return "done", msg

        if cmd == "autoimages":
            if drive.is_configured():
                drive.sync_assets_down(base)
                drive.sync_work_down(slug, base)
            from ..images.flux import generate_all_flux_images
            res = generate_all_flux_images(slug, root=base)
            # Cloud Lanczos upscale to 1920x1080
            proj_dir = base / "projects" / slug
            flux_dir = proj_dir / "images_flux"
            img_dir = proj_dir / "images"
            img_dir.mkdir(parents=True, exist_ok=True)
            for fp in sorted(flux_dir.glob("IMG*.png")):
                upscale_image_lanczos(fp, img_dir / f"{fp.stem}.png")
            if drive.is_configured():
                drive.sync_work_up(slug, base)
            msg = f"🎨 Cloud FLUX images ready for '{slug}' ({res.get('generated', 0)} generated, upscaled 1080p Lanczos) in {int(time.time()-t0)}s."
            _report_worker_done(job_id, "done", msg)
            return "done", msg

        if cmd == "render_chunk":
            parts = args.split()
            chunk_idx = int(parts[0]) if parts else 0
            num_chunks = int(parts[1]) if len(parts) > 1 else 4
            if drive.is_configured():
                drive.sync_assets_down(base)
                drive.sync_work_down(slug, base)
            out_mp4 = render_chunk(slug, chunk_idx, num_chunks=num_chunks, preview=False, root=base)
            if drive.is_configured():
                drive.upload_file(out_mp4, ["Work", slug, "chunks"], f"chunk_{chunk_idx}.mp4")
            msg = f"✅ Chunk {chunk_idx + 1}/{num_chunks} for '{slug}' rendered ({round(out_mp4.stat().st_size/1024/1024, 2)} MB) in {int(time.time()-t0)}s."
            return "done", msg

        if cmd == "render_concat":
            num_chunks = int(args.strip()) if args.strip().isdigit() else 4
            if drive.is_configured():
                drive.sync_assets_down(base)
                drive.sync_work_down(slug, base)
            proj_dir = base / "projects" / slug
            chunks_dir = proj_dir / "build" / "chunks"
            chunks_dir.mkdir(parents=True, exist_ok=True)
            if drive.is_configured():
                drive.download_folder(["Work", slug, "chunks"], chunks_dir)
            chunk_paths = [chunks_dir / f"chunk_{i}.mp4" for i in range(num_chunks) if (chunks_dir / f"chunk_{i}.mp4").is_file()]
            final_mp4 = proj_dir / "out" / f"{slug}_final.mp4"
            concat_chunks(chunk_paths, final_mp4, normalize_lufs=-14.0)

            from ..thumbs.compose import generate_thumbnails
            generate_thumbnails(slug, root=base)
            from ..release.pack import build_release_pack
            build_release_pack(slug, thumb="A", root=base)

            drive_links: dict[str, str] = {}
            if drive.is_configured():
                v_up = drive.upload_file(final_mp4, ["Review", slug])
                drive_links["video"] = v_up.get("webViewLink", "")
                for t in ("A", "B", "C"):
                    tp = proj_dir / "out" / "thumbs" / f"thumb_{t}.png"
                    if tp.is_file():
                        tu = drive.upload_file(tp, ["Review", slug])
                        drive_links[f"thumb_{t}"] = tu.get("webViewLink", "")

            kit_path, kit_text = build_upload_kit(slug, drive_links=drive_links, root=base)
            if drive.is_configured():
                ku = drive.upload_file(kit_path, ["Review", slug])
                drive_links["upload_kit"] = ku.get("webViewLink", "")

            data = json.loads((proj_dir / "scenes.json").read_text(encoding="utf-8"))
            case = f"Case #{int(data.get('episode') or 1):03d}"
            ready_msg = format_ready_message(slug, case, drive_links, kit_text, recommended_thumb="A")
            _send_tg_message(
                ready_msg,
                reply_markup={"inline_keyboard": [[
                    {"text": "⭐ Default Thumb A", "callback_data": f"thumb_pick:{slug}:A"},
                    {"text": "Thumb B", "callback_data": f"thumb_pick:{slug}:B"},
                    {"text": "Thumb C", "callback_data": f"thumb_pick:{slug}:C"},
                ]]},
            )
            thumb_photos = [
                (proj_dir / "out" / "thumbs" / f"thumb_{t}.png", f"{case} — Thumb {t}{' ⭐' if t == 'A' else ''}")
                for t in ("A", "B", "C")
            ]
            clip = proj_dir / "build" / f"{slug}_60s_clip.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(final_mp4), "-t", "60", "-vf", "scale=854:480",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-c:a", "aac", "-b:a", "96k",
                 "-movflags", "+faststart", str(clip)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            asyncio.run(_send_tg_media(thumb_photos, (clip, f"{case} — 60s preview (full 1080p in Drive Review)")))
            summary = f"✅ Cloud render + upload kit done for '{slug}' ({round(final_mp4.stat().st_size/1024/1024, 2)} MB) in {int(time.time()-t0)}s."
            _report_worker_done(job_id, "done", summary)
            return "done", summary

        if cmd == "dry_run_clip":
            if drive.is_configured():
                drive.sync_assets_down(base)
                drive.sync_work_down(slug, base)
            proj_dir = base / "projects" / slug
            clip_out = proj_dir / "build" / f"{slug}_cloud_dryrun.mp4"
            # Render first 3 scenes (~25-60s) as cloud dry run
            render_chunk(slug, 0, num_chunks=12, preview=True, out_path=clip_out, root=base)
            frame_out = proj_dir / "build" / "cloud_dryrun_frame.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-ss", "5", "-i", str(clip_out), "-frames:v", "1", "-q:v", "3", str(frame_out)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            drive_links = {}
            if drive.is_configured():
                up = drive.upload_file(clip_out, ["Work", "_dry_run"], f"{slug}_cloud_dryrun.mp4")
                drive_links["video"] = up.get("webViewLink", "")
            kit_path, kit_text = build_upload_kit(slug, drive_links=drive_links, root=base)
            if drive.is_configured():
                ku = drive.upload_file(kit_path, ["Work", "_dry_run"], f"{slug}_UPLOAD_KIT.txt")
                drive_links["upload_kit"] = ku.get("webViewLink", "")
            ready_msg = format_ready_message(slug, "Dry Run", drive_links, kit_text)
            _send_tg_message(ready_msg)
            asyncio.run(_send_tg_media([(frame_out, f"Cloud dry-run frame ({slug})")], (clip_out, f"Cloud dry-run clip ({slug})")))
            msg = f"✅ Cloud dry run for '{slug}' finished in {int(time.time()-t0)}s."
            _report_worker_done(job_id, "done", msg)
            return "done", msg

        if cmd == "build":
            if drive.is_configured():
                drive.sync_assets_down(base)
                drive.sync_work_down(slug, base)
            from ..render.pipeline import render_project
            proj_dir = base / "projects" / slug
            prev_mp4 = proj_dir / "out" / f"{slug}_preview.mp4"
            render_project(slug, preview=True, out_path=prev_mp4)
            clip = proj_dir / "build" / f"{slug}_60s_preview.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(prev_mp4), "-t", "60", "-vf", "scale=854:480",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-c:a", "aac", "-b:a", "96k",
                 "-movflags", "+faststart", str(clip)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if drive.is_configured():
                drive.upload_file(prev_mp4, ["Work", slug], f"{slug}_preview.mp4")
            _send_tg_message(
                f"✅ Cloud 720p preview ready for '{slug}' ({int(time.time()-t0)}s).",
                reply_markup={"inline_keyboard": [[
                    {"text": "🎨 Make images", "callback_data": f"autoimages:{slug}"},
                    {"text": "✍️ Fix with note", "callback_data": f"fixnote:{slug}"},
                ]]},
            )
            asyncio.run(_send_tg_media([], (clip, f"{slug} — 60s preview clip")))
            msg = f"✅ Cloud build preview done for '{slug}' in {int(time.time()-t0)}s."
            _report_worker_done(job_id, "done", msg)
            return "done", msg

        return "failed", f"Unknown cloud command: {cmd}"
    except DriveAuthExpiredError as exc:
        base_url = os.environ.get("CLOUD_WORKER_URL", "https://btb-bot.f1-telegram-bot-worker.workers.dev").strip().rstrip("/")
        reauth_url = f"{base_url}/oauth/start"
        err = (
            f"🔑 Google Drive OAuth token expired (Testing-mode 7-day limit) during /{cmd} {slug}.\n"
            f"Tap the button below on your phone to re-authorize, then re-run /{cmd} {slug}."
        )
        _report_worker_done(job_id, "failed", str(exc))
        _send_tg_message(
            err,
            reply_markup={"inline_keyboard": [[{"text": "🔑 Re-authorize Google Drive", "url": reauth_url}]]},
        )
        return "failed", str(exc)
    except Exception as exc:
        err = f"❌ Cloud job #{job_id} (/{cmd} {slug}) failed: {exc}"
        _report_worker_done(job_id, "failed", err)
        _send_tg_message(err)
        return "failed", err
