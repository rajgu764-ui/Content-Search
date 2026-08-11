"""Request handler: user content requests and admin request management."""

from __future__ import annotations

from datetime import datetime, timezone

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message

from app.config import LOG_CHANNEL
from app.database.mongodb import get_db
from app.database.repositories.misc import fulfill_request, get_pending_requests, get_user_requests, log_event
from app.keyboards.main import home_keyboard

router = Router(name="request")


@router.callback_query(F.data.startswith("inline:request:"))
async def request_content(callback: CallbackQuery) -> None:
    """Optional 'Request this content' button on no-results inline hint."""
    query_text = callback.data.split(":", 2)[2]
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_request", True)
    await callback.bot.send_message(
        callback.from_user.id,
        f"🎬 Send the movie or series name you'd like to request.\n\n"
        f"Suggestion: <b>{query_text}</b>",
        parse_mode="HTML",
    )


@router.message(F.text)
async def submit_request(message: Message) -> None:
    """Capture the requested content name while the user is in request mode."""
    from app.services.redis_service import get_session, clear_session
    if not await get_session(message.from_user.id, "awaiting_request"):
        return
    await clear_session(message.from_user.id, "awaiting_request")
    title = message.text.strip()
    if not title:
        await message.answer("❌ Request cancelled — empty title.")
        return
    db = await get_db()
    await db.requests.insert_one({
        "title": title,
        "user_id": message.from_user.id,
        "username": message.from_user.username or "",
        "created_at": datetime.now(timezone.utc),
        "fulfilled": False,
    })
    await log_event(db, "request", user_id=message.from_user.id,
                    details={"title": title, "source": "inline_hint"})
    await message.answer(f"✅ Your request for <b>{title}</b> was recorded. "
                         f"An admin will be notified.", parse_mode="HTML")

    if LOG_CHANNEL:
        try:
            await message.bot.send_message(
                LOG_CHANNEL,
                f"📬 <b>New content request</b>\n"
                f"🎬 Title: {title}\n"
                f"👤 User: <code>{message.from_user.id}</code> "
                f"(<a href='tg://user?id={message.from_user.id}'>profile</a>)",
                parse_mode="HTML",
            )
        except Exception:  # noqa: BLE001
            pass


@router.callback_query(F.data.startswith("admin:requests"))
async def admin_requests(callback: CallbackQuery) -> None:
    db = await get_db()
    requests = await get_pending_requests(db)
    lines = ["📋 <b>PENDING REQUESTS</b>\n"]
    for r in requests[:10]:
        lines.append(f"• {r['title']} (user {r['user_id']})")
    if not requests:
        lines.append("No pending requests.")
    await callback.message.edit_text("\n".join(lines), reply_markup=home_keyboard())


@router.callback_query(F.data.startswith("admin:requests:fulfill:"))
async def admin_requests_fulfill(callback: CallbackQuery) -> None:
    request_id = callback.data.split(":")[3]
    from bson import ObjectId
    db = await get_db()
    await fulfill_request(db, ObjectId(request_id), callback.from_user.id)
    await callback.answer("✅ Request marked as fulfilled.", show_alert=True)
    await admin_requests(callback)
