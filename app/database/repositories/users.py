"""User, admin, and access-control repository."""

from __future__ import annotations

import time
from datetime import datetime, timezone, timedelta
from typing import Any

from motor.motor_asyncio import AsyncIOMotorCollection

from app.config import ADMIN_IDS


async def _users(db) -> AsyncIOMotorCollection:
    return db.users


async def _admins(db) -> AsyncIOMotorCollection:
    return db.admins


async def upsert_user(db, telegram_id: int, username: str | None = None,
                      first_name: str | None = None, last_name: str | None = None) -> dict:
    now = datetime.now(timezone.utc)
    update = {
        "$set": {
            "telegram_id": telegram_id,
            "username": username,
            "first_name": first_name,
            "last_name": last_name,
            "last_active": now,
        },
        "$setOnInsert": {
            "created_at": now,
            "search_count": 0,
            "is_banned": False,
            "ban_reason": None,
            "banned_until": None,
        },
        "$inc": {},
    }
    result = await db.users.update_one(
        {"telegram_id": telegram_id}, update, upsert=True
    )
    doc = await db.users.find_one({"telegram_id": telegram_id})
    return doc


async def get_user(db, telegram_id: int) -> dict | None:
    return await db.users.find_one({"telegram_id": telegram_id})


async def is_banned(db, telegram_id: int) -> tuple[bool, str | None]:
    doc = await db.users.find_one({"telegram_id": telegram_id})
    if doc is None:
        return False, None
    if doc.get("is_banned") and not doc.get("banned_until"):
        return True, doc.get("ban_reason") or "Permanent ban"
    if doc.get("banned_until"):
        until = doc["banned_until"]
        if isinstance(until, datetime) and until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        if until and until > datetime.now(timezone.utc):
            return True, doc.get("ban_reason") or "Temporary ban"
    return False, None


async def ban_user(db, telegram_id: int, reason: str | None = None,
                   until: datetime | None = None) -> None:
    update: dict[str, Any] = {"is_banned": True, "ban_reason": reason, "banned_at": datetime.now(timezone.utc)}
    if until:
        update["banned_until"] = until
    await db.users.update_one({"telegram_id": telegram_id}, {"$set": update})


async def unban_user(db, telegram_id: int) -> None:
    await db.users.update_one(
        {"telegram_id": telegram_id},
        {"$set": {"is_banned": False, "ban_reason": None, "banned_until": None}},
    )


async def count_users(db) -> dict:
    total = await db.users.count_documents({})
    banned = await db.users.count_documents({"is_banned": True})
    thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
    active = await db.users.count_documents({"last_active": {"$gte": thirty_days_ago}})
    return {"total": total, "banned": banned, "active": active}


# ---------------------------------------------------------------------------
# Admins
# ---------------------------------------------------------------------------

async def is_admin(db, telegram_id: int) -> bool:
    if telegram_id in ADMIN_IDS:
        return True
    doc = await db.admins.find_one({"telegram_id": telegram_id, "status": "active"})
    return doc is not None


async def get_admin(db, telegram_id: int) -> dict | None:
    return await db.admins.find_one({"telegram_id": telegram_id})


async def add_admin(db, telegram_id: int, role: str = "moderator",
                    permissions: list[str] | None = None, added_by: int | None = None) -> None:
    now = datetime.now(timezone.utc)
    await db.admins.update_one(
        {"telegram_id": telegram_id},
        {
            "$set": {
                "telegram_id": telegram_id,
                "role": role,
                "permissions": permissions or [],
                "status": "active",
                "added_at": now,
                "added_by": added_by,
            }
        },
        upsert=True,
    )


async def remove_admin(db, telegram_id: int) -> None:
    await db.admins.update_one(
        {"telegram_id": telegram_id},
        {"$set": {"status": "removed", "removed_at": datetime.now(timezone.utc)}},
    )


def has_permission(admin_doc: dict | None, permission: str) -> bool:
    if admin_doc is None:
        return False
    if admin_doc.get("role") == "owner":
        return True
    if admin_doc.get("role") == "super_admin":
        return True
    return permission in admin_doc.get("permissions", [])


ROLE_HIERARCHY = {"owner": 5, "super_admin": 4, "moderator": 3, "broadcaster": 2, "support": 1}


def can_manage(admin_doc: dict | None, target_role: str) -> bool:
    if admin_doc is None:
        return False
    return ROLE_HIERARCHY.get(admin_doc.get("role", ""), 0) > ROLE_HIERARCHY.get(target_role, 0)
