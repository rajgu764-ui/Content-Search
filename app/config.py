"""
Central configuration for the Telegram Movie & Series Search Bot.

Sensitive values (tokens, URIs, keys) are loaded from environment variables
(preferably via a `.env` file). All UI images are configured here as
Telegram `file_id` values — images are NEVER stored in MongoDB.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _env_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


def _env_bool(key: str, default: bool) -> bool:
    return os.getenv(key, "1" if default else "0").lower() in ("1", "true", "yes", "on")


def _env_list(key: str, default: list[str] | None = None) -> list[int]:
    raw = os.getenv(key, "")
    if not raw:
        return default or []
    result = []
    for part in raw.replace(",", " ").split():
        try:
            result.append(int(part))
        except ValueError:
            continue
    return result


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------
BOT_TOKEN: str = _env("BOT_TOKEN")
OWNER_ID: int = _env_int("OWNER_ID", 0)
ADMIN_IDS: list[int] = _env_list("ADMIN_IDS", ([OWNER_ID] if OWNER_ID else []))
SUPPORT_CHAT_ID: int = _env_int("SUPPORT_CHAT_ID", 0)

BOT_NAME: str = _env("BOT_NAME", "MovieSearchBot")

# Resolved once at startup via get_me (falls back to BOT_NAME)
BOT_USERNAME: str = _env("BOT_USERNAME", "")

# Bot mode: "polling" or "webhook"
BOT_MODE: str = _env("BOT_MODE", "polling").lower()
WEBHOOK_URL: str = _env("WEBHOOK_URL", "")
WEBHOOK_SECRET: str = _env("WEBHOOK_SECRET", "")
WEBHOOK_PATH: str = _env("WEBHOOK_PATH", f"/webhook/{BOT_TOKEN[:16]}")

# Polling settings
POLLING_ALLOWED_UPDATES: list[str] = ["message", "inline_query", "callback_query",
                                      "my_chat_member", "chat_member"]
POLLING_DROP_PENDING_UPDATES: bool = _env_bool("POLLING_DROP_PENDING_UPDATES", True)

# Required channel subscription (user must join these channels)
REQUIRED_CHANNEL_IDS: list[int] = _env_list("REQUIRED_CHANNEL_IDS")

# When true, users must also hold a manual admin-granted subscription
# (in addition to joining required channels and verifying) to access files.
# When false, joining the required channels + 24h verification is enough.
MANDATORY_SUBSCRIPTION_ENABLED: bool = _env_bool("MANDATORY_SUBSCRIPTION_ENABLED", False)

# Dedicated channels (optional; used for logging, auth and indexing)
#   AUTH_CHANNEL   - channel user must join before receiving files
#   BIN_CHANNEL    - channel where uploaded files are stored / dumped (indexer)
#   LOG_CHANNEL    - general bot activity / request logs
#   PREMIUM_LOG_CHANNEL  - premium / paid subscription event logs
#   VERIFIED_LOG_CHANNEL - verification completion event logs
AUTH_CHANNEL: int = _env_int("AUTH_CHANNEL", 0)
BIN_CHANNEL: int = _env_int("BIN_CHANNEL", 0)

# Database channel: where the bot stores content files by default
# (used by the indexer and content handlers when no per-file channel is set)
DATABASE_CHANNEL: int = _env_int("DATABASE_CHANNEL", 0)
LOG_CHANNEL: int = _env_int("LOG_CHANNEL", 0)
PREMIUM_LOG_CHANNEL: int = _env_int("PREMIUM_LOG_CHANNEL", 0)
VERIFIED_LOG_CHANNEL: int = _env_int("VERIFIED_LOG_CHANNEL", 0)

# Telegram client API credentials (required when using a User/MTProto client
# for channel indexing or restricted-file forwarding; leave empty if unused)
API_ID: int = _env_int("API_ID", 0)
API_HASH: str = _env("API_HASH", "")

# ---------------------------------------------------------------------------
# MongoDB
# ---------------------------------------------------------------------------
MONGODB_URI: str = _env("MONGODB_URI", "mongodb://mongo:27017")
MONGODB_DATABASE: str = _env("MONGODB_DATABASE", "movie_search_bot")

# ---------------------------------------------------------------------------
# Redis
# ---------------------------------------------------------------------------
REDIS_URL: str = _env("REDIS_URL", "redis://redis:6379/0")

# ---------------------------------------------------------------------------
# FastAPI verification web server
# ---------------------------------------------------------------------------
WEB_HOST: str = _env("WEB_HOST", "0.0.0.0")
WEB_PORT: int = _env_int("WEB_PORT", 8000)

# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
VERIFICATION_DURATION_SECONDS: int = _env_int("VERIFICATION_DURATION_SECONDS", 86400)  # 24h
VERIFICATION_RATE_LIMIT_ATTEMPTS: int = _env_int("VERIFICATION_RATE_LIMIT_ATTEMPTS", 3)
VERIFICATION_RATE_LIMIT_WINDOW_SECONDS: int = _env_int(
    "VERIFICATION_RATE_LIMIT_WINDOW_SECONDS", 600
)
VERIFICATION_TOKEN_TTL_SECONDS: int = _env_int("VERIFICATION_TOKEN_TTL_SECONDS", 3600)

# ---------------------------------------------------------------------------
# URL Shortener (pluggable API-based provider)
# ---------------------------------------------------------------------------
SHORTENER_API_URL: str = _env("SHORTENER_API_URL", "")
SHORTENER_API_KEY: str = _env("SHORTENER_API_KEY", "")
SHORTENER_PROVIDER: str = _env("SHORTENER_PROVIDER", "generic")  # generic / adfly / cuty / custom
SHORTENER_TIMEOUT_SECONDS: float = float(_env("SHORTENER_TIMEOUT_SECONDS", "10"))

# ---------------------------------------------------------------------------
# Rate limiting (Redis-backed, configurable)
# ---------------------------------------------------------------------------
RATE_LIMIT_SEARCH_PER_MINUTE: int = _env_int("RATE_LIMIT_SEARCH_PER_MINUTE", 10)
RATE_LIMIT_REQUEST_PER_HOUR: int = _env_int("RATE_LIMIT_REQUEST_PER_HOUR", 5)
RATE_LIMIT_CALLBACK_PER_MINUTE: int = _env_int("RATE_LIMIT_CALLBACK_PER_MINUTE", 60)

# ---------------------------------------------------------------------------
# TMDB enrichment (real posters, ratings, overviews for search results)
# ---------------------------------------------------------------------------
TMDB_ENABLED: bool = _env_bool("TMDB_ENABLED", True)
TMDB_KEYS: list[str] = [
    k for k in _env(
        "TMDB_KEYS",
        "fb7bb23f03b6994dafc674c074d01761,e55425032d3d0f371fc776f302e7c09b,"
        "8301a21598f8b45668d5711a814f01f6,8cf43ad9c085135b9479ad5cf6bbcbda,"
        "da63548086e399ffc910fbc08526df05,13e53ff644a8bd4ba37b3e1044ad24f3,"
        "269890f657dddf4635473cf4cf456576,a2f888b27315e62e471b2d587048f32e,"
        "8476a7ab80ad76f0936744df0430e67c,5622cafbfe8f8cfe358a29c53e19bba0,"
        "ae4bd1b6fce2a5648671bfc171d15ba4,257654f35e3dff105574f97fb4b97035,"
        "2f4038e83265214a0dcd6ec2eb3276f5,9e43f45f94705cc8e1d5a0400d19a7b7,"
        "af6887753365e14160254ac7f4345dd2,06f10fc8741a672af455421c239a1ffc,"
        "09ad8ace66eec34302943272db0e8d2c",
    ).split(",") if k.strip()
]
TMDB_API_BASE: str = _env("TMDB_API_BASE", "https://api.themoviedb.org/3")
TMDB_IMAGE_BASE: str = _env("TMDB_IMAGE_BASE", "https://image.tmdb.org/t/p/")

# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
SEARCH_RESULTS_PER_PAGE: int = _env_int("SEARCH_RESULTS_PER_PAGE", 10)
SEARCH_REDIS_CACHE_TTL_SECONDS: int = _env_int("SEARCH_REDIS_CACHE_TTL_SECONDS", 300)

# ---------------------------------------------------------------------------
# Trending algorithm weights (configurable scoring)
# ---------------------------------------------------------------------------
TRENDING_WEIGHT_SEARCH: float = float(_env("TRENDING_WEIGHT_SEARCH", "1"))
TRENDING_WEIGHT_SELECTION: float = float(_env("TRENDING_WEIGHT_SELECTION", "2"))
TRENDING_WEIGHT_ACCESS: float = float(_env("TRENDING_WEIGHT_ACCESS", "3"))
TRENDING_RECENT_ACTIVITY_BONUS_WINDOW_HOURS: int = _env_int(
    "TRENDING_RECENT_ACTIVITY_BONUS_WINDOW_HOURS", 72
)
TRENDING_RECENT_ACTIVITY_BONUS: float = float(_env("TRENDING_RECENT_ACTIVITY_BONUS", "1.5"))

# ---------------------------------------------------------------------------
# Content indexer
# ---------------------------------------------------------------------------
INDEXER_CHANNEL_ID: int = _env_int("INDEXER_CHANNEL_ID", 0)
INDEXER_BATCH_SIZE: int = _env_int("INDEXER_BATCH_SIZE", 50)
INDEXER_START_MESSAGE_ID: int = _env_int("INDEXER_START_MESSAGE_ID", 0)

# ---------------------------------------------------------------------------
# Broadcast
# ---------------------------------------------------------------------------
BROADCAST_CONCURRENCY: int = _env_int("BROADCAST_CONCURRENCY", 50)
BROADCAST_BATCH_SIZE: int = _env_int("BROADCAST_BATCH_SIZE", 100)
BROADCAST_COOLDOWN_SECONDS: float = float(_env("BROADCAST_COOLDOWN_SECONDS", "0.5"))

# ---------------------------------------------------------------------------
# Maintenance mode
# ---------------------------------------------------------------------------
MAINTENANCE_ENABLED: bool = _env_bool("MAINTENANCE_ENABLED", False)

# ---------------------------------------------------------------------------
# Languages (admin-configurable list)
# ---------------------------------------------------------------------------
LANGUAGES: list[str] = _env("LANGUAGES", "English,Hindi,Bangla,Tamil,Telugu,Malayalam,Kannada").split(",")

# ---------------------------------------------------------------------------
# Qualities
# ---------------------------------------------------------------------------
QUALITIES: list[str] = ["480p", "720p", "1080p", "2160p"]

# ---------------------------------------------------------------------------
# UI Images — Telegram file_id values, configured here, never in MongoDB
# Leave empty to send text-only messages for that screen.
# ---------------------------------------------------------------------------
START_IMAGE: str = _env("START_IMAGE", "")
SEARCH_IMAGE: str = _env("SEARCH_IMAGE", "")
MOVIE_IMAGE: str = _env("MOVIE_IMAGE", "")
SERIES_IMAGE: str = _env("SERIES_IMAGE", "")
LATEST_IMAGE: str = _env("LATEST_IMAGE", "")
TRENDING_IMAGE: str = _env("TRENDING_IMAGE", "")
HELP_IMAGE: str = _env("HELP_IMAGE", "")
NO_RESULT_IMAGE: str = _env("NO_RESULT_IMAGE", "")
VERIFICATION_IMAGE: str = _env("VERIFICATION_IMAGE", "")
PROFILE_IMAGE: str = _env("PROFILE_IMAGE", "")
ADMIN_IMAGE: str = _env("ADMIN_IMAGE", "")
ERROR_IMAGE: str = _env("ERROR_IMAGE", "")

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_LEVEL: str = _env("LOG_LEVEL", "INFO").upper()
AUDIT_LOG_TELEGRAM_ENABLED: bool = _env_bool("AUDIT_LOG_TELEGRAM_ENABLED", True)

# ---------------------------------------------------------------------------
# Backup (paths for mongodump; schedule via cron / docker-compose job)
# ---------------------------------------------------------------------------
BACKUP_DIR: str = _env("BACKUP_DIR", "/backups")
BACKUP_RETENTION_DAYS: int = _env_int("BACKUP_RETENTION_DAYS", 30)
