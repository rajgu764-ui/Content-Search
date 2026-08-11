"""Handler tests with mocked DB/Redis."""

from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

import pytest
from aiogram.types import User, Message, CallbackQuery, Chat

from app.config import MAINTENANCE_ENABLED


def _user(uid: int = 555) -> User:
    return User(id=uid, is_bot=False, first_name="Test")


def _chat(cid: int = 1) -> Chat:
    return Chat(id=cid, type="private")


def _message(text: str, uid: int = 555) -> MagicMock:
    """Return a MagicMock with Message semantics — real Message objects are frozen."""
    msg = MagicMock(spec=Message)
    msg.message_id = 1
    msg.text = text
    msg.from_user = _user(uid)
    msg.chat = _chat()
    msg.answer = AsyncMock()
    msg.answer_photo = AsyncMock()
    msg.answer_video = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.answer_inline_query = AsyncMock()
    msg.bot.send_message = AsyncMock()
    msg.bot.send_photo = AsyncMock()
    msg.bot.forward_message = AsyncMock()
    msg.bot.get_chat_member = AsyncMock()
    return msg


def _callback(data: str, uid: int = 555) -> MagicMock:
    msg = MagicMock(spec=Message)
    msg.message = _message("/x", uid)
    msg.edit_text = AsyncMock()
    msg.answer = AsyncMock()
    cb = MagicMock(spec=CallbackQuery)
    cb.message = msg
    cb.data = data
    cb.from_user = _user(uid)
    cb.bot = MagicMock()
    cb.bot.answer_inline_query = AsyncMock()
    cb.bot.send_message = AsyncMock()
    cb.bot.send_photo = AsyncMock()
    cb.bot.forward_message = AsyncMock()
    cb.bot.get_chat_member = AsyncMock()
    return cb


# ---------------------------------------------------------------------------
# /start
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_registers_user_and_shows_home():
    from app.handlers.start import cmd_start

    msg = _message("/start")
    msg.answer = AsyncMock()

    with patch("app.database.mongodb.get_db") as mock_get_db, \
         patch("app.database.mongodb.get_collection"), \
         patch("app.handlers.start.log_event", new_callable=AsyncMock):
        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        await cmd_start(msg)
    # START_IMAGE may be a real URL (default placeholder); in that case the
    # home screen is sent as a photo and msg.answer is never invoked.
    if msg.answer_photo.called:
        caption = msg.answer_photo.call_args[1].get("caption", "")
    else:
        caption = msg.answer.call_args[0][0] if msg.answer.call_args[0] else ""
    assert msg.answer.called or msg.answer_photo.called
    assert "Welcome" in caption


# ---------------------------------------------------------------------------
# Admin authorization
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_admin_rejects_non_admin():
    from app.handlers.admin import cmd_admin

    msg = _message("/admin")
    msg.answer = AsyncMock()

    with patch("app.handlers.admin.get_db"), \
         patch("app.handlers.admin.is_admin", new_callable=AsyncMock, return_value=False):
        await cmd_admin(msg)

    msg.answer.assert_called_once()
    assert "restricted" in msg.answer.call_args[0][0]


@pytest.mark.asyncio
async def test_admin_shows_panel_for_admin():
    from app.handlers.admin import cmd_admin

    msg = _message("/admin")
    msg.answer_photo = AsyncMock()

    with patch("app.handlers.admin.get_db"), \
         patch("app.handlers.admin.is_admin", new_callable=AsyncMock, return_value=True):
        await cmd_admin(msg)

    assert msg.answer_photo.called


# ---------------------------------------------------------------------------
# Inline search empty query
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_inline_empty_query_hint():
    from app.handlers.inline import inline_search

    msg = MagicMock()
    msg.query = MagicMock()
    msg.query.query = ""
    msg.query.from_user = _user()
    msg.query.answer = AsyncMock()

    with patch("app.handlers.inline.get_db"), \
         patch("app.handlers.inline.log_event", new_callable=AsyncMock):
        await inline_search(msg.query)

    msg.query.answer.assert_called_once()
    results = msg.query.answer.call_args[1]["results"]
    assert results[0].title == "🔎 Search Movies & Series"


# ---------------------------------------------------------------------------
# Verification flow
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_verify_status_unverified():
    from app.handlers.verification import verify_status

    cb = _callback("nav:verify")

    with patch("app.handlers.verification.get_db"), \
         patch("app.handlers.verification.check_user_verification",
               new_callable=AsyncMock, return_value={"verified": False,
                                                     "verification": None,
                                                     "expires_at": None}), \
         patch("app.handlers.verification.log_event", new_callable=AsyncMock):
        await verify_status(cb)
    # VERIFICATION_IMAGE may be a real URL (default placeholder); in that case
    # the status screen is sent as a photo via send_photo instead of edit_text.
    if cb.bot.send_photo.called:
        caption = cb.bot.send_photo.call_args[1].get("caption", "")
    elif cb.message.edit_text.called:
        caption = cb.message.edit_text.call_args[0][0]
    else:
        caption = cb.message.answer.call_args[0][0]
    assert cb.bot.send_photo.called or cb.message.edit_text.called or cb.message.answer.called
    assert "🔴 None" in caption


