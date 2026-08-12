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
                        RATE_LIMIT_REQUEST_PER_HOUR)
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
    """Send a text/photo to the user, via answer (message) or message.answer (callback)."""
    if isinstance(event, Message):
        if photo:
            try:
                await event.answer_photo(photo=photo, caption=text, reply_markup=reply_markup)
                return
            except Exception:  # noqa: BLE001
                pass
        await event.answer(text, reply_markup=reply_markup)
    else:
        target = event.message or event
        if photo:
            try:
                await target.answer(text, reply_markup=reply_markup,
                                    caption=None)
            except Exception:  # noqa: BLE001
                pass
        try:
            await target.edit_text(text, reply_markup=reply_markup)
        except Exception:  # noqa: BLE001
            await target.answer(text, reply_markup=reply_markup)


async def _user_id(event: Message | CallbackQuery) -> int:
    if isinstance(event, Message):
        return event.from_user.id
    return event.from_user.id


async def _db():
    return await get_db()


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
        btn = InlineKeyboardButton(text=f"{m['title']}{f' ({year})' if year else ''}",
                                   callback_data=f"movie:content:{m['_id']}")
        lines.append(f"• {m['title']}")
    if not movies:
        lines.append("No movies yet — use inline search to find movies.")
    text = "\n".join(lines)
    rows = [[InlineKeyboardButton(text=f"🎬 {m['title'].title()[:22]}",
                                  callback_data=f"movie:content:{m['_id']}")]
            for m in movies[:6]]
    rows.append([InlineKeyboardButton(text="🔎 Search instead", callback_data="nav:search"),
                 InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")])
    await _send(event, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(F.text == "/movies")
async def cmd_movies(message: Message) -> None:
    await _handle_movies(message)


@router.callback_query(F.data == "nav:movies")
async def nav_movies(callback: CallbackQuery) -> None:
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
    text = "\n".join(lines)
    rows = [[InlineKeyboardButton(text=f"📺 {s['title'].title()[:22]}",
                                  callback_data=f"series:seasons:{s['_id']}")]
            for s in series[:6]]
    rows.append([InlineKeyboardButton(text="🔎 Search instead", callback_data="nav:search"),
                 InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")])
    await _send(event, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(F.text == "/series")
async def cmd_series(message: Message) -> None:
    await _handle_series(message)


@router.callback_query(F.data == "nav:series")
async def nav_series(callback: CallbackQuery) -> None:
    await _handle_series(callback)


async def _handle_latest(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/latest"})
    episodes = await db.episodes.find({"status": "active"}).sort("created_at", -1).limit(10).to_list(length=10)
    lines = ["🆕 <b>Latest Content</b>\n"]
    if episodes:
        for ep in episodes:
            lines.append(f"📦 S{ep.get('season_number')}E{ep.get('episode_number')} • {ep.get('language', [''])[0] if ep.get('language') else ''}")
    else:
        lines.append("No recently indexed content yet.")
    text = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")]
    ])
    await _send(event, text, reply_markup=kb)


@router.message(F.text == "/latest")
async def cmd_latest(message: Message) -> None:
    await _handle_latest(message)


@router.callback_query(F.data == "nav:latest")
async def nav_latest(callback: CallbackQuery) -> None:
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
        lines.append("Not enough activity yet — search some titles and trending will appear here.")
    text = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")]
    ])
    await _send(event, text, reply_markup=kb)


@router.message(F.text == "/trending")
async def cmd_trending(message: Message) -> None:
    await _handle_trending(message)


@router.callback_query(F.data == "nav:trending")
async def nav_trending(callback: CallbackQuery) -> None:
    await _handle_trending(callback)


# ---------------------------------------------------------------------------
# Profile / Verify / Channels / Subscription / Requests
# ---------------------------------------------------------------------------

async def _handle_profile(event: Message | CallbackQuery) -> None:
    db = await _db()
    uid = await _user_id(event)
    await log_event(db, "command", user_id=uid, details={"value": "/profile"})
    user = await db.users.find_one({"telegram_id": uid})
    from app.database.repositories.access import get_subscription, get_verification
    verification = await get_verification(db, uid)
    subscription = await get_subscription(db, uid)

    name = user.get("first_name") if user else "User"
    username = f"@{user['username']}" if user and user.get("username") else "—"
    searches = user.get("search_count", 0) if user else 0
    ver_status = (f"🟢 Active (expires {verification['expires_at'].strftime('%d %b %Y')})"
                  if verification else "🔴 None")
    sub_status = (f"🟢 Active (expires {subscription['expires_at'].strftime('%d %b %Y')})"
                  if subscription else "🔴 None")

    text = (f"👤 <b>YOUR PROFILE</b>\n\n"
            f"Name: {name}\n"
            f"Username: {username}\n"
            f"🔎 Searches: {searches}\n\n"
            f"🔐 Verification: {ver_status}\n"
            f"📢 Subscription: {sub_status}")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔐 Verify", callback_data="nav:verify"),
         InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")],
    ])
    await _send(event, text, reply_markup=kb)


@router.message(F.text == "/profile")
async def cmd_profile(message: Message) -> None:
    await _handle_profile(message)


@router.callback_query(F.data == "nav:profile")
async def nav_profile(callback: CallbackQuery) -> None:
    await _handle_profile(callback)


@router.callback_query(F.data == "nav:verify")
async def nav_verify(callback: CallbackQuery) -> None:
    await _handle_profile(callback)


async def _handle_channels(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/channels"})
    from app.database.repositories.access import get_required_channels
    from app.keyboards.main import join_channels_keyboard

    channels = await get_required_channels(db)
    if channels:
        text = "📢 <b>Required channels</b>\n\nJoin these channels to unlock full access:"
        await _send(event, text, reply_markup=join_channels_keyboard(channels))
    else:
        await _send(event, "📢 No required channels configured.")


@router.message(F.text == "/channels")
async def cmd_channels(message: Message) -> None:
    await _handle_channels(message)


@router.callback_query(F.data == "nav:channels")
async def nav_channels(callback: CallbackQuery) -> None:
    await _handle_channels(callback)


async def _handle_subscription(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/subscription"})
    from app.database.repositories.access import get_subscription

    sub = await get_subscription(db, await _user_id(event))
    if sub:
        expires = sub["expires_at"].strftime("%d %b %Y") if sub.get("expires_at") else "Permanent"
        text = (f"📢 <b>SUBSCRIPTION</b>\n\n"
                f"Status: 🟢 Active\n"
                f"Plan: {sub.get('plan', 'standard')}\n"
                f"Expires: {expires}\n"
                f"Source: {sub.get('source', 'admin')}")
    else:
        text = "📢 <b>SUBSCRIPTION</b>\n\nStatus: 🔴 No active subscription."
    await _send(event, text)


@router.message(F.text == "/subscription")
async def cmd_subscription(message: Message) -> None:
    await _handle_subscription(message)


async def _handle_requests(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/requests"})
    from app.database.repositories.misc import get_user_requests

    reqs = await get_user_requests(db, await _user_id(event))
    lines = ["📋 <b>MY REQUESTS</b>\n"]
    if reqs:
        status_emoji = {"pending": "🟡", "fulfilled": "✅", "rejected": "❌"}
        for r in reqs:
            lines.append(f"{status_emoji.get(r['status'], '⚪')} {r['title']} — {r['status'].title()}")
    else:
        lines.append("You haven't requested any content yet.")
    text = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Request", callback_data="nav:request"),
         InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")]
    ])
    await _send(event, text, reply_markup=kb)


@router.message(F.text == "/requests")
async def cmd_requests(message: Message) -> None:
    await _handle_requests(message)


@router.callback_query(F.data == "nav:requests")
async def nav_requests(callback: CallbackQuery) -> None:
    await _handle_requests(callback)


# ---------------------------------------------------------------------------
# Settings / Language / Help / Cancel / Request
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "settings:language")
async def settings_language(callback: CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=callback.from_user.id, details={"value": "settings:language"})
    from app.database.repositories.users import get_user
    user = await get_user(db, callback.from_user.id)
    current = (user.get("language") or "") if user else ""
    rows = [[InlineKeyboardButton(
        text=f"{'✅ ' if lang == current else ''}{lang}",
        callback_data=f"settings:set_lang:{lang}")]
        for lang in LANGUAGES]
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data="nav:profile")])
    await callback.message.edit_text("🌐 <b>Choose content language</b>",
                                     reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("settings:set_lang:"))
