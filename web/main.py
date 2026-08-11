"""
FastAPI web server: handles Telegram webhook updates and verification callbacks.
"""

from __future__ import annotations

from fastapi import FastAPI, Request, Response, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import BOT_TOKEN, WEBHOOK_PATH, WEBHOOK_SECRET
from app.utils.logging import web_logger

app = FastAPI(title="Movie Search Bot — Verification & Webhook Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post(WEBHOOK_PATH)
async def telegram_webhook(request: Request) -> Response:
    """Receive Telegram webhook updates and dispatch to the Aiogram dispatcher."""
    from aiogram import Bot
    from aiogram.types import Update
    from aiogram.client.default import DefaultBotProperties
    from aiogram.enums import ParseMode

    body = await request.json()
    update = Update.model_validate(body, context={"bot": None})

    bot: Bot = request.app.state.bot
    dp = request.app.state.dp
    await dp.feed_update(bot, update)
    return Response(status_code=200)


# ---------------------------------------------------------------------------
# Verification flow
# ---------------------------------------------------------------------------

from web.routes.verification import router as verification_router

app.include_router(verification_router, prefix="/verify", tags=["verification"])
