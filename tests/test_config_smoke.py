"""Smoke test: validate real configuration values and dispatcher build."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, "/home/ubuntu/movie_search_bot")

from app.config import (ADMIN_IDS, API_HASH, API_ID, AUTH_CHANNEL, BIN_CHANNEL,
                        BOT_TOKEN, INDEXER_CHANNEL_ID, LOG_CHANNEL, MONGODB_URI,
                        OWNER_ID, PREMIUM_LOG_CHANNEL, SUPPORT_CHAT_ID,
                        VERIFIED_LOG_CHANNEL)


def test_config_values() -> None:
    assert BOT_TOKEN and BOT_TOKEN.count(":") == 1, "BOT_TOKEN invalid"
    assert OWNER_ID > 0, "OWNER_ID not set"
    assert OWNER_ID in ADMIN_IDS, "OWNER_ID must be in ADMIN_IDS"
    assert SUPPORT_CHAT_ID < 0, "SUPPORT_CHAT_ID should be a negative channel/group id"
    assert AUTH_CHANNEL < 0, "AUTH_CHANNEL must be a negative channel id"
    assert BIN_CHANNEL < 0, "BIN_CHANNEL must be a negative channel id"
    assert BIN_CHANNEL == INDEXER_CHANNEL_ID, "BIN_CHANNEL and INDEXER_CHANNEL_ID should match"
    assert LOG_CHANNEL < 0, "LOG_CHANNEL must be a negative channel id"
    assert PREMIUM_LOG_CHANNEL < 0, "PREMIUM_LOG_CHANNEL must be a negative channel id"
    assert VERIFIED_LOG_CHANNEL < 0, "VERIFIED_LOG_CHANNEL must be a negative channel id"
    assert "mongodb+srv://" in MONGODB_URI, "MONGODB_URI must be Atlas SRV URL"
    assert API_ID > 0, "API_ID must be set"
    assert len(API_HASH) == 32, "API_HASH must be 32 hex chars"


async def main() -> None:
    test_config_values()
    print("config values OK")

    from app.bot import build_dispatcher  # noqa: E402
    dp = build_dispatcher()
    routers = [r.name for r in dp.sub_routers]
    print("dispatcher routers:", routers)
    assert len(routers) >= 9, "expected at least 9 routers"


if __name__ == "__main__":
    asyncio.run(main())
