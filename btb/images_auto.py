"""Phase Images FLUX — Automatic episode scene & thumbnail generation via Cloudflare Workers AI.

Strict $0: uses the existing Cloudflare Worker's `POST /pc/image` (daily safety cap 9,000 neurons),
fixed seed per episode, local RapidOCR text guard + blank guard (1 auto-redo), local upscale to
1920x1080 (Real-ESRGAN in `tools/realesrgan/` if present, else Lanczos+Unsharp), and rembg cutout
for square thumbnail objects.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import config as C
from .render.layers import cutout

DEFAULT_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
SCENE_SIZE = (1536, 864)       # 16:9 native FLUX.2 size (~132 neurons)
THUMB_OBJ_SIZE = (1024, 1024)  # 1:1 native FLUX.2 size (~105 neurons)
FINAL_SCENE_SIZE = (1920, 1080)
DAILY_NEURON_CAP = 9000

FLUX_PREFIX = "flat vector cartoon illustration, bold outlines, limited palette navy, gold, green, white"
FLUX_NEGATIVE = "no text, no letters, no words, no people, no hands, no detective, no logos"

_OCR_ENGINE = None


def episode_seed(slug: str) -> int:
    """Deterministic fixed seed per episode so all images share the same visual style."""
    digest = hashlib.sha1(f"btb-flux-{slug}".encode("utf-8")).hexdigest()[:8]
    return int(digest, 16) % 1_000_000_000


def parse_episode_prompts(pdir: Path) -> list[dict[str, Any]]:
    """Parse `projects/<slug>/image_prompts.md` into ordered [{filename, subdir, is_obj, description}]."""
    ip = pdir / "image_prompts.md"
    if not ip.is_file():
        raise FileNotFoundError(f"image_prompts.md not found in {pdir}")
    raw = ip.read_text(encoding="utf-8")
    items: list[dict[str, Any]] = []
    cur_name: str | None = None
    cur_lines: list[str] = []

    def _flush() -> None:
        nonlocal cur_name, cur_lines
        if cur_name and cur_lines:
            desc = " ".join(cur_lines).strip()
            idx = desc.lower().find("flat 2d cartoon illustration")
            core = desc[:idx].rstrip(" ,.") if idx > 0 else desc
            upper = cur_name.upper()
            is_obj = upper.startswith("THUMB_OBJ_")
            is_bg = upper.startswith("THUMB_BG_")
            if is_obj:
                fname = f"thumb_obj_{upper.split('_')[-1]}"
                subdir = "thumbs_src"
            elif is_bg:
                fname = f"thumb_bg_{upper.split('_')[-1]}"
                subdir = "thumbs_src"
            else:
                fname = cur_name.upper().replace(".PNG", ".png")
                subdir = "images"
            items.append({
                "filename": fname,
                "label": Path(fname).stem,
                "subdir": subdir,
                "is_obj": is_obj,
                "description": core,
            })
        cur_name = None
        cur_lines = []

    for line in raw.splitlines():
        m = re.match(r"^##\s+((?:IMG\d+|THUMB_(?:OBJ|BG)_[A-C])\.png)\b", line.strip(), flags=re.IGNORECASE)
        if m:
            _flush()
            cur_name = m.group(1)
        elif cur_name is not None:
            s = line.strip()
            if s.startswith("---") or s.startswith("# "):
                _flush()
            elif s:
                cur_lines.append(s)
    _flush()
    return items


def build_flux_prompt(description: str, *, is_obj: bool = False, extra_note: str = "") -> str:
    core = description.strip().rstrip(".")
    if extra_note.strip():
        core = f"{core}, {extra_note.strip()}"
    if is_obj:
        return f"{FLUX_PREFIX}, {core}, single centered object isolated on plain solid white background, {FLUX_NEGATIVE}"
    return f"{FLUX_PREFIX}, {core}, {FLUX_NEGATIVE}"


def is_nearly_blank(img: Image.Image) -> bool:
    """Return True if the image is nearly a single flat color (std dev < 10)."""
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    return float(arr.std()) < 10.0


def ocr_letter_count(img: Image.Image) -> int:
    """Count ASCII letters detected by local RapidOCR (returns 0 if unavailable)."""
    global _OCR_ENGINE
    try:
        if _OCR_ENGINE is None:
            from rapidocr_onnxruntime import RapidOCR
            _OCR_ENGINE = RapidOCR()
        arr = np.asarray(img.convert("RGB"))
        res, _ = _OCR_ENGINE(arr)
        if not res:
            return 0
        text = " ".join(str(item[1]) for item in res if len(item) >= 2)
        return len(re.findall(r"[A-Za-z]", text))
    except Exception:
        return 0


def upscale_scene_1080p(img: Image.Image) -> Image.Image:
    """Upscale a 16:9 scene to 1920x1080 using Real-ESRGAN in tools/realesrgan/ if installed,
    else crisp Lanczos + gentle unsharp mask."""
    rgb = img.convert("RGB")
    if rgb.size == FINAL_SCENE_SIZE:
        return rgb
    esrgan = C.ROOT / "tools" / "realesrgan" / "realesrgan-ncnn-vulkan.exe"
    if esrgan.is_file():
        try:
            import tempfile
            td = Path(tempfile.mkdtemp())
            inp, out = td / "in.png", td / "out.png"
            rgb.save(inp, format="PNG")
            subprocess.run(
                [str(esrgan), "-i", str(inp), "-o", str(out), "-n", "realesrgan-x4plus-anime", "-s", "2"],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90,
            )
            if out.is_file():
                with Image.open(out) as up:
                    return up.convert("RGB").resize(FINAL_SCENE_SIZE, Image.LANCZOS)
        except Exception:
            pass
    up = rgb.resize(FINAL_SCENE_SIZE, Image.LANCZOS)
    return up.filter(ImageFilter.UnsharpMask(radius=1.2, percent=90, threshold=3))


def call_worker_image(
    prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    width: int = SCENE_SIZE[0],
    height: int = SCENE_SIZE[1],
    steps: int = 4,
    seed: int | None = None,
) -> tuple[bytes, dict[str, int]]:
    """Call POST <CLOUD_WORKER_URL>/pc/image and return (image_bytes, neuron_headers)."""
    C.load_env()
    base = os.environ.get("CLOUD_WORKER_URL", "").strip().rstrip("/")
    key = os.environ.get("PC_WORKER_KEY", "").strip()
    if not base or not key:
        raise RuntimeError("CLOUD_WORKER_URL or PC_WORKER_KEY not set in .env")
    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "width": int(width),
        "height": int(height),
        "steps": int(steps),
    }
    if seed is not None:
        payload["seed"] = int(seed)
    req = urllib.request.Request(
        f"{base}/pc/image",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "X-PC-Key": key,
            "Content-Type": "application/json",
            "User-Agent": "btb-images-auto/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
            meta = {
                "neurons_est": int(resp.headers.get("X-Neurons-Est", "0") or 0),
                "neurons_used": int(resp.headers.get("X-Neurons-Used", "0") or 0),
                "neurons_limit": int(resp.headers.get("X-Neurons-Limit", str(DAILY_NEURON_CAP)) or DAILY_NEURON_CAP),
            }
            return raw, meta
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Worker /pc/image HTTP {exc.code}: {body[:300]}") from exc


def generate_one_image(
    item: dict[str, Any],
    dest: Path,
    *,
    seed: int,
    model: str = DEFAULT_MODEL,
    extra_note: str = "",
    generator_fn: Callable[..., tuple[bytes, dict[str, int]]] | None = None,
    ocr_fn: Callable[[Image.Image], int] | None = None,
) -> dict[str, Any]:
    """Generate, quality-check (OCR + blank, 1 auto-redo), upscale/cutout, and save one image."""
    gen = generator_fn or call_worker_image
    ocr = ocr_fn or ocr_letter_count
    is_obj = bool(item.get("is_obj"))
    w, h = THUMB_OBJ_SIZE if is_obj else SCENE_SIZE
    prompt = build_flux_prompt(item["description"], is_obj=is_obj, extra_note=extra_note)

    total_est = 0
    last_used = 0
    used_seed = seed
    redone_reason = ""
    img: Image.Image | None = None

    for attempt in range(2):
        cur_seed = seed if attempt == 0 else seed + 101
        raw, meta = gen(prompt, model=model, width=w, height=h, steps=4, seed=cur_seed)
        total_est += int(meta.get("neurons_est", 0))
        last_used = int(meta.get("neurons_used", last_used))
        used_seed = cur_seed
        cand = Image.open(io.BytesIO(raw))
        cand.load()
        blank = is_nearly_blank(cand)
        letters = ocr(cand) if not blank else 0
        img = cand
        if attempt == 0 and (blank or letters >= 3):
            redone_reason = "blank" if blank else f"ocr({letters} letters)"
            continue
        break

    assert img is not None
    dest.parent.mkdir(parents=True, exist_ok=True)
    if is_obj:
        # Cut out white background with rembg alpha matting
        tmp_p = dest.parent / f".tmp_{dest.name}"
        img.convert("RGBA").save(tmp_p, format="PNG")
        cut_img, _ = cutout(tmp_p, dest.parent / ".cutout_cache")
        try:
            tmp_p.unlink()
        except OSError:
            pass
        cut_img.save(dest, format="PNG")
        out_size = cut_img.size
    else:
        up = upscale_scene_1080p(img)
        up.save(dest, format="PNG", optimize=True)
        out_size = up.size

    return {
        "filename": item["filename"],
        "dest": str(dest),
        "size": list(out_size),
        "seed": used_seed,
        "neurons_est": total_est,
        "neurons_used_today": last_used,
        "redone": redone_reason or None,
    }


def build_flux_contact_sheet(
    entries: list[tuple[str, Path, Path | None]],
    out_path: Path,
) -> Path:
    """Render a labeled contact sheet. If `gemini_path` is provided for an item, draws Gemini | FLUX side by side."""
    cols = 3
    rows = max(1, (len(entries) + cols - 1) // cols)
    tw, th, lh = 480, 270, 36
    sheet = Image.new("RGB", (cols * tw, rows * (th + lh)), (11, 31, 58))
    d = ImageDraw.Draw(sheet)
    for idx, (label, flux_p, gem_p) in enumerate(entries):
        r, c = divmod(idx, cols)
        x0, y0 = c * tw, r * (th + lh)
        if gem_p is not None and gem_p.is_file():
            # Side-by-side: left half Gemini, right half FLUX
            hw = (tw - 12) // 2
            with Image.open(gem_p) as gi:
                sheet.paste(gi.convert("RGB").resize((hw, th - 8), Image.LANCZOS), (x0 + 4, y0 + 4))
            with Image.open(flux_p) as fi:
                sheet.paste(fi.convert("RGB").resize((hw, th - 8), Image.LANCZOS), (x0 + 8 + hw, y0 + 4))
            lbl = f"{label} (Gemini | FLUX)"
        else:
            with Image.open(flux_p) as fi:
                sheet.paste(fi.convert("RGB").resize((tw - 8, th - 8), Image.LANCZOS), (x0 + 4, y0 + 4))
            lbl = label
        d.rectangle([x0, y0 + th, x0 + tw, y0 + th + lh], fill=(11, 31, 58))
        d.text((x0 + 10, y0 + th + 9), lbl[:52], fill=(245, 183, 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="JPEG", quality=88)
    return out_path


def run_auto_images(
    slug: str,
    *,
    only: list[str] | None = None,
    extra_note: str = "",
    seed_offset: int = 0,
    model: str = DEFAULT_MODEL,
    root: Path | None = None,
    preserve_existing_gemini: bool = True,
    send_telegram: bool = True,
    generator_fn: Callable[..., tuple[bytes, dict[str, int]]] | None = None,
    ocr_fn: Callable[[Image.Image], int] | None = None,
) -> dict[str, Any]:
    """Generate all (or selected `only`) episode images with Workers AI FLUX + quality guard."""
    t0 = time.monotonic()
    pdir = (root or C.PROJECTS) / slug
    items = parse_episode_prompts(pdir)
    if only:
        want = {x.strip().lower().replace(".png", "") for x in only}
        items = [it for it in items if it["label"].lower() in want or it["filename"].lower().replace(".png", "") in want]

    # Check if Gemini images already exist in Drive Inbox or project images/
    inbox_imgs: dict[str, Path] = {}
    try:
        from . import drive as DRV
        broot = DRV.resolve_backup_root()
        if broot is not None:
            ib = broot / "Inbox" / slug
            if ib.is_dir():
                for f in ib.iterdir():
                    if f.is_file() and f.suffix.lower() in DRV.IMAGE_EXTS:
                        inbox_imgs[f.stem.lower()] = f
    except Exception:
        pass
    use_flux_dir = bool(preserve_existing_gemini and inbox_imgs)

    base_seed = episode_seed(slug) + int(seed_offset)
    results: list[dict[str, Any]] = []
    sheet_entries: list[tuple[str, Path, Path | None]] = []
    total_neurons = 0
    last_used_today = 0

    for item in items:
        if use_flux_dir and item["subdir"] == "images":
            dest = pdir / "images_flux" / item["filename"]
        elif use_flux_dir and item["subdir"] == "thumbs_src":
            dest = pdir / "images_flux" / item["filename"]
        else:
            dest = pdir / item["subdir"] / item["filename"]

        r = generate_one_image(
            item,
            dest,
            seed=base_seed,
            model=model,
            extra_note=extra_note,
            generator_fn=generator_fn,
            ocr_fn=ocr_fn,
        )
        results.append(r)
        total_neurons += r["neurons_est"]
        last_used_today = r["neurons_used_today"]
        gem_p = inbox_imgs.get(item["label"].lower())
        sheet_entries.append((item["label"], dest, gem_p))

    elapsed = round(time.monotonic() - t0, 1)
    log_dir = pdir / ("images_flux" if use_flux_dir else "images")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_doc = {
        "slug": slug,
        "model": model,
        "seed": base_seed,
        "elapsed_s": elapsed,
        "total_neurons_est": total_neurons,
        "neurons_used_today": last_used_today,
        "saved_to_flux_dir": use_flux_dir,
        "images": results,
    }
    (log_dir / "auto_log.json").write_text(json.dumps(log_doc, indent=2), encoding="utf-8")

    sheet_path = build_flux_contact_sheet(sheet_entries, pdir / "build" / "flux_contact_sheet.jpg")

    if send_telegram and sheet_path.is_file():
        asyncio.run(_send_flux_sheet_to_telegram(slug, sheet_path, items, total_neurons, last_used_today))

    return {
        "ok": True,
        "slug": slug,
        "model": model,
        "seed": base_seed,
        "count": len(results),
        "elapsed_s": elapsed,
        "total_neurons_est": total_neurons,
        "neurons_used_today": last_used_today,
        "saved_to_flux_dir": use_flux_dir,
        "contact_sheet": str(sheet_path),
        "results": results,
    }


async def _send_flux_sheet_to_telegram(
    slug: str,
    sheet_path: Path,
    items: list[dict[str, Any]],
    total_neurons: int,
    used_today: int,
) -> None:
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("ADMIN_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("✅ Use all", callback_data=f"flux_use_all:{slug}"),
            InlineKeyboardButton("✍️ Redo with note", callback_data=f"flux_note:{slug}"),
        ]
    ]
    btn_row: list[InlineKeyboardButton] = []
    for it in items:
        lbl = it["label"]
        btn_row.append(InlineKeyboardButton(f"🔁 {lbl}", callback_data=f"flux_redo:{slug}:{lbl}"))
        if len(btn_row) == 3:
            rows.append(btn_row)
            btn_row = []
    if btn_row:
        rows.append(btn_row)

    kb = InlineKeyboardMarkup(rows)
    cap = (
        f"🎨 FLUX auto-images for '{slug}' ({len(items)} images)\n"
        f"Neurons this run: ~{total_neurons} | Today: {used_today} / 10,000\n"
        f"Tap ✅ Use all, 🔁 to redo one image, or reply `/reimage {slug} IMG05 <note>`."
    )
    async with Bot(token=token) as bot:
        with open(sheet_path, "rb") as f:
            await bot.send_photo(chat_id=int(chat_id), photo=f, caption=cap[:1024], reply_markup=kb)
