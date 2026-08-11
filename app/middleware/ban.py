"""Ban middleware: blocks banned users from all bot interactions."""

from __future__ import annotations

from typing import Any, Callable, Awaitable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.database.repositories.users import is_banned


class BanMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)

        db = data.get("db")
        if db is not None:
            banned, reason = await is_banned(db, user.id)
            if banned:
                if event.text and event.text.startswith("/"):
                    try:
                        message = f"🚫 You are banned.\nReason: {reason}" if reason else "🚫 You are banned."
                        await event.answer(message)
                    except Exception:  # noqa: BLE001
                        pass
                return None

        return await handler(event, data)
