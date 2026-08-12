"""Series handler: series details, season selection, episode selection."""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery

from app.config import SERIES_IMAGE
from app.database.mongodb import get_db
from app.database.repositories.content import get_episode, get_season_episodes, get_series
from app.database.repositories.misc import log_event
from app.keyboards.series import episode_details_keyboard, episodes_keyboard, series_details_keyboard

router = Router(name="series")


@router.callback_query(F.data.startswith("series:seasons:"))
async def series_seasons(callback: CallbackQuery) -> None:
    series_id = callback.data.split(":")[2]
    db = await get_db()
    series = await get_series(db, series_id)
    if series is None:
        await callback.answer("Series not found.", show_alert=True)
        return

    total_seasons = series.get("total_seasons") or 0
    year = series.get("year") or ""
    text = (f"📺 <b>{series['title'].upper()}</b>\n\n"
            f"📅 Year: {year}\n"
            f"Seasons: {total_seasons}")
    await callback.message.edit_text(text, reply_markup=series_details_keyboard(series_id, total_seasons))


@router.callback_query(F.data.startswith("series:season:"))
async def series_season(callback: CallbackQuery) -> None:
    # series:season:{series_id}:{season}
    parts = callback.data.split(":")
    series_id, season = parts[2], int(parts[3])
    db = await get_db()
    series = await get_series(db, series_id)
    if series is None:
        await callback.answer("Series not found.", show_alert=True)
        return

    episodes = await get_season_episodes(db, series_id, season)
    text = f"📺 <b>{series['title'].upper()}</b>\nSeason {season}\n\nSelect Episode:"
    await callback.message.edit_text(
        text,
        reply_markup=episodes_keyboard(series_id, season, episodes, page=1),
    )


@router.callback_query(F.data.startswith("series:eps_page:"))
async def series_episodes_page(callback: CallbackQuery) -> None:
    # series:eps_page:{series_id}:{season}:{page}
    parts = callback.data.split(":")
    series_id, season, page = parts[2], int(parts[3]), int(parts[4])
    db = await get_db()
    series = await get_series(db, series_id)
    if series is None:
        await callback.answer("Series not found.", show_alert=True)
        return

    episodes = await get_season_episodes(db, series_id, season)
    text = f"📺 <b>{series['title'].upper()}</b>\nSeason {season}\n\nSelect Episode:"
    await callback.message.edit_text(
        text,
        reply_markup=episodes_keyboard(series_id, season, episodes, page=page),
    )


@router.callback_query(F.data.startswith("series:episode:"))
async def series_episode(callback: CallbackQuery) -> None:
    # series:episode:{series_id}:{season}:{episode}
    parts = callback.data.split(":")
    series_id, season, episode = parts[2], int(parts[3]), int(parts[4])
    db = await get_db()

    episode_doc = await db.episodes.find_one({
        "series_id": series_id, "season_number": season, "episode_number": episode,
    })
    series = await get_series(db, series_id)
    if episode_doc is None or series is None:
        await callback.answer("Episode not found.", show_alert=True)
        return

    await log_event(db, "search_select", user_id=callback.from_user.id,
                    content_id=str(episode_doc["_id"]))

    languages = episode_doc.get("language", []) or series.get("language", [])
    qualities = episode_doc.get("qualities", [])
    text = (f"📺 <b>{series['title'].upper()}</b>\n\n"
            f"Season {season} • Episode {episode}\n\n"
            f"Available Languages:\n"
            + "\n".join(f"🌐 {l}" for l in languages)
            + "\n\nAvailable Quality:\n"
            + "\n".join(f"🎞️ {q}" for q in qualities))
    await callback.message.edit_text(
        text,
        reply_markup=episode_details_keyboard(series_id, season, episode, languages, qualities),
    )


@router.callback_query(F.data.startswith("series:ep_quality:"))
async def series_ep_quality(callback: CallbackQuery) -> None:
    # series:ep_quality:{series_id}:{season}:{episode}:{quality}
    parts = callback.data.split(":")
    series_id, season, episode, quality = parts[2], int(parts[3]), int(parts[4]), parts[5]
    db = await get_db()

    from app.services.content import check_access
    result = await check_access(db, callback.bot, callback.from_user.id)
    if not result["allowed"]:
        if result["action"] == "verify":
            from app.config import WEBHOOK_URL
            from app.keyboards.verification import verify_now_keyboard
            from app.services.verification import start_verification

            ver = await start_verification(db, callback.from_user.id, WEBHOOK_URL)
            if ver:
                await callback.message.edit_text(
                    "🔐 <b>Verification Required</b>\n\nYour access verification has expired.",
                    reply_markup=verify_now_keyboard(ver["url"], callback.data),
                )
            else:
                await callback.answer("⏳ Too many verification attempts. Try again in 10 minutes.", show_alert=True)
        return

    episode_doc = await db.episodes.find_one({
        "series_id": series_id, "season_number": season, "episode_number": episode,
    })
    series = await get_series(db, series_id)

    delivered = False
    if episode_doc:
        file_ref = await db.files.find_one({"content_id": episode_doc["_id"]})
        if file_ref:
            try:
                await callback.bot.forward_message(
                    callback.message.chat.id,
                    from_chat_id=file_ref["telegram_channel_id"],
                    message_id=file_ref["telegram_message_id"],
                )
                delivered = True
            except Exception:  # noqa: BLE001
                delivered = False

    await log_event(db, "access", user_id=callback.from_user.id,
                    content_id=str(episode_doc["_id"]) if episode_doc else None,
                    details={"quality": quality, "file_missing": not delivered})

    if delivered:
        await callback.message.edit_text(
            f"✅ <b>{series['title']}</b>\nSeason {season} • Episode {episode} • {quality}\n\nContent delivered.",
        )
    else:
        await callback.message.edit_text(
            "❌ <b>File Not Found</b>\n\n"
            f"The <b>{quality}</b> file for <b>{series['title']}</b> "
            f"Season {season} Episode {episode} is not available in the "
            "database channel right now.\n\n"
            "It may have been deleted, or the admin hasn't added it yet. "
            "Please try another quality or ask the admin to upload the file.\n\n"
            "Tip: you can also use /request to notify the admin.",
        )


@router.callback_query(F.data.startswith("series:ep_lang:"))
async def series_ep_lang(callback: CallbackQuery) -> None:
    # series:ep_lang:{series_id}:{season}:{episode}:{language}
    parts = callback.data.split(":")
    series_id, season, episode, language = parts[2], int(parts[3]), int(parts[4]), parts[5]
    series = await get_series(db := await get_db(), series_id)
    if not series:
        await callback.answer("Episode not found.", show_alert=True)
        return
    episode_doc = await db.episodes.find_one({
        "series_id": series_id, "season_number": season, "episode_number": episode,
    })
    await callback.answer(f"🌐 Language set to {language}", show_alert=True)
    await log_event(db, "search_select", user_id=callback.from_user.id,
                    content_id=str(episode_doc["_id"]) if episode_doc else None,
                    details={"language": language})
