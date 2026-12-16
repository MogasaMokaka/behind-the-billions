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


def pull_inbox_images(
    slug: str,
    root: Path | None = None,
    backup_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Copy matching images from `<Drive>/Inbox/<slug>/` into `projects/<slug>/images/` (or `thumbs_src/`)."""
    broot = resolve_backup_root(backup_dir)
    if broot is None:
        return {
            "ok": False,
            "skipped": True,
            "copied": [],
            "unmatched": [],
            "missing": [],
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

    for f in sorted(inbox_dir.iterdir()):
        if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
            continue
        target_name, subdir = _match_image_name(f.name, exp_scene, exp_thumb)
        if not target_name:
            unmatched.append(f.name)
            continue
        dest_dir = pdir / subdir
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / target_name
        shutil.copy2(f, dest)
        copied.append(f"{subdir}/{target_name}")

    have_scene = {p.name.lower() for p in (pdir / "images").glob("*")} if (pdir / "images").is_dir() else set()
    missing = [e for e in exp_scene if e.lower() not in have_scene]
    return {
        "ok": True,
        "skipped": False,
        "inbox_dir": str(inbox_dir),
        "copied": copied,
        "unmatched": unmatched,
        "missing": missing,
        "message": f"Pulled {len(copied)} image(s) from {inbox_dir}; {len(unmatched)} unmatched; {len(missing)} still missing.",
    }
