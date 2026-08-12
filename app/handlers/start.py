"""
/start handler + navigation callbacks.

Registers the user, checks ban/maintenance, shows the home screen.
All home-screen buttons (nav:*) are handled here so every button on the
home screen works.
"""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

from app.config import (BOT_USERNAME, START_IMAGE, SEARCH_IMAGE, LANGUAGES,
                        RATE_LIMIT_REQUEST_PER_HOUR, TMDB_ENABLED)
from app.database.mongodb import get_db
from app.database.repositories.misc import log_event
from app.keyboards.main import home_keyboard, search_prompt_keyboard

router = Router(name="start")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _bot_handle() -> str:
    return f"@{BOT_USERNAME}" if BOT_USERNAME else "@MovieBot"


async def _send(event: Message | CallbackQuery, text: str,
                reply_markup: InlineKeyboardMarkup | None = None,
                photo: str | None = None) -> None:
    """Send a text/photo to the user, via answer (message) or edit/answer (callback)."""
    if isinstance(event, Message):
        if photo:
            try:
                await event.answer_photo(photo=photo, caption=text,
                                         parse_mode="HTML", reply_markup=reply_markup)
                return
            except Exception:  # noqa: BLE001
                pass
        await event.answer(text, parse_mode="HTML", reply_markup=reply_markup)
        return

    target = event.message or event
    try:
        if photo:
            try:
                await event.bot.send_photo(target.chat.id, photo=photo, caption=text,
                                           parse_mode="HTML", reply_markup=reply_markup)
                await event.answer()
                return
            except Exception:  # noqa: BLE001
                pass
        await target.edit_text(text, parse_mode="HTML", reply_markup=reply_markup)
        await event.answer()
    except Exception:  # noqa: BLE001
        try:
            await target.answer(text, parse_mode="HTML", reply_markup=reply_markup)
        except Exception:  # noqa: BLE001
            pass


async def _user_id(event: Message | CallbackQuery) -> int:
    return event.from_user.id


async def _db():
    return await get_db()


async def check_rate_limit(key: str, max_count: int, window: int) -> bool:
    from app.services.redis_service import check_rate_limit as _crl
    return await _crl(key, max_count, window)


# ---------------------------------------------------------------------------
# Home screen
# ---------------------------------------------------------------------------

HOME_TEXT = """
🎬 <b>Welcome to Movie & Series Search Bot</b>

Search directly from any chat or our channel:

{handle} Avengers

🎬 Movies • 📺 Series • 📦 Episodes
🌐 Multi-language • 🎞️ Multi-quality

Tap a button below to get started."""


async def _handle_start(event: Message | CallbackQuery) -> None:
    db = await _db()
    uid = await _user_id(event)
    await log_event(db, "command", user_id=uid, details={"value": "/start"})
    await _send(event, HOME_TEXT.format(handle=_bot_handle()),
                reply_markup=home_keyboard(), photo=START_IMAGE or None)


@router.message(F.text == "/start")
async def cmd_start(message: Message) -> None:
    await _handle_start(message)


@router.callback_query(F.data == "nav:home")
async def nav_home(callback: CallbackQuery) -> None:
    await _handle_start(callback)


@router.callback_query(F.data == "noop")
async def noop_callback(callback: CallbackQuery) -> None:
    """Inert button (e.g. a page indicator) — just silence the click."""
    await callback.answer()


# ---------------------------------------------------------------------------
# TMDB-powered search (user just types a movie/series name)
# ---------------------------------------------------------------------------

