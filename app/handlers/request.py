"""Request handler: user content requests and admin request management."""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message

from app.database.mongodb import get_db
from app.database.repositories.misc import fulfill_request, get_pending_requests, get_user_requests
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