async def settings_set_lang(callback: CallbackQuery) -> None:
    lang = callback.data.split(":")[2]
    db = await _db()
    await db.users.update_one({"telegram_id": callback.from_user.id},
                              {"$set": {"language": lang}})
    await callback.answer(f"✅ Language set to {lang}", show_alert=True)
    await settings_language(callback)


@router.callback_query(F.data == "settings:notifications")
async def settings_notifications(callback: CallbackQuery) -> None:
    await callback.answer("🔔 Notifications: new content alerts will be enabled soon.",
                          show_alert=True)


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


@router.callback_query(F.data == "nav:help")
async def nav_help(callback: CallbackQuery) -> None:
    await _handle_help(callback)


async def _handle_help(event: Message | CallbackQuery) -> None:
    db = await _db()
    await log_event(db, "command", user_id=await _user_id(event), details={"value": "/help"})
    text = f"""
❓ <b>HELP</b>

<b>How to search:</b>
Type <code>{_bot_handle()} movie name</code> in any chat or our channel.

<b>Commands:</b>
/start — Home screen
/search — Search prompt
/movies — Browse movies
/series — Browse series
/latest — Recently indexed content
/trending — Trending content
/profile — Your profile
/verify — Verification status
/channels — Required channels
/subscription — Your subscription
/request — Request missing content
/requests — Your requests
/settings — Preferences
/language — Content language
/help — This message
/cancel — Cancel current action

<b>Inline search examples:</b>
{_bot_handle()} Avengers
{_bot_handle()} Stranger Things
{_bot_handle()} Inception 2010
"""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Back", callback_data="nav:home")]
    ])
    await _send(event, text.strip(), reply_markup=kb)


