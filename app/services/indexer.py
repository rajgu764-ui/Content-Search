"""
Content indexer service.

Indexes authorized content channel messages:
  Telegram Message -> Indexer -> Metadata Parser -> Duplicate Check -> MongoDB
"""

from __future__ import annotations

from datetime import datetime, timezone

from aiogram import Bot
from aiogram.types import Message

from app.config import DATABASE_CHANNEL, INDEXER_CHANNEL_ID
from app.database.mongodb import get_db
from app.database.repositories.content import (insert_content, upsert_episode,
                                               upsert_movie, upsert_series, upsert_file)
from app.services.search import get_db as _get_db
from app.utils.logging import indexer_logger
from app.utils.parser import parse_content


class IndexerStats:
    def __init__(self) -> None:
        self.processed = 0
        self.new = 0
        self.updated = 0
        self.skipped = 0
        self.errors = 0
        self.running = False
        self.started_at: datetime | None = None


stats = IndexerStats()


def get_indexer_stats() -> dict:
    return {
        "running": stats.running,
        "processed": stats.processed,
        "new": stats.new,
        "updated": stats.updated,
        "skipped": stats.skipped,
        "errors": stats.errors,
        "started_at": stats.started_at.isoformat() if stats.started_at else None,
    }


async def index_message(bot: Bot, message: Message, channel_id: int | None = None) -> dict:
    """Index a single channel message. Returns outcome dict."""
    target_channel = channel_id or message.chat.id or DATABASE_CHANNEL or INDEXER_CHANNEL_ID
    caption = message.caption or message.text or ""

    parsed = parse_content(caption)
    if parsed.content_type == "unknown" and not parsed.title:
        stats.skipped += 1
        return {"action": "skipped", "reason": "unparseable"}

    db = await get_db()
    now = datetime.now(timezone.utc)
    outcome: dict = {"action": "", "content_id": None}

    try:
        if parsed.content_type == "movie":
            content = await upsert_movie(db, {
                "title": parsed.title,
                "year": parsed.year,
                "language": parsed.languages or ["English"],
                "qualities": parsed.qualities,
            })
            outcome["action"] = "movie"
        elif parsed.content_type == "series":
            content = await upsert_series(db, {
                "title": parsed.title,
                "year": parsed.year,
                "language": parsed.languages or ["English"],
            })
            outcome["action"] = "series"
        else:
            # Episode: needs a linked series
            series = await db.series.find_one({"normalized_title": parsed.normalized_title})
            if series is None:
                # Create the series document implicitly
                series = await upsert_series(db, {
                    "title": parsed.title,
                    "year": parsed.year,
                    "language": parsed.languages or ["English"],
                })
            if parsed.season and parsed.episode:
                content = await upsert_episode(db, {
                    "series_id": series["_id"],
                    "season_number": parsed.season,
                    "episode_number": parsed.episode,
                    "language": parsed.languages or ["English"],
                    "qualities": parsed.qualities,
                })
                outcome["action"] = "episode"
            else:
                content = series
                outcome["action"] = "series"

        # Store Telegram file reference (authorized media stays in channel)
        file_id = None
        if message.document:
            file_id = message.document.file_id
        elif message.video:
            file_id = message.video.file_id
        elif message.audio:
            file_id = message.audio.file_id
        elif message.animation:
            file_id = message.animation.file_id

        if file_id:
            await upsert_file(
                db,
                channel_id=target_channel,
                message_id=message.message_id,
                content_id=content.get("_id"),
                file_id=file_id,
                file_unique_id=(message.document.file_unique_id if message.document else None),
            )

        stats.processed += 1
        stats.new += 1 if content.get("_id") else 0
        outcome["content_id"] = str(content.get("_id"))
        return outcome
    except Exception:  # noqa: BLE001
        stats.errors += 1
        indexer_logger.exception("Failed to index message %s", message.message_id)
        return {"action": "error"}


async def run_full_index(bot: Bot, channel_id: int, start_id: int = 1) -> dict:
    """Full re-index: walk channel history from start_id forward."""
    if stats.running:
        return {"error": "Indexer already running"}
    stats.running = True
    stats.processed = stats.new = stats.updated = stats.skipped = stats.errors = 0
    stats.started_at = datetime.now(timezone.utc)

    try:
        message_id = start_id
        consecutive_errors = 0
        while consecutive_errors < 100:
            try:
                message = await bot.forward_message(
                    chat_id=channel_id, from_chat_id=channel_id, message_id=message_id
                )
                # NOTE: In production the bot should be added to the channel and
                # use get_chat_history-style retrieval (bot must have admin rights
                # or channel must be public). Here we use message-level iteration.
                await index_message(bot, message, channel_id=channel_id)
                consecutive_errors = 0
            except Exception:  # noqa: BLE001
                consecutive_errors += 1
            message_id += 1
    finally:
        stats.running = False

    return get_indexer_stats()


async def run_batch_index(bot: Bot, channel_id: int, message_ids: list[int]) -> dict:
    """Manual / range re-index of specific message IDs."""
    results = {"new": 0, "skipped": 0, "errors": 0}
    for mid in message_ids:
        try:
            message = await bot.forward_message(chat_id=channel_id, from_chat_id=channel_id,
                                                message_id=mid)
            outcome = await index_message(bot, message, channel_id=channel_id)
            if outcome["action"] == "error":
                results["errors"] += 1
            elif outcome["action"] == "skipped":
                results["skipped"] += 1
            else:
                results["new"] += 1
        except Exception:  # noqa: BLE001
            results["errors"] += 1
    return results
