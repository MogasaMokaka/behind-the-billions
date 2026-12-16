"""Phase 06 — Resumable, idempotent pipeline orchestrator, backup, and cleanup.

State machine:
  topic -> researched -> scripted -> script_approved -> images_ready
  -> voice_ready -> aligned -> rendered -> shorts_done -> thumbs_done -> published
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Any

from . import config as C
from . import gates as GATES
from . import logging_setup as LOG
from . import scenes as S
from . import tracking as TR
from .audio import clean as CLEAN
from .bot import state as ST
from .captions import align as ALIGN
from .captions import render as CAP_RENDER
from .captions import srt as SRT
from .gemini import steps as GSTEPS
from .render import pipeline as PIPE
from .shorts import pipeline as SHORTS
from .thumbs import compose as THUMBS

log = logging.getLogger("btb.orchestrator")


def _should_run(state: dict[str, Any], stage: str, force: bool) -> bool:
    if force:
        return True
    return not ST.is_stage_done(state, stage)


def run_pipeline(slug: str, topic: str | None = None, force: bool = False,
                 dry_run: bool = False, preview: bool = False,
                 root: Path | None = None, quiet: bool = False,
                 allow_tts: bool = False, allow_unverified: bool = False) -> dict[str, Any]:
    """Run all automated stages from `topic` through `thumbs_done`, resuming cleanly."""
    LOG.setup_logging()
    base = root or C.PROJECTS
    pdir = base / slug
    pdir.mkdir(parents=True, exist_ok=True)
    st = ST.load_state(slug, root=base)
    resolved_topic = (topic or st.get("topic") or slug.replace("-", " ").title()).strip()
    executed: list[str] = []

    def _step(stage: str, fn):
        nonlocal st
        if not _should_run(st, stage, force):
            if not quiet:
                print(f"  [skip] {stage} (already done)")
            return
        if not quiet:
            print(f"  [run]  {stage}...")
        try:
            fn()
            st = ST.mark_stage(slug, stage, root=base, topic=resolved_topic)
            executed.append(stage)
        except Exception as exc:
            msg = LOG.format_step_error(stage, slug, exc)
            log.exception(msg)
            raise RuntimeError(msg) from exc

    # 1. topic
    _step("topic", lambda: None)

    # 2. researched
    _step("researched", lambda: GSTEPS.run_research(slug, resolved_topic, dry_run=dry_run, root=base))

    # 3. scripted (script + scenes + imageprompts + package)
    def _do_scripted():
        GSTEPS.run_script(slug, dry_run=dry_run, root=base)
        GSTEPS.run_scenes(slug, dry_run=dry_run, root=base)
        GSTEPS.run_imageprompts(slug, dry_run=dry_run, root=base)
        GSTEPS.run_package(slug, dry_run=dry_run, root=base)

    _step("scripted", _do_scripted)

    # 4. script_approved (auto-approved in CLI/dry-run batch run)
    _step("script_approved", lambda: None)

    # 5. images_ready (placeholders fill any missing images)
    _step("images_ready", lambda: None)

    # 6. voice_ready
    _step("voice_ready", lambda: None)

    # 7. aligned
    def _do_aligned():
        if dry_run:
            return
        proj = S.load_project(slug, root=base)
        aud_dir = pdir / "audio"
        sec_files = []
        for sec in proj.sections:
            matches = sorted(aud_dir.glob(f"{sec['id']}.*")) if aud_dir.is_dir() else []
            if matches:
                sec_files.append((sec["id"], matches[0]))
        if len(sec_files) == len(proj.sections) and sec_files:
            _, metas = CLEAN.clean_and_join_sections(sec_files, proj.build)
            ALIGN.align_project(proj, metas)

    _step("aligned", _do_aligned)

    # 8. rendered
    def _do_rendered():
        proj = S.load_project(slug, root=base)
        caps = None
        words_path = proj.build / "aligned_words.json"
        if not dry_run and words_path.is_file():
            words = json.loads(words_path.read_text(encoding="utf-8"))
            SRT.write_srt(words, proj.out / f"{slug}.srt")
            W, H, _, _, _ = PIPE._resolve_video_settings("long", preview, None, None)
            caps = CAP_RENDER.LongCaptions(words, W, H)
        PIPE.render_project(
            slug, preview=preview, dry_run=dry_run, captions=caps, root=base, quiet=quiet,
            allow_tts=allow_tts, allow_unverified=allow_unverified,
        )

    _step("rendered", _do_rendered)

    # 9. shorts_done (skipped when brand.yaml shorts.enabled is false)
    if C.shorts_enabled():
        _step("shorts_done", lambda: SHORTS.generate_shorts(slug, dry_run=dry_run, preview=preview, root=base, quiet=quiet))
    elif not quiet:
        print("  [skip] shorts_done (shorts paused in config/brand.yaml)")

    # 10. thumbs_done
    _step("thumbs_done", lambda: THUMBS.generate_thumbnails(slug, root=base))

    return {
        "slug": slug,
        "topic": resolved_topic,
        "stage": st["stage"],
        "executed": executed,
        "state_path": str(ST.state_path(slug, root=base)),
    }


def _resolve_backup_root(backup_dir: Path | str | None) -> Path | None:
    from . import drive as DRV
    return DRV.resolve_backup_root(backup_dir)


def backup_review(slug: str, root: Path | None = None, backup_dir: Path | None = None) -> dict[str, Any]:
    """Copy `out/` (video, Shorts, thumbnails, srt) + `packaging.json` to `BACKUP_DIR/Review/<slug>/`."""
    broot = _resolve_backup_root(backup_dir)
    if broot is None:
        msg = "BACKUP_DIR is not set in .env — skipping Review backup."
        log.warning(msg)
        return {"ok": False, "skipped": True, "message": msg}

    src = (root or C.PROJECTS) / slug
    if not src.is_dir():
        raise FileNotFoundError(f"Project folder not found: {src}")

    dest = broot / "Review" / slug
    dest.mkdir(parents=True, exist_ok=True)
    copied = 0

    out_dir = src / "out"
    if out_dir.is_dir():
        shutil.copytree(out_dir, dest / "out", dirs_exist_ok=True)
        copied += sum(1 for p in out_dir.rglob("*") if p.is_file())
    pkg = src / "packaging.json"
    if pkg.is_file():
        shutil.copy2(pkg, dest / "packaging.json")
        copied += 1

    return {"ok": True, "skipped": False, "dest": str(dest), "files_copied": copied,
            "message": f"Backed up {copied} review file(s) to {dest}"}


def backup_project(slug: str, root: Path | None = None, backup_dir: Path | None = None) -> dict[str, Any]:
    """Archive a published project to Drive: MOVE heavy folders (out/, audio/, images/, thumbs_src/)
    to Published/<slug>/, delete local build/ cache, and keep small text files in the repo."""
    from . import drive as DRV
    broot = _resolve_backup_root(backup_dir)
    if broot is None:
        msg = "BACKUP_DIR is not set in .env — skipping Published backup."
        log.warning(msg)
        return {"ok": False, "skipped": True, "message": msg}

    src = (root or C.PROJECTS) / slug
    if not src.is_dir():
        raise FileNotFoundError(f"Project folder not found: {src}")

    DRV.ensure_drive_layout(broot)
    review_dir = broot / "Review" / slug
    dest = broot / "Published" / slug
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Move existing Review/<slug> into Published/<slug> first
    if review_dir.is_dir():
        if dest.is_dir():
            shutil.copytree(review_dir, dest, dirs_exist_ok=True)
            shutil.rmtree(review_dir)
        else:
            shutil.move(str(review_dir), str(dest))
    else:
        dest.mkdir(parents=True, exist_ok=True)

    copied = 0
    # Copy small rebuildable text files (stay in repo AND backed up on Drive)
    text_names = (
        "research.md", "facts.json", "FACT_CHECK.md", "script.md", "script.json",
        "scenes.json", "image_prompts.md", "packaging.json", "shorts.json",
        "state.json", "RECORD_ME.md",
    )
    for fname in text_names:
        f = src / fname
        if f.is_file():
            shutil.copy2(f, dest / fname)
            copied += 1
    for cf in src.glob("script_claude_v*.md"):
        if cf.is_file():
            shutil.copy2(cf, dest / cf.name)
            copied += 1

    # MOVE heavy folders (out/, audio/, images/, thumbs_src/) to Drive Published/<slug>/ — keeps C: light!
    moved = 0
    for sub in ("out", "audio", "images", "thumbs_src"):
        sdir = src / sub
        if sdir.is_dir():
            tdir = dest / sub
            shutil.copytree(sdir, tdir, dirs_exist_ok=True)
            moved += sum(1 for p in sdir.rglob("*") if p.is_file())
            shutil.rmtree(sdir)

    # Delete local build/ cache immediately
    bdir = src / "build"
    if bdir.is_dir():
        shutil.rmtree(bdir)

    st = ST.load_state(slug, root=root)
    st["backed_up"] = True
    st["archived_to"] = str(dest)
    ST.save_state(slug, st, root=root)
    return {
        "ok": True,
        "skipped": False,
        "dest": str(dest),
        "files_copied": copied + moved,
        "files_moved": moved,
        "message": f"Archived '{slug}' to {dest} (moved {moved} heavy file(s), copied {copied} text file(s), cleared build/)",
    }


def mark_published(slug: str, youtube_url: str, root: Path | None = None,
                   dry_run: bool = False, csv_path: Path | None = None,
                   backup_dir: Path | None = None, allow_unverified: bool = False) -> dict[str, Any]:
    """Mark a project published, log it in tracking.csv, back it up, and announce on channel if configured."""
    base = root or C.PROJECTS
    pdir = base / slug
    GATES.check_facts_gate(pdir, step="published", allow_unverified=allow_unverified, dry_run=dry_run)
    title = slug
    for fname in ("packaging.json", "scenes.json", "script.json"):
        p = pdir / fname
        if p.is_file():
            d = json.loads(p.read_text(encoding="utf-8"))
            title = d.get("title") or (d.get("titles", [slug])[0] if d.get("titles") else slug)
            break

    pub_date = time.strftime("%Y-%m-%d")
    if not dry_run:
        try:
            from . import git_sync
            git_sync.pull_rebase_with_bank_merge()
        except Exception:
            pass
    ST.mark_stage(slug, "published", root=base, youtube_url=youtube_url, published_at=pub_date)
    TR.upsert_row(slug, {"title": title, "publish_date": pub_date, "url": youtube_url}, csv_path=csv_path)

    bkp = backup_project(slug, root=base, backup_dir=backup_dir)
    channel_status = ""
    try:
        from .channel import poster
        ch_res = poster.post_new_video(slug, youtube_url, root=base, dry_run=dry_run)
        channel_status = ch_res.get("message", "")
    except ImportError:
        channel_status = ""
    except Exception as exc:
        channel_status = f"Channel post skipped: {exc}"

    return {
        "slug": slug,
        "url": youtube_url,
        "publish_date": pub_date,
        "backup": bkp,
        "backup_status": bkp["message"],
        "channel_status": channel_status,
    }


def clean_project(slug: str, root: Path | None = None, confirmed: bool = False) -> str:
    """Delete `build/` cache for a published project to save disk space."""
    base = root or C.PROJECTS
    st = ST.load_state(slug, root=base)
    if st.get("stage") != "published":
        return f"Refusing to clean '{slug}': project is at stage '{st.get('stage')}', not 'published'."
    if not confirmed:
        return f"Clean aborted for '{slug}' (confirmation required)."
    bdir = base / slug / "build"
    if not bdir.is_dir():
        return f"No build/ folder to clean for '{slug}'."
    shutil.rmtree(bdir)
    return f"Deleted build/ cache for published project '{slug}'."


def clean_all_published(root: Path | None = None, confirmed: bool = False) -> str:
    """Delete build/ caches across every published project to free disk space."""
    if not confirmed:
        return "Clean aborted (pass --yes to confirm)."
    base = root or C.PROJECTS
    if not base.is_dir():
        return "No projects directory found."
    cleaned: list[str] = []
    freed_bytes = 0
    for pdir in sorted(base.iterdir()):
        if not pdir.is_dir():
            continue
        st = ST.load_state(pdir.name, root=base)
        if st.get("stage") != "published":
            continue
        bdir = pdir / "build"
        if bdir.is_dir():
            freed_bytes += sum(f.stat().st_size for f in bdir.rglob("*") if f.is_file())
            shutil.rmtree(bdir)
            cleaned.append(pdir.name)
    if not cleaned:
        return "No build/ caches found in published projects."
    return f"Cleaned {len(cleaned)} published project(s) ({', '.join(cleaned)}), freed {freed_bytes / (1024 * 1024):.1f} MB."
