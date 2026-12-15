"""Telegram channel poster: daily verified facts, new-video announcements, and test post."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from .. import config as C
from . import bank as BK
from . import card as CARD

CARDS_DIR = C.ROOT / "data" / "channel_cards"


def get_channel_id() -> str | None:
    C.load_env()
    cid = os.environ.get("CHANNEL_ID", "").strip()
    return cid or None


def format_fact_caption(fact: dict[str, Any]) -> str:
    lines = [
        f"💡 {fact.get('company', 'Business Fact')}: {fact.get('headline', '')}".strip(),
        "",
        fact.get("fact", "").strip(),
    ]
    if fact.get("explanation"):
        lines.extend(["", fact["explanation"].strip()])
    src = fact.get("source", "").strip()
    url = fact.get("source_url", "").strip()
    if src and url:
        lines.extend(["", f"Source: {src} — {url}"])
    elif src:
        lines.extend(["", f"Source: {src}"])
    return "\n".join(lines).strip()


async def _send_photo_async(token: str, chat_id: str, photo_path: Path, caption: str) -> int:
    from telegram import Bot
    async with Bot(token=token) as bot:
        with open(photo_path, "rb") as f:
            msg = await bot.send_photo(chat_id=chat_id, photo=f, caption=caption)
            return msg.message_id


async def _send_message_async(token: str, chat_id: str, text: str) -> int:
    from telegram import Bot
    async with Bot(token=token) as bot:
        msg = await bot.send_message(chat_id=chat_id, text=text)
        return msg.message_id


async def _send_drafts_for_approval_async(token: str, admin_chat_id: int, drafts: list[dict[str, Any]]) -> int:
    from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
    sent = 0
    async with Bot(token=token) as bot:
        for f in drafts:
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Approve fact", callback_data=f"bank_ok:{f['id']}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"bank_no:{f['id']}"),
            ]])
            await bot.send_message(chat_id=admin_chat_id, text=f"[DRAFT — UNVERIFIED]\n{format_fact_caption(f)}", reply_markup=kb)
            sent += 1
    return sent


def post_daily(count: int = 1, dry_run: bool = False, bank_path: Path | None = None,
               cards_dir: Path | None = None) -> dict[str, Any]:
    """Post up to `count` unposted VERIFIED facts (or save sample cards in dry-run)."""
    bank = BK.load_bank(bank_path)
    cands = BK.unposted_verified(bank)[:max(1, count)]
    cdir = cards_dir or CARDS_DIR
    cdir.mkdir(parents=True, exist_ok=True)

    posted: list[dict[str, Any]] = []
    if not cands:
        return {"posted": [], "count": 0, "message": "No unposted verified facts available."}

    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    channel_id = get_channel_id()

    if not dry_run and (not token or not channel_id):
        return {
            "posted": [],
            "count": 0,
            "skipped": True,
            "message": "CHANNEL_ID or TELEGRAM_BOT_TOKEN not set in .env — skipped live post.",
        }

    for fact in cands:
        if not fact.get("verified"):
            continue  # Double safety check: never post unverified
        card_path = cdir / f"{fact['id']}.png"
        CARD.render_fact_card(fact, card_path)
        caption = format_fact_caption(fact)

        if dry_run:
            print(f"--- [channel dry-run] {fact['id']} ---")
            print(caption)
            print(f"Card saved: {card_path}\n")
            posted.append({"id": fact["id"], "card": str(card_path), "caption": caption, "dry_run": True})
        else:
            mid = asyncio.run(_send_photo_async(token, channel_id, card_path, caption))  # type: ignore[arg-type]
            BK.mark_posted(fact["id"], bank_path=bank_path)
            posted.append({"id": fact["id"], "card": str(card_path), "message_id": mid, "dry_run": False})

    return {"posted": posted, "count": len(posted), "message": f"Processed {len(posted)} daily fact post(s)."}


def post_new_video(slug: str, youtube_url: str, root: Path | None = None, dry_run: bool = False) -> dict[str, Any]:
    """Announce a newly published video (thumbnail + 1-line hook + link) on the public channel."""
    pdir = (root or C.PROJECTS) / slug
    title = slug
    hook = "New business breakdown is live!"
    if (pdir / "packaging.json").is_file():
        pkg = json.loads((pdir / "packaging.json").read_text(encoding="utf-8"))
        if pkg.get("titles"):
            title = pkg["titles"][0]
    if (pdir / "scenes.json").is_file():
        sc = json.loads((pdir / "scenes.json").read_text(encoding="utf-8"))
        title = sc.get("title") or title
        if sc.get("scenes"):
            hook = sc["scenes"][0].get("line", hook)

    caption = f"🎬 New Video: {title}\n\n{hook}\n\nWatch here: {youtube_url}"
    thumb = pdir / "out" / "thumbs" / "thumb_A.png"

    if dry_run:
        return {"ok": True, "dry_run": True, "caption": caption, "thumb": str(thumb) if thumb.is_file() else "", "message": "Dry-run channel announcement prepared."}

    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    channel_id = get_channel_id()
    if not token or not channel_id:
        return {"ok": False, "skipped": True, "message": "CHANNEL_ID not set in .env — skipped channel post."}

    if thumb.is_file():
        mid = asyncio.run(_send_photo_async(token, channel_id, thumb, caption))
    else:
        mid = asyncio.run(_send_message_async(token, channel_id, caption))
    return {"ok": True, "message_id": mid, "message": f"Posted new video announcement to {channel_id} (message_id={mid})."}


def test_channel_post() -> dict[str, Any]:
    """Post one test message to CHANNEL_ID and immediately delete it."""
    C.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    channel_id = get_channel_id()
    if not token or not channel_id:
        return {"ok": False, "skipped": True, "message": "CHANNEL_ID or TELEGRAM_BOT_TOKEN not set."}

    async def _run():
        from telegram import Bot
        async with Bot(token=token) as bot:
            sent = await bot.send_message(chat_id=channel_id, text="Behind the Billions channel connection test ✅")
            await bot.delete_message(chat_id=channel_id, message_id=sent.message_id)
            return sent.message_id

    mid = asyncio.run(_run())
    return {"ok": True, "message_id": mid, "message": f"Posted and deleted test message (id={mid}) in {channel_id}."}