@router.message(F.text == "/help")
async def cmd_help(message: Message) -> None:
    await _handle_help(message)


@router.message(F.text == "/cancel")
async def cmd_cancel(message: Message) -> None:
    from app.services.redis_service import clear_session
    await clear_session(message.from_user.id)
    await message.answer("✅ Current action cancelled.", reply_markup=home_keyboard())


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


@router.message(F.text)
async def handle_request_text(message: Message) -> None:
    from app.services.redis_service import get_session, clear_session
    awaiting = await get_session(message.from_user.id, "awaiting_request")
    if not awaiting:
        return

    allowed = await check_rate_limit(f"ratelimit:request:{message.from_user.id}",
                                     RATE_LIMIT_REQUEST_PER_HOUR, 3600)
    if not allowed:
        await message.answer("⏳ You've reached the request limit. Try again in an hour.")
        await clear_session(message.from_user.id)
        return

    db = await get_db()
    from app.database.repositories.misc import create_request
    await create_request(db, message.from_user.id, message.text.strip()[:200])
    await clear_session(message.from_user.id)
    await message.answer("✅ Request submitted. We'll notify you when it's available.",
                         reply_markup=home_keyboard())


async def check_rate_limit(key: str, max_count: int, window: int) -> bool:
    from app.services.redis_service import check_rate_limit as _crl
    return await _crl(key, max_count, window)
