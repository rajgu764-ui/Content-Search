"""Movie handler: details, quality selection, language filtering, access flow."""

from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery

from app.config import MOVIE_IMAGE
from app.database.mongodb import get_db
from app.database.repositories.content import get_movie
from app.database.repositories.misc import log_event
from app.keyboards.main import back_keyboard
from app.keyboards.movie import language_keyboard, movie_details_keyboard, quality_keyboard
from app.services.content import check_access

router = Router(name="movie")


async def _safe_edit(message: CallbackQuery, text: str, keyboard=None, photo: str | None = None) -> None:
    try:
        if photo:
            await message.bot.send_photo(message.message.chat.id, photo=photo, caption=text,
                                         parse_mode="HTML", reply_markup=keyboard)
        else:
            await message.bot.send_message(message.message.chat.id, text=text,
                                           parse_mode="HTML", reply_markup=keyboard)
    except Exception:  # noqa: BLE001
        pass


@router.callback_query(F.data.startswith("movie:content:"))
async def movie_content(callback: CallbackQuery) -> None:
    content_id = callback.data.split(":")[2]
    db = await get_db()
    movie = await get_movie(db, content_id)
    if movie is None:
        await callback.answer("Content not found.", show_alert=True)
        return

    await log_event(db, "search_select", user_id=callback.from_user.id, content_id=content_id)

    year = movie.get("year") or ""
    rating = movie.get("rating") or ""
    rating_text = f"⭐ Rating: {rating}/10" if rating else ""
    languages = ", ".join(movie.get("language", [])) or "—"
    genres = ", ".join(movie.get("genres", [])) or "—"

    text = (f"🎬 <b>{movie['title'].upper()}</b>\n\n"
            f"📅 Year: {year}\n"
            f"{rating_text}\n"
            f"🌐 Language: {languages}\n"
            f"🎭 Genre: {genres}\n\n"
            f"📝 <b>Description:</b>\n{movie.get('description') or '—'}")

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=movie_details_keyboard(content_id))


@router.callback_query(F.data.startswith("movie:quality:select:"))
async def movie_quality_select(callback: CallbackQuery) -> None:
    # movie:quality:select:{content_id}:{quality}
    parts = callback.data.split(":")
    content_id, quality = parts[3], parts[4]
    db = await get_db()

    # Access check
    result = await check_access(db, callback.bot, callback.from_user.id, content_id=content_id)
    if not result["allowed"]:
        if result["action"] == "verify":
            from app.config import WEBHOOK_URL
            from app.services.verification import start_verification
            from app.keyboards.verification import verify_now_keyboard

            ver = await start_verification(db, callback.from_user.id, WEBHOOK_URL)
            if ver:
                await callback.message.edit_text(
                    "🔐 <b>Verification Required</b>\n\nYour access verification has expired.",
                    reply_markup=verify_now_keyboard(ver["url"], callback.data),
                )
            else:
                await callback.answer("⏳ Too many verification attempts. Try again in 10 minutes.", show_alert=True)
        elif result["action"] == "join_channels":
            from app.keyboards.main import join_channels_keyboard
            await callback.message.edit_text("📢 <b>Join Required Channels</b>",
                                             reply_markup=join_channels_keyboard(result["payload"]["channels"]))
        elif result["action"] == "no_subscription":
            await callback.message.edit_text("📢 A valid subscription is required to access this content.",
                                             reply_markup=back_keyboard(callback.data))
        elif result["action"] == "unavailable":
            await callback.message.edit_text("⚠️ This content is currently unavailable.")
        elif result["action"] == "banned":
            await callback.message.edit_text(f"🚫 {result['reason']}")
        return

    # Content available — deliver authorized Telegram reference
    file_ref = result["payload"].get("file")
    if file_ref:
        try:
            await callback.bot.forward_message(
                callback.message.chat.id,
                from_chat_id=file_ref["telegram_channel_id"],
                message_id=file_ref["telegram_message_id"],
            )
        except Exception:  # noqa: BLE001
            # Message deleted from channel or channel access lost → file gone
            file_ref = None

    if not file_ref:
        await callback.message.edit_text(
            "❌ <b>File Not Found</b>\n\n"
            f"The <b>{quality}</b> file for this content is not available "
            "in the database channel right now.\n\n"
            "It may have been deleted, or the admin hasn't added it yet. "
            "Please try another quality or ask the admin to upload the file.\n\n"
            "Tip: you can also use /request to notify the admin.",
            reply_markup=back_keyboard("nav:home"),
        )
        await log_event(db, "access", user_id=callback.from_user.id, content_id=content_id,
                        details={"quality": quality, "file_missing": True})
        return

    await callback.answer()
    await log_event(db, "access", user_id=callback.from_user.id, content_id=content_id,
                    details={"quality": quality})
    await callback.message.edit_text(
        f"✅ <b>{quality}</b> content delivered.\n\nEnjoy!",
        reply_markup=back_keyboard("nav:home"),
    )


@router.callback_query(F.data.startswith("movie:quality:"))
async def movie_quality(callback: CallbackQuery) -> None:
    content_id = callback.data.split(":")[2]
    db = await get_db()
    movie = await get_movie(db, content_id)
    if movie is None:
        await callback.answer("Content not found.", show_alert=True)
        return

    from app.config import QUALITIES
    available = [q for q in (movie.get("qualities") or QUALITIES) if q in QUALITIES]
    text = (f"🎞️ <b>QUALITY</b>\n\n{movie['title']}\n\n"
            f"Available qualities: {', '.join(available)}")
    await callback.message.edit_text(text, reply_markup=quality_keyboard(content_id, available))


@router.callback_query(F.data.startswith("movie:lang:"))
async def movie_language(callback: CallbackQuery) -> None:
    content_id = callback.data.split(":")[3]
    lang = callback.data.split(":")[4]
    db = await get_db()
    movie = await get_movie(db, content_id)
    if movie is None:
        await callback.answer("Content not found.", show_alert=True)
        return

    text = (f"🌐 <b>LANGUAGE</b>\n\n{movie['title']}\n\n"
            f"Selected: {lang}")
    await callback.message.edit_text(text, reply_markup=quality_keyboard(content_id, movie.get("qualities") or []))
