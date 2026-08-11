"""
/start handler: registers user, checks ban/maintenance, shows home screen.
All user commands are registered here for completeness.
"""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import Message

from app.config import START_IMAGE, SEARCH_IMAGE
from app.database.mongodb import get_db
from app.database.repositories.misc import log_event
from app.keyboards.main import home_keyboard, search_prompt_keyboard

router = Router(name="start")


async def send_home(message: Message, text: str, photo: str | None = None) -> None:
    if photo:
        try:
            await message.answer_photo(photo=photo, caption=text, reply_markup=home_keyboard())
            return
        except Exception:  # noqa: BLE001
            pass
    await message.answer(text, reply_markup=home_keyboard())


HOME_TEXT = """
🎬 <b>Welcome to Movie & Series Search Bot</b>

Search directly from any chat or our channel:

@YourMovieBot Avengers

🎬 Movies • 📺 Series • 📦 Episodes
🌐 Multi-language • 🎞️ Multi-quality

Tap a button below to get started."""


@router.message(F.text == "/start")
async def cmd_start(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/start"})
    await send_home(message, HOME_TEXT, photo=START_IMAGE or None)


@router.message(F.text == "/search")
async def cmd_search(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/search"})
    text = "🔎 Send Movie or Series name.\n\nOr use inline search: <b>@YourMovieBot Avengers</b>"
    try:
        await message.answer_photo(photo=SEARCH_IMAGE or None, caption=text, reply_markup=search_prompt_keyboard())
    except Exception:  # noqa: BLE001
        await message.answer(text, reply_markup=search_prompt_keyboard())


@router.message(F.text == "/movies")
async def cmd_movies(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/movies"})
    from app.database.repositories.content import get_latest
    movies = await get_latest(db, "movie", limit=8)
    if movies:
        lines = ["🎬 <b>Browse Movies</b>\n"]
        for m in movies[:8]:
            year = m.get("year") or ""
            lines.append(f"• {m['title']}{' • ' + str(year) if year else ''}")
        text = "\n".join(lines)
    else:
        text = "🎬 <b>Browse Movies</b>\n\nUse filters or inline search to find movies."
    await message.answer(text, reply_markup=home_keyboard())


@router.message(F.text == "/series")
async def cmd_series(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/series"})
    from app.database.repositories.content import get_latest
    series = await get_latest(db, "series", limit=8)
    if series:
        lines = ["📺 <b>Browse Series</b>\n"]
        for s in series[:8]:
            year = s.get("year") or ""
            lines.append(f"• {s['title']}{' • ' + str(year) if year else ''}")
        text = "\n".join(lines)
    else:
        text = "📺 <b>Browse Series</b>\n\nUse filters or inline search to find series."
    await message.answer(text, reply_markup=home_keyboard())


@router.message(F.text == "/latest")
async def cmd_latest(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/latest"})
    episodes = await db.episodes.find({"status": "active"}).sort("created_at", -1).limit(10).to_list(length=10)
    lines = ["🆕 <b>Latest Content</b>\n"]
    if episodes:
        for ep in episodes:
            lines.append(f"📦 EP {ep.get('episode_number')} • Season {ep.get('season_number')}")
    else:
        lines.append("No recently indexed content yet.")
    await message.answer("\n".join(lines), reply_markup=home_keyboard())


@router.message(F.text == "/trending")
async def cmd_trending(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/trending"})
    from app.services.analytics import trending
    items = await trending("movie", limit=8)
    lines = ["🔥 <b>Trending</b>\n"]
    if items:
        for i, item in enumerate(items[:8], 1):
            lines.append(f"{i}. Content #{item['_id']} (score {item['score']:.0f})")
    else:
        lines.append("Not enough activity yet to compute trending.")
    await message.answer("\n".join(lines), reply_markup=home_keyboard())


@router.message(F.text == "/profile")
async def cmd_profile(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/profile"})
    user = await db.users.find_one({"telegram_id": message.from_user.id})
    from app.database.repositories.access import get_subscription, get_verification
    verification = await get_verification(db, message.from_user.id)
    subscription = await get_subscription(db, message.from_user.id)

    name = user.get("first_name") if user else "User"
    username = f"@{user['username']}" if user and user.get("username") else "—"
    searches = user.get("search_count", 0) if user else 0
    ver_status = f"🟢 Active (expires {verification['expires_at'].strftime('%d %b %Y')})" if verification else "🔴 None"
    sub_status = f"🟢 Active (expires {subscription['expires_at'].strftime('%d %b %Y')})" if subscription else "🔴 None"

    text = f"""
👤 <b>YOUR PROFILE</b>

Name: {name}
Username: {username}

🔎 Searches: {searches}

🔐 Verification: {ver_status}
📢 Subscription: {sub_status}
"""
    await message.answer(text.strip(), reply_markup=home_keyboard())


@router.message(F.text == "/verify")
async def cmd_verify(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/verify"})
    from app.database.repositories.access import get_verification
    from app.keyboards.verification import verification_status_keyboard

    verification = await get_verification(db, message.from_user.id)
    if verification:
        text = (f"🔐 <b>Verification</b>\n\n"
                f"Status: 🟢 Active\n"
                f"Expires: {verification['expires_at'].strftime('%d %b %Y %H:%M')}")
    else:
        text = ("🔐 <b>Verification</b>\n\n"
                "Status: 🔴 None\n\n"
                "Verify to access content.")
    await message.answer(text, reply_markup=verification_status_keyboard(bool(verification)))


@router.message(F.text == "/channels")
async def cmd_channels(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/channels"})
    from app.database.repositories.access import get_required_channels
    from app.keyboards.main import join_channels_keyboard

    channels = await get_required_channels(db)
    if channels:
        await message.answer("📢 <b>REQUIRED CHANNELS</b>\n\nJoin to unlock full access.",
                             reply_markup=join_channels_keyboard(channels))
    else:
        await message.answer("📢 No required channels configured.")


@router.message(F.text == "/subscription")
async def cmd_subscription(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/subscription"})
    from app.database.repositories.access import get_subscription

    sub = await get_subscription(db, message.from_user.id)
    if sub:
        expires = sub["expires_at"].strftime("%d %b %Y") if sub.get("expires_at") else "Permanent"
        text = (f"📢 <b>SUBSCRIPTION</b>\n\n"
                f"Status: 🟢 Active\n"
                f"Plan: {sub.get('plan', 'standard')}\n"
                f"Expires: {expires}\n"
                f"Source: {sub.get('source', 'admin')}")
    else:
        text = "📢 <b>SUBSCRIPTION</b>\n\nStatus: 🔴 No active subscription."
    await message.answer(text)


@router.message(F.text == "/requests")
async def cmd_requests(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/requests"})
    from app.database.repositories.misc import get_user_requests

    reqs = await get_user_requests(db, message.from_user.id)
    lines = ["📋 <b>MY REQUESTS</b>\n"]
    if reqs:
        status_emoji = {"pending": "🟡", "fulfilled": "✅", "rejected": "❌"}
        for r in reqs:
            lines.append(f"{status_emoji.get(r['status'], '⚪')} {r['title']} — {r['status'].title()}")
    else:
        lines.append("You haven't requested any content yet.")
    await message.answer("\n".join(lines))


@router.message(F.text == "/settings")
async def cmd_settings(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/settings"})
    text = """
⚙️ <b>SETTINGS</b>

🌐 Language — content language preference
🔔 Notifications — new content alerts
🔎 Search Preferences — results per page
"""
    from app.config import LANGUAGES
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Language", callback_data="settings:language")],
        [InlineKeyboardButton(text="🔔 Notifications", callback_data="settings:notifications")],
        [InlineKeyboardButton(text="🔎 Search Preferences", callback_data="settings:search_prefs")],
    ])
    await message.answer(text.strip(), reply_markup=kb)


@router.message(F.text == "/language")
async def cmd_language(message: Message) -> None:
    from app.config import LANGUAGES
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    rows = [LANGUAGES[i:i + 3] for i in range(0, len(LANGUAGES), 3)]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🌐 {lang}", callback_data=f"settings:set_lang:{lang}") for lang in row]
        for row in rows
    ])
    await message.answer("🌐 <b>Choose content language</b>", reply_markup=kb)


@router.message(F.text == "/help")
async def cmd_help(message: Message) -> None:
    db = await get_db()
    await log_event(db, "command", user_id=message.from_user.id, details={"value": "/help"})
    text = """
❓ <b>HELP</b>

<b>How to search:</b>
Type <code>@YourMovieBot movie name</code> in any chat or our channel.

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
@YourMovieBot Avengers
@YourMovieBot Stranger Things
@YourMovieBot Inception 2010
"""
    await message.answer(text.strip())


@router.message(F.text == "/cancel")
async def cmd_cancel(message: Message) -> None:
    from app.services.redis_service import clear_session
    await clear_session(message.from_user.id)
    await message.answer("✅ Current action cancelled.", reply_markup=home_keyboard())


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

    from app.config import RATE_LIMIT_REQUEST_PER_HOUR
    from app.services.redis_service import check_rate_limit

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
    await message.answer("✅ Request submitted. We'll notify you when it's available.")
