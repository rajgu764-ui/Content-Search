"""
Redis service: caching, rate limiting, sessions, queues, and token storage.

Graceful degradation: if Redis is unreachable (wrong REDIS_URL, container
networking issue, etc.), the bot automatically falls back to an in-memory
store so it keeps working — at the cost of losing rate limits, caches and
tokens on restart.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import REDIS_URL
from app.utils.logging import logger

_redis: Redis | None = None
_redis_unreachable: bool = False


# ---------------------------------------------------------------------------
# Minimal in-memory fallback (used only when Redis cannot be reached)
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_mem: dict[str, tuple[float | None, Any]] = {}


def _mem_get(key: str) -> Any | None:
    with _lock:
        entry = _mem.get(key)
        if entry is None:
            return None
        ttl_at, value = entry
        if ttl_at is not None and time.time() > ttl_at:
            _mem.pop(key, None)
            return None
        return value


def _mem_set(key: str, value: Any, ex: int | None = None) -> None:
    with _lock:
        ttl_at = (time.time() + ex) if ex else None
        _mem[key] = (ttl_at, value)


def _mem_del(key: str) -> None:
    with _lock:
        _mem.pop(key, None)


def _mem_delete_pattern(pattern: str) -> int:
    import re
    rx = re.compile(pattern.replace("*", ".*").replace("?", "."))
    with _lock:
        keys = [k for k in _mem if rx.fullmatch(k)]
        for k in keys:
            _mem.pop(k, None)
    return len(keys)


async def get_redis() -> Redis | None:
    """Return the Redis client, or None when Redis is unreachable (fallback mode)."""
    global _redis, _redis_unreachable  # noqa: PLW0603
    if _redis_unreachable:
        return None
    if _redis is None:
        if not REDIS_URL:
            logger.warning("REDIS_URL is empty — falling back to in-memory storage.")
            _redis_unreachable = True
            return None
        try:
            _redis = Redis.from_url(REDIS_URL, decode_responses=True)
        except (ValueError, TypeError) as exc:
            logger.warning("Invalid REDIS_URL (%s) — %s. Falling back to in-memory storage. "
                           "Please set a complete Redis connection URL (e.g. "
                           "redis://default:PASSWORD@host:PORT).", REDIS_URL, exc)
            _redis_unreachable = True
            _redis = None
            return None
        try:
            await _redis.ping()
        except RedisError as exc:
            logger.warning("Redis unreachable (%s) — falling back to in-memory storage. "
                           "Check REDIS_URL (%s) in your deployment.", exc, REDIS_URL)
            _redis_unreachable = True
            _redis = None
            return None
    return _redis


def _fallback_available() -> bool:
    return True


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
    if redis is None:
        return _mem_get(key)
    raw = await redis.get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


async def cache_set(key: str, value: Any, ttl: int = 300) -> None:
    redis = await get_redis()
    if redis is None:
        _mem_set(key, json.dumps(value, default=str), ex=ttl)
        return
    await redis.set(key, json.dumps(value, default=str), ex=ttl)


async def cache_delete(key: str) -> None:
    """Remove a single key from the cache."""
    redis = await get_redis()
    if redis is None:
        _mem_del(key)
        return
    await redis.delete(key)


async def cache_delete_pattern(pattern: str) -> None:
    redis = await get_redis()
    if redis is None:
        _mem_delete_pattern(pattern)
        return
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
    if redis is None:
        # Fallback mode: no rate limiting when Redis is unavailable
        return True
    try:
        current = await redis.incr(key)
        if current == 1:
            await redis.expire(key, window_seconds)
        return current <= max_count
    except RedisError:
        return True


# ---------------------------------------------------------------------------
# Verification tokens (Redis-backed secure token store)
# ---------------------------------------------------------------------------

TOKEN_PREFIX = "vtoken:"


async def store_verification_token(token: str, data: dict, ttl: int) -> None:
    redis = await get_redis()
    if redis is None:
        _mem_set(TOKEN_PREFIX + token, json.dumps(data, default=str), ex=ttl)
        return
    await redis.set(TOKEN_PREFIX + token, json.dumps(data, default=str), ex=ttl)


async def get_verification_token(token: str) -> dict | None:
    redis = await get_redis()
    if redis is None:
        return _mem_get(TOKEN_PREFIX + token)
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
    if redis is None:
        data = _mem_get(TOKEN_PREFIX + token)
        _mem_del(TOKEN_PREFIX + token)
        return data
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
    session_key = f"{SESSION_PREFIX}{user_id}:{key}"
    if redis is None:
        _mem_set(session_key, json.dumps(value, default=str), ex=ttl)
        return
    await redis.set(session_key, json.dumps(value, default=str), ex=ttl)


async def get_session(user_id: int, key: str) -> Any | None:
    redis = await get_redis()
    session_key = f"{SESSION_PREFIX}{user_id}:{key}"
    if redis is None:
        return _mem_get(session_key)
    raw = await redis.get(session_key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


async def clear_session(user_id: int, key: str | None = None) -> None:
    redis = await get_redis()
    if redis is None:
        if key:
            _mem_del(f"{SESSION_PREFIX}{user_id}:{key}")
        else:
            _mem_delete_pattern(f"{SESSION_PREFIX}{user_id}:*")
        return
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
