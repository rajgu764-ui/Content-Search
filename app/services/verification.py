"""
Verification service: secure token generation, shortener integration,
expiration handling, and validation flow.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.config import (SHORTENER_API_KEY, SHORTENER_API_URL,
                        VERIFICATION_DURATION_SECONDS, VERIFICATION_TOKEN_TTL_SECONDS,
                        VERIFIED_LOG_CHANNEL)
from app.database.mongodb import get_db
from app.database.repositories.access import get_verification, grant_verification, reset_verification
from app.services.redis_service import (check_rate_limit, consume_verification_token,
                                        store_verification_token)
from app.utils.logging import logger
from app.utils.tokens import generate_secure_token

VERIFICATION_RATE_LIMIT_KEY = "ratelimit:verify:{user_id}"


async def check_user_verification(db, telegram_id: int) -> dict:
    """Return verification status dict: {verified, verification, reason}."""
    verification = await get_verification(db, telegram_id)
    if verification:
        return {
            "verified": True,
            "verification": verification,
            "expires_at": verification["expires_at"],
        }
    return {"verified": False, "verification": None, "expires_at": None}


async def start_verification(db, telegram_id: int, callback_base_url: str) -> dict | None:
    """
    Create a cryptographically secure single-use verification token and
    (optionally) wrap the verification URL with the configured shortener.

    Returns dict with token data and the URL to present to the user,
    or None when rate limited.
    """
    rate_key = VERIFICATION_RATE_LIMIT_KEY.format(user_id=telegram_id)
    allowed = await check_rate_limit(rate_key, 3, 600)
    if not allowed:
        return None

    token = generate_secure_token()
    data = {
        "token": token,
        "user_id": telegram_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "used": False,
    }
    await store_verification_token(token, data, ttl=VERIFICATION_TOKEN_TTL_SECONDS)

    # Verify link handled by the FastAPI server
    base = (callback_base_url or "").strip().rstrip("/")
    if not base or not base.startswith("http"):
        # No verification web server configured — return the raw token URL
        # so the handler can still show something useful instead of crashing.
        return {"token": token, "url": f"https://t.me/?start=verify_{token}"}

    verify_url = f"{base}/verify/{token}"

    # Shortener (pluggable, optional)
    final_url = verify_url
    if SHORTENER_API_URL and SHORTENER_API_KEY:
        try:
            from app.services.shortener import create_short_url
            shortened = await create_short_url(verify_url)
            if shortened:
                final_url = shortened
                await _store_shortener_link(db, token, shortened, verify_url)
        except Exception:  # noqa: BLE001 — shortener failure must not break verification
            pass

    return {"token": token, "url": final_url}


async def complete_verification(token: str, signature: str) -> dict:
    """
    Validate a verification token from the FastAPI callback.

    The caller (FastAPI) must provide the WEBHOOK_SECRET-based signature so
    that only our own server can mark verifications complete.
    """
    import hmac
    import hashlib

    from app.config import WEBHOOK_SECRET

    expected = hmac.new(
        WEBHOOK_SECRET.encode(), token.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return {"ok": False, "reason": "invalid_signature"}

    data = await consume_verification_token(token)
    if data is None:
        return {"ok": False, "reason": "token_missing_or_expired"}
    if data.get("used"):
        return {"ok": False, "reason": "token_already_used"}

    db = await get_db()
    await grant_verification(
        db,
        telegram_id=int(data["user_id"]),
        duration_seconds=VERIFICATION_DURATION_SECONDS,
        reason="api_verification",
    )
    logger.info("Verification completed for user %s via token %s", data["user_id"], token[:8])

    # Optional log to the verified-log Telegram channel
    if VERIFIED_LOG_CHANNEL:
        try:
            from aiogram import Bot
            from app.config import BOT_TOKEN
            bot = Bot(token=BOT_TOKEN)
            await bot.send_message(
                VERIFIED_LOG_CHANNEL,
                (f"✅ <b>Verification completed</b>\n"
                 f"👤 User: <code>{data['user_id']}</code>\n"
                 f"⏳ Duration: {VERIFICATION_DURATION_SECONDS // 3600}h"),
            )
            await bot.session.close()
        except Exception:  # noqa: BLE001
            logger.exception("Failed to notify verified-log channel")

    return {"ok": True}


async def admin_grant_verification(db, telegram_id: int, duration_seconds: int,
                                   granted_by: int) -> dict:
    await grant_verification(
        db,
        telegram_id=telegram_id,
        duration_seconds=duration_seconds,
        reason="admin_grant",
        granted_by=granted_by,
    )
    return {"ok": True}


async def admin_reset_verification(db, telegram_id: int, admin_id: int) -> None:
    await reset_verification(db, telegram_id)
    logger.info("Verification reset for user %s by admin %s", telegram_id, admin_id)


async def _store_shortener_link(db, token: str, short_url: str, destination: str) -> None:
    await db.shortener_links.update_one(
        {"token": token},
        {
            "$set": {
                "token": token,
                "short_url": short_url,
                "destination": destination,
                "created_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
