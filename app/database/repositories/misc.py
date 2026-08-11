"""Miscellaneous repositories: requests, search channels, logs, analytics, settings."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta

from app.config import SEARCH_RESULTS_PER_PAGE


# ---------------------------------------------------------------------------
# Content requests
# ---------------------------------------------------------------------------

async def create_request(db, telegram_id: int, title: str) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "user_id": telegram_id,
        "title": title,
        "status": "pending",  # pending | fulfilled | rejected
        "created_at": now,
        "updated_at": now,
    }
    result = await db.requests.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def get_user_requests(db, telegram_id: int) -> list[dict]:
    cursor = db.requests.find({"user_id": telegram_id}, sort=[("created_at", -1)]).limit(20)
    return await cursor.to_list(length=20)


async def get_pending_requests(db, limit: int = 50) -> list[dict]:
    cursor = db.requests.find({"status": "pending"}, sort=[("created_at", -1)]).limit(limit)
    return await cursor.to_list(length=limit)


async def fulfill_request(db, request_id, admin_id: int) -> None:
    await db.requests.update_one(
        {"_id": request_id},
        {"$set": {"status": "fulfilled", "updated_at": datetime.now(timezone.utc), "handled_by": admin_id}},
    )


# ---------------------------------------------------------------------------
# Search history & analytics
# ---------------------------------------------------------------------------

async def log_search(db, telegram_id: int, query: str, result_count: int,
                     selected_id=None) -> None:
    doc = {
        "user_id": telegram_id,
        "query": query.lower().strip()[:200],
        "result_count": result_count,
        "selected_id": selected_id,
        "created_at": datetime.now(timezone.utc),
    }
    await db.search_history.insert_one(doc)
    await db.analytics.insert_one({
        "metric": "search",
        "value": query.lower().strip()[:200],
        "user_id": telegram_id,
        "created_at": doc["created_at"],
    })


async def log_event(db, metric: str, user_id: int | None = None,
                    content_id=None, details: dict | None = None) -> None:
    doc = {
        "metric": metric,
        "user_id": user_id,
        "content_id": content_id,
        "details": details or {},
        "created_at": datetime.now(timezone.utc),
    }
    await db.analytics.insert_one(doc)


# ---------------------------------------------------------------------------
# Audit log (admin actions)
# ---------------------------------------------------------------------------

def build_audit_entry(event: str, admin_id: int, target_user_id: int | None = None,
                      details: dict | None = None) -> dict:
    return {
        "event": event,
        "admin_id": admin_id,
        "target_user_id": target_user_id,
        "details": details or {},
        "created_at": datetime.now(timezone.utc),
    }


async def log_audit(db, entry: dict) -> None:
    await db.admin_logs.insert_one(entry)


async def get_audit_logs(db, limit: int = 50) -> list[dict]:
    cursor = db.admin_logs.find({}, sort=[("created_at", -1)]).limit(limit)
    return await cursor.to_list(length=limit)


# ---------------------------------------------------------------------------
# Settings (dynamic config)
# ---------------------------------------------------------------------------

async def get_setting(db, key: str, default=None):
    doc = await db.settings.find_one({"key": key})
    return doc["value"] if doc else default


async def set_setting(db, key: str, value, updated_by: int | None = None) -> None:
    await db.settings.update_one(
        {"key": key},
        {"$set": {"key": key, "value": value, "updated_by": updated_by,
                  "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )


async def get_trending(db, content_type: str = "movie", limit: int = 20,
                       weights: dict | None = None) -> list[dict]:
    """
    Trending algorithm with configurable weights:
      score = searches * w_search + selections * w_selection + accesses * w_access
      + recent activity bonus for content accessed within the bonus window.
    """
    if weights is None:
        from app.config import (TRENDING_WEIGHT_SEARCH, TRENDING_WEIGHT_SELECTION,
                                 TRENDING_WEIGHT_ACCESS,
                                 TRENDING_RECENT_ACTIVITY_BONUS_WINDOW_HOURS,
                                 TRENDING_RECENT_ACTIVITY_BONUS)
        weights = {
            "search": TRENDING_WEIGHT_SEARCH,
            "selection": TRENDING_WEIGHT_SELECTION,
            "access": TRENDING_WEIGHT_ACCESS,
            "bonus_window_hours": TRENDING_RECENT_ACTIVITY_BONUS_WINDOW_HOURS,
            "bonus": TRENDING_RECENT_ACTIVITY_BONUS,
        }

    bonus_since = datetime.now(timezone.utc) - timedelta(hours=weights.get("bonus_window_hours", 72))

    pipeline = [
        {"$match": {"content_id": {"$ne": None}}},
        {
            "$group": {
                "_id": "$content_id",
                "searches": {
                    "$sum": {
                        "$cond": [{"$eq": ["$metric", "search"]}, 1, 0]
                    }
                },
                "selections": {"$sum": {"$cond": [{"$eq": ["$metric", "search_select"]}, 1, 0]}},
                "accesses": {"$sum": {"$cond": [{"$eq": ["$metric", "access"]}, 1, 0]}},
                "recent_activity": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$eq": ["$metric", "access"]},
                                    {"$gte": ["$created_at", bonus_since]},
                                ]
                            },
                            1,
                            0,
                        ]
                    }
                },
            }
        },
        {
            "$addFields": {
                "score": {
                    "$add": [
                        {"$multiply": ["$searches", weights.get("search", 1)]},
                        {"$multiply": ["$selections", weights.get("selection", 2)]},
                        {"$multiply": ["$accesses", weights.get("access", 3)]},
                        {
                            "$cond": [
                                {"$gt": ["$recent_activity", 0]},
                                weights.get("bonus", 1.5),
                                0,
                            ]
                        },
                    ]
                }
            }
        },
        {"$sort": {"score": -1}},
        {"$limit": limit},
    ]
    results = await db.analytics.aggregate(pipeline).to_list(length=limit)
    return results


async def get_command_counts(db, days: int = 7) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    cursor = db.analytics.aggregate([
        {"$match": {"metric": "command", "created_at": {"$gte": since}}},
        {"$group": {"_id": "$value", "count": {"$sum": 1}}},
    ])
    rows = await cursor.to_list(length=100)
    return {row["_id"]: row["count"] for row in rows}


# ---------------------------------------------------------------------------
# Search channels
# ---------------------------------------------------------------------------

async def get_search_channels(db) -> list[dict]:
    cursor = db.channels.find({"status": "active"})
    return await cursor.to_list(length=100)


async def add_search_channel(db, channel_id: int, title: str = "",
                             search_enabled: bool = True,
                             inline_search_enabled: bool = True,
                             movies_enabled: bool = True,
                             series_enabled: bool = True) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "channel_id": channel_id,
        "title": title,
        "search_enabled": search_enabled,
        "inline_search_enabled": inline_search_enabled,
        "movies_enabled": movies_enabled,
        "series_enabled": series_enabled,
        "status": "active",
        "created_at": now,
        "updated_at": now,
    }
    result = await db.channels.update_one(
        {"channel_id": channel_id},
        {"$set": doc, "$setOnInsert": doc},
        upsert=True,
    )
    return doc


async def update_search_channel(db, channel_id: int, updates: dict) -> None:
    updates["updated_at"] = datetime.now(timezone.utc)
    await db.channels.update_one({"channel_id": channel_id}, {"$set": updates})


# ---------------------------------------------------------------------------
# Audit / admin logs
# ---------------------------------------------------------------------------

async def log_audit(db, entry: dict) -> None:
    await db.admin_logs.insert_one(entry)


async def get_audit_logs(db, limit: int = 50, event: str | None = None) -> list[dict]:
    query: dict = {}
    if event:
        query["event"] = event
    cursor = db.admin_logs.find(query, sort=[("created_at", -1)]).limit(limit)
    return await cursor.to_list(length=limit)


# ---------------------------------------------------------------------------
# Global settings
# ---------------------------------------------------------------------------

async def get_setting(db, key: str, default=None):
    doc = await db.settings.find_one({"key": key})
    return doc["value"] if doc else default


async def set_setting(db, key: str, value, updated_by: int | None = None) -> None:
    await db.settings.update_one(
        {"key": key},
        {
            "$set": {
                "value": value,
                "updated_at": datetime.now(timezone.utc),
                "updated_by": updated_by,
            },
            "$setOnInsert": {"key": key},
        },
        upsert=True,
    )


async def get_settings(db) -> dict:
    cursor = db.settings.find({})
    return {doc["key"]: doc["value"] async for doc in cursor}
