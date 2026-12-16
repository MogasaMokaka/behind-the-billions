"""Phase Bot Cloud — Windows PC Worker (`python -m btb worker`) & Telegram webhook helpers.

Polls the 24/7 Cloudflare Worker (`GET /pc/next` every 10s, `POST /pc/heartbeat` every 60s),
executes queued heavy jobs using the existing BTB handlers, sends media files straight to
Telegram via Bot API, and reports completion via `POST /pc/done`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Callable

from . import config as C
from . import tracking as TR

log = logging.getLogger("btb.worker")


def setup_worker_logging() -> Path:
    log_dir = C.ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "worker.log"
    if not any(isinstance(h, RotatingFileHandler) for h in log.handlers):
        fh = RotatingFileHandler(str(log_path), maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        log.addHandler(fh)
        log.setLevel(logging.INFO)
    return log_path


def _cloud_cfg() -> tuple[str, str]:
    C.load_env()
    base = os.environ.get("CLOUD_WORKER_URL", "").strip().rstrip("/")
    key = os.environ.get("PC_WORKER_KEY", "").strip()
    if not base or not key:
        raise RuntimeError("CLOUD_WORKER_URL or PC_WORKER_KEY is not set in .env")
    return base, key


def _http_json(method: str, url: str, key: str, body: dict[str, Any] | None = None, timeout: int = 20) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-PC-Key": key, "User-Agent": "btb-pc-worker"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def pc_heartbeat(base_url: str, key: str, buffer_count: int | None = None) -> dict[str, Any]:
    payload = {} if buffer_count is None else {"buffer_count": int(buffer_count)}
    return _http_json("POST", f"{base_url}/pc/heartbeat", key, payload)


def pc_next(base_url: str, key: str) -> dict[str, Any] | None:
    res = _http_json("GET", f"{base_url}/pc/next", key)
    return res.get("job")


def pc_done(base_url: str, key: str, job_id: int, status: str, result_text: str) -> dict[str, Any]:
    return _http_json("POST", f"{base_url}/pc/done", key, {
        "id": int(job_id),
        "status": status,
        "result_text": result_text[:3500],
    })


def pc_notify(base_url: str, key: str, text: str) -> dict[str, Any]:
    return _http_json("POST", f"{base_url}/pc/notify", key, {"text": text[:3500]})


async def _send_photo_tg(photo_path: Path, caption: str) -> None:
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("ADMIN_CHAT_ID", "").strip()
    if not token or not chat_id or not photo_path.is_file():
        return
    from telegram import Bot
    async with Bot(token=token) as bot:
        with open(photo_path, "rb") as f:
            await bot.send_photo(chat_id=int(chat_id), photo=f, caption=caption[:1024])


def execute_job(
    job: dict[str, Any],
    *,
    root: Path | None = None,
    notify: Callable[[str], None] | None = None,
    send_media: bool = True,
) -> tuple[str, str]:
    """Execute one claimed job using existing BTB handlers. Returns (status, result_text)."""
    jid = int(job.get("id", 0))
    cmd = str(job.get("command", "")).strip().lower()
    raw_args = str(job.get("args", "")).strip()
    parts = raw_args.split()
    slug = parts[0] if parts else ""

    def _note(msg: str) -> None:
        if notify:
            try:
                notify(msg)
            except Exception:
                pass

    try:
        if cmd in ("pullimages", "images"):
            if not slug:
                return "failed", "Missing slug: /pullimages <slug>"
            _note(f"⏳ Job #{jid} started: pulling Drive Inbox images for '{slug}'...")
            from . import drive as DRV
            res = DRV.pull_inbox_images(slug, root=root)
            msg = res["message"]
            if res.get("unmatched"):
                msg += "\nUnmatched: " + ", ".join(res["unmatched"])
            sheet = res.get("contact_sheet")
            if send_media and sheet and Path(sheet).is_file():
                asyncio.run(_send_photo_tg(Path(sheet), msg))
            return ("done" if res.get("ok") else "failed"), msg

        if cmd == "autoimages":
            if not slug:
                return "failed", "Missing slug: /autoimages <slug>"
            _note(f"⏳ Job #{jid} started: generating FLUX images for '{slug}'...")
            from . import images_auto as IA
            res = IA.run_auto_images(slug, root=root, send_telegram=send_media)
            return "done", f"Generated {res['count']} FLUX images for '{slug}' (~{res['total_neurons_est']} neurons, today {res['neurons_used_today']}/10,000)."

        if cmd == "reimage":
            if len(parts) < 2:
                return "failed", "Usage: /reimage <slug> <IMGxx> [note]"
            target_img = parts[1]
            note = " ".join(parts[2:]).strip()
            _note(f"⏳ Job #{jid} started: redoing {target_img} for '{slug}'...")
            from . import images_auto as IA
            res = IA.run_auto_images(slug, only=[target_img], extra_note=note, seed_offset=int(time.time()) % 997 + 1, root=root, send_telegram=send_media)
            return "done", f"Redone {target_img} for '{slug}' (~{res['total_neurons_est']} neurons)."

        if cmd == "usescript":
            if not slug:
                return "failed", "Missing slug: /usescript <slug>"
            _note(f"⏳ Job #{jid} started: importing Claude script for '{slug}'...")
            from . import script_import as SI
            res = SI.import_claude_script(slug, root=root, run_chain=True)
            return "done", f"Imported {res['source_file']} for '{slug}': {res['sections_count']} sections, {res.get('scenes_count', 0)} scenes."

        if cmd in ("render", "build"):
            if not slug:
                return "failed", f"Missing slug: /{cmd} <slug>"
            preview = "--preview" in parts or "preview" in parts[1:]
            _note(f"⏳ Job #{jid} started: rendering '{slug}' ({'720p preview' if preview else '1080p final'})...")
            from .render import pipeline as PIPE
            res = PIPE.render_project(slug, preview=preview, root=root)
            return "done", f"Rendered {res['output']} ({res.get('rendered_duration', 0):.1f}s)"

        if cmd == "thumbs":
            if not slug:
                return "failed", "Missing slug: /thumbs <slug>"
            _note(f"⏳ Job #{jid} started: generating thumbnails for '{slug}'...")
            from .thumbs import compose as THUMBS
            res = THUMBS.generate_thumbnails(slug, root=root)
            sheet = Path(res["contact_sheet"])
            if send_media and sheet.is_file():
                asyncio.run(_send_photo_tg(sheet, f"Thumbnails ready for '{slug}'"))
            return "done", f"Generated {len(res.get('thumbnails', []))} thumbnails for '{slug}'."

        if cmd == "clean":
            from . import orchestrator as ORCH
            if "--all-published" in parts or slug == "all":
                return "done", ORCH.clean_all_published(root=root, confirmed=True)
            if not slug:
                return "failed", "Missing slug: /clean <slug> (or /clean --all-published)"
            return "done", ORCH.clean_project(slug, root=root, confirmed=True)

        if cmd == "callback":
            data = raw_args
            if data.startswith("voice_pick:"):
                import yaml
                vname = data.split(":", 1)[1].strip()
                bp = C.CONFIG_DIR / "brand.yaml"
                bdata = yaml.safe_load(bp.read_text(encoding="utf-8")) or {}
                vcfg = bdata.get("voice") or {}
                vcfg["name"] = vname
                bdata["voice"] = vcfg
                bp.write_text(yaml.safe_dump(bdata, sort_keys=False, allow_unicode=True), encoding="utf-8")
                C.brand.cache_clear()
                return "done", f"Saved Buck's voice: {vname}"
            if data.startswith("logo_ok:") or data.startswith("logo_no:"):
                action, lslug = data.split(":", 1)
                from .thumbs import logo as LOGO
                LOGO.approve_logo(lslug, approved=(action == "logo_ok"), root=root)
                return "done", f"Logo for '{lslug}' marked {'approved' if action == 'logo_ok' else 'rejected'}."
            if data.startswith("flux_use_all:"):
                fslug = data.split(":", 1)[1].strip()
                pdir = (root or C.PROJECTS) / fslug
                fdir = pdir / "images_flux"
                if fdir.is_dir():
                    import shutil
                    for fp in fdir.iterdir():
                        if not fp.is_file() or fp.suffix.lower() != ".png":
                            continue
                        sub = "thumbs_src" if fp.name.lower().startswith("thumb_") else "images"
                        dest_name = f"{fp.stem}.png"
                        (pdir / sub).mkdir(parents=True, exist_ok=True)
                        shutil.copy2(fp, pdir / sub / dest_name)
                return "done", f"Approved all FLUX images for '{fslug}' ✅"
            if data.startswith("flux_redo:"):
                _, fslug, flbl = data.split(":", 2)
                from . import images_auto as IA
                res = IA.run_auto_images(fslug, only=[flbl], seed_offset=int(time.time()) % 997 + 1, root=root, send_telegram=send_media)
                return "done", f"Redone {flbl} for '{fslug}' (~{res['total_neurons_est']} neurons)."
            if data.startswith("flux_note:"):
                fslug = data.split(":", 1)[1].strip()
                return "done", f"Send `/reimage {fslug} IMG05 <your note>` to redo any image with custom changes."
            return "done", f"Recorded button action: {data}"

        return "failed", f"Unsupported PC command '/{cmd}'."
    except Exception as exc:
        log.exception("Job #%s (/%s %s) failed", jid, cmd, raw_args)
        return "failed", f"{type(exc).__name__}: {exc}"


def run_worker_loop(poll_s: float = 10.0, heartbeat_s: float = 60.0, once: bool = False) -> None:
    """Main PC worker loop: heartbeat every 60s, poll /pc/next every 10s, 30s crash backoff."""
    setup_worker_logging()
    log.info("Starting Behind the Billions PC worker (poll=%ss, heartbeat=%ss)", poll_s, heartbeat_s)
    last_hb = 0.0
    while True:
        try:
            base, key = _cloud_cfg()
            now = time.monotonic()
            if now - last_hb >= heartbeat_s:
                try:
                    buf_n = len(TR.get_buffer())
                except Exception:
                    buf_n = 0
                pc_heartbeat(base, key, buffer_count=buf_n)
                last_hb = now

            job = pc_next(base, key)
            if job:
                jid = int(job["id"])
                log.info("Claimed job #%s: /%s %s", jid, job.get("command"), job.get("args"))
                status, result_text = execute_job(job, notify=lambda m: pc_notify(base, key, m))
                pc_done(base, key, jid, status, result_text)
                log.info("Finished job #%s (%s): %s", jid, status, result_text[:200])
                last_hb = time.monotonic()

            if once:
                return
            time.sleep(poll_s)
        except KeyboardInterrupt:
            log.info("PC worker stopped by KeyboardInterrupt.")
            return
        except Exception as exc:
            log.exception("PC worker loop error (retrying in 30s): %s", exc)
            if once:
                raise
            time.sleep(30.0)


# -- Step 6: Telegram Webhook <-> Polling switch helpers ----------------------

def _tg_api(method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in .env")
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def webhook_on() -> dict[str, Any]:
    """Point Telegram webhook to the Cloudflare Worker (with secret_token, drop_pending_updates=False)."""
    C.load_env()
    base = os.environ.get("CLOUD_WORKER_URL", "").strip().rstrip("/")
    secret = os.environ.get("WEBHOOK_SECRET", "").strip()
    if not base or not secret:
        raise RuntimeError("CLOUD_WORKER_URL or WEBHOOK_SECRET is not set in .env")
    set_res = _tg_api("setWebhook", {
        "url": f"{base}/webhook",
        "secret_token": secret,
        "drop_pending_updates": False,
    })
    info = _tg_api("getWebhookInfo")
    return {"setWebhook": set_res, "getWebhookInfo": info}


def webhook_off() -> dict[str, Any]:
    """Delete Telegram webhook so emergency polling mode (`btb bot --polling`) can run."""
    return _tg_api("deleteWebhook", {"drop_pending_updates": False})
