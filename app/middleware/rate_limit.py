"""Rate limit middleware: Redis-backed per-user limits for search and callbacks."""

from __future__ import annotations

from typing import Any, Callable, Awaitable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.config import RATE_LIMIT_CALLBACK_PER_MINUTE, RATE_LIMIT_SEARCH_PER_MINUTE
from app.services.redis_service import check_rate_limit


class RateLimitMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)

        uid = str(user.id)

        # Inline query (search) rate limit
        if hasattr(event, "query") and event.query is not None:
            allowed = await check_rate_limit(
                f"ratelimit:search:{uid}", RATE_LIMIT_SEARCH_PER_MINUTE, 60
            )
            if not allowed:
                try:
                    results = await event.answer(results=[], cache_time=5,
                                                 switch_pm_text="⏳ Too many searches. Try again soon.",
                                                 switch_pm_parameter="rl")
                except Exception:  # noqa: BLE001
                    pass
                return None

        # Regular message rate limit (commands / text)
        if hasattr(event, "text") and getattr(event, "text", None):
            allowed = await check_rate_limit(
                f"ratelimit:message:{uid}", 30, 60
            )
            if not allowed:
                try:
                    await event.answer("⏳ Please slow down.")
                except Exception:  # noqa: BLE001
                    pass
                return None

        # Callback rate limit
        if hasattr(event, "data") and getattr(event, "data", None):
            allowed = await check_rate_limit(
                f"ratelimit:callback:{uid}", RATE_LIMIT_CALLBACK_PER_MINUTE, 60
            )
            if not allowed:
                try:
                    await event.answer("⏳ Please slow down.", show_alert=False)
                except Exception:  # noqa: BLE001
                    pass
                return None

        return await handler(event, data)
