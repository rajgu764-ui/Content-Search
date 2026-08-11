"""
Redis service: caching, rate limiting, sessions, queues, and token storage.
"""

from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis

from app.config import REDIS_URL

_redis: Redis | None = None


async def get_redis() -> Redis:
    global _redis  # noqa: PLW0603
    if _redis is None:
        _redis = Redis.from_url(REDIS_URL, decode_responses=True)
    return _redis


async def close_redis() -> None:
    global _redis  # noqa: PLW0603
    if _redis is not None:
        await _redis.close()
        _redis = None


# ---------------------------------------------------------------------------
# Caching
# ---------------------------------------------------------------------------

async def cache_get(key: str) -> Any | None:
    redis = await get_redis()
    raw = await redis.get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


async def cache_set(key: str, value: Any, ttl: int = 300) -> None:
    redis = await get_redis()
    await redis.set(key, json.dumps(value, default=str), ex=ttl)


async def cache_delete_pattern(pattern: str) -> None:
    redis = await get_redis()
    cursor = 0
    while True:
        cursor, keys = await redis.scan(cursor, match=pattern, count=100)
        if keys:
            await redis.delete(*keys)
        if cursor == 0:
            break


# ---------------------------------------------------------------------------
# Rate limiting (sliding window via sorted sets is heavier; use simple
# incrementing counters with TTL for per-minute / per-hour windows)
# ---------------------------------------------------------------------------

async def check_rate_limit(key: str, max_count: int, window_seconds: int) -> bool:
    """Return True if the caller is ALLOWED (under limit)."""
    redis = await get_redis()
    current = await redis.incr(key)
    if current == 1:
        await redis.expire(key, window_seconds)
    return current <= max_count


# ---------------------------------------------------------------------------
# Verification tokens (Redis-backed secure token store)
# ---------------------------------------------------------------------------

TOKEN_PREFIX = "vtoken:"


async def store_verification_token(token: str, data: dict, ttl: int) -> None:
    redis = await get_redis()
    await redis.set(TOKEN_PREFIX + token, json.dumps(data, default=str), ex=ttl)


async def get_verification_token(token: str) -> dict | None:
    redis = await get_redis()
    raw = await redis.get(TOKEN_PREFIX + token)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


async def consume_verification_token(token: str) -> dict | None:
    """Atomically get and delete a verification token (single-use)."""
    redis = await get_redis()
    pipe = redis.pipeline(transaction=True)
    pipe.get(TOKEN_PREFIX + token)
    pipe.delete(TOKEN_PREFIX + token)
    results = await pipe.execute()
    raw = results[0]
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------------------
# Sessions (temporary FSM-like session storage)
# ---------------------------------------------------------------------------

SESSION_PREFIX = "session:"


async def set_session(user_id: int, key: str, value: Any, ttl: int = 1800) -> None:
    redis = await get_redis()
    await redis.set(f"{SESSION_PREFIX}{user_id}:{key}", json.dumps(value, default=str), ex=ttl)


async def get_session(user_id: int, key: str) -> Any | None:
    redis = await get_redis()
    raw = await redis.get(f"{SESSION_PREFIX}{user_id}:{key}")
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


async def clear_session(user_id: int, key: str | None = None) -> None:
    redis = await get_redis()
    if key:
        await redis.delete(f"{SESSION_PREFIX}{user_id}:{key}")
    else:
        cursor = 0
        while True:
            cursor, keys = await redis.scan(cursor, match=f"{SESSION_PREFIX}{user_id}:*", count=100)
            if keys:
                await redis.delete(*keys)
            if cursor == 0:
                break
