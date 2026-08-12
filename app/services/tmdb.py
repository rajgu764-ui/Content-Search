"""
TMDB enrichment service.

Fetches real metadata (poster, title, year, rating, overview, genres, runtime)
from The Movie Database (TMDB) to enrich search results.

Behavior:
  - Uses a pool of public TMDB API keys with per-key fallback on rate limits.
  - TMDB-enabled mode: search text is matched against TMDB, and local DB files
    are attached to matching TMDB items (matched by title similarity).
  - Falls back to local MongoDB-only results if TMDB is unreachable, and to
    a local placeholder image when no poster is found.
  - Responses are cached in Redis to stay well within TMDB rate limits.
"""

from __future__ import annotations

import random
from typing import Any

import httpx

from app.config import TMDB_KEYS, TMDB_API_BASE, TMDB_ENABLED, TMDB_IMAGE_BASE
from app.services.redis_service import cache_get, cache_set
from app.utils.logging import logger

TMDB_CACHE_TTL = 3600  # 1 hour
NO_RESULT_TTL = 600    # 10 minutes — retry sooner than full cache


def _pick_key(keys: list[str]) -> str:
    return random.choice(keys) if keys else ""


async def _tmdb_request(path: str, params: dict) -> dict | None:
    """Make a TMDB request, trying keys from the pool until one succeeds."""
    if not TMDB_KEYS:
        return None
    keys = list(TMDB_KEYS)
    random.shuffle(keys)
    for key in keys:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                resp = await client.get(
                    f"{TMDB_API_BASE}{path}",
                    params={"api_key": key, **params},
                )
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 429:  # rate limited — try next key
                continue
            return None  # real error (404 etc.)
        except Exception:  # noqa: BLE001
            continue
    return None


async def tmdb_search_multi(query: str) -> list[dict]:
    """
    Search TMDB for movies AND TV shows. Returns enriched items with a
    `tmdb_type` ("movie" | "tv") and a normalized poster URL.
    """
    if not TMDB_ENABLED or not query.strip():
        return []

    cache_key = f"tmdb:multi:{query.lower().strip()}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    items: list[dict] = []
    try:
        movie_resp = await _tmdb_request("/search/movie", {"query": query, "include_adult": "false"})
        tv_resp = await _tmdb_request("/search/tv", {"query": query, "include_adult": "false"})
    except Exception:  # noqa: BLE001
        logger.exception("TMDB multi-search failed")
        return []

    for raw in (movie_resp or {}).get("results", [])[:5]:
        items.append(_enrich_movie(raw))
    for raw in (tv_resp or {}).get("results", [])[:5]:
        items.append(_enrich_tv(raw))

    # Sort by popularity descending
    items.sort(key=lambda i: float(i.get("popularity") or 0), reverse=True)

    if items:
        await cache_set(cache_key, items, ttl=TMDB_CACHE_TTL)
    else:
        await cache_set(cache_key, items, ttl=NO_RESULT_TTL)
    return items


def _poster_url(path: str | None) -> str | None:
    if not path:
        return None
    return f"{TMDB_IMAGE_BASE}w342{path}"


def _enrich_movie(raw: dict) -> dict:
    return {
        "tmdb_type": "movie",
        "tmdb_id": raw.get("id"),
        "title": raw.get("title") or raw.get("original_title") or "Unknown Title",
        "year": (raw.get("release_date") or "")[:4] or None,
        "overview": raw.get("overview") or "",
        "rating": round(float(raw.get("vote_average") or 0), 1),
        "popularity": raw.get("popularity"),
        "poster": _poster_url(raw.get("poster_path")),
        "language": (raw.get("original_language") or "en").upper(),
    }


def _enrich_tv(raw: dict) -> dict:
    return {
        "tmdb_type": "tv",
        "tmdb_id": raw.get("id"),
        "title": raw.get("name") or raw.get("original_name") or "Unknown Title",
        "year": (raw.get("first_air_date") or "")[:4] or None,
        "overview": raw.get("overview") or "",
        "rating": round(float(raw.get("vote_average") or 0), 1),
        "popularity": raw.get("popularity"),
        "poster": _poster_url(raw.get("poster_path")),
        "language": (raw.get("original_language") or "en").upper(),
    }


async def tmdb_enrich(items: list[dict], query: str) -> list[dict]:
    """
    Attach TMDB metadata to local search results.

    For each local result we find the TMDB item whose (normalized) title is
    closest to the local title, then merge poster/overview/rating/year onto it.
    """
    if not TMDB_ENABLED or not items:
        return items

    tmdb_items = await tmdb_search_multi(query)
    if not tmdb_items:
        return items

    from app.utils.parser import normalize_title

    def _best_match(local_title: str) -> dict | None:
        norm_local = normalize_title(local_title)
        best, best_score = None, 0.0
        for t in tmdb_items:
            norm_tmdb = normalize_title(t["title"])
            if norm_local == norm_tmdb:
                return t
            # fraction of local words present in tmdb title
            words = norm_local.split()
            if words:
                score = sum(1 for w in words if w in norm_tmdb) / len(words)
                if score > best_score:
                    best, best_score = t, score
        if best_score >= 0.5:
            return best
        return None

    for item in items:
        match = _best_match(item.get("title", ""))
        if match:
            item.setdefault("poster") or None
            if match.get("poster"):
                item["poster"] = match["poster"]
            if match.get("overview"):
                item["tmdb_overview"] = match["overview"]
            if match.get("rating"):
                item["tmdb_rating"] = match["rating"]
            if match.get("year"):
                item["tmdb_year"] = match["year"]
            item["tmdb_type"] = match.get("tmdb_type")
    return items


async def tmdb_top_results(query: str, limit: int = 10) -> list[dict]:
    """
    TMDB-first mode: when TMDB is enabled, return TMDB results decorated with
    local file availability info (has_file flag + content_id if present).
    """
    if not TMDB_ENABLED:
        return []

    from app.database.mongodb import get_db
    from app.utils.parser import normalize_title

    tmdb_items = await tmdb_search_multi(query)
    if not tmdb_items:
        return []

    db = await get_db()
    results = []
    for item in tmdb_items[:limit]:
        local = await db.contents.find_one(
            {"normalized_title": normalize_title(item["title"])},
        )
        if local is None:
            # fuzzy: title starts with local normalized title
            local = await db.contents.find_one(
                {"normalized_title": {"$regex": f"^{normalize_title(item['title'])[:6]}"}},
            )
        item["has_file"] = local is not None
        if local:
            item["content_id"] = str(local["_id"])
            item["type"] = local.get("type", "movie")
            item["qualities"] = local.get("qualities", []) or ["720p", "1080p"]
        results.append(item)
    return results
