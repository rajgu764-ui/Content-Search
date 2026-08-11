"""
Content access check service.

Before delivering authorized content, the system checks:
  - Ban
  - Required channel subscription
  - Manual subscription
  - Verification (24h default)
  - Content availability
"""

from __future__ import annotations

from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest

from app.config import (MANDATORY_SUBSCRIPTION_ENABLED, REQUIRED_CHANNEL_IDS)
from app.database.repositories.access import (get_required_channels, get_subscription,
                                              get_verification)
from app.database.repositories.content import get_file
from app.database.repositories.users import get_user
from app.utils.logging import logger


async def check_access(db, bot: Bot, telegram_id: int,
                       content_id=None, channel_id: int | None = None,
                       message_id: int | None = None) -> dict:
    """
    Run the full access pipeline. Returns a result dict:
      {allowed: bool, action: str, reason: str, payload: dict}

    Actions:
      - allowed            -> content reference ready
      - banned             -> user is banned
      - join_channels      -> must join required channels
      - no_subscription    -> manual subscription required
      - verify             -> verification required (token flow)
      - unavailable        -> content reference missing
    """
    # 1. Ban
    user = await get_user(db, telegram_id)
    if user and user.get("is_banned"):
        until = user.get("banned_until")
        if isinstance(until, datetime) and until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        if until and until <= datetime.now(timezone.utc):
            # expired temp ban -> auto-unban
            await db.users.update_one(
                {"telegram_id": telegram_id},
                {"$set": {"is_banned": False, "banned_until": None}},
            )
        else:
            return {
                "allowed": False,
                "action": "banned",
                "reason": user.get("ban_reason") or "You are banned.",
            }

    # 2. Required channel subscription
    required = await get_required_channels(db)
    if required:
        missing = []
        for channel in required:
            cid = channel["channel_id"]
            try:
                member = await bot.get_chat_member(cid, telegram_id)
                if member.status in ("left", "kicked"):
                    missing.append(channel)
            except TelegramBadRequest:
                # Cannot check membership; be lenient but log
                logger.warning("Cannot check membership for channel %s", cid)
                continue
            except Exception:  # noqa: BLE001
                logger.exception("Chat member check failed for channel %s", cid)
                continue
        if missing:
            return {
                "allowed": False,
                "action": "join_channels",
                "reason": "Please join the required channels.",
                "payload": {"channels": missing},
            }

    # 3. Manual subscription (enforced only when explicitly enabled)
    subscription = await get_subscription(db, telegram_id)
    if subscription is None and MANDATORY_SUBSCRIPTION_ENABLED:
        # Manual subscription enforced only when configured
        return {"allowed": False, "action": "no_subscription",
                "reason": "A valid subscription is required to access this content."}

    # 4. Verification
    verification = await get_verification(db, telegram_id)
    if verification is None:
        return {"allowed": False, "action": "verify",
                "reason": "Your access verification has expired."}

    # 5. Content availability
    if channel_id is not None and message_id is not None:
        file_ref = await get_file(db, channel_id, message_id)
        if file_ref is None:
            return {"allowed": False, "action": "unavailable",
                    "reason": "This content is currently unavailable."}
        return {"allowed": True, "action": "allowed", "payload": {"file": file_ref}}

    return {"allowed": True, "action": "allowed", "payload": {}}
