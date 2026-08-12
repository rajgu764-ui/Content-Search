"""
Admin handler: full admin panel with role/permission checks, user management,
channels, content, indexer, broadcast, analytics, logs, settings.
"""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message

from app.config import ADMIN_IMAGE
from app.database.mongodb import get_db
from app.database.repositories.misc import build_audit_entry, get_audit_logs, get_setting, log_audit, set_setting
from app.database.repositories.users import (add_admin, can_manage, get_admin, has_permission,
                                             is_admin, remove_admin)
from app.keyboards.admin import (admin_main_keyboard, admins_management_keyboard, ban_duration_keyboard,
                                 broadcast_audience_keyboard, broadcast_confirm_keyboard,
                                 broadcast_type_keyboard, indexer_keyboard, pin_manager_keyboard,
                                 remove_admin_keyboard, settings_keyboard, subscription_duration_keyboard,
                                 users_management_keyboard, verification_duration_keyboard)
from app.keyboards.main import home_keyboard
from app.services.analytics import dashboard
from app.services.indexer import get_indexer_stats, run_batch_index, run_full_index
from app.utils.logging import logger

router = Router(name="admin")


async def _require_admin(callback: CallbackQuery) -> bool:
    db = await get_db()
    if not await is_admin(db, callback.from_user.id):
        await callback.answer("⛔ Admins only.", show_alert=True)
        return False
    return True


def _admin_keyboard(callback: CallbackQuery, permission: str) -> bool:
    """Return True and show error if the admin lacks the permission."""
    admin_doc = callback.message.get("admin_doc") if isinstance(callback.message, dict) else None
    if not has_permission(admin_doc, permission):
        callback.answer("⛔ Insufficient permissions.", show_alert=True)
        return False
    return True


@router.message(F.text == "/admin")
async def cmd_admin(message: Message) -> None:
    db = await get_db()
    if not await is_admin(db, message.from_user.id):
        await message.answer("⛔ This command is restricted to administrators.")
        return
    text = "🎛️ <b>ADMIN PANEL</b>\n\nSelect a section:"
    try:
        await message.answer_photo(photo=ADMIN_IMAGE, caption=text, reply_markup=admin_main_keyboard())
    except Exception:  # noqa: BLE001
        await message.answer(text, reply_markup=admin_main_keyboard())


