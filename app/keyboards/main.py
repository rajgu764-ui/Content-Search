"""Main keyboard builders: home, search prompts, navigation."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo


def home_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎬 Movies", callback_data="nav:movies"),
            InlineKeyboardButton(text="📺 Series", callback_data="nav:series"),
        ],
        [
            InlineKeyboardButton(text="🆕 Latest", callback_data="nav:latest"),
            InlineKeyboardButton(text="🔥 Trending", callback_data="nav:trending"),
        ],
        [
            InlineKeyboardButton(text="🔎 Search", switch_inline_query_current_chat=""),
        ],
        [
            InlineKeyboardButton(text="👤 Profile", callback_data="nav:profile"),
            InlineKeyboardButton(text="🔐 Verify", callback_data="nav:verify"),
        ],
        [
            InlineKeyboardButton(text="📢 Channels", callback_data="nav:channels"),
            InlineKeyboardButton(text="❓ Help", callback_data="nav:help"),
        ],
    ])


def search_prompt_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔎 Inline Search", switch_inline_query_current_chat="")],
        [InlineKeyboardButton(text="🔙 Back", callback_data="nav:home")],
    ])


def back_keyboard(callback: str = "nav:home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Back", callback_data=callback)],
    ])


def pagination_keyboard(prefix: str, page: int, has_next: bool) -> InlineKeyboardMarkup:
    row = []
    if page > 1:
        row.append(InlineKeyboardButton(text="◀️ Prev", callback_data=f"{prefix}:page:{page - 1}"))
    row.append(InlineKeyboardButton(text=f"{page}", callback_data="noop"))
    if has_next:
        row.append(InlineKeyboardButton(text="Next ▶️", callback_data=f"{prefix}:page:{page + 1}"))
    return InlineKeyboardMarkup(inline_keyboard=[row])


def join_channels_keyboard(channels: list[dict]) -> InlineKeyboardMarkup:
    keyboard = []
    for channel in channels:
        title = channel.get("title") or str(channel["channel_id"])
        link = channel.get("invite_link") or f"https://t.me/{abs(channel['channel_id'])}"
        keyboard.append([InlineKeyboardButton(text=f"📢 Join {title}", url=link)])
    keyboard.append([InlineKeyboardButton(text="✅ I've Joined", callback_data="access:check_channels")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
