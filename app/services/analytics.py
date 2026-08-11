"""Analytics service: dashboard metrics, command counts, trending, search stats."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta

from app.database.mongodb import get_db
from app.database.repositories.content import count_content
from app.database.repositories.misc import get_command_counts, get_trending
from app.database.repositories.users import count_users


async def dashboard() -> dict:
    db = await get_db()
    users = await count_users(db)
    content = await count_content(db)
    commands = await get_command_counts()
    since = datetime.now(timezone.utc) - timedelta(days=1)
    searches_24h = await db.analytics.count_documents({"metric": "search", "created_at": {"$gte": since}})
    verified = await db.verifications.count_documents({"expires_at": {"$gt": datetime.now(timezone.utc)}})
    subscribed = await db.subscriptions.count_documents({"expires_at": {"$gt": datetime.now(timezone.utc)}})

    # Recent broadcast stats
    cursor = db.broadcast_jobs.find({}, sort=[("created_at", -1)]).limit(5)
    recent_broadcasts = [
        {
            "target": b.get("target"),
            "sent": b.get("sent"),
            "failed": b.get("failed"),
            "blocked": b.get("blocked"),
        }
        async for b in cursor
    ]

    return {
        "users": users,
        "content": content,
        "commands": commands,
        "searches_24h": searches_24h,
        "verifications": verified,
        "subscriptions": subscribed,
        "recent_broadcasts": recent_broadcasts,
    }


async def trending(content_type: str = "movie", limit: int = 20) -> list[dict]:
    db = await get_db()
    return await get_trending(db, content_type=content_type, limit=limit)


async def search_stats(days: int = 7) -> dict:
    db = await get_db()
    since = datetime.now(timezone.utc) - timedelta(days=days)
    cursor = db.search_history.find({"created_at": {"$gte": since}})
    total = 0
    top_queries: dict[str, int] = {}
    async for doc in cursor:
        total += 1
        query = (doc.get("query") or "").lower().strip()
        if query:
            top_queries[query] = top_queries.get(query, 0) + 1
    top = sorted(top_queries.items(), key=lambda kv: kv[1], reverse=True)[:20]
    return {"total": total, "top_queries": top}
