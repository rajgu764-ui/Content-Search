"""Admin panel keyboard builders."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from app.database.repositories.users import ROLE_HIERARCHY


def admin_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👥 Users", callback_data="admin:users"),
            InlineKeyboardButton(text="🛡️ Admins", callback_data="admin:admins"),
        ],
        [
            InlineKeyboardButton(text="📢 Channel Search", callback_data="admin:channels"),
            InlineKeyboardButton(text="🎬 Content", callback_data="admin:content"),
        ],
        [
            InlineKeyboardButton(text="🔄 Indexer", callback_data="admin:indexer"),
            InlineKeyboardButton(text="📢 Subscription", callback_data="admin:subscription"),
        ],
        [
            InlineKeyboardButton(text="🔐 Verification", callback_data="admin:verification"),
            InlineKeyboardButton(text="🔗 Shortener", callback_data="admin:shortener"),
        ],
        [
            InlineKeyboardButton(text="📢 Broadcast", callback_data="admin:broadcast"),
            InlineKeyboardButton(text="📌 Pin Manager", callback_data="admin:pin"),
        ],
        [
            InlineKeyboardButton(text="📊 Analytics", callback_data="admin:analytics"),
            InlineKeyboardButton(text="📜 Logs", callback_data="admin:logs"),
        ],
        [
            InlineKeyboardButton(text="⚙️ Settings", callback_data="admin:settings"),
            InlineKeyboardButton(text="🛠️ System", callback_data="admin:system"),
        ],
    ])


def users_management_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔎 Search User (by ID)", callback_data="admin:users:search")],
        [InlineKeyboardButton(text="🚫 Ban", callback_data="admin:users:ban")],
        [InlineKeyboardButton(text="✅ Unban", callback_data="admin:users:unban")],
        [InlineKeyboardButton(text="📢 Give Subscription", callback_data="admin:users:sub_give")],
        [InlineKeyboardButton(text="❌ Remove Subscription", callback_data="admin:users:sub_remove")],
        [InlineKeyboardButton(text="🔐 Give Verification", callback_data="admin:users:verify_give")],
        [InlineKeyboardButton(text="🔄 Reset Verification", callback_data="admin:users:verify_reset")],
        [InlineKeyboardButton(text="🔙 Back", callback_data="admin:main")],
    ])


def ban_duration_keyboard(user_id: int) -> InlineKeyboardMarkup:
    durations = [("1 Hour", 3600), ("6 Hours", 21600), ("12 Hours", 43200), ("1 Day", 86400),
                 ("3 Days", 259200), ("7 Days", 604800), ("30 Days", 2592000), ("Permanent", 0)]
    rows = []
    row = []
    for label, seconds in durations:
        row.append(InlineKeyboardButton(text=label, callback_data=f"admin:users:ban:do:{user_id}:{seconds}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data="admin:users")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def subscription_duration_keyboard(user_id: int) -> InlineKeyboardMarkup:
    durations = [("1 Day", 86400), ("3 Days", 259200), ("7 Days", 604800), ("30 Days", 2592000),
                 ("90 Days", 7776000), ("1 Year", 31536000), ("Permanent", 0)]
    rows = []
    row = []
    for label, seconds in durations:
        row.append(InlineKeyboardButton(text=label, callback_data=f"admin:users:sub:do:{user_id}:{seconds}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data="admin:users")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def verification_duration_keyboard(user_id: int) -> InlineKeyboardMarkup:
    durations = [("1 Hour", 3600), ("6 Hours", 21600), ("12 Hours", 43200), ("24 Hours", 86400),
                 ("3 Days", 259200), ("7 Days", 604800), ("30 Days", 2592000), ("Permanent", 0)]
    rows = []
    row = []
    for label, seconds in durations:
        row.append(InlineKeyboardButton(text=label, callback_data=f"admin:users:verify:do:{user_id}:{seconds}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data="admin:users")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def broadcast_audience_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="All Users", callback_data="admin:broadcast:aud:all"),
            InlineKeyboardButton(text="Active", callback_data="admin:broadcast:aud:active"),
        ],
        [
            InlineKeyboardButton(text="Verified", callback_data="admin:broadcast:aud:verified"),
            InlineKeyboardButton(text="Subscribed", callback_data="admin:broadcast:aud:subscribed"),
        ],
        [InlineKeyboardButton(text="🔙 Back", callback_data="admin:broadcast")],
    ])


def broadcast_type_keyboard(audience: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📝 Text", callback_data=f"admin:broadcast:type:{audience}:text"),
            InlineKeyboardButton(text="🖼 Photo", callback_data=f"admin:broadcast:type:{audience}:photo"),
        ],
        [
            InlineKeyboardButton(text="🎬 Video", callback_data=f"admin:broadcast:type:{audience}:video"),
            InlineKeyboardButton(text="📄 Document", callback_data=f"admin:broadcast:type:{audience}:document"),
        ],
        [InlineKeyboardButton(text="🔙 Back", callback_data="admin:broadcast")],
    ])


def broadcast_confirm_keyboard(audience: str, message_type: str, count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🚀 Send to {count:,}", callback_data=f"admin:broadcast:send:{audience}:{message_type}")],
        [InlineKeyboardButton(text="❌ Cancel", callback_data="admin:broadcast")],
    ])


def admins_management_keyboard() -> InlineKeyboardMarkup:
    roles = ["owner", "super_admin", "moderator", "broadcaster", "support"]
    rows = []
    row = []
    for role in roles:
        row.append(InlineKeyboardButton(text=f"➕ {role.title()}", callback_data=f"admin:admins:add:{role}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([
        InlineKeyboardButton(text="📋 List Admins", callback_data="admin:admins:list"),
        InlineKeyboardButton(text="🔙 Back", callback_data="admin:main"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def remove_admin_keyboard(admin_id: int, target_role: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Remove Admin", callback_data=f"admin:admins:remove:{admin_id}:{target_role}")],
        [InlineKeyboardButton(text="🔙 Back", callback_data="admin:admins")],
    ])


def settings_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🛠️ Maintenance OFF", callback_data="admin:settings:maintenance"),
        ],
        [
            InlineKeyboardButton(text="📢 Required Channels", callback_data="admin:settings:req_channels"),
        ],
        [
            InlineKeyboardButton(text="🌐 Languages", callback_data="admin:settings:languages"),
            InlineKeyboardButton(text="⏱ Rate Limits", callback_data="admin:settings:ratelimits"),
        ],
        [InlineKeyboardButton(text="🔙 Back", callback_data="admin:main")],
    ])


def pin_manager_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📌 Pin in Chat", callback_data="admin:pin:pin")],
        [InlineKeyboardButton(text="📍 Unpin in Chat", callback_data="admin:pin:unpin")],
        [InlineKeyboardButton(text="🔙 Back", callback_data="admin:main")],
    ])


def indexer_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔄 Full Re-index", callback_data="admin:indexer:full"),
            InlineKeyboardButton(text="⏹ Stop Indexer", callback_data="admin:indexer:stop"),
        ],
        [
            InlineKeyboardButton(text="📥 Index Range", callback_data="admin:indexer:range"),
            InlineKeyboardButton(text="🔄 Status", callback_data="admin:indexer"),
        ],
        [InlineKeyboardButton(text="🔙 Back", callback_data="admin:main")],
    ])
