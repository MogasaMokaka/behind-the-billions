"""Async Telegram control-panel bot (`python -m btb bot`).

Security:
- Strictly enforces ADMIN_CHAT_ID; all other chats/users are silently ignored.
- Respects Telegram limits (20 MB download, 50 MB upload).
- Persists per-project state in `projects/<slug>/state.json`.
- Runs heavy jobs in background worker threads (`asyncio.to_thread`) so the bot
  stays responsive and reports errors cleanly with the failing step.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from .. import config as C
from .. import gates as GATES
from .. import scenes as S
from ..audio import clean as CLEAN
from ..captions import align as ALIGN
from ..captions import render as CAP_RENDER
from ..captions import srt as SRT
from ..gemini import steps as GSTEPS
from ..render import pipeline as PIPE
from . import helpers as H
from . import state as ST

log = logging.getLogger("btb.bot")

HELP_TEXT = (
    "Behind the Billions — Control Panel\n\n"
    "Commands:\n"
    "/new — get 5 topic ideas and start a video\n"
    "/status — show current project stage & missing files\n"
    "/projects — list all projects\n"
    "/resume <slug> — switch to and resume a project\n"
    "/import <slug> — import a Gemini Deep Research export (.md/.txt/.docx)\n"
    "/usescript <slug> — load Claude's script_claude_vN.md & build scenes/prompts/packaging\n"
    "/logo <slug> [company] — fetch official logo from Wikidata/Commons or upload PNG/SVG\n"
    "/skipimages — continue with branded placeholders for missing images\n"
    "/buffer — list finished-but-unpublished videos\n"
    "/published <slug> <youtube_url> — mark video published (+ backup + channel post)\n"
    "/track <slug> — enter YouTube Studio stats for a video\n"
    "/clean <slug> — delete build/ cache for a published project\n"
    "/cancel — clear active project selection\n"
    "/help — show this help"
)


def _expected_images_for_project(pdir: Path) -> list[str]:
    sc_path = pdir / "scenes.json"
    if not sc_path.is_file():
        return []
    data = json.loads(sc_path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for sc in data.get("scenes", []):
        for role, rel in S.asset_refs(sc):
            if role == "mascot" or rel.startswith("mascot/"):
                continue
            found.add(Path(rel).name)
    return sorted(found)


def _expected_sections_for_project(pdir: Path) -> list[dict[str, str]]:
    for fname in ("scenes.json", "script.json"):
        p = pdir / fname
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
            return [
                {"id": s["id"], "name": s.get("name", s["id"]), "script": s.get("script", "")}
                for s in data.get("sections", [])
            ]
    return []


def _scan_received_images(pdir: Path, expected: list[str]) -> list[str]:
    img_dir = pdir / "images"
    if not img_dir.is_dir():
        return []
    existing = {p.name.lower(): p.name for p in img_dir.iterdir() if p.is_file()}
    return [e for e in expected if e.lower() in existing]


def _scan_received_audio(pdir: Path, section_ids: list[str]) -> list[str]:
    aud_dir = pdir / "audio"
    if not aud_dir.is_dir():
        return []
    out = []
    for sid in section_ids:
        if any(aud_dir.glob(f"{sid}.*")):
            out.append(sid)
    return out


def _find_section_audio_files(pdir: Path, section_ids: list[str]) -> list[tuple[str, Path]]:
    aud_dir = pdir / "audio"
    out: list[tuple[str, Path]] = []
    for sid in section_ids:
        matches = sorted(aud_dir.glob(f"{sid}.*"))
        if matches:
            out.append((sid, matches[0]))
    return out


def _sync_project_audio_paths(pdir: Path) -> None:
    """Update scenes.json section audio filenames to match whatever extension Jaqcus uploaded."""
    sc_path = pdir / "scenes.json"
    if not sc_path.is_file():
        return
    data = json.loads(sc_path.read_text(encoding="utf-8"))
    aud_dir = pdir / "audio"
    changed = False
    for sec in data.get("sections", []):
        sid = sec["id"]
        matches = sorted(aud_dir.glob(f"{sid}.*")) if aud_dir.is_dir() else []
        if matches:
            rel = f"audio/{matches[0].name}"
            if sec.get("audio") != rel:
                sec["audio"] = rel
                changed = True
    if changed:
        sc_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


class BotController:
    """Core Telegram bot controller wrapping python-telegram-bot handlers."""

    def __init__(self, admin_chat_id: int, root: Path | None = None, dry_run: bool = False):
        self.admin_chat_id = int(admin_chat_id)
        self.root = root or C.PROJECTS
        self.dry_run = dry_run
        self._topics_cache: list[dict[str, Any]] = []
        self._running_jobs: dict[str, asyncio.Task] = {}

    def _allowed(self, update) -> bool:
        chat = getattr(update, "effective_chat", None)
        cid = getattr(chat, "id", None)
        return H.is_admin(cid, self.admin_chat_id)

    def _spawn(self, name: str, coro, chat_id: int, bot) -> None:
        async def _runner():
            try:
                await coro
            except Exception as exc:
                log.exception("Background job '%s' failed", name)
                await bot.send_message(
                    chat_id=chat_id,
                    text=f"Step '{name}' failed: {exc}\nFix the issue and use /resume to retry.",
                )
        task = asyncio.create_task(_runner())
        self._running_jobs[name] = task

    # -- Commands -------------------------------------------------------------

    async def cmd_help(self, update, context) -> None:
        if not self._allowed(update):
            return
        await update.effective_message.reply_text(HELP_TEXT)

    async def cmd_cancel(self, update, context) -> None:
        if not self._allowed(update):
            return
        ST.set_active_slug(None)
        await update.effective_message.reply_text("Cleared active project. Use /new or /resume <slug> anytime.")

    async def cmd_projects(self, update, context) -> None:
        if not self._allowed(update):
            return
        projs = ST.list_projects(root=self.root)
        if not projs:
            await update.effective_message.reply_text("No projects yet. Tap /new to start one.")
            return
        active = ST.get_active_slug()
        lines = ["Projects:"]
        for p in projs:
            mark = " (active)" if p["slug"] == active else ""
            lines.append(f"- {p['slug']} — stage: {p.get('stage', '?')}{mark}")
        lines.append("\nUse /resume <slug> to switch.")
        await update.effective_message.reply_text("\n".join(lines))

    async def cmd_status(self, update, context) -> None:
        if not self._allowed(update):
            return
        slug = ST.get_active_slug()
        if not slug:
            await update.effective_message.reply_text("No active project. Use /new or /resume <slug>.")
            return
        pdir = self.root / slug
        st = ST.load_state(slug, root=self.root)
        exp_img = st.get("images_expected") or _expected_images_for_project(pdir)
        rec_img = _scan_received_images(pdir, exp_img)
        secs = _expected_sections_for_project(pdir)
        sec_ids = [s["id"] for s in secs]
        rec_aud = _scan_received_audio(pdir, sec_ids)
        miss_img = [x for x in exp_img if x not in rec_img]
        miss_aud = [x for x in sec_ids if x not in rec_aud]
        msg = (
            f"Project: {slug}\n"
            f"Stage: {st.get('stage')}\n"
            f"Images: {len(rec_img)}/{len(exp_img)}"
            + (f" (missing: {', '.join(miss_img)})" if miss_img else " (all ready)") + "\n"
            f"Voice sections: {len(rec_aud)}/{len(sec_ids)}"
            + (f" (missing: {', '.join(miss_aud)})" if miss_aud else " (all ready)")
        )
        await update.effective_message.reply_text(msg)

    async def cmd_new(self, update, context) -> None:
        if not self._allowed(update):
            return
        await update.effective_message.reply_text("Brainstorming 5 topic ideas...")
        self._spawn(
            "topics",
            self._send_topics(update.effective_chat.id, context.bot),
            update.effective_chat.id,
            context.bot,
        )

    async def _send_topics(self, chat_id: int, bot) -> None:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        data = await asyncio.to_thread(GSTEPS.run_topics, self.dry_run, None, None, self.root)
        topics = data.get("topics", [])[:5]
        self._topics_cache = topics
        lines = ["Pick a topic for this week's video:\n"]
        buttons = []
        for idx, t in enumerate(topics):
            lines.append(f"{idx + 1}. {t['title']}\n   Hook: {t['hook']}\n   Why: {t.get('why_click', '')}")
            buttons.append([InlineKeyboardButton(f"{idx + 1}. {t['title'][:45]}", callback_data=f"topic:{idx}")])
        buttons.append([InlineKeyboardButton("More ideas", callback_data="topic:more")])
        await bot.send_message(
            chat_id=chat_id,
            text="\n".join(lines),
            reply_markup=InlineKeyboardMarkup(buttons),
        )

    async def cmd_resume(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        if not args:
            await update.effective_message.reply_text("Usage: /resume <slug>")
            return
        slug = args[0].strip()
        pdir = self.root / slug
        if not pdir.is_dir():
            await update.effective_message.reply_text(f"Project '{slug}' not found.")
            return
        ST.set_active_slug(slug)
        st = ST.load_state(slug, root=self.root)
        await update.effective_message.reply_text(f"Resumed '{slug}' at stage: {st.get('stage')}.")
        stage = st.get("stage", "topic")
        if stage in ("researched", "scripted"):
            await self._send_script_check(update.effective_chat.id, context.bot, slug)
        elif stage == "script_approved":
            await self._send_image_prompts(update.effective_chat.id, context.bot, slug)
        elif stage == "images_ready":
            await self._send_voice_prompts(update.effective_chat.id, context.bot, slug)
        elif stage == "voice_ready":
            self._spawn("align", self._run_align_step(update.effective_chat.id, context.bot, slug), update.effective_chat.id, context.bot)
        elif stage == "aligned":
            self._spawn("render", self._run_render_step(update.effective_chat.id, context.bot, slug), update.effective_chat.id, context.bot)

    async def cmd_import(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        if not args:
            await update.effective_message.reply_text("Usage: /import <slug> (then send your .md, .txt, or .docx Deep Research file)")
            return
        slug = re.sub(r"[^a-z0-9-]+", "-", args[0].strip().lower()).strip("-") or "video-project"
        ST.set_active_slug(slug)
        st = ST.load_state(slug, root=self.root)
        st["pending_action"] = {"type": "import", "slug": slug}
        ST.save_state(slug, st, root=self.root)
        await update.effective_message.reply_text(
            f"Ready to import Deep Research for '{slug}'. Send the `.md`, `.txt`, or `.docx` file now."
        )

    async def cmd_usescript(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        slug = args[0].strip() if args else (ST.get_active_slug() or "")
        if not slug:
            await update.effective_message.reply_text("Usage: /usescript <slug>")
            return
        ST.set_active_slug(slug)
        await update.effective_message.reply_text(f"Importing Claude's script for '{slug}' and building scenes, image prompts & packaging...")
        self._spawn(
            f"usescript:{slug}",
            self._run_usescript_flow(update.effective_chat.id, context.bot, slug),
            update.effective_chat.id,
            context.bot,
        )

    async def _run_usescript_flow(self, chat_id: int, bot, slug: str) -> None:
        from .. import script_import as SI
        res = await asyncio.to_thread(SI.import_claude_script, slug, root=self.root, run_chain=True, dry_run=self.dry_run, allow_unverified=True)
        ST.mark_stage(slug, "scripted", root=self.root, topic=res["title"])
        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"Loaded `{res['source_file']}` ✅ ({res['sections_count']} sections, {res['total_words']} words, "
                f"Flesch {res['flesch']}).\nBuilt {res.get('scenes_count', 0)} scenes + image_prompts.md + packaging.json."
            ),
        )
        await self._send_script_check(chat_id, bot, slug)

    async def cmd_logo(self, update, context) -> None:
        if not self._allowed(update):
            return
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        from ..thumbs import logo as LOGO

        args = getattr(context, "args", []) or []
        if not args:
            await update.effective_message.reply_text("Usage: /logo <slug> [Company name]")
            return
        slug = args[0].strip()
        company = " ".join(args[1:]).strip()
        ST.set_active_slug(slug)
        if not company:
            st = ST.load_state(slug, root=self.root)
            st["pending_action"] = {"type": "logo", "slug": slug}
            ST.save_state(slug, st, root=self.root)
            await update.effective_message.reply_text(f"Send the official PNG or SVG logo file for '{slug}' now.")
            return

        res = await asyncio.to_thread(LOGO.fetch_company_logo, slug, company, dry_run=self.dry_run, root=self.root)
        if res["status"] == "ok":
            meta = res["meta"]
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Use", callback_data=f"logo_ok:{slug}"),
                InlineKeyboardButton("❌ Don't use", callback_data=f"logo_no:{slug}"),
            ]])
            cap = f"Logo for {meta['company']} ({meta['wikidata_id']})\nSource: {meta['commons_url']}\nLicence: {meta['licence']}"
            with open(res["logo_png"], "rb") as f:
                await context.bot.send_photo(chat_id=update.effective_chat.id, photo=f, caption=cap, reply_markup=kb)
        elif res["status"] == "ambiguous":
            btns = [
                [InlineKeyboardButton(f"{c['label']} — {c['description'][:35]}", callback_data=f"logo_pick:{slug}:{c['id']}")]
                for c in res.get("candidates", [])[:3]
            ]
            await update.effective_message.reply_text(
                f"Multiple matches for '{company}'. Pick the right company:",
                reply_markup=InlineKeyboardMarkup(btns),
            )
        else:
            st = ST.load_state(slug, root=self.root)
            st["pending_action"] = {"type": "logo", "slug": slug}
            ST.save_state(slug, st, root=self.root)
            await update.effective_message.reply_text(res["message"])

    async def cmd_skipimages(self, update, context) -> None:
        if not self._allowed(update):
            return
        slug = ST.get_active_slug()
        if not slug:
            await update.effective_message.reply_text("No active project. Use /resume <slug> first.")
            return
        ST.mark_stage(slug, "images_ready", root=self.root, images_skipped=True)
        await update.effective_message.reply_text(
            f"Skipping remaining images for '{slug}' — missing ones will render as branded placeholders."
        )
        await self._send_voice_prompts(update.effective_chat.id, context.bot, slug)

    # -- Phase 06 commands (delegated cleanly if modules exist) ---------------

    async def cmd_buffer(self, update, context) -> None:
        if not self._allowed(update):
            return
        from .. import tracking
        items = tracking.get_buffer(root=self.root)
        if not items:
            await update.effective_message.reply_text("Buffer is empty (0/3 ready videos). Use /new to start one.")
            return
        lines = [f"Ready-to-publish buffer ({len(items)}/3 target):"]
        for it in items:
            lines.append(f"- {it['slug']} ({it['stage']})")
        await update.effective_message.reply_text("\n".join(lines))

    async def cmd_published(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        if len(args) < 2:
            await update.effective_message.reply_text("Usage: /published <slug> <youtube_url>")
            return
        slug, url = args[0].strip(), args[1].strip()
        from .. import orchestrator
        res = await asyncio.to_thread(orchestrator.mark_published, slug, url, self.root, self.dry_run)
        msg = f"Marked '{slug}' as published: {url}\nBackup: {res.get('backup_status', 'skipped')}"
        if res.get("channel_status"):
            msg += f"\nChannel: {res['channel_status']}"
        await update.effective_message.reply_text(msg)

    async def cmd_pullimages(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        slug = args[0].strip() if args else ST.get_active_slug()
        if not slug:
            await update.effective_message.reply_text("Usage: /pullimages <slug>")
            return
        from .. import drive as DRV
        res = await asyncio.to_thread(DRV.pull_inbox_images, slug, self.root)
        msg = res["message"]
        if res.get("unmatched"):
            msg += "\nUnmatched files in Drive Inbox (which IMGxx are these?): " + ", ".join(res["unmatched"])
        if res.get("missing"):
            msg += "\nStill missing: " + ", ".join(res["missing"])
        sheet = res.get("contact_sheet")
        if sheet and Path(sheet).is_file() and not self.dry_run:
            with open(sheet, "rb") as f:
                await update.effective_message.reply_photo(photo=f, caption=msg[:1024])
        else:
            await update.effective_message.reply_text(msg)

    async def cmd_release(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        if len(args) < 4:
            await update.effective_message.reply_text(
                "Usage: /release <slug> <youtube_url> <YYYY-MM-DD> <HH:MM>\n"
                "(Time is Africa/Dar_es_Salaam, same as YouTube Studio.)"
            )
            return
        slug, url, d_str, t_str = args[0].strip(), args[1].strip(), args[2].strip(), args[3].strip()
        from .. import release as REL
        try:
            entry = REL.schedule_release(slug, url, d_str, t_str, root=self.root)
        except Exception as exc:
            await update.effective_message.reply_text(f"Could not schedule release: {exc}")
            return
        # Commit release/<slug>/ + release/schedule.yaml and push
        if not self.dry_run:
            import subprocess
            try:
                subprocess.run(["git", "add", f"release/{slug}", "release/schedule.yaml"], cwd=C.ROOT, check=False)
                subprocess.run(["git", "commit", "-m", f"chore(release): schedule {slug}"], cwd=C.ROOT, check=False)
                subprocess.run(["git", "pull", "--rebase", "--autostash"], cwd=C.ROOT, check=False)
                subprocess.run(["git", "push"], cwd=C.ROOT, check=False)
            except Exception:
                pass
        preview = REL.render_post_caption(slug, url)
        when_eat = REL.format_utc_as_eat(entry["publish_at"])
        await update.effective_message.reply_text(
            f"✅ Scheduled '{slug}' for {when_eat} ({entry['publish_at']}).\n\n"
            f"Exact channel post preview:\n---\n{preview}"
        )

    async def cmd_releases(self, update, context) -> None:
        if not self._allowed(update):
            return
        from .. import release as REL
        await update.effective_message.reply_text(REL.format_releases_list())

    async def cmd_unrelease(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        if not args:
            await update.effective_message.reply_text("Usage: /unrelease <slug>")
            return
        slug = args[0].strip()
        from .. import release as REL
        ok = REL.unrelease(slug)
        if not ok:
            await update.effective_message.reply_text(f"No release entry found for '{slug}'.")
            return
        if not self.dry_run:
            import subprocess
            try:
                subprocess.run(["git", "add", "release/schedule.yaml"], cwd=C.ROOT, check=False)
                subprocess.run(["git", "commit", "-m", f"chore(release): unrelease {slug}"], cwd=C.ROOT, check=False)
                subprocess.run(["git", "pull", "--rebase", "--autostash"], cwd=C.ROOT, check=False)
                subprocess.run(["git", "push"], cwd=C.ROOT, check=False)
            except Exception:
                pass
        await update.effective_message.reply_text(f"❌ Cancelled scheduled release for '{slug}'.")

    async def cmd_track(self, update, context) -> None:
        if not self._allowed(update):
            return
        args = getattr(context, "args", []) or []
        if not args:
            await update.effective_message.reply_text("Usage: /track <slug>")
            return
        slug = args[0].strip()
        from .. import tracking
        fields = list(tracking.TRACK_PROMPT_FIELDS)
        ST.set_active_slug(slug)
        st = ST.load_state(slug, root=self.root)
        st["pending_action"] = {"type": "track", "slug": slug, "fields": fields, "index": 0, "values": {}}
        ST.save_state(slug, st, root=self.root)
        await update.effective_message.reply_text(
            f"Tracking YouTube Studio stats for '{slug}'. Send '-' to skip any field.\n"
            f"1/{len(fields)} — Enter `{fields[0]}`:"
        )

    async def cmd_clean(self, update, context) -> None:
        if not self._allowed(update):
            return
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        args = getattr(context, "args", []) or []
        slug = args[0].strip() if args else (ST.get_active_slug() or "")
        if not slug:
            await update.effective_message.reply_text("Usage: /clean <slug>")
            return
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton(f"Confirm clean {slug}", callback_data=f"clean_ok:{slug}"),
            InlineKeyboardButton("Cancel", callback_data="clean_no"),
        ]])
        await update.effective_message.reply_text(
            f"Delete build/ cache for '{slug}'? (Only allowed for published projects.)",
            reply_markup=kb,
        )

    # -- Callbacks ------------------------------------------------------------

    async def on_callback(self, update, context) -> None:
        if not self._allowed(update):
            return
        q = update.callback_query
        await q.answer()
        data = q.data or ""
        chat_id = update.effective_chat.id

        if data == "topic:more":
            await q.edit_message_text("Fetching 5 more topic ideas...")
            self._spawn("topics", self._send_topics(chat_id, context.bot), chat_id, context.bot)
            return

        if data.startswith("voice_pick:"):
            vname = data.split(":", 1)[1].strip()
            import yaml
            bp = C.CONFIG_DIR / "brand.yaml"
            bdata = yaml.safe_load(bp.read_text(encoding="utf-8")) or {}
            vcfg = bdata.get("voice") or {}
            vcfg["name"] = vname
            bdata["voice"] = vcfg
            bp.write_text(yaml.safe_dump(bdata, sort_keys=False, allow_unicode=True), encoding="utf-8")
            C.brand.cache_clear()
            await q.edit_message_text(f"🎙️ Saved Buck's voice: {vname} ✅")
            return

        if data.startswith("topic:"):
            idx = int(data.split(":")[1])
            if idx >= len(self._topics_cache):
                await context.bot.send_message(chat_id=chat_id, text="Topic list expired. Run /new again.")
                return
            chosen = self._topics_cache[idx]
            slug = re.sub(r"[^a-z0-9-]+", "-", chosen["slug"].lower()).strip("-") or "video-project"
            ST.set_active_slug(slug)
            ST.mark_stage(slug, "topic", root=self.root, topic=chosen["topic"])
            await q.edit_message_text(f"Selected: {chosen['title']}\nSlug: {slug}\nRunning research, script, scenes, image prompts & packaging...")
            self._spawn(
                f"make:{slug}",
                self._run_make_flow(chat_id, context.bot, slug, chosen["topic"]),
                chat_id,
                context.bot,
            )
            return

        if data.startswith("fact_ok:") or data.startswith("fact_fix:"):
            action, slug, fid = data.split(":", 2)
            verified = action == "fact_ok"
            if verified:
                doc = GSTEPS.load_facts(slug, root=self.root)
                target = next((f for f in doc.get("facts", []) if str(f.get("id", "")).upper() == fid.upper()), None)
                if target and target.get("weak_source"):
                    await q.edit_message_text(
                        f"{q.message.text}\n\n⚠️ Blocked: '{fid}' has a weak/unconfirmed source ({target.get('source_url') or 'none'}). "
                        f"Replace its source URL in facts.json with a primary filing before verifying."
                    )
                    return
            GSTEPS.verify_fact(slug, fid, verified=verified, root=self.root)
            label = "✅ Verified" if verified else "✏️ Marked needs fix"
            await q.edit_message_text(f"{q.message.text}\n\nStatus: {label}")
            return

        if data.startswith("script_ok:"):
            slug = data.split(":", 1)[1]
            ST.mark_stage(slug, "script_approved", root=self.root)
            await q.edit_message_text(f"Script approved for '{slug}' ✅")
            await self._send_image_prompts(chat_id, context.bot, slug)
            return

        if data.startswith("script_regen:"):
            slug = data.split(":", 1)[1]
            await q.edit_message_text(f"Regenerating script & scenes for '{slug}'...")
            self._spawn(
                f"regen:{slug}",
                self._regen_script(chat_id, context.bot, slug),
                chat_id,
                context.bot,
            )
            return

        if data.startswith("mm_accept:"):
            _, slug, sid, line_no = data.split(":", 3)
            st = ST.load_state(slug, root=self.root)
            acc = list(st.get("accepted_mismatches", []))
            key = f"{sid}:{line_no}"
            if key not in acc:
                acc.append(key)
            st["accepted_mismatches"] = acc
            ST.save_state(slug, st, root=self.root)
            await q.edit_message_text(f"{q.message.text}\n\n✅ Accepted.")
            remaining = [m for m in st.get("mismatches", []) if f"{m['section_id']}:{m['line_number']}" not in acc]
            if not remaining:
                ST.mark_stage(slug, "aligned", root=self.root)
                await context.bot.send_message(chat_id=chat_id, text=f"All lines cleared for '{slug}'. Starting render...")
                self._spawn(f"render:{slug}", self._run_render_step(chat_id, context.bot, slug), chat_id, context.bot)
            return

        if data.startswith("mm_rerecord:"):
            _, slug, sid = data.split(":", 2)
            await q.edit_message_text(f"{q.message.text}\n\n🎤 Send replacement audio file named `{sid}.m4a` (or caption `{sid}`).")
            return

        if data.startswith("make_shorts:"):
            slug = data.split(":", 1)[1]
            await q.edit_message_text(f"Generating Shorts for '{slug}'...")
            self._spawn(f"shorts:{slug}", self._run_shorts_step(chat_id, context.bot, slug), chat_id, context.bot)
            return

        if data.startswith("make_thumbs:"):
            slug = data.split(":", 1)[1]
            await q.edit_message_text(f"Generating 3 thumbnail variants for '{slug}'...")
            self._spawn(f"thumbs:{slug}", self._run_thumbs_step(chat_id, context.bot, slug), chat_id, context.bot)
            return

        if data.startswith("clean_ok:"):
            slug = data.split(":", 1)[1]
            from .. import orchestrator
            msg = await asyncio.to_thread(orchestrator.clean_project, slug, self.root, True)
            await q.edit_message_text(msg)
            return

        if data == "clean_no":
            await q.edit_message_text("Clean cancelled.")
            return

        if data.startswith("bank_ok:") or data.startswith("bank_no:"):
            action, fid = data.split(":", 1)
            from ..channel import bank
            if action == "bank_ok":
                bank.approve_fact(fid, approved=True)
                await q.edit_message_text(f"{q.message.text}\n\n✅ Approved for daily channel.")
            else:
                bank.approve_fact(fid, approved=False)
                await q.edit_message_text(f"{q.message.text}\n\n❌ Rejected.")
            return

        if data.startswith("logo_ok:") or data.startswith("logo_no:"):
            action, slug = data.split(":", 1)
            from ..thumbs import logo as LOGO
            approved = action == "logo_ok"
            LOGO.approve_logo(slug, approved=approved, root=self.root)
            status = "✅ Approved for thumbnails." if approved else "❌ Will not use this logo."
            await context.bot.send_message(chat_id=chat_id, text=f"Logo for '{slug}': {status}")
            return

        if data.startswith("gemini_script:"):
            slug = data.split(":", 1)[1]
            await q.edit_message_text(f"Generating Gemini backup script + scenes for '{slug}'...")
            self._spawn(
                f"regen:{slug}",
                self._regen_script(chat_id, context.bot, slug),
                chat_id,
                context.bot,
            )
            return

        if data.startswith("logo_pick:"):
            _, slug, qid = data.split(":", 2)
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
            from ..thumbs import logo as LOGO
            res = await asyncio.to_thread(LOGO.fetch_company_logo, slug, qid, qid=qid, dry_run=self.dry_run, root=self.root)
            if res["status"] == "ok":
                meta = res["meta"]
                kb = InlineKeyboardMarkup([[
                    InlineKeyboardButton("✅ Use", callback_data=f"logo_ok:{slug}"),
                    InlineKeyboardButton("❌ Don't use", callback_data=f"logo_no:{slug}"),
                ]])
                with open(res["logo_png"], "rb") as f:
                    await context.bot.send_photo(
                        chat_id=chat_id, photo=f,
                        caption=f"Logo ({qid})\nSource: {meta['commons_url']}",
                        reply_markup=kb,
                    )
            else:
                await context.bot.send_message(chat_id=chat_id, text=res["message"])
            return

    # -- Incoming files & text ------------------------------------------------

    async def on_text(self, update, context) -> None:
        if not self._allowed(update):
            return
        slug = ST.get_active_slug()
        if not slug:
            return
        st = ST.load_state(slug, root=self.root)
        pa = st.get("pending_action")
        if not pa or pa.get("type") != "track":
            return
        val = (update.effective_message.text or "").strip()
        fields = pa["fields"]
        idx = int(pa["index"])
        if val != "-":
            pa["values"][fields[idx]] = val
        idx += 1
        if idx < len(fields):
            pa["index"] = idx
            st["pending_action"] = pa
            ST.save_state(slug, st, root=self.root)
            await update.effective_message.reply_text(f"{idx + 1}/{len(fields)} — Enter `{fields[idx]}` (or `-` to skip):")
        else:
            from .. import tracking
            tracking.upsert_row(pa["slug"], pa["values"])
            st["pending_action"] = None
            ST.save_state(slug, st, root=self.root)
            await update.effective_message.reply_text(f"Saved tracking stats for '{pa['slug']}' ✅")

    async def on_file(self, update, context) -> None:
        if not self._allowed(update):
            return
        msg = update.effective_message
        slug = ST.get_active_slug()
        if not slug:
            await msg.reply_text("No active project. Use /new or /resume <slug> first.")
            return
        pdir = self.root / slug
        caption = msg.caption or ""

        # Determine file object, original name, mime, size, and whether voice note
        is_voice = msg.voice is not None
        if msg.document:
            fobj = msg.document
            fname = fobj.file_name or ""
            mime = fobj.mime_type or ""
            size = fobj.file_size
        elif msg.audio:
            fobj = msg.audio
            fname = fobj.file_name or f"audio.m4a"
            mime = fobj.mime_type or "audio/mp4"
            size = fobj.file_size
        elif msg.voice:
            fobj = msg.voice
            fname = "voice.ogg"
            mime = fobj.mime_type or "audio/ogg"
            size = fobj.file_size
        elif msg.photo:
            fobj = msg.photo[-1]
            fname = ""
            mime = "image/jpeg"
            size = fobj.file_size
        else:
            return

        ok_sz, sz_err = H.check_download_size(size)
        if not ok_sz:
            await msg.reply_text(sz_err)
            return

        # Handle Deep Research file upload when /import <slug> is active
        st_cur = ST.load_state(slug, root=self.root)
        pa = st_cur.get("pending_action") or {}
        ext_low = Path(fname).suffix.lower()
        if pa.get("type") == "import" and ext_low in {".md", ".txt", ".docx"}:
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
            from .. import research_import as RI
            pdir.mkdir(parents=True, exist_ok=True)
            dest = pdir / f"research_deep{ext_low}"
            tg_file = await context.bot.get_file(fobj.file_id)
            await tg_file.download_to_drive(str(dest))
            res = await asyncio.to_thread(RI.import_deep_research, slug, dest, None, self.root)
            ST.mark_stage(slug, "researched", root=self.root, topic=res["topic"], pending_action=None)
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("⚡ Use Gemini backup script", callback_data=f"gemini_script:{slug}"),
            ]])
            await msg.reply_text(
                f"Research imported ✅ ({res['facts_count']} facts, {res['weak_source_count']} weak).\n"
                f"Next: ask Claude to write the script for `{slug}`, then send `/usescript {slug}`.",
                reply_markup=kb,
            )
            return

        is_img = mime.startswith("image/") or Path(fname).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        is_aud = is_voice or mime.startswith("audio/") or Path(fname).suffix.lower() in {".m4a", ".mp3", ".wav", ".ogg", ".oga", ".aac"}

        if is_img:
            exp = _expected_images_for_project(pdir)
            mapped = H.map_image_filename(fname, caption, expected=exp)
            if not mapped:
                await msg.reply_text("Could not tell which image this is. Name it `IMG01.png` (or put `IMG01` in the caption).")
                return
            dest = pdir / "images" / mapped
            dest.parent.mkdir(parents=True, exist_ok=True)
            tg_file = await context.bot.get_file(fobj.file_id)
            await tg_file.download_to_drive(str(dest))
            rec = _scan_received_images(pdir, exp)
            missing = [x for x in exp if x not in rec]
            ST.mark_stage(slug, "images_ready" if not missing else "script_approved", root=self.root,
                          images_expected=exp, images_received=rec)
            reply = f"Saved `{mapped}` ({len(rec)}/{len(exp)})."
            if msg.photo:
                reply += "\nTip: send images as Files (uncompressed) for sharpest quality."
            if missing:
                reply += f"\nStill missing: {', '.join(missing)} (or /skipimages)."
            elif C.voice_mode() == "ai":
                reply += "\nAll images received! Using AI narrator voice (Buck's voice) — rendering video..."
            else:
                reply += "\nAll images received! Moving to voice recording..."
            await msg.reply_text(reply)
            if not missing:
                if C.voice_mode() == "ai":
                    ST.mark_stage(slug, "voice_ready", root=self.root)
                    self._spawn(
                        f"render:{slug}",
                        self._run_render_step(update.effective_chat.id, context.bot, slug),
                        update.effective_chat.id,
                        context.bot,
                    )
                else:
                    await self._send_voice_prompts(update.effective_chat.id, context.bot, slug)
            return

        if is_aud:
            secs = _expected_sections_for_project(pdir)
            sec_ids = [s["id"] for s in secs]
            default_ext = ".ogg" if is_voice else ".m4a"
            mapped = H.map_audio_filename(fname, caption, expected_sections=sec_ids, default_ext=default_ext)
            if not mapped:
                await msg.reply_text("Could not tell which section this audio belongs to. Name it `s01.m4a` (or put `s01` in the caption).")
                return
            dest = pdir / "audio" / mapped
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Remove older extension for same section if re-recorded
            stem = Path(mapped).stem
            for old in dest.parent.glob(f"{stem}.*"):
                if old.name != dest.name:
                    old.unlink()
            tg_file = await context.bot.get_file(fobj.file_id)
            await tg_file.download_to_drive(str(dest))
            _sync_project_audio_paths(pdir)
            rec = _scan_received_audio(pdir, sec_ids)
            missing = [x for x in sec_ids if x not in rec]
            warn = "\n⚠️ Voice note received — accepted, but sending M4A/MP3 as a File gives noticeably cleaner audio." if is_voice else ""
            if missing:
                ST.save_state(slug, {**ST.load_state(slug, root=self.root), "audio_expected": sec_ids, "audio_received": rec}, root=self.root)
                await msg.reply_text(f"Saved `{mapped}` ({len(rec)}/{len(sec_ids)}).{warn}\nStill missing: {', '.join(missing)}")
            else:
                ST.mark_stage(slug, "voice_ready", root=self.root, audio_expected=sec_ids, audio_received=rec, accepted_mismatches=[])
                await msg.reply_text(f"Saved `{mapped}` — all {len(sec_ids)} voice sections received!{warn}\nCleaning audio & aligning captions...")
                self._spawn(
                    f"align:{slug}",
                    self._run_align_step(update.effective_chat.id, context.bot, slug),
                    update.effective_chat.id,
                    context.bot,
                )

    # -- Background workflow steps --------------------------------------------

    async def _run_make_flow(self, chat_id: int, bot, slug: str, topic: str) -> None:
        await asyncio.to_thread(GSTEPS.run_make, slug, topic, self.dry_run, self.root, None)
        pdir = self.root / slug
        exp_img = _expected_images_for_project(pdir)
        secs = [s["id"] for s in _expected_sections_for_project(pdir)]
        ST.mark_stage(slug, "scripted", root=self.root, topic=topic, images_expected=exp_img, audio_expected=secs)
        await bot.send_message(chat_id=chat_id, text=f"Draft ready for '{slug}'! Sending script & numbers to review...")
        await self._send_script_check(chat_id, bot, slug)

    async def _regen_script(self, chat_id: int, bot, slug: str) -> None:
        await asyncio.to_thread(GSTEPS.run_script, slug, self.dry_run, self.root, None)
        await asyncio.to_thread(GSTEPS.run_scenes, slug, self.dry_run, self.root, None)
        await asyncio.to_thread(GSTEPS.run_imageprompts, slug, self.dry_run, self.root, None)
        await self._send_script_check(chat_id, bot, slug)

    async def _send_script_check(self, chat_id: int, bot, slug: str) -> None:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        pdir = self.root / slug
        secs = _expected_sections_for_project(pdir)
        for sec in secs:
            txt = f"[{sec['id']} — {sec['name']}]\n{sec['script']}"
            for chunk in H.chunk_text(txt):
                await bot.send_message(chat_id=chat_id, text=chunk)

        # Step 0b: Claude handles fact-checking; report count instead of sending per-fact buttons to Jaqcus
        facts_path = pdir / "facts.json"
        if facts_path.is_file():
            raw_f = json.loads(facts_path.read_text(encoding="utf-8"))
            flist = raw_f if isinstance(raw_f, list) else raw_f.get("facts", [])
            n_checked = sum(1 for f in flist if isinstance(f, dict) and f.get("verified") is True)
            await bot.send_message(chat_id=chat_id, text=f"Facts checked by Claude ✅ ({n_checked})")

        kb_done = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Approve script", callback_data=f"script_ok:{slug}"),
            InlineKeyboardButton("🔄 Regenerate script", callback_data=f"script_regen:{slug}"),
        ]])
        await bot.send_message(chat_id=chat_id, text="Ready to approve the script?", reply_markup=kb_done)

    async def _send_image_prompts(self, chat_id: int, bot, slug: str) -> None:
        pdir = self.root / slug
        ip_path = pdir / "image_prompts.md"
        if ip_path.is_file():
            for chunk in H.chunk_text(ip_path.read_text(encoding="utf-8")):
                await bot.send_message(chat_id=chat_id, text=chunk)
        await bot.send_message(
            chat_id=chat_id,
            text="Send each generated image as a File named `IMG01.png`… (or put `IMG01` in the caption).\n"
                 "Or send /skipimages to render with branded placeholders.",
        )

    async def _send_voice_prompts(self, chat_id: int, bot, slug: str) -> None:
        pdir = self.root / slug
        secs = _expected_sections_for_project(pdir)
        await bot.send_message(
            chat_id=chat_id,
            text="Record each section below and send it back **as a File** (M4A or MP3, under 20 MB):",
        )
        for sec in secs:
            await bot.send_message(
                chat_id=chat_id,
                text=f"File: `{sec['id']}.m4a` ({sec['name']})\n\n{sec['script']}",
            )

    async def _run_align_step(self, chat_id: int, bot, slug: str) -> None:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        pdir = self.root / slug
        proj = S.load_project(slug, root=self.root)
        sec_ids = [s["id"] for s in proj.sections]
        section_files = _find_section_audio_files(pdir, sec_ids)
        if self.dry_run:
            mismatches = []
        else:
            _, metas = await asyncio.to_thread(CLEAN.clean_and_join_sections, section_files, proj.build)
            align_res = await asyncio.to_thread(ALIGN.align_project, proj, metas)
            mismatches = align_res["mismatches"]

        st = ST.load_state(slug, root=self.root)
        st["mismatches"] = mismatches
        ST.save_state(slug, st, root=self.root)

        if mismatches:
            await bot.send_message(chat_id=chat_id, text=f"Found {len(mismatches)} line(s) that didn't match closely:")
            for m in mismatches:
                txt = (
                    f"Section {m['section_id']}, line {m['line_number']} doesn't match (ratio {m['match_ratio']}).\n"
                    f"Script: {m['script']}\nHeard: {m['heard']}"
                )
                kb = InlineKeyboardMarkup([[
                    InlineKeyboardButton(f"Re-record {m['section_id']}", callback_data=f"mm_rerecord:{slug}:{m['section_id']}"),
                    InlineKeyboardButton("Accept", callback_data=f"mm_accept:{slug}:{m['section_id']}:{m['line_number']}"),
                ]])
                await bot.send_message(chat_id=chat_id, text=txt, reply_markup=kb)
            return

        ST.mark_stage(slug, "aligned", root=self.root)
        await bot.send_message(chat_id=chat_id, text=f"Alignment clean for '{slug}'! Starting final render...")
        await self._run_render_step(chat_id, bot, slug)

    async def _run_render_step(self, chat_id: int, bot, slug: str) -> None:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        proj = S.load_project(slug, root=self.root)
        # Bot NEVER allows a TTS final render and strictly checks verified facts
        if not self.dry_run:
            try:
                GATES.check_tts_gate(proj, preview=False, allow_tts=False, dry_run=False, step="bot render")
            except GATES.SafetyGateError as exc:
                await bot.send_message(chat_id=chat_id, text=f"⛔ {exc}")
                return
            try:
                GATES.check_facts_gate(proj.dir, step="bot render", allow_unverified=False, dry_run=False)
            except GATES.SafetyGateError as exc:
                await bot.send_message(
                    chat_id=chat_id,
                    text=f"⛔ Render blocked: {len(exc.unverified_facts)} fact(s) used in scenes are not verified yet. Tap ✅ on each one below, then /resume {slug}:",
                )
                for f in exc.unverified_facts:
                    fid = f.get("id", "F?")
                    val = f"{f.get('value', '')} {f.get('unit', '')}".strip()
                    ftxt = f"Fact {fid}: {f.get('claim', '')}" + (f" = {val}" if val else "") + f"\nSource: {f.get('source', '')}"
                    kb = InlineKeyboardMarkup([[
                        InlineKeyboardButton("✅ Verified", callback_data=f"fact_ok:{slug}:{fid}"),
                        InlineKeyboardButton("✏️ Needs fix", callback_data=f"fact_fix:{slug}:{fid}"),
                    ]])
                    await bot.send_message(chat_id=chat_id, text=ftxt, reply_markup=kb)
                return

        srt_path = proj.out / f"{slug}.srt"
        words_path = proj.build / "aligned_words.json"
        caps = None
        if not self.dry_run and words_path.is_file():
            words = json.loads(words_path.read_text(encoding="utf-8"))
            SRT.write_srt(words, srt_path)
            W, H_px, _, _, _ = PIPE._resolve_video_settings("long", False, None, None)
            caps = CAP_RENDER.LongCaptions(words, W, H_px)

        plan = await asyncio.to_thread(
            PIPE.render_project, slug, False, self.dry_run, False, None, caps, None, None, self.root, True, True, False, False
        )
        ST.mark_stage(slug, "rendered", root=self.root)
        out_video = Path(plan["output"])

        if not self.dry_run and out_video.is_file():
            send_vid = await asyncio.to_thread(H.compress_for_telegram, out_video)
            ok_up, _ = H.check_upload_size(send_vid)
            if ok_up:
                with open(send_vid, "rb") as f:
                    await bot.send_video(chat_id=chat_id, video=f, caption=f"Preview for {slug}\nFull file: {out_video}")
            else:
                await bot.send_message(chat_id=chat_id, text=f"Rendered video exceeds 50 MB even after compression.\nFull file on disk: {out_video}")
            if srt_path.is_file():
                with open(srt_path, "rb") as f:
                    await bot.send_document(chat_id=chat_id, document=f, filename=srt_path.name)
        else:
            await bot.send_message(chat_id=chat_id, text=f"Render complete for '{slug}'.\nFull file on disk: {out_video}")

        pkg_path = proj.dir / "packaging.json"
        if pkg_path.is_file():
            pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
            titles = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(pkg.get("titles", [])))
            await bot.send_message(chat_id=chat_id, text=f"Title options:\n{titles}")
            for chunk in H.chunk_text(f"Description:\n{pkg.get('description', '')}"):
                await bot.send_message(chat_id=chat_id, text=chunk)

        buttons = []
        if C.shorts_enabled():
            buttons.append(InlineKeyboardButton("🎬 Make Shorts", callback_data=f"make_shorts:{slug}"))
        buttons.append(InlineKeyboardButton("🖼️ Make Thumbnails", callback_data=f"make_thumbs:{slug}"))
        kb = InlineKeyboardMarkup([buttons])
        await bot.send_message(chat_id=chat_id, text="Next step:", reply_markup=kb)

    async def _run_shorts_step(self, chat_id: int, bot, slug: str) -> None:
        from ..shorts import pipeline as SHORTS
        res = await asyncio.to_thread(SHORTS.generate_shorts, slug, self.dry_run, False, self.root)
        ST.mark_stage(slug, "shorts_done", root=self.root)
        for item in res.get("shorts", []):
            p = Path(item["output"])
            if not self.dry_run and p.is_file():
                send_p = await asyncio.to_thread(H.compress_for_telegram, p)
                ok_up, _ = H.check_upload_size(send_p)
                if ok_up:
                    with open(send_p, "rb") as f:
                        await bot.send_video(chat_id=chat_id, video=f, caption=f"{item['id']}: {item['title']}\n{item['caption']}")
        await bot.send_message(
            chat_id=chat_id,
            text=f"Shorts ready ({len(res.get('shorts', []))})! Reminder: set the Related Video link in YouTube Studio to the long video.",
        )

    async def _run_thumbs_step(self, chat_id: int, bot, slug: str) -> None:
        from ..thumbs import compose as THUMBS
        res = await asyncio.to_thread(THUMBS.generate_thumbnails, slug, self.root)
        ST.mark_stage(slug, "thumbs_done", root=self.root)
        sheet = Path(res["contact_sheet"])
        if not self.dry_run and sheet.is_file():
            with open(sheet, "rb") as f:
                await bot.send_photo(chat_id=chat_id, photo=f, caption="Phone-size contact sheet (320x180 each)")
        for tp in res.get("thumbnails", []):
            p = Path(tp)
            if not self.dry_run and p.is_file():
                with open(p, "rb") as f:
                    await bot.send_document(chat_id=chat_id, document=f, filename=p.name)
        pkg_path = self.root / slug / "packaging.json"
        titles_txt = ""
        if pkg_path.is_file():
            pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
            titles_txt = "\n".join(f"- {t}" for t in pkg.get("titles", [])[:3])
        await bot.send_message(
            chat_id=chat_id,
            text=f"3 thumbnails ready!\nTop 3 titles:\n{titles_txt}\n\nReminder: run A/B test titles & thumbnails in YouTube Studio (desktop).",
        )


def build_application(token: str, admin_chat_id: int, root: Path | None = None, dry_run: bool = False):
    from telegram.ext import ApplicationBuilder, CallbackQueryHandler, CommandHandler, MessageHandler, filters

    ctrl = BotController(admin_chat_id=admin_chat_id, root=root, dry_run=dry_run)
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", ctrl.cmd_help))
    app.add_handler(CommandHandler("help", ctrl.cmd_help))
    app.add_handler(CommandHandler("new", ctrl.cmd_new))
    app.add_handler(CommandHandler("status", ctrl.cmd_status))
    app.add_handler(CommandHandler("projects", ctrl.cmd_projects))
    app.add_handler(CommandHandler("resume", ctrl.cmd_resume))
    app.add_handler(CommandHandler("import", ctrl.cmd_import))
    app.add_handler(CommandHandler("usescript", ctrl.cmd_usescript))
    app.add_handler(CommandHandler("pullimages", ctrl.cmd_pullimages))
    app.add_handler(CommandHandler("release", ctrl.cmd_release))
    app.add_handler(CommandHandler("releases", ctrl.cmd_releases))
    app.add_handler(CommandHandler("unrelease", ctrl.cmd_unrelease))
    app.add_handler(CommandHandler("logo", ctrl.cmd_logo))
    app.add_handler(CommandHandler("skipimages", ctrl.cmd_skipimages))
    app.add_handler(CommandHandler("cancel", ctrl.cmd_cancel))
    app.add_handler(CommandHandler("buffer", ctrl.cmd_buffer))
    app.add_handler(CommandHandler("published", ctrl.cmd_published))
    app.add_handler(CommandHandler("track", ctrl.cmd_track))
    app.add_handler(CommandHandler("clean", ctrl.cmd_clean))
    app.add_handler(CallbackQueryHandler(ctrl.on_callback))
    app.add_handler(MessageHandler(filters.Document.ALL | filters.AUDIO | filters.VOICE | filters.PHOTO, ctrl.on_file))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, ctrl.on_text))
    return app, ctrl


async def send_online_ping(message: str = "Behind the Billions bot is online ✅") -> dict[str, Any]:
    """Send a single startup/health message to ADMIN_CHAT_ID and return metadata."""
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    admin_id = H.get_admin_chat_id()
    if not token or admin_id is None:
        raise RuntimeError("TELEGRAM_BOT_TOKEN or ADMIN_CHAT_ID is not set in .env")
    from telegram import Bot
    async with Bot(token=token) as bot:
        me = await bot.get_me()
        sent = await bot.send_message(chat_id=admin_id, text=message)
        return {"bot_username": me.username, "message_id": sent.message_id, "chat_id": admin_id}


def run_bot(dry_run: bool = False, ping_only: bool = False) -> None:
    if dry_run:
        from .dry_run import run_dry_conversation
        res = run_dry_conversation()
        print(f"[bot dry-run] Completed full flow for '{res['slug']}': {len(res['messages'])} messages, final stage={res['final_stage']}")
        return

    if ping_only:
        info = asyncio.run(send_online_ping())
        print(f"Sent online ping via @{info['bot_username']} (message_id={info['message_id']})")
        return

    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    admin_id = H.get_admin_chat_id()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in .env")
    if admin_id is None:
        raise RuntimeError("ADMIN_CHAT_ID is not set in .env")

    app, _ = build_application(token=token, admin_chat_id=admin_id, dry_run=False)
    print(f"Behind the Billions bot polling (admin={admin_id})...")
    app.run_polling()
