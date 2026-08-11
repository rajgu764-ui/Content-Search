"""
Inline mode handler: the primary channel-search experience.

@YourMovieBot Avengers  ->  inline results from MongoDB
"""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import InlineQuery, InlineQueryResultArticle, InputTextMessageContent

from app.config import SEARCH_RESULTS_PER_PAGE
from app.database.mongodb import get_db
from app.database.repositories.misc import log_event, log_search
from app.services.search import search_contents

router = Router(name="inline")


@router.inline_query()
async def inline_search(query: InlineQuery) -> None:
    text = (query.query or "").strip()

    db = await get_db()
    await log_event(db, "command", user_id=query.from_user.id, details={"value": "inline_search"})

    # Empty query
    if not text:
        await query.answer(
            results=[
                InlineQueryResultArticle(
                    id="empty_hint",
                    title="🔎 Search Movies & Series",
                    description="Type a movie or series name.",
                    input_message_content=InputTextMessageContent(
                        message_text="🔎 <b>Search Movies & Series</b>\n\n"
                                     "Type a movie or series name.\n\n"
                                     "Example: <code>@YourMovieBot Avengers</code>",
                        parse_mode="HTML",
                    ),
                    thumbnail_url=None,
                )
            ],
            cache_time=0,
        )
        return

    page = 1
    offset = (query.offset or "").strip()
    if offset.isdigit():
        page = int(offset)

    # Language/type hints via inline syntax: "avengers lang:english"
    language = None
    search_text = text
    if "lang:" in text:
        parts = text.split("lang:", 1)
        search_text = parts[0].strip()
        language = parts[1].strip().capitalize()

    results, total, _parsed = await search_contents(
        search_text, page=page, language=language,
    )

    await log_search(db, query.from_user.id, search_text, total)

    articles = []
    for doc in results:
        content_type = doc.get("type", "movie")
        year = doc.get("year") or ""
        languages = ", ".join(doc.get("language", [])[:2]) or "—"
        qualities = ", ".join(doc.get("qualities", [])[:3]) or "—".join(["720p", "1080p"])
        rating = doc.get("rating") or 0
        rating_text = f"⭐ {rating}/10" if rating else ""

        if content_type == "movie":
            title = f"🎬 {doc['title']}"
            description = f"{year} • Movie\n{languages}\n{qualities}\n{rating_text}\n\nTap to view details"
            emoji = "🎬"
        elif content_type == "series":
            title = f"📺 {doc['title']}"
            description = f"{year}\n{languages}\nSeasons: {doc.get('total_seasons') or '—'}\n{rating_text}"
            emoji = "📺"
        elif content_type == "episode":
            title = f"📦 {doc['title']} S{doc.get('season_number')}E{doc.get('episode_number')}"
            description = f"{languages}\n{qualities}"
            emoji = "📦"
        else:
            title = f"🔎 {doc['title']}"
            description = f"{year}\n{languages}"
            emoji = "🔎"

        content_id = str(doc["_id"])
        articles.append(
            InlineQueryResultArticle(
                id=f"{emoji}{content_id}",
                title=title,
                description=description,
                input_message_content=InputTextMessageContent(
                    message_text=f"{title}\n\n<b>Selected:</b> {doc['title']}",
                    parse_mode="HTML",
                ),
                # Detailed view is opened via callback in the article message.
                # Telegram inline results don't support inline keyboards directly,
                # so the bot posts the selection and immediately follows up with
                # a details message below.
            )
        )

    next_offset = ""
    if page * SEARCH_RESULTS_PER_PAGE < total:
        next_offset = str(page + 1)

    await query.answer(
        results=articles,
        next_offset=next_offset,
        cache_time=60,
    )

    # Immediately send details for the first selected result
    if articles:
        await _post_details(query, results[0])


async def _post_details(query: InlineQuery, doc: dict) -> None:
    """After user picks an inline result, post full details in the chat."""
    from app.config import MOVIE_IMAGE, SERIES_IMAGE
    from app.database.repositories.content import get_season_episodes
    from app.keyboards.main import back_keyboard
    from app.keyboards.movie import movie_details_keyboard
    from app.keyboards.series import series_details_keyboard

    content_type = doc.get("type", "movie")
    year = doc.get("year") or ""
    languages = ", ".join(doc.get("language", [])) or "—"
    genres = ", ".join(doc.get("genres", [])) or "—"
    rating = doc.get("rating") or ""
    rating_text = f"⭐ Rating: {rating}/10" if rating else ""
    content_id = str(doc["_id"])

    if content_type == "movie":
        photo = MOVIE_IMAGE or None
        text = (f"🎬 <b>{doc['title'].upper()}</b>\n\n"
                f"📅 Year: {year}\n"
                f"{rating_text}\n"
                f"🌐 Language: {languages}\n"
                f"🎭 Genre: {genres}\n\n"
                f"📝 <b>Description:</b>\n{doc.get('description') or '—'}")
        keyboard = movie_details_keyboard(content_id)
    elif content_type == "series":
        photo = SERIES_IMAGE or None
        total_seasons = doc.get("total_seasons") or 0
        text = (f"📺 <b>{doc['title'].upper()}</b>\n\n"
                f"📅 Year: {year}\n"
                f"{rating_text}\n"
                f"🌐 Language: {languages}\n\n"
                f"Seasons: {total_seasons}")
        keyboard = series_details_keyboard(content_id, total_seasons)
    else:
        photo = None
        text = f"📦 <b>{doc['title']}</b>"
        keyboard = back_keyboard("noop")

    try:
        if photo:
            await query.bot.send_photo(
                chat_id=query.from_user.id,
                photo=photo,
                caption=text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        else:
            await query.bot.send_message(
                chat_id=query.from_user.id,
                text=text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
    except Exception:  # noqa: BLE001
        # User may have blocked the bot; ignore.
        pass