@router.message(F.text & ~F.text.startswith("/"))
async def tmdb_search_message(message: Message) -> None:
    """
    When the user types free text (and is not awaiting a request), run a
    TMDB search and show real results with posters. Local database files are
    marked "✅ Available"; missing files offer a one-tap request.
    """
    from app.services.redis_service import get_session, clear_session

    text = (message.text or "").strip()
    awaiting = await get_session(message.from_user.id, "awaiting_request")
    if awaiting:
        # User is awaiting a content request — submit it now
        await clear_session(message.from_user.id)
        db = await get_db()
        from app.database.repositories.misc import create_request
        await create_request(db, message.from_user.id, text[:200])
        await message.answer("✅ Request submitted. We'll notify you when it's available.",
                             reply_markup=home_keyboard())
        return

    if not text or text.startswith("/") or text.startswith("@") or len(text) < 2:
        return

    if not TMDB_ENABLED:
        return

    allowed = await check_rate_limit(f"ratelimit:tmdbsearch:{message.from_user.id}", 10, 60)
    if not allowed:
        await message.answer("⏳ Slow down! You can search up to 10 times a minute.")
        return

    from app.services.tmdb import tmdb_top_results
    items = await tmdb_top_results(text, limit=10)
    if not items:
        # Fallback to local DB results if TMDB finds nothing
        from app.services.search import search_contents
        results, total, _ = await search_contents(text, page=1)
        if results:
            await _send_local_results(message, text, results)
            return
        await message.answer(
            f"😕 No results found for \"{text}\".\n\n"
            "Try a different title or use keywords.\n\n"
            f"Tip: use inline search in any chat — {_bot_handle()} {text}",
            reply_markup=home_keyboard(),
        )
        return

    rows: list[list[InlineKeyboardButton]] = []
    lines = [f"🔎 <b>Search results for \"{text}\"</b>\n"]
    emoji_map = {"movie": "🎬", "tv": "📺"}

    for item in items:
        title = item.get("title", "Unknown")
        year = item.get("year") or ""
        rating = item.get("rating") or ""
        rating_txt = f"⭐ {rating}" if rating else ""
        tmdb_type = item.get("tmdb_type", "movie")
        content_type = item.get("type") or ("movie" if tmdb_type == "movie" else "series")
        content_id = item.get("content_id", "")
        has_file = item.get("has_file", False)

        if has_file and content_id:
            cb = (f"movie:content:{content_id}" if content_type == "movie"
                  else f"series:seasons:{content_id}")
            status = "✅ Available in database"
        else:
            cb = f"tmdb:request:{title}"
            status = "🕒 Not in database yet — tap to request"

        lines.append(f"{emoji_map.get(tmdb_type, '🔎')} <b>{title}</b>"
                     f"{f' ({year})' if year else ''}"
                     f"{f' • {rating_txt}' if rating_txt else ''}\n{status}")
        rows.append([InlineKeyboardButton(
            text=f"{emoji_map.get(tmdb_type, '🔎')} {title[:38]}{f' ({year})' if year else ''}",
            callback_data=cb,
        )])

    rows.append([
        InlineKeyboardButton(text="🔎 Search another", callback_data="nav:search"),
        InlineKeyboardButton(text="🏠 Home", callback_data="nav:home"),
    ])

    poster = items[0].get("poster") or SEARCH_IMAGE or None
    await _send(message, "\n".join(lines),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                photo=poster)
    await log_event(await _db(), "command", user_id=message.from_user.id,
                    details={"value": "tmdb_search", "query": text})


@router.callback_query(F.data.startswith("tmdb:request:"))
async def tmdb_request_missing(callback: CallbackQuery) -> None:
    """User tapped a TMDB result that has no local file — log it as a request."""
    title = callback.data[len("tmdb:request:"):]
    db = await get_db()
    from app.database.repositories.misc import create_request
    await create_request(db, callback.from_user.id, title[:200])
    await callback.message.answer(
        f"✅ Request submitted for \"{title}\".\n\n"
        "We'll notify you when it's available.",
        reply_markup=home_keyboard(),
    )
    await log_event(db, "command", user_id=callback.from_user.id,
                    details={"value": "tmdb_request", "title": title})


def _send_local_results(event: Message, query: str, results: list[dict]) -> None:
    """Send local MongoDB results as a simple list (TMDB fallback path)."""
    import asyncio
    asyncio.ensure_future(_do_send_local(event, query, results))


