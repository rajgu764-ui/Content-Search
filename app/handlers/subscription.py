"""Subscription handler: admin-granted subscription management actions."""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery

from app.config import PREMIUM_LOG_CHANNEL
from app.database.mongodb import get_db
from app.database.repositories.access import grant_subscription, remove_subscription
from app.database.repositories.misc import build_audit_entry, log_audit
from app.database.repositories.users import get_admin
from app.keyboards.admin import subscription_duration_keyboard, users_management_keyboard

router = Router(name="subscription")


@router.callback_query(F.data.startswith("admin:users:sub:duration:"))
async def sub_duration(callback: CallbackQuery) -> None:
    user_id = int(callback.data.split(":")[4])
    await callback.message.edit_text("📢 <b>SUBSCRIPTION DURATION</b>",
                                     reply_markup=subscription_duration_keyboard(user_id))


@router.callback_query(F.data.startswith("admin:users:sub:grant:"))
async def sub_grant(callback: CallbackQuery) -> None:
    # admin:users:sub:grant:{user_id}:{seconds}
    parts = callback.data.split(":")
    target_id, seconds = int(parts[3]), int(parts[4])
    db = await get_db()
    admin = await get_admin(db, callback.from_user.id)
    duration = seconds if seconds else None
    await grant_subscription(db, target_id, duration_seconds=duration,
                             granted_by=callback.from_user.id)
    await log_audit(db, build_audit_entry("SUBSCRIPTION_GIVE", callback.from_user.id,
                                          target_user_id=target_id, details={"seconds": seconds}))
    await callback.answer(f"📢 Subscription granted to {target_id}.", show_alert=True)
    await callback.message.edit_text("👥 <b>USER MANAGEMENT</b>",
                                     reply_markup=users_management_keyboard())

    if PREMIUM_LOG_CHANNEL:
        try:
            await callback.bot.send_message(
                PREMIUM_LOG_CHANNEL,
                f"💎 <b>Subscription granted</b>\n"
                f"👤 User: <code>{target_id}</code>\n"
                f"👑 Granted by: <code>{callback.from_user.id}</code>\n"
                f"⏳ Duration: {seconds}s (0 = permanent)",
                parse_mode="HTML",
            )
        except Exception:  # noqa: BLE001
            pass


@router.callback_query(F.data.startswith("admin:users:sub:revoke:"))
async def sub_revoke(callback: CallbackQuery) -> None:
    target_id = int(callback.data.split(":")[3])
    db = await get_db()
    await remove_subscription(db, target_id)
    await log_audit(db, build_audit_entry("SUBSCRIPTION_REMOVE", callback.from_user.id,
                                          target_user_id=target_id))
    await callback.answer(f"❌ Subscription removed for {target_id}.", show_alert=True)
    await callback.message.edit_text("👥 <b>USER MANAGEMENT</b>",
                                     reply_markup=users_management_keyboard())
