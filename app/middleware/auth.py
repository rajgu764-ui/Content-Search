"""
Auth middleware: registers/updates users on every update, checks maintenance
mode, and loads admin status. Admins keep access during maintenance.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Awaitable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User

from app.config import ADMIN_IDS, MAINTENANCE_ENABLED, OWNER_ID
from app.database.mongodb import get_db
from app.database.repositories.users import is_admin


class AuthMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        if user is None:
            return await handler(event, data)

        db = await get_db()
        await db.users.update_one(
            {"telegram_id": user.id},
            {
                "$set": {
                    "telegram_id": user.id,
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "last_active": datetime.now(timezone.utc),
                },
                "$setOnInsert": {
                    "created_at": datetime.now(timezone.utc),
                    "search_count": 0,
                    "is_banned": False,
                },
            },
            upsert=True,
        )
        data["db"] = db
        data["is_admin"] = await is_admin(db, user.id)

        # Maintenance mode: admins (including OWNER_ID) keep access
        privileged = data["is_admin"] or user.id == OWNER_ID or user.id in ADMIN_IDS
        if MAINTENANCE_ENABLED and not privileged:
            # Silently drop non-admin traffic during maintenance (bots typically
            # show a maintenance message via a broadcast or status message)
            return None

        return await handler(event, data)
