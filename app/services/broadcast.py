"""
Broadcast service: audience targeting, confirmation, progress tracking,
and statistics. Supports text, photo, video, document, animation, audio
with inline buttons.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramBadRequest
from aiogram.types import (InlineKeyboardMarkup, InputFile, Message)

from app.config import BROADCAST_BATCH_SIZE, BROADCAST_CONCURRENCY
from app.database.mongodb import get_db
from app.utils.logging import broadcast_logger


async def _audience_query(audience: str):
    """Build MongoDB filter for audience selection."""
    if audience == "all":
        return {}
    if audience == "active":
        from datetime import timedelta
        since = datetime.now(timezone.utc) - timedelta(days=30)
        return {"last_active": {"$gte": since}}
    if audience == "verified":
        db = await get_db()
        active_user_ids = {
            doc["user_id"]
            async for doc in db.verifications.find(
                {"expires_at": {"$gt": datetime.now(timezone.utc)}},
                projection={"user_id": 1},
            )
        }
        return {"telegram_id": {"$in": list(active_user_ids)}}
    if audience == "subscribed":
        db = await get_db()
        active_user_ids = {
            doc["user_id"]
            async for doc in db.subscriptions.find(
                {"expires_at": {"$gt": datetime.now(timezone.utc)}},
                projection={"user_id": 1},
            )
        }
        return {"telegram_id": {"$in": list(active_user_ids)}}
    return {}


async def count_audience(audience: str, selected_ids: list[int] | None = None) -> int:
    if audience == "selected" and selected_ids:
        return len(selected_ids)
    db = await get_db()
    return await db.users.count_documents(await _audience_query(audience))


async def send_broadcast(
    bot: Bot,
    audience: str,
    message_type: str,  # text, photo, video, document, animation, audio
    text: str = "",
    file: InputFile | str | None = None,
    buttons: InlineKeyboardMarkup | None = None,
    selected_ids: list[int] | None = None,
    admin_id: int = 0,
) -> dict:
    """Send a broadcast and return statistics."""
    db = await get_db()

    if audience == "selected" and selected_ids:
        user_ids = selected_ids
    else:
        query = await _audience_query(audience)
        user_ids = [
            doc["telegram_id"]
            async for doc in db.users.find(query, projection={"telegram_id": 1})
        ]

    target = len(user_ids)
    sent = failed = blocked = 0

    # Record broadcast job
    job = {
        "admin_id": admin_id,
        "audience": audience,
        "message_type": message_type,
        "text": text[:500],
        "target": target,
        "sent": 0,
        "failed": 0,
        "blocked": 0,
        "status": "running",
        "created_at": datetime.now(timezone.utc),
    }
    job_id = (await db.broadcast_jobs.insert_one(job)).inserted_id

    semaphore = asyncio.Semaphore(BROADCAST_CONCURRENCY)

    async def deliver(user_id: int) -> None:
        nonlocal sent, failed, blocked
        async with semaphore:
            try:
                if message_type == "text":
                    await bot.send_message(user_id, text, reply_markup=buttons)
                elif message_type == "photo":
                    await bot.send_photo(user_id, photo=file, caption=text, reply_markup=buttons)
                elif message_type == "video":
                    await bot.send_video(user_id, video=file, caption=text, reply_markup=buttons)
                elif message_type == "document":
                    await bot.send_document(user_id, document=file, caption=text, reply_markup=buttons)
                elif message_type == "animation":
                    await bot.send_animation(user_id, animation=file, caption=text, reply_markup=buttons)
                elif message_type == "audio":
                    await bot.send_audio(user_id, audio=file, caption=text, reply_markup=buttons)
                sent += 1
            except TelegramForbiddenError:
                blocked += 1
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after or 10)
                try:
                    if message_type == "text":
                        await bot.send_message(user_id, text, reply_markup=buttons)
                    else:
                        await bot.send_photo(user_id, photo=file, caption=text, reply_markup=buttons)
                    sent += 1
                except Exception:  # noqa: BLE001
                    failed += 1
            except TelegramBadRequest:
                blocked += 1
            except Exception:  # noqa: BLE001
                failed += 1

    batches = [user_ids[i:i + BROADCAST_BATCH_SIZE]
               for i in range(0, len(user_ids), BROADCAST_BATCH_SIZE)]
    for batch in batches:
        await asyncio.gather(*(deliver(uid) for uid in batch))

    await db.broadcast_jobs.update_one(
        {"_id": job_id},
        {"$set": {"sent": sent, "failed": failed, "blocked": blocked,
                  "status": "completed", "completed_at": datetime.now(timezone.utc)}},
    )

    broadcast_logger.info(
        "Broadcast complete: target=%d sent=%d failed=%d blocked=%d",
        target, sent, failed, blocked,
    )
    return {"target": target, "sent": sent, "failed": failed, "blocked": blocked}
