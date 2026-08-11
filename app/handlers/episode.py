"""Episode handler: episode selection and delivery (detailed view)."""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery

from app.database.mongodb import get_db
from app.database.repositories.misc import log_event

router = Router(name="episode")


@router.callback_query(F.data.startswith("episode:deliver:"))
async def episode_deliver(callback: CallbackQuery) -> None:
    """Deliver episode content after access checks."""
    parts = callback.data.split(":")
    series_id, season, episode = parts[2], int(parts[3]), int(parts[4])
    db = await get_db()

    episode_doc = await db.episodes.find_one({
        "series_id": series_id,
        "season_number": season,
        "episode_number": episode,
        "status": "active",
    })
    if episode_doc is None:
        await callback.answer("Episode not found.", show_alert=True)
        return

    file_ref = await db.files.find_one({"content_id": episode_doc["_id"]})
    if file_ref:
        await callback.bot.forward_message(
            callback.message.chat.id,
            from_chat_id=file_ref["telegram_channel_id"],
            message_id=file_ref["telegram_message_id"],
        )
        await log_event(db, "access", user_id=callback.from_user.id,
                        content_id=str(episode_doc["_id"]))
        await callback.answer("✅ Content delivered.", show_alert=False)
    else:
        await callback.answer("⚠️ Content reference not found.", show_alert=True)
