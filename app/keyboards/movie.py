"""Movie-related keyboard builders."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def movie_details_keyboard(content_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎬 Watch / Get Content", callback_data=f"movie:content:{content_id}")],
        [InlineKeyboardButton(text="🎞️ Quality", callback_data=f"movie:quality:{content_id}")],
        [
            InlineKeyboardButton(text="🔙 Back", callback_data="nav:movies"),
            InlineKeyboardButton(text="🏠 Home", callback_data="nav:home"),
        ],
    ])


def quality_keyboard(content_id: str, qualities: list[str]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=q, callback_data=f"movie:quality:select:{content_id}:{q}")
        for q in qualities
    ]
    rows = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data=f"movie:content:{content_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def language_keyboard(content_id: str, languages: list[str]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=f"🌐 {lang}", callback_data=f"movie:lang:select:{content_id}:{lang}")
        for lang in languages
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data=f"movie:quality:{content_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def browsing_keyboard(content_type: str, page: int, filters: list[str] | None = None) -> InlineKeyboardMarkup:
    keyboard = []
    if filters:
        keyboard.append([
            InlineKeyboardButton(text=f"🔎 {f.title()}", callback_data=f"{content_type}:filter:{f}")
            for f in filters
        ])
    row = []
    if page > 1:
        row.append(InlineKeyboardButton(text="◀️", callback_data=f"{content_type}:browse:{page - 1}"))
    row.append(InlineKeyboardButton(text=f"Page {page}", callback_data="noop"))
    row.append(InlineKeyboardButton(text="▶️", callback_data=f"{content_type}:browse:{page + 1}"))
    keyboard.append(row)
    keyboard.append([InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