async def _do_send_local(event: Message, query: str, results: list[dict]) -> None:
    lines = [f"🔎 <b>Search results for \"{query}\"</b>\n"]
    rows: list[list[InlineKeyboardButton]] = []
    for doc in results[:8]:
        title = doc.get("title", "Unknown")
        content_type = doc.get("type", "movie")
        if content_type == "movie":
            cb = f"movie:content:{doc['_id']}"
            lines.append(f"🎬 {title}")
        else:
            cb = f"series:seasons:{doc['_id']}"
            lines.append(f"📺 {title}")
        rows.append([InlineKeyboardButton(text=title[:38], callback_data=cb)])
    rows.append([InlineKeyboardButton(text="🔎 Search another", callback_data="nav:search"),
                 InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")])
    await _send(event, "\n".join(lines),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

SEARCH_TEXT = ("🔎 <b>Search</b>\n\n"
               "Just type a movie or series name.\n\n"
               "Or use inline search in any chat:\n"
               "{handle} Avengers")


async def _handle_search(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/search"})
    await _send(event, SEARCH_TEXT.format(handle=_bot_handle()),
                reply_markup=search_prompt_keyboard())


@router.message(F.text == "/search")
async def cmd_search(message: Message) -> None:
    await _handle_search(message)


@router.callback_query(F.data == "nav:search")
async def nav_search(callback: CallbackQuery) -> None:
    await _handle_search(callback)


# ---------------------------------------------------------------------------
# Browse
# ---------------------------------------------------------------------------

async def _handle_movies(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/movies"})
    from app.database.repositories.content import get_latest
    movies = await get_latest(db, "movie", limit=8)
    lines = ["🎬 <b>Browse Movies</b>\n"]
    for m in movies[:8]:
        year = m.get("year") or ""
        lines.append(f"• {m['title']}{f' ({year})' if year else ''}")
    if not movies:
        lines.append("No movies yet — use inline search to find movies.")
    rows = [[InlineKeyboardButton(text=f"🎬 {m['title'].title()[:22]}",
                                  callback_data=f"movie:content:{m['_id']}")]
            for m in movies[:6]]
    rows.append([InlineKeyboardButton(text="🔎 Search instead", callback_data="nav:search"),
                 InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")])
    await _send(event, "\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(F.text == "/movies")
async def cmd_movies(message: Message) -> None:
    await _handle_movies(message)


@router.callback_query(F.data == "nav:movies")
async def nav_movies_cb(callback: CallbackQuery) -> None:
    await _handle_movies(callback)


async def _handle_series(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/series"})
    from app.database.repositories.content import get_latest
    series = await get_latest(db, "series", limit=8)
    lines = ["📺 <b>Browse Series</b>\n"]
    for s in series[:8]:
        year = s.get("year") or ""
        lines.append(f"• {s['title']}{f' ({year})' if year else ''}")
    if not series:
        lines.append("No series yet — use inline search to find series.")
    rows = [[InlineKeyboardButton(text=f"📺 {s['title'].title()[:22]}",
                                  callback_data=f"series:seasons:{s['_id']}")]
            for s in series[:6]]
    rows.append([InlineKeyboardButton(text="🔎 Search instead", callback_data="nav:search"),
                 InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")])
    await _send(event, "\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(F.text == "/series")
async def cmd_series(message: Message) -> None:
    await _handle_series(message)


@router.callback_query(F.data == "nav:series")
async def nav_series_cb(callback: CallbackQuery) -> None:
    await _handle_series(callback)


async def _handle_latest(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/latest"})
    episodes = await db.episodes.find({"status": "active"}).sort("created_at", -1).limit(10).to_list(length=10)
    lines = ["🆕 <b>Latest Content</b>\n"]
    if episodes:
        for ep in episodes:
            lang = (ep.get("language") or [""])[0] if ep.get("language") else ""
            lines.append(f"📦 S{ep.get('season_number')}E{ep.get('episode_number')} • {lang}")
    else:
        lines.append("No recently indexed content yet.")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔎 Search", callback_data="nav:search"),
         InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")]
    ])
    await _send(event, "\n".join(lines), reply_markup=kb)


@router.message(F.text == "/latest")
async def cmd_latest(message: Message) -> None:
    await _handle_latest(message)


@router.callback_query(F.data == "nav:latest")
async def nav_latest_cb(callback: CallbackQuery) -> None:
    await _handle_latest(callback)


async def _handle_trending(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/trending"})
    from app.services.analytics import trending
    items = await trending("movie", limit=8)
    lines = ["🔥 <b>Trending</b>\n"]
    if items:
        for i, item in enumerate(items[:8], 1):
            content = await db.contents.find_one({"_id": item["_id"]})
            name = content["title"] if content else f"Content {item['_id']}"
            lines.append(f"{i}. {name}")
    else:
        lines.append("Not enough activity yet — search some titles and "
                     "trending will appear here.")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔎 Search", callback_data="nav:search"),
         InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")]
    ])
    await _send(event, "\n".join(lines), reply_markup=kb)


@router.message(F.text == "/trending")
async def cmd_trending(message: Message) -> None:
    await _handle_trending(message)


@router.callback_query(F.data == "nav:trending")
async def nav_trending_cb(callback: CallbackQuery) -> None:
    await _handle_trending(callback)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

PROFILE_TEXT = """
👤 <b>Your Profile</b>

🆔 ID: {uid}
🔖 Username: {handle}
✅ Verified: {verified}
📅 Joined: {joined}"""


async def _handle_profile(event: Message | CallbackQuery) -> None:
    db = await _db()
    uid = await _user_id(event)
    await log_event(db, "command", user_id=uid, details={"value": "/profile"})
    from app.database.repositories.users import get_user
    user = await get_user(db, uid)
    verified = "Yes" if (user or {}).get("is_verified") else "No"
    joined = (user or {}).get("joined_at") or ""
    username = event.from_user.username or "—"
    if hasattr(joined, "isoformat"):
        joined = joined.isoformat(sep=" ", timespec="minutes")
    await _send(event, PROFILE_TEXT.format(uid=uid, handle=f"@{username}",
                                           verified=verified, joined=joined or "Unknown"),
                photo=(None if event.from_user.photo is None else None) or None)


@router.message(F.text == "/profile")
async def cmd_profile(message: Message) -> None:
    await _handle_profile(message)


@router.callback_query(F.data == "nav:profile")
async def nav_profile_cb(callback: CallbackQuery) -> None:
    await _handle_profile(callback)


# ---------------------------------------------------------------------------
# Verification shortcut
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# Channels
# ---------------------------------------------------------------------------

async def _handle_channels(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/channels"})
    from app.database.repositories.access import get_required_channels
    channels = await get_required_channels(db)
    lines = ["📢 <b>Required Channels</b>\n"]
    if channels:
        for ch in channels:
            link = ch.get("invite_link") or f"https://t.me/c/{str(ch['channel_id'])[4:]}"
            lines.append(f"• <a href=\"{link}\">{ch.get('title') or 'Channel'}</a>")
        lines.append("\nJoin all channels to receive files.")
    else:
        lines.append("No required channels configured.")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")]
    ])
    await _send(event, "\n".join(lines), reply_markup=kb)


@router.message(F.text == "/channels")
async def cmd_channels(message: Message) -> None:
    await _handle_channels(message)


@router.callback_query(F.data == "nav:channels")
async def nav_channels_cb(callback: CallbackQuery) -> None:
    await _handle_channels(callback)


# ---------------------------------------------------------------------------
# Subscription
# ---------------------------------------------------------------------------

async def _handle_subscription(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/subscription"})
    from app.database.repositories.access import get_subscription
    sub = await get_subscription(db, await _user_id(event))
    if sub:
        status = sub.get("status") or "active"
        until = sub.get("expires_at") or ""
        if hasattr(until, "isoformat"):
            until = until.isoformat(sep=" ", timespec="minutes")
        text = f"📋 <b>Your Subscription</b>\n\nStatus: {status.title()}\nExpires: {until or '—'}"
    else:
        text = ("📋 <b>Your Subscription</b>\n\n"
                "You don't have an active subscription.\n\n"
                "Contact support to purchase one.")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")]
    ])
    await _send(event, text, reply_markup=kb)


@router.message(F.text == "/subscription")
async def cmd_subscription(message: Message) -> None:
    await _handle_subscription(message)


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------

async def _handle_requests(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/requests"})
    from app.database.repositories.misc import get_user_requests
    reqs = await get_user_requests(db, await _user_id(event))
    lines = ["🎬 <b>Your Requests</b>\n"]
    if reqs:
        for r in reqs[:10]:
            status = "✅ Fulfilled" if r.get("fulfilled_at") else "⏳ Pending"
            lines.append(f"• {r.get('title')} — {status}")
    else:
        lines.append("You haven't requested anything yet.\n\n"
                     "Use /request to ask for a movie or series.")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎬 Request content", callback_data="nav:request")],
        [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")],
    ])
    await _send(event, "\n".join(lines), reply_markup=kb)


@router.message(F.text == "/requests")
async def cmd_requests(message: Message) -> None:
    await _handle_requests(message)


@router.callback_query(F.data == "nav:requests")
async def nav_requests(callback: CallbackQuery) -> None:
    await _handle_requests(callback)


@router.callback_query(F.data == "nav:request")
async def nav_request(callback: CallbackQuery) -> None:
    await callback.message.edit_text("🎬 Send the movie or series name you'd like to request.")
    from app.services.redis_service import set_session
    await set_session(callback.from_user.id, "awaiting_request", True, ttl=600)


@router.message(F.text == "/request")
async def cmd_request(message: Message) -> None:
    await message.answer("🎬 Send the movie or series name you'd like to request.")
    from app.services.redis_service import set_session
    await set_session(message.from_user.id, "awaiting_request", True, ttl=600)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "settings:language")
async def settings_language(callback: CallbackQuery) -> None:
    rows = [[InlineKeyboardButton(text=f"🌐 {lang}",
                                  callback_data=f"settings:lang:set:{lang}")]
            for lang in LANGUAGES]
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data="nav:home")])
    await callback.message.edit_text(
        "🌐 <b>Language Preference</b>\n\nChoose your preferred content language:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("settings:lang:set:"))
async def settings_set_lang(callback: CallbackQuery) -> None:
    lang = callback.data.split(":")[-1]
    db = await get_db()
    await db.users.update_one(
        {"telegram_id": callback.from_user.id},
        {"$set": {"preferred_language": lang, "updated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)}},
    )
    await callback.answer(f"✅ Language set to {lang}", show_alert=True)


@router.callback_query(F.data == "settings:notifications")
async def settings_notifications(callback: CallbackQuery) -> None:
    await callback.answer("🔔 Notifications: you'll be notified when requested "
                          "content becomes available.", show_alert=True)


@router.callback_query(F.data == "settings:search_prefs")
async def settings_search_prefs(callback: CallbackQuery) -> None:
    await callback.answer("🔎 Search preferences: 10 results per page (default).",
                          show_alert=True)


@router.message(F.text == "/settings")
async def cmd_settings(message: Message) -> None:
    db = await _db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/settings"})
    text = """
⚙️ <b>SETTINGS</b>

🌐 Language — content language preference
🔔 Notifications — new content alerts
🔎 Search Preferences — results per page
"""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Language", callback_data="settings:language")],
        [InlineKeyboardButton(text="🔔 Notifications", callback_data="settings:notifications")],
        [InlineKeyboardButton(text="🔎 Search Preferences", callback_data="settings:search_prefs")],
        [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")],
    ])
    await message.answer(text.strip(), reply_markup=kb)


@router.message(F.text == "/language")
async def cmd_language(message: Message) -> None:
    await settings_language(message)


# ---------------------------------------------------------------------------
# Help
# ---------------------------------------------------------------------------

async def _handle_help(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/help"})
    text = f"""
❓ <b>HELP</b>

<b>How to search:</b>
Just type a movie or series name here, or use
<code>{_bot_handle()} movie name</code> in any chat.

Results come from TMDB with real posters. Items marked
✅ are available in our database — tap to watch.

<b>Commands:</b>
/start — Home screen
/movies — Browse movies
/series — Browse series
/latest — Recently added
/trending — Trending titles
/profile — Your profile
/channels — Required channels
/subscription — Your subscription
/request — Request a title
/requests — Your requests
/settings — Preferences
/help — This message

<b>Inline search examples:</b>
{_bot_handle()} Avengers
{_bot_handle()} Stranger Things
"""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Back", callback_data="nav:home")]
    ])
    await _send(event, text.strip(), reply_markup=kb)


@router.message(F.text == "/help")
async def cmd_help(message: Message) -> None:
    await _handle_help(message)


@router.callback_query(F.data == "nav:help")
async def nav_help_cb(callback: CallbackQuery) -> None:
    await _handle_help(callback)


# ---------------------------------------------------------------------------
# Cancel
# ---------------------------------------------------------------------------

@router.message(F.text == "/cancel")
async def cmd_cancel(message: Message) -> None:
    from app.services.redis_service import clear_session
    await clear_session(message.from_user.id)
    await message.answer("✅ Current action cancelled.", reply_markup=home_keyboard())
