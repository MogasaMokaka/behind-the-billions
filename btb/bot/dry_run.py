"""Offline dry-run simulator for the Telegram bot (`python -m btb bot --dry-run`).

Walks the entire weekly flow with a FakeTelegram layer + DryRunClient:
/new -> pick topic -> make -> verify fact -> approve script -> upload IMG01 / skipimages
-> upload audio sections -> alignment -> render dry-run.
Zero real Telegram messages or API calls.
"""
from __future__ import annotations

import asyncio
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from . import app as BOT_APP
from . import state as ST


@dataclass
class FakeBot:
    messages: list[dict[str, Any]] = field(default_factory=list)
    files_by_id: dict[str, bytes] = field(default_factory=dict)

    async def send_message(self, chat_id: int, text: str, reply_markup=None) -> Any:
        self.messages.append({"chat_id": chat_id, "text": text, "reply_markup": reply_markup})
        return SimpleNamespace(text=text, message_id=len(self.messages))

    async def send_video(self, chat_id: int, video=None, caption: str = "") -> Any:
        self.messages.append({"chat_id": chat_id, "video": True, "caption": caption})
        return SimpleNamespace(message_id=len(self.messages))

    async def send_document(self, chat_id: int, document=None, filename: str = "") -> Any:
        self.messages.append({"chat_id": chat_id, "document": filename})
        return SimpleNamespace(message_id=len(self.messages))

    async def send_photo(self, chat_id: int, photo=None, caption: str = "") -> Any:
        self.messages.append({"chat_id": chat_id, "photo": True, "caption": caption})
        return SimpleNamespace(message_id=len(self.messages))

    async def get_file(self, file_id: str) -> Any:
        payload = self.files_by_id.get(file_id, b"FAKE_MEDIA_BYTES")

        class _F:
            async def download_to_drive(self, path: str) -> None:
                Path(path).write_bytes(payload)

        return _F()


def _make_update(chat_id: int, bot: FakeBot, text: str = "", caption: str = "",
                 document=None, audio=None, voice=None, photo=None, callback_data: str | None = None):
    async def _reply(msg_text: str, reply_markup=None):
        return await bot.send_message(chat_id, msg_text, reply_markup=reply_markup)

    msg = SimpleNamespace(
        text=text,
        caption=caption,
        document=document,
        audio=audio,
        voice=voice,
        photo=photo,
        reply_text=_reply,
    )

    cb = None
    if callback_data is not None:
        async def _answer():
            return None

        async def _edit(new_text: str):
            bot.messages.append({"chat_id": chat_id, "edited": new_text})

        cb = SimpleNamespace(data=callback_data, answer=_answer, edit_message_text=_edit, message=msg)

    return SimpleNamespace(
        effective_chat=SimpleNamespace(id=chat_id),
        effective_message=msg,
        callback_query=cb,
    )


async def _wait_jobs(ctrl: BOT_APP.BotController) -> None:
    while ctrl._running_jobs:
        tasks = list(ctrl._running_jobs.values())
        ctrl._running_jobs.clear()
        await asyncio.gather(*tasks)


async def _run_flow_async(root: Path, admin_id: int = 123456) -> dict[str, Any]:
    prev_active = ST.get_active_slug()
    try:
        bot = FakeBot()
        ctrl = BOT_APP.BotController(admin_chat_id=admin_id, root=root, dry_run=True)
        ctx = SimpleNamespace(bot=bot, args=[])

        # 0. Unauthorized user is ignored silently
        bad_upd = _make_update(999999, bot, text="/help")
        await ctrl.cmd_help(bad_upd, ctx)
        assert len(bot.messages) == 0, "Non-admin user must be ignored silently"

        # 1. /new -> 5 topic ideas
        await ctrl.cmd_new(_make_update(admin_id, bot), ctx)
        await _wait_jobs(ctrl)

        # 2. Tap topic 0 -> runs make (dry-run) -> sends script + facts
        await ctrl.on_callback(_make_update(admin_id, bot, callback_data="topic:0"), ctx)
        await _wait_jobs(ctrl)
        slug = ST.get_active_slug()
        assert slug, "Active slug should be set after picking a topic"

        # 3. Verify fact F01 & approve script
        await ctrl.on_callback(_make_update(admin_id, bot, text="Fact F01", callback_data=f"fact_ok:{slug}:F01"), ctx)
        await ctrl.on_callback(_make_update(admin_id, bot, callback_data=f"script_ok:{slug}"), ctx)

        # 4. Upload IMG01.png, then /skipimages for the rest
        doc_img = SimpleNamespace(file_id="img1", file_name="IMG01.png", mime_type="image/png", file_size=1024)
        await ctrl.on_file(_make_update(admin_id, bot, document=doc_img), ctx)
        await ctrl.cmd_skipimages(_make_update(admin_id, bot), ctx)

        # 5. Upload all audio sections
        secs = BOT_APP._expected_sections_for_project(root / slug)
        for sec in secs:
            doc_aud = SimpleNamespace(file_id=f"aud_{sec['id']}", file_name=f"{sec['id']}.m4a", mime_type="audio/mp4", file_size=2048)
            await ctrl.on_file(_make_update(admin_id, bot, document=doc_aud), ctx)
        await _wait_jobs(ctrl)

        # 6. /status check
        await ctrl.cmd_status(_make_update(admin_id, bot), ctx)
        final_state = ST.load_state(slug, root=root)
        return {
            "slug": slug,
            "final_stage": final_state["stage"],
            "messages": bot.messages,
            "state": final_state,
        }
    finally:
        ST.set_active_slug(prev_active)


def run_dry_conversation(root: Path | None = None) -> dict[str, Any]:
    if root is not None:
        return asyncio.run(_run_flow_async(root))
    with tempfile.TemporaryDirectory(prefix="btb_bot_dry_") as tmp:
        return asyncio.run(_run_flow_async(Path(tmp)))
