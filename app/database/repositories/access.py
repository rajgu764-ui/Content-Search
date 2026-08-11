"""Access repositories: verifications, subscriptions, required channels."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta

from app.config import VERIFICATION_DURATION_SECONDS


async def get_verification(db, telegram_id: int) -> dict | None:
    """Return the newest active verification for the user."""
    now = datetime.now(timezone.utc)
    cursor = db.verifications.find(
        {"user_id": telegram_id, "expires_at": {"$gt": now}, "status": "active"},
        sort=[("expires_at", -1)],
    ).limit(1)
    docs = await cursor.to_list(length=1)
    return docs[0] if docs else None


async def grant_verification(
    db,
    telegram_id: int,
    duration_seconds: int = VERIFICATION_DURATION_SECONDS,
    reason: str = "user_request",
    granted_by: int | None = None,
) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "user_id": telegram_id,
        "status": "active",
        "granted_at": now,
        "expires_at": now + timedelta(seconds=duration_seconds),
        "reason": reason,
        "granted_by": granted_by,
        "created_at": now,
    }
    result = await db.verifications.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def reset_verification(db, telegram_id: int) -> None:
    now = datetime.now(timezone.utc)
    await db.verifications.update_many(
        {"user_id": telegram_id},
        {"$set": {"status": "revoked", "revoked_at": now}},
    )


async def get_subscription(db, telegram_id: int) -> dict | None:
    now = datetime.now(timezone.utc)
    cursor = db.subscriptions.find(
        {"user_id": telegram_id, "expires_at": {"$gt": now}, "status": "active"},
        sort=[("expires_at", -1)],
    ).limit(1)
    docs = await cursor.to_list(length=1)
    return docs[0] if docs else None


async def grant_subscription(
    db,
    telegram_id: int,
    duration_seconds: int | None = None,
    plan: str = "standard",
    granted_by: int | None = None,
    source: str = "admin",
) -> dict:
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(seconds=duration_seconds)) if duration_seconds else None
    doc = {
        "user_id": telegram_id,
        "status": "active",
        "plan": plan,
        "source": source,
        "granted_at": now,
        "expires_at": expires_at,
        "granted_by": granted_by,
        "created_at": now,
    }
    result = await db.subscriptions.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def remove_subscription(db, telegram_id: int) -> None:
    now = datetime.now(timezone.utc)
    await db.subscriptions.update_many(
        {"user_id": telegram_id},
        {"$set": {"status": "revoked", "revoked_at": now}},
    )


# ---------------------------------------------------------------------------
# Required channels (user must join these)
# ---------------------------------------------------------------------------

async def get_required_channels(db) -> list[dict]:
    cursor = db.required_channels.find({"status": "active"})
    return await cursor.to_list(length=100)


async def add_required_channel(db, channel_id: int, title: str = "", invite_link: str = "") -> None:
    await db.required_channels.update_one(
        {"channel_id": channel_id},
        {
            "$set": {
                "channel_id": channel_id,
                "title": title,
                "invite_link": invite_link,
                "status": "active",
            },
            "$setOnInsert": {"created_at": datetime.now(timezone.utc)},
        },
        upsert=True,
    )


async def remove_required_channel(db, channel_id: int) -> None:
    await db.required_channels.update_one(
        {"channel_id": channel_id}, {"$set": {"status": "removed"}}
    )
