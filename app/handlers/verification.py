"""
Verification handler: status, re-verification flow, required-channel check.
"""

from __future__ import annotations

from datetime import datetime, timezone

from aiogram import Router, F
from aiogram.types import CallbackQuery

from app.config import VERIFICATION_IMAGE, WEBHOOK_URL
from app.database.mongodb import get_db
from app.database.repositories.access import get_required_channels, get_verification
from app.database.repositories.misc import log_event
from app.keyboards.verification import verification_status_keyboard, verify_now_keyboard
from app.services.verification import check_user_verification, start_verification

router = Router(name="verification")


@router.callback_query(F.data == "nav:verify")
async def verify_status(callback: CallbackQuery) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=callback.from_user.id, details={"value": "/verify"})
    status = await check_user_verification(db, callback.from_user.id)

    if status["verified"]:
        expires = status["expires_at"].strftime("%d %b %Y %H:%M")
        text = (f"🔐 <b>Verification</b>\n\n"
                f"Status: 🟢 Active\n"
                f"Expires: {expires}")
    else:
        text = "🔐 <b>Verification</b>\n\nStatus: 🔴 None\n\nVerify to access content."

    try:
        if VERIFICATION_IMAGE:
            await callback.bot.send_photo(
                callback.message.chat.id, photo=VERIFICATION_IMAGE,
                caption=text, reply_markup=verification_status_keyboard(status["verified"]),
            )
        else:
            await callback.message.edit_text(text, reply_markup=verification_status_keyboard(status["verified"]))
    except Exception:  # noqa: BLE001
        await callback.message.answer(text, reply_markup=verification_status_keyboard(status["verified"]))


@router.callback_query(F.data == "access:verify_start")
async def verify_start(callback: CallbackQuery) -> None:
    db = await get_db()
    ver = await start_verification(db, callback.from_user.id, WEBHOOK_URL)
    if ver is None:
        await callback.answer("⏳ Too many verification attempts. Try again in 10 minutes.", show_alert=True)
        return
    text = ("🔐 <b>Verification Required</b>\n\n"
            "Tap the button below to complete verification.\n"
            "Verification is valid for 24 hours.")
    kb = verify_now_keyboard(ver["url"])
    try:
        if callback.message.text:
            await callback.message.edit_text(text, reply_markup=kb)
        else:
            await callback.message.answer(text, reply_markup=kb)
    except Exception:  # noqa: BLE001
        await callback.message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "access:check_channels")
async def check_channels(callback: CallbackQuery) -> None:
    db = await get_db()
    required = await get_required_channels(db)
    missing = []
    for channel in required:
        try:
            member = await callback.bot.get_chat_member(channel["channel_id"], callback.from_user.id)
            if member.status in ("left", "kicked"):
                missing.append(channel)
        except Exception:  # noqa: BLE001
            continue

    if missing:
        from app.keyboards.main import join_channels_keyboard
        await callback.answer("Please join all required channels first.", show_alert=True)
        await callback.message.edit_text("📢 <b>Join Required Channels</b>",
                                         reply_markup=join_channels_keyboard(missing))
    else:
        await callback.answer("✅ All required channels joined!", show_alert=True)
