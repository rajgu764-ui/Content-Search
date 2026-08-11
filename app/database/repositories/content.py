"""Content repository: movies, series, episodes, files (Telegram references)."""

from __future__ import annotations

from datetime import datetime, timezone

from app.utils.parser import normalize_title


async def insert_content(db, data: dict) -> dict:
    """Insert a content document (movie / series / episode)."""
    doc = {
        "title": data["title"],
        "normalized_title": normalize_title(data["title"]),
        "type": data.get("type", "movie"),
        "year": data.get("year"),
        "language": data.get("language", []),
        "genres": data.get("genres", []),
        "description": data.get("description", ""),
        "rating": data.get("rating"),
        "status": data.get("status", "active"),
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    if data.get("season_number") is not None:
        doc["season_number"] = data["season_number"]
    if data.get("episode_number") is not None:
        doc["episode_number"] = data["episode_number"]
    if data.get("series_id"):
        doc["series_id"] = data["series_id"]
    result = await db.contents.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def upsert_movie(db, data: dict) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "title": data["title"],
        "normalized_title": normalize_title(data["title"]),
        "type": "movie",
        "year": data.get("year"),
        "language": data.get("language", []),
        "genres": data.get("genres", []),
        "description": data.get("description", ""),
        "rating": data.get("rating"),
        "status": data.get("status", "active"),
        "updated_at": now,
    }
    result = await db.movies.update_one(
        {"title": data["title"], "year": data.get("year")},
        {"$set": doc, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    if result.upserted_id:
        doc["_id"] = result.upserted_id
    else:
        doc["_id"] = (await db.movies.find_one({"title": data["title"], "year": data.get("year")})).get("_id")
    return doc


async def upsert_series(db, data: dict) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "title": data["title"],
        "normalized_title": normalize_title(data["title"]),
        "type": "series",
        "year": data.get("year"),
        "language": data.get("language", []),
        "genres": data.get("genres", []),
        "total_seasons": data.get("total_seasons"),
        "status": data.get("status", "active"),
        "updated_at": now,
    }
    result = await db.series.update_one(
        {"title": data["title"]},
        {"$set": doc, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    if result.upserted_id:
        doc["_id"] = result.upserted_id
    else:
        doc["_id"] = (await db.series.find_one({"title": data["title"]})).get("_id")
    return doc


async def upsert_episode(db, data: dict) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "series_id": data["series_id"],
        "season_number": data["season_number"],
        "episode_number": data["episode_number"],
        "title": data.get("title", f"Episode {data['episode_number']}"),
        "language": data.get("language", []),
        "qualities": data.get("qualities", []),
        "status": data.get("status", "active"),
        "updated_at": now,
    }
    result = await db.episodes.update_one(
        {
            "series_id": data["series_id"],
            "season_number": data["season_number"],
            "episode_number": data["episode_number"],
        },
        {"$set": doc, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    if result.upserted_id:
        doc["_id"] = result.upserted_id
    else:
        doc["_id"] = (
            await db.episodes.find_one(
                {
                    "series_id": data["series_id"],
                    "season_number": data["season_number"],
                    "episode_number": data["episode_number"],
                }
            )
        ).get("_id")
    return doc


async def upsert_file(db, channel_id: int, message_id: int, content_id,
                      file_id: str, file_unique_id: str | None = None) -> None:
    now = datetime.now(timezone.utc)
    await db.files.update_one(
        {"telegram_channel_id": channel_id, "telegram_message_id": message_id},
        {
            "$set": {
                "content_id": content_id,
                "file_id": file_id,
                "file_unique_id": file_unique_id,
                "telegram_channel_id": channel_id,
                "telegram_message_id": message_id,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )


async def get_file(db, channel_id: int, message_id: int) -> dict | None:
    return await db.files.find_one(
        {"telegram_channel_id": channel_id, "telegram_message_id": message_id}
    )


async def get_movie(db, content_id) -> dict | None:
    try:
        from bson import ObjectId
        return await db.movies.find_one({"_id": ObjectId(str(content_id))})
    except Exception:
        return None


async def get_series(db, series_id) -> dict | None:
    try:
        from bson import ObjectId
        return await db.series.find_one({"_id": ObjectId(str(series_id))})
    except Exception:
        return None


async def get_episode(db, episode_id) -> dict | None:
    try:
        from bson import ObjectId
        return await db.episodes.find_one({"_id": ObjectId(str(episode_id))})
    except Exception:
        return None


async def get_season_episodes(db, series_id, season_number: int) -> list[dict]:
    cursor = db.episodes.find(
        {"series_id": series_id, "season_number": season_number, "status": "active"},
        sort=[("episode_number", 1)],
    )
    return await cursor.to_list(length=1000)


async def count_content(db, content_type: str | None = None) -> dict:
    result = {}
    if content_type:
        result[content_type] = await db.contents.count_documents({"type": content_type})
    else:
        result["movies"] = await db.movies.count_documents({"status": "active"})
        result["series"] = await db.series.count_documents({"status": "active"})
        result["episodes"] = await db.episodes.count_documents({"status": "active"})
    return result


async def get_latest(db, content_type: str, limit: int = 20) -> list[dict]:
    collection = db.movies if content_type == "movie" else db.series
    cursor = collection.find({"status": "active"}, sort=[("created_at", -1)]).limit(limit)
    return await cursor.to_list(length=limit)


async def get_latest_episodes(db, limit: int = 20) -> list[dict]:
    cursor = db.episodes.find({"status": "active"}, sort=[("created_at", -1)]).limit(limit)
    return await cursor.to_list(length=limit)