# ---------------------------------------------------------------------------
# Admin main navigation
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "admin:main")
async def admin_main(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    await callback.message.edit_text("🎛️ <b>ADMIN PANEL</b>\n\nSelect a section:",
                                     reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "admin:users")
async def admin_users(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    await callback.message.edit_text("👥 <b>USER MANAGEMENT</b>",
                                     reply_markup=users_management_keyboard())


@router.callback_query(F.data == "admin:admins")
async def admin_admins(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    await callback.message.edit_text("🛡️ <b>ADMIN MANAGEMENT</b>",
                                     reply_markup=admins_management_keyboard())


@router.callback_query(F.data == "admin:channels")
async def admin_channels(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    db = await get_db()
    channels = await db.channels.find({"status": "active"}).to_list(length=50)
    lines = ["📢 <b>CHANNEL SEARCH</b>\n\n<b>Connected Channels:</b>"]
    if channels:
        for ch in channels:
            status = "🟢" if ch.get("search_enabled") else "🔴"
            lines.append(f"{status} {ch.get('title') or ch['channel_id']}")
    else:
        lines.append("No channels configured.")
    from app.keyboards.admin import indexer_keyboard
    keyboard = indexer_keyboard()  # reuse indexer kb for channel actions
    await callback.message.edit_text("\n".join(lines), reply_markup=keyboard)


@router.callback_query(F.data == "admin:content")
async def admin_content(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    db = await get_db()
    from app.database.repositories.content import count_content
    counts = await count_content(db)
    text = (f"🎬 <b>CONTENT</b>\n\n"
            f"🎬 Movies: {counts.get('movies', 0):,}\n"
            f"📺 Series: {counts.get('series', 0):,}\n"
            f"📦 Episodes: {counts.get('episodes', 0):,}")
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "admin:indexer")
async def admin_indexer(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    s = get_indexer_stats()
    status = "🟢 Running" if s["running"] else "⚪ Idle"
    text = (f"🔄 <b>INDEXER</b>\n\n"
            f"Status: {status}\n\n"
            f"Processed: {s['processed']:,}\n"
            f"New: {s['new']:,}\n"
            f"Updated: {s['updated']:,}\n"
            f"Skipped: {s['skipped']:,}\n"
            f"Errors: {s['errors']:,}")
    await callback.message.edit_text(text, reply_markup=indexer_keyboard())


@router.callback_query(F.data == "admin:indexer:full")
async def admin_indexer_full(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.config import INDEXER_CHANNEL_ID
    await callback.answer("⏳ Starting full re-index...", show_alert=True)
    import asyncio
    asyncio.create_task(run_full_index(callback.bot, INDEXER_CHANNEL_ID))
    await admin_indexer(callback)


@router.callback_query(F.data == "admin:indexer:stop")
async def admin_indexer_stop(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.indexer import stats as indexer_stats
    indexer_stats.running = False
    await callback.answer("⏹ Indexer stop requested.", show_alert=True)
    await admin_indexer(callback)


@router.callback_query(F.data == "admin:indexer:range")
async def admin_indexer_range(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_indexer_range", True)
    await callback.message.edit_text("📥 <b>INDEX RANGE</b>\n\nSend message IDs separated by spaces (e.g. 100 101 102).")


@router.callback_query(F.data == "admin:subscription")
async def admin_subscription(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    await callback.message.edit_text("📢 <b>SUBSCRIPTION MANAGEMENT</b>\n\nUse /admin → Users to manage.",
                                     reply_markup=users_management_keyboard())


@router.callback_query(F.data == "admin:verification")
async def admin_verification(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    await callback.message.edit_text("🔐 <b>VERIFICATION MANAGEMENT</b>\n\nUse /admin → Users to manage.",
                                     reply_markup=users_management_keyboard())


@router.callback_query(F.data == "admin:shortener")
async def admin_shortener(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.config import SHORTENER_API_URL, SHORTENER_PROVIDER
    status = "✅ Configured" if SHORTENER_API_URL else "⚪ Not configured"
    text = (f"🔗 <b>SHORTENER</b>\n\n"
            f"Provider: {SHORTENER_PROVIDER}\n"
            f"Status: {status}\n\n"
            "Configure SHORTENER_API_URL and SHORTENER_API_KEY in .env")
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "admin:broadcast")
async def admin_broadcast(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    await callback.message.edit_text("📢 <b>BROADCAST</b>\n\nSelect audience:",
                                     reply_markup=broadcast_audience_keyboard())


@router.callback_query(F.data.startswith("admin:broadcast:aud:"))
async def admin_broadcast_aud(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    audience = callback.data.split(":")[3]
    from app.services.broadcast import count_audience
    count = await count_audience(audience)
    await callback.message.edit_text(
        f"📢 <b>BROADCAST</b>\n\nAudience: <b>{audience.title()}</b>\nEstimated: {count:,}\n\nSelect message type:",
        reply_markup=broadcast_type_keyboard(audience),
    )


@router.callback_query(F.data.startswith("admin:broadcast:type:"))
async def admin_broadcast_type(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    # admin:broadcast:type:{audience}:{type}
    parts = callback.data.split(":")
    audience, message_type = parts[3], parts[4]
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "broadcast", {"audience": audience, "type": message_type})
    if message_type == "text":
        await callback.message.edit_text("📝 <b>BROADCAST TEXT</b>\n\nSend the message text.")
    else:
        await callback.message.edit_text(f"📤 <b>Send the {message_type} file</b> (with optional caption).")


@router.callback_query(F.data.startswith("admin:broadcast:send:"))
async def admin_broadcast_send(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    parts = callback.data.split(":")
    audience, message_type = parts[3], parts[4]
    from app.services.broadcast import count_audience
    count = await count_audience(audience)
    await callback.message.edit_text(
        f"📢 <b>BROADCAST</b>\n\nAudience: {count:,}\n\nReady to send?",
        reply_markup=broadcast_confirm_keyboard(audience, message_type, count),
    )


@router.callback_query(F.data == "admin:pin")
async def admin_pin(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    await callback.message.edit_text("📌 <b>PIN MANAGER</b>", reply_markup=pin_manager_keyboard())


@router.callback_query(F.data == "admin:pin:pin")
async def admin_pin_pin(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_pin", {"action": "pin"})
    await callback.message.edit_text("📌 <b>PIN</b>\n\nForward the message you want to pin to this chat.")


@router.callback_query(F.data == "admin:pin:unpin")
async def admin_pin_unpin(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_pin", {"action": "unpin"})
    await callback.message.edit_text("📍 <b>UNPIN</b>\n\nSend the chat/channel ID (e.g. -1001234567890).")


@router.callback_query(F.data == "admin:analytics")
async def admin_analytics(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    data = await dashboard()
    users = data["users"]
    content = data["content"]
    text = (f"📊 <b>ANALYTICS</b>\n\n"
            f"👥 Total Users: {users['total']:,}\n"
            f"🟢 Active (30d): {users['active']:,}\n"
            f"🚫 Banned: {users['banned']:,}\n\n"
            f"🎬 Movies: {content.get('movies', 0):,}\n"
            f"📺 Series: {content.get('series', 0):,}\n"
            f"📦 Episodes: {content.get('episodes', 0):,}\n\n"
            f"🔎 Searches (24h): {data['searches_24h']:,}\n"
            f"🔐 Verifications: {data['verifications']:,}\n"
            f"📢 Subscriptions: {data['subscriptions']:,}")
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "admin:logs")
async def admin_logs(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    db = await get_db()
    logs = await get_audit_logs(db, limit=10)
    lines = ["📜 <b>AUDIT LOGS</b>\n"]
    if logs:
        for entry in logs:
            when = entry["created_at"].strftime("%d %b %H:%M")
            lines.append(f"[{when}] {entry['event']} by {entry['admin_id']}")
    else:
        lines.append("No recent audit events.")
    await callback.message.edit_text("\n".join(lines), reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "admin:settings")
async def admin_settings(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.config import MAINTENANCE_ENABLED
    kb = settings_keyboard()
    # Toggle maintenance button label
    await callback.message.edit_text("⚙️ <b>SETTINGS</b>", reply_markup=kb)


@router.callback_query(F.data == "admin:settings:maintenance")
async def admin_settings_maintenance(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.config import MAINTENANCE_ENABLED
    db = await get_db()
    new_value = not MAINTENANCE_ENABLED
    await set_setting(db, "maintenance_enabled", new_value, updated_by=callback.from_user.id)
    event = "MAINTENANCE_ON" if new_value else "MAINTENANCE_OFF"
    await log_audit(db, build_audit_entry(event, callback.from_user.id))
    await callback.answer(f"🛠️ Maintenance {'enabled' if new_value else 'disabled'}.", show_alert=True)
    await admin_settings(callback)


@router.callback_query(F.data == "admin:settings:languages")
async def admin_settings_languages(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.config import LANGUAGES
    await callback.message.edit_text(
        "🌐 <b>Enabled Languages</b>\n\n" + "\n".join(f"• {lang}" for lang in LANGUAGES),
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data == "admin:settings:ratelimits")
async def admin_settings_ratelimits(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.config import (RATE_LIMIT_SEARCH_PER_MINUTE, RATE_LIMIT_REQUEST_PER_HOUR,
                            RATE_LIMIT_CALLBACK_PER_MINUTE, VERIFICATION_RATE_LIMIT_ATTEMPTS,
                            VERIFICATION_RATE_LIMIT_WINDOW_SECONDS)
    window_min = VERIFICATION_RATE_LIMIT_WINDOW_SECONDS // 60
    text = ("⏱ <b>Current Rate Limits</b>\n\n"
            f"🔎 Search: {RATE_LIMIT_SEARCH_PER_MINUTE}/min\n"
            f"📩 Requests: {RATE_LIMIT_REQUEST_PER_HOUR}/hour\n"
            f"🖱️ Callbacks: {RATE_LIMIT_CALLBACK_PER_MINUTE}/min\n"
            f"🔐 Verification: {VERIFICATION_RATE_LIMIT_ATTEMPTS} attempts / {window_min} min")
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "admin:settings:req_channels")
async def admin_settings_req_channels(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.database.repositories.access import get_required_channels
    db = await get_db()
    channels = await get_required_channels(db)
    lines = ["📢 <b>Required Channels</b>\n"]
    if channels:
        for c in channels:
            lines.append(f"• {c.get('title', c.get('channel_id', '?'))} — "
                         f"{'✅' if c.get('enabled', True) else '❌'}")
    else:
        lines.append("No required channels configured. Add channels from Admin Panel → Channels.")
    await callback.message.edit_text("\n".join(lines), reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "admin:system")
async def admin_system(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    text = ("🛠️ <b>SYSTEM</b>\n\n"
            "✅ Bot running\n"
            "🐍 Python 3.12+\n"
            "🤖 Aiogram 3.x\n"
            "🍃 MongoDB\n"
            "📦 Redis")
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())


# ---------------------------------------------------------------------------
# User management actions
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "admin:users:search")
async def admin_users_search(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_user_lookup", True)
    await callback.message.edit_text("🔎 <b>SEARCH USER</b>\n\nSend the user's Telegram ID.")


@router.callback_query(F.data == "admin:users:ban")
async def admin_users_ban(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_ban_user", True)
    await callback.message.edit_text("🚫 <b>BAN USER</b>\n\nSend the user's Telegram ID.")


@router.callback_query(F.data.startswith("admin:users:ban:do:"))
async def admin_users_ban_do(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    # admin:users:ban:do:{user_id}:{seconds}
    parts = callback.data.split(":")
    target_id, seconds = int(parts[4]), int(parts[5])
    db = await get_db()
    from datetime import timedelta
    until = None
    if seconds:
        until = __import__("datetime").datetime.now(__import__("datetime").timezone.utc) + timedelta(seconds=seconds)
    from app.database.repositories.users import ban_user
    reason = "Permanent ban" if not seconds else f"Temporary ban ({seconds}s)"
    await ban_user(db, target_id, reason=reason, until=until)
    await log_audit(db, build_audit_entry("USER_BAN", callback.from_user.id, target_user_id=target_id,
                                          details={"seconds": seconds}))
    await callback.answer(f"🚫 User {target_id} banned.", show_alert=True)
    await admin_users(callback)


@router.callback_query(F.data == "admin:users:unban")
async def admin_users_unban(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_unban_user", True)
    await callback.message.edit_text("✅ <b>UNBAN USER</b>\n\nSend the user's Telegram ID.")


@router.callback_query(F.data == "admin:users:sub_give")
async def admin_users_sub_give(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_sub_user", True)
    await callback.message.edit_text("📢 <b>GIVE SUBSCRIPTION</b>\n\nSend the user's Telegram ID.")


@router.callback_query(F.data.startswith("admin:users:sub:do:"))
async def admin_users_sub_do(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    parts = callback.data.split(":")
    target_id, seconds = int(parts[4]), int(parts[5])
    db = await get_db()
    duration = seconds if seconds else None
    from app.database.repositories.access import grant_subscription
    await grant_subscription(db, target_id, duration_seconds=duration, granted_by=callback.from_user.id)
    await log_audit(db, build_audit_entry("SUBSCRIPTION_GIVE", callback.from_user.id,
                                          target_user_id=target_id, details={"seconds": seconds}))
    await callback.answer(f"📢 Subscription granted to {target_id}.", show_alert=True)


@router.callback_query(F.data == "admin:users:sub_remove")
async def admin_users_sub_remove(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_sub_remove_user", True)
    await callback.message.edit_text("❌ <b>REMOVE SUBSCRIPTION</b>\n\nSend the user's Telegram ID.")


@router.callback_query(F.data == "admin:users:verify_give")
async def admin_users_verify_give(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_verify_user", True)
    await callback.message.edit_text("🔐 <b>GIVE VERIFICATION</b>\n\nSend the user's Telegram ID.")


@router.callback_query(F.data.startswith("admin:users:verify:do:"))
async def admin_users_verify_do(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    parts = callback.data.split(":")
    target_id, seconds = int(parts[4]), int(parts[5])
    db = await get_db()
    from app.services.verification import admin_grant_verification
    await admin_grant_verification(db, target_id, seconds, granted_by=callback.from_user.id)
    await log_audit(db, build_audit_entry("VERIFICATION_GIVE", callback.from_user.id,
                                          target_user_id=target_id, details={"seconds": seconds}))
    await callback.answer(f"🔐 Verification granted to {target_id}.", show_alert=True)


@router.callback_query(F.data == "admin:users:verify_reset")
async def admin_users_verify_reset(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_verify_reset_user", True)
    await callback.message.edit_text("🔄 <b>RESET VERIFICATION</b>\n\nSend the user's Telegram ID.")


# ---------------------------------------------------------------------------
# Admin management
# ---------------------------------------------------------------------------

@router.callback_query(F.data.startswith("admin:admins:add:"))
async def admin_add(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    role = callback.data.split(":")[3]
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_admin_add", {"role": role})
    await callback.message.edit_text(f"➕ <b>ADD {role.upper()}</b>\n\nSend the user's Telegram ID.")


@router.callback_query(F.data == "admin:admins:list")
async def admin_list(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    db = await get_db()
    admins = await db.admins.find({"status": "active"}).to_list(length=100)
    lines = ["🛡️ <b>ADMINS</b>\n"]
    for a in admins:
        lines.append(f"• {a.get('telegram_id')} — {a.get('role', 'unknown')}")
    if not admins:
        lines.append("No admins configured besides owner.")
    await callback.message.edit_text("\n".join(lines), reply_markup=admins_management_keyboard())


@router.callback_query(F.data.startswith("admin:admins:remove:"))
async def admin_remove(callback: CallbackQuery) -> None:
    if not await _require_admin(callback):
        return
    parts = callback.data.split(":")
    target_id, target_role = int(parts[3]), parts[4]
    db = await get_db()
    me = await get_admin(db, callback.from_user.id)
    if not can_manage(me, target_role):
        await callback.answer("⛔ Cannot manage this role.", show_alert=True)
        return
    await remove_admin(db, target_id)
    await log_audit(db, build_audit_entry("ADMIN_REMOVE", callback.from_user.id, target_user_id=target_id))
    await callback.answer(f"🗑 Admin {target_id} removed.", show_alert=True)
    await admin_list(callback)