# ---------------------------------------------------------------------------
# Access check pipeline
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_access_check_ban():
    from app.services.content import check_access

    bot = MagicMock()
    with patch("app.services.content.get_user", new_callable=AsyncMock,
               return_value={"is_banned": True, "ban_reason": "spam", "banned_until": None}), \
         patch("app.services.content.get_required_channels", new_callable=AsyncMock, return_value=[]), \
         patch("app.services.content.get_subscription", new_callable=AsyncMock, return_value=None), \
         patch("app.services.content.get_verification", new_callable=AsyncMock, return_value=None):
        db = MagicMock()
        result = await check_access(db, bot, 123)

    assert not result["allowed"]
    assert result["action"] == "banned"


@pytest.mark.asyncio
async def test_access_check_missing_verification():
    from app.services.content import check_access

    bot = MagicMock()
    with patch("app.services.content.get_user", new_callable=AsyncMock, return_value=None), \
         patch("app.services.content.get_required_channels", new_callable=AsyncMock, return_value=[]), \
         patch("app.services.content.get_subscription", new_callable=AsyncMock, return_value=None), \
         patch("app.services.content.get_verification", new_callable=AsyncMock, return_value=None):
        db = MagicMock()
        result = await check_access(db, bot, 123)

    assert not result["allowed"]
    assert result["action"] == "verify"


@pytest.mark.asyncio
async def test_access_check_allowed_with_file():
    from app.services.content import check_access

    bot = MagicMock()
    file_ref = {"telegram_channel_id": -100111, "telegram_message_id": 42}
    with patch("app.services.content.get_user", new_callable=AsyncMock, return_value=None), \
         patch("app.services.content.get_required_channels", new_callable=AsyncMock, return_value=[]), \
         patch("app.services.content.get_subscription", new_callable=AsyncMock, return_value={"status": "active"}), \
         patch("app.services.content.get_verification", new_callable=AsyncMock, return_value={"status": "active"}), \
         patch("app.services.content.get_file", new_callable=AsyncMock, return_value=file_ref):
        db = MagicMock()
        result = await check_access(db, bot, 123, channel_id=-100111, message_id=42)

    assert result["allowed"]
    assert result["payload"]["file"] == file_ref


# ---------------------------------------------------------------------------
# Verification service token start
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_verification_creates_token():
    from app.services.verification import start_verification

    with patch("app.services.verification.get_db", new_callable=AsyncMock), \
         patch("app.services.verification.check_rate_limit", new_callable=AsyncMock, return_value=True), \
         patch("app.services.verification.store_verification_token", new_callable=AsyncMock), \
         patch("app.services.verification._store_shortener_link", new_callable=AsyncMock):
        result = await start_verification(MagicMock(), 123, "https://example.com")

    assert result is not None
    assert result["url"].startswith("https://example.com/verify/")
    assert len(result["token"]) > 32


# ---------------------------------------------------------------------------
# Maintenance middleware
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_maintenance_blocks_normal_user():
    from app.middleware.auth import AuthMiddleware

    mw = AuthMiddleware()
    event = _message("/start")
    handler = AsyncMock()
    with patch("app.middleware.auth.MAINTENANCE_ENABLED", True), \
         patch("app.middleware.auth.get_db", new_callable=AsyncMock), \
         patch("app.middleware.auth.is_admin", new_callable=AsyncMock, return_value=False):
        data = {"event_from_user": _user()}
        result = await mw(handler, event, data)

    assert result is None
    handler.assert_not_called()


@pytest.mark.asyncio
async def test_maintenance_allows_admin():
    from app.middleware.auth import AuthMiddleware

    mw = AuthMiddleware()
    event = _message("/start")
    handler = AsyncMock(return_value="ok")
    with patch("app.middleware.auth.MAINTENANCE_ENABLED", True), \
         patch("app.middleware.auth.get_db", new_callable=AsyncMock), \
         patch("app.middleware.auth.is_admin", new_callable=AsyncMock, return_value=True):
        data = {"event_from_user": _user()}
        result = await mw(handler, event, data)

    assert result == "ok"


# ---------------------------------------------------------------------------
# Rate limit middleware
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_rate_limit_allows_normal():
    from app.middleware.rate_limit import RateLimitMiddleware

    mw = RateLimitMiddleware()
    handler = AsyncMock(return_value="ok")
    with patch("app.middleware.rate_limit.check_rate_limit", new_callable=AsyncMock, return_value=True):
        data = {"event_from_user": _user()}
        result = await mw(handler, _message("/start"), data)
    assert result == "ok"


@pytest.mark.asyncio
async def test_rate_limit_blocks_over_limit():
    from app.middleware.rate_limit import RateLimitMiddleware

    mw = RateLimitMiddleware()
    handler = AsyncMock()
    with patch("app.middleware.rate_limit.check_rate_limit", new_callable=AsyncMock, return_value=False):
        data = {"event_from_user": _user()}
        msg = _message("/start")
        result = await mw(handler, msg, data)
    assert result is None
    handler.assert_not_called()
    msg.answer.assert_called()
