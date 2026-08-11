"""
MongoDB connection, collection access, and index setup.
"""

from __future__ import annotations

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import MONGODB_DATABASE, MONGODB_URI
from app.utils.logging import logger

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None

COLLECTIONS = {
    "users",
    "admins",
    "channels",
    "contents",
    "movies",
    "series",
    "episodes",
    "files",
    "verifications",
    "subscriptions",
    "required_channels",
    "shortener_links",
    "requests",
    "search_history",
    "broadcasts",
    "broadcast_jobs",
    "admin_logs",
    "analytics",
    "settings",
}


async def get_client() -> AsyncIOMotorClient:
    global _client  # noqa: PLW0603
    if _client is None:
        _client = AsyncIOMotorClient(
            MONGODB_URI,
            maxPoolSize=50,
            minPoolSize=5,
            connectTimeoutMS=5000,
            serverSelectionTimeoutMS=5000,
        )
    return _client


async def get_db() -> AsyncIOMotorDatabase:
    global _db  # noqa: PLW0603
    if _db is None:
        client = await get_client()
        _db = client[MONGODB_DATABASE]
    return _db


def get_collection(name: str):
    """Shortcut to fetch a collection from the (lazily initialized) database."""
    if _db is None:
        raise RuntimeError("Database not initialized; call get_db() first.")
    return _db[name]


async def create_indexes() -> None:
    """Create all required indexes on startup."""
    db = await get_db()

    await db.users.create_index("telegram_id", unique=True)
    await db.users.create_index("last_active")
    await db.users.create_index("banned_until")

    await db.admins.create_index("telegram_id", unique=True)

    await db.contents.create_index([("normalized_title", 1), ("type", 1)])
    await db.contents.create_index("type")
    await db.contents.create_index("year")
    await db.contents.create_index("created_at")
    await db.contents.create_index("status")

    await db.movies.create_index("normalized_title")
    await db.movies.create_index([("normalized_title", 1), ("year", -1)])
    await db.movies.create_index("status")

    await db.series.create_index("normalized_title")
    await db.series.create_index([("normalized_title", 1), ("year", -1)])
    await db.series.create_index("status")

    await db.episodes.create_index("series_id")
    await db.episodes.create_index(
        [("series_id", 1), ("season_number", 1), ("episode_number", 1)], unique=True
    )
    await db.episodes.create_index("status")

    await db.files.create_index(
        [("telegram_channel_id", 1), ("telegram_message_id", 1)], unique=True
    )
    await db.files.create_index("file_unique_id")

    await db.search_history.create_index("user_id")
    await db.search_history.create_index("created_at")
    await db.search_history.create_index([("content_id", 1), ("created_at", -1)])

    await db.verifications.create_index("user_id")
    await db.verifications.create_index("expires_at")
    await db.verifications.create_index("token", sparse=True)

    await db.subscriptions.create_index("user_id")
    await db.subscriptions.create_index("expires_at")

    await db.required_channels.create_index("channel_id", unique=True)

    await db.requests.create_index("user_id")
    await db.requests.create_index("status")

    await db.admin_logs.create_index("created_at")
    await db.admin_logs.create_index("event")

    await db.analytics.create_index("created_at")
    await db.analytics.create_index("metric")

    logger.info("MongoDB indexes ensured.")


async def close_db() -> None:
    global _client, _db  # noqa: PLW0603
    if _client is not None:
        _client.close()
        _client = None
        _db = None
