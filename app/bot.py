"""
Telegram Movie & Series Search Bot — main entry point.

Supports both polling and webhook modes (configured via BOT_MODE in .env).
"""

from __future__ import annotations

import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.config import (BOT_MODE, BOT_TOKEN, POLLING_ALLOWED_UPDATES,
                        POLLING_DROP_PENDING_UPDATES, WEBHOOK_PATH, WEBHOOK_URL)
from app import config as _app_config
from app.database.mongodb import close_db, create_indexes
from app.handlers import (admin, commands, episode, inline, movie, request,
                          series, subscription, verification)
from app.middleware.auth import AuthMiddleware
from app.middleware.ban import BanMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.services.redis_service import close_redis
from app.utils.logging import logger


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()

    # Middleware order: auth (register user) -> ban -> rate limit
    dp.message.middleware(AuthMiddleware())
    dp.message.middleware(BanMiddleware())
    dp.message.middleware(RateLimitMiddleware())
    dp.callback_query.middleware(BanMiddleware())
    dp.callback_query.middleware(RateLimitMiddleware())
    dp.inline_query.middleware(RateLimitMiddleware())

    # Handlers (commands router already includes start.router)
    dp.include_router(commands.router)       # /start and user commands
    dp.include_router(inline.router)         # inline search
    dp.include_router(movie.router)          # movie details/quality
    dp.include_router(series.router)         # series/seasons/episodes
    dp.include_router(episode.router)        # episode delivery
    dp.include_router(verification.router)   # verification flow
    dp.include_router(subscription.router)   # subscription actions
    dp.include_router(request.router)        # content requests
    dp.include_router(admin.router)          # admin panel

    return dp


async def on_startup(bot: Bot) -> None:
    await create_indexes()
    me = await bot.get_me()
    _app_config.BOT_USERNAME = me.username or _app_config.BOT_USERNAME or me.first_name
    logger.info("Bot started as @%s", _app_config.BOT_USERNAME)

    if BOT_MODE == "webhook" and WEBHOOK_URL:
        await bot.set_webhook(
            url=WEBHOOK_URL + WEBHOOK_PATH,
            allowed_updates=POLLING_ALLOWED_UPDATES,
            secret_token=WEBHOOK_SECRET or None,
        )
        logger.info("Webhook set: %s%s", WEBHOOK_URL, WEBHOOK_PATH)


async def on_shutdown(bot: Bot) -> None:
    await close_db()
    await close_redis()
    if BOT_MODE == "webhook":
        await bot.delete_webhook(drop_pending_updates=True)
    await bot.session.close()
    logger.info("Bot stopped.")


async def run_polling() -> None:
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher()
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    await dp.start_polling(
        bot,
        allowed_updates=POLLING_ALLOWED_UPDATES,
        drop_pending_updates=POLLING_DROP_PENDING_UPDATES,
    )


async def run_webhook() -> None:
    """Webhook mode: run FastAPI server that handles Telegram updates."""
    from web.main import app as web_app
    import uvicorn

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher()
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    # Share bot/dp with the FastAPI app
    web_app.state.bot = bot
    web_app.state.dp = dp

    config = uvicorn.Config(web_app, host="0.0.0.0", port=8000)
    server = uvicorn.Server(config)
    await server.serve()


async def main() -> None:
    if BOT_MODE == "webhook":
        await run_webhook()
    else:
        await run_polling()


if __name__ == "__main__":
    asyncio.run(main())
