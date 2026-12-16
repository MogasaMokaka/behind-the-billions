"""Phase EP1 Step 7 — Google Drive (5 TB) storage layout, detection, and Inbox image pull."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

from . import config as C
from . import scenes as S

DRIVE_SUBFOLDERS = ("Inbox", "Review", "Published", "Archive", "Assets")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def detect_google_drive() -> Path | None:
    """Return `<Drive>/My Drive/BehindTheBillions` if Google Drive for Desktop is mounted, else None."""
    candidates: list[Path] = []
    for letter in ("G", "H", "I", "D", "E", "F"):
        candidates.append(Path(f"{letter}:\\My Drive"))
    home = Path.home()
    candidates.extend([home / "Google Drive" / "My Drive", home / "My Drive"])
    for c in candidates:
        try:
            if c.is_dir():
                return c / "BehindTheBillions"
        except OSError:
            continue
    return None


def resolve_backup_root(backup_dir: Path | str | None = None) -> Path | None:
    """Resolve backup root from explicit arg, BACKUP_DIR in .env, or detected Google Drive."""
    if backup_dir is not None:
        s = str(backup_dir).strip()
        return Path(s) if (s and s != ".") else None
    C.load_env()
    s = os.environ.get("BACKUP_DIR", "").strip()
    if s:
        return Path(s)
    return detect_google_drive()


def ensure_drive_layout(backup_root: Path) -> dict[str, Path]:
    """Create BehindTheBillions/{Inbox,Review,Published,Archive,Assets} folders."""
    out: dict[str, Path] = {}
    for name in DRIVE_SUBFOLDERS:
        p = backup_root / name
        p.mkdir(parents=True, exist_ok=True)
        out[name] = p
    return out


def _expected_project_images(pdir: Path) -> tuple[list[str], list[str]]:
    """Return (scene_image_names, thumb_image_names) expected for a project."""
    scene_imgs: list[str] = []
    sp = pdir / "scenes.json"
    if sp.is_file():
        try:
            proj = S.load_project(pdir.name, root=pdir.parent)
            seen: set[str] = set()
            for sc in proj.scenes:
                for role, rel in S.asset_refs(sc):
                    if role == "mascot" or str(rel).startswith("mascot/"):
                        continue
                    fname = Path(rel).name
                    if fname not in seen:
                        seen.add(fname)
                        scene_imgs.append(fname)
        except Exception:
            pass
    thumb_imgs: list[str] = []
    pkg_p = pdir / "packaging.json"
    if pkg_p.is_file():
        try:
            pkg = json.loads(pkg_p.read_text(encoding="utf-8"))
            for th in pkg.get("thumbnails", [])[:3]:
                vid = str(th.get("id") or "A").upper()
                thumb_imgs.append(f"thumb_obj_{vid}.png")
                thumb_imgs.append(f"thumb_bg_{vid}.png")
        except Exception:
            pass
    return sorted(scene_imgs), thumb_imgs


def _match_image_name(fname: str, expected_scene: list[str], expected_thumb: list[str]) -> tuple[str | None, str]:
    """Match an inbox filename to (target_name, target_subdir). Returns (None, '') if unmatched."""
    low = fname.lower()
    stem = Path(fname).stem.lower()
    # Direct match against expected scene images
    for exp in expected_scene:
        if low == exp.lower() or stem == Path(exp).stem.lower():
            return exp, "images"
    # Match numeric patterns like img01, 01, scene_01 -> IMG01.png
    m = re.search(r"(?:img[_\-\s]*)?(\d{1,2})\b", stem)
    if m and not stem.startswith("thumb"):
        idx = int(m.group(1))
        cand = f"IMG{idx:02d}.png"
        for exp in expected_scene:
            if exp.lower() == cand.lower():
                return exp, "images"
    # Direct match against thumbnail images
    for exp in expected_thumb:
        if low == exp.lower() or stem == Path(exp).stem.lower():
            return exp, "thumbs_src"
    return None, ""


def _downscale_and_save(src: Path, dest: Path, *, max_width: int = 1920, cutout_white: bool = False) -> None:
    """Copy/downscale image to max_width px (preserving aspect ratio). Optionally rembg-cutout white bg."""
    from PIL import Image
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(src) as im:
            im.load()
            if im.width > max_width:
                nh = max(1, int(round(im.height * max_width / im.width)))
                im = im.resize((max_width, nh), Image.LANCZOS)
            if cutout_white:
                from .render.layers import cutout
                tmp_src = dest.parent / f".tmp_{dest.name}"
                im.convert("RGBA").save(tmp_src, format="PNG")
                cut_img, _ = cutout(tmp_src, dest.parent / ".cutout_cache")
                try:
                    tmp_src.unlink()
                except OSError:
                    pass
                cut_img.save(dest, format="PNG")
                return
            if dest.suffix.lower() == ".png":
                im.save(dest, format="PNG", optimize=True)
            else:
                im.convert("RGB").save(dest, format="JPEG", quality=92)
    except Exception:
        shutil.copy2(src, dest)


def _build_inbox_contact_sheet(mappings: list[tuple[str, Path]], out_path: Path) -> Path | None:
    """Render a labeled contact sheet (`IMG01 = orig.png`) so Jaqcus can confirm/swap in Telegram."""
    if not mappings:
        return None
    from PIL import Image, ImageDraw
    cols = min(3, len(mappings))
    rows = (len(mappings) + cols - 1) // cols
    tw, th, label_h = 360, 202, 34
    sheet = Image.new("RGB", (cols * tw, rows * (th + label_h)), (11, 31, 58))
    d = ImageDraw.Draw(sheet)
    for idx, (label, path) in enumerate(mappings):
        r, c = divmod(idx, cols)
        x0, y0 = c * tw, r * (th + label_h)
        try:
            with Image.open(path) as im:
                thumb = im.convert("RGB").resize((tw - 8, th - 8), Image.LANCZOS)
                sheet.paste(thumb, (x0 + 4, y0 + 4))
        except Exception:
            d.rectangle([x0 + 4, y0 + 4, x0 + tw - 4, y0 + th - 4], fill=(22, 51, 92))
        d.rectangle([x0, y0 + th, x0 + tw, y0 + th + label_h], fill=(11, 31, 58))
        d.text((x0 + 8, y0 + th + 8), label[:46], fill=(245, 183, 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="JPEG", quality=88)
    return out_path


def pull_inbox_images(
    slug: str,
    root: Path | None = None,
    backup_dir: Path | str | None = None,
    map_by_order: bool = True,
) -> dict[str, Any]:
    """Copy images from `<Drive>/Inbox/<slug>/` into `projects/<slug>/images/` (or `thumbs_src/`).
    Matches by IMGxx / thumb_* filename first; remaining files map by creation/mtime order (oldest = next IMGxx,
    then THUMB_OBJ_A.. / THUMB_BG_A..) when `map_by_order=True`. Builds a contact sheet for confirmation."""
    broot = resolve_backup_root(backup_dir)
    if broot is None:
        return {
            "ok": False,
            "skipped": True,
            "copied": [],
            "unmatched": [],
            "missing": [],
            "contact_sheet": None,
            "message": "BACKUP_DIR / Google Drive not configured.",
        }

    pdir = (root or C.PROJECTS) / slug
    if not pdir.is_dir():
        raise FileNotFoundError(f"Project folder not found: {pdir}")

    ensure_drive_layout(broot)
    inbox_dir = broot / "Inbox" / slug
    inbox_dir.mkdir(parents=True, exist_ok=True)

    exp_scene, exp_thumb = _expected_project_images(pdir)
    copied: list[str] = []
    unmatched: list[str] = []
    mappings: list[tuple[str, Path]] = []
    used_targets: set[tuple[str, str]] = set()
    leftover_files: list[Path] = []

    inbox_files = sorted(
        [f for f in inbox_dir.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS],
        key=lambda p: (p.stat().st_ctime, p.stat().st_mtime, p.name.lower()),
    )

    # Pass 1: exact / pattern filename matches
    for f in inbox_files:
        target_name, subdir = _match_image_name(f.name, exp_scene, exp_thumb)
        if not target_name:
            leftover_files.append(f)
            continue
        dest_dir = pdir / subdir
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / target_name
        _downscale_and_save(f, dest, max_width=1920, cutout_white=target_name.lower().startswith("thumb_obj_"))
        used_targets.add((subdir, target_name.lower()))
        copied.append(f"{subdir}/{target_name}")
        mappings.append((f"{target_name} = {f.name}", dest))

    # Pass 2: map remaining random-named Gemini downloads by oldest-first order
    if leftover_files and map_by_order:
        remaining_slots: list[tuple[str, str]] = []
        for e in exp_scene:
            if ("images", e.lower()) not in used_targets:
                remaining_slots.append(("images", e))
        for e in exp_thumb:
            if ("thumbs_src", e.lower()) not in used_targets:
                remaining_slots.append(("thumbs_src", e))
        for f in leftover_files:
            if remaining_slots:
                subdir, target_name = remaining_slots.pop(0)
                dest_dir = pdir / subdir
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest = dest_dir / target_name
                _downscale_and_save(f, dest, max_width=1920, cutout_white=target_name.lower().startswith("thumb_obj_"))
                copied.append(f"{subdir}/{target_name}")
                mappings.append((f"{target_name} = {f.name}", dest))
            else:
                unmatched.append(f.name)
    else:
        unmatched.extend(f.name for f in leftover_files)

    sheet_path = _build_inbox_contact_sheet(mappings, pdir / "build" / "inbox_confirm.jpg")
    have_scene = {p.name.lower() for p in (pdir / "images").glob("*")} if (pdir / "images").is_dir() else set()
    missing = [e for e in exp_scene if e.lower() not in have_scene]
    return {
        "ok": True,
        "skipped": False,
        "inbox_dir": str(inbox_dir),
        "copied": copied,
        "unmatched": unmatched,
        "missing": missing,
        "mappings": [m[0] for m in mappings],
        "contact_sheet": str(sheet_path) if sheet_path else None,
        "message": f"Pulled {len(copied)} image(s) from {inbox_dir}; {len(unmatched)} unmatched; {len(missing)} still missing.",
    }
