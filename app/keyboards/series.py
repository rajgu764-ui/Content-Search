"""Series-related keyboard builders: seasons, episodes, episode details."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def series_details_keyboard(series_id: str, total_seasons: int) -> InlineKeyboardMarkup:
    rows = []
    for season in range(1, total_seasons + 1):
        rows.append([InlineKeyboardButton(text=f"Season {season}", callback_data=f"series:season:{series_id}:{season}")])
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data="nav:series")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def episodes_keyboard(series_id: str, season: int, episodes: list[dict],
                      page: int = 1, page_size: int = 10) -> InlineKeyboardMarkup:
    start = (page - 1) * page_size
    page_eps = episodes[start:start + page_size]
    total_pages = max(1, -(-len(episodes) // page_size))

    keyboard = []
    row = []
    for ep in page_eps:
        row.append(InlineKeyboardButton(
            text=f"EP {ep['episode_number']:02d}",
            callback_data=f"series:episode:{series_id}:{season}:{ep['episode_number']}",
        ))
        if len(row) == 3:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    if total_pages > 1:
        nav = []
        if page > 1:
            nav.append(InlineKeyboardButton(text="◀️", callback_data=f"series:eps_page:{series_id}:{season}:{page - 1}"))
        nav.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="noop"))
        if page < total_pages:
            nav.append(InlineKeyboardButton(text="▶️", callback_data=f"series:eps_page:{series_id}:{season}:{page + 1}"))
        keyboard.append(nav)

    keyboard.append([InlineKeyboardButton(text="🔙 Seasons", callback_data=f"series:seasons:{series_id}")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def episode_details_keyboard(series_id: str, season: int, episode: int,
                             languages: list[str], qualities: list[str]) -> InlineKeyboardMarkup:
    keyboard = []
    if languages:
        keyboard.append([
            InlineKeyboardButton(text=f"🌐 {lang}", callback_data=f"series:ep_lang:{series_id}:{season}:{episode}:{lang}")
            for lang in languages[:4]
        ])
    if qualities:
        keyboard.append([
            InlineKeyboardButton(text=f"🎞️ {q}", callback_data=f"series:ep_quality:{series_id}:{season}:{episode}:{q}")
            for q in qualities[:4]
        ])
    keyboard.append([InlineKeyboardButton(text="🔙 Episodes", callback_data=f"series:season:{series_id}:{season}")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def episode_quality_keyboard(series_id: str, season: int, episode: int,
                             qualities: list[str], language: str | None = None) -> InlineKeyboardMarkup:
    """Quality selection for an episode (after language chosen)."""
    keyboard = [[
        InlineKeyboardButton(text=f"🎞️ {q}", callback_data=f"series:ep_quality:{series_id}:{season}:{episode}:{q}")
        for q in qualities[:4]
    ]]
    keyboard.append([InlineKeyboardButton(text="🔙 Back", callback_data=f"series:episode:{series_id}:{season}:{episode}")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
