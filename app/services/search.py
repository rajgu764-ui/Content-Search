"""
Search engine: case-insensitive, partial/exact/multi-word matching,
whitespace normalization, year detection, ranking, pagination with cache.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from app.config import SEARCH_REDIS_CACHE_TTL_SECONDS, SEARCH_RESULTS_PER_PAGE
from app.database.mongodb import get_collection
from app.services.redis_service import cache_get, cache_set
from app.utils.parser import normalize_title

YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-2]\d)\b")


def parse_query(query: str) -> dict:
    """Split raw query into words, detected year, and type hints."""
    text = " ".join(query.lower().strip().split())

    # Language hint: avengers lang:hindi
    lang_hint = None
    lang_match = re.search(r"\blang:(\w+)\b", text)
    if lang_match:
        lang_hint = lang_match.group(1)
        text = text[: lang_match.start()] + text[lang_match.end():]
        text = " ".join(text.split())

    year = None
    year_match = YEAR_RE.search(text)
    if year_match:
        year = int(year_match.group(0))
        text = text[: year_match.start()] + text[year_match.end():]
        text = " ".join(text.split())

    type_hint = None
    for hint in ("movie", "film", "series", "show", "season", "ep"):
        if re.search(rf"\b{hint}\b", text):
            type_hint = hint
            text = re.sub(rf"\b{hint}\b", "", text)
            text = " ".join(text.split())
            break

    words = [w for w in text.split() if w and w not in ("the", "a", "an")]
    return {"raw": query.strip(), "text": text, "words": words, "year": year, "type": type_hint, "language": lang_hint}


def score_result(doc: dict, query: dict) -> float:
    """
    Ranking:
      1. Exact title match
      2. Title prefix match
      3. Strong partial match
      4. Alternative title match
      5. Popularity (rating)
      6. Recent content
    """
    title = (doc.get("title") or "").lower()
    normalized = doc.get("normalized_title", "") or normalize_title(title)
    query_text = query["text"]
    words = query["words"]

    score = 0.0

    if query_text and (title == query_text or normalized == query_text):
        score += 100.0                       # exact match
    elif query_text and (title.startswith(query_text) or normalized.startswith(query_text)):
        score += 75.0                        # prefix match
    else:
        # partial / multi-word: fraction of query words present in normalized title
        if words and normalized:
            matched = sum(1 for w in words if w in normalized)
            score += 40.0 * (matched / len(words))  # strong partial scaled by coverage
        elif query_text and query_text in normalized:
            score += 45.0

    # Alternative titles
    for alt in doc.get("alternative_titles", []):
        alt_norm = normalize_title(alt)
        if query_text and (alt_norm == query_text or alt_norm.startswith(query_text)):
            score += 60.0
        elif query_text and query_text in alt_norm:
            score += 35.0

    # Popularity
    rating = doc.get("rating") or 0
    score += float(rating or 0) * 0.5

    # Recency bonus
    created = doc.get("created_at")
    if isinstance(created, datetime):
        age_days = (datetime.now(timezone.utc) - created).total_seconds() / 86400
        if age_days < 30:
            score += 3.0
        elif age_days < 90:
            score += 1.5

    return score


async def search_contents(
    query: str,
    page: int = 1,
    content_type: str | None = None,
    language: str | None = None,
    force_refresh: bool = False,
) -> tuple[list[dict], int, dict]:
    """
    Search contents collection. Returns (results, total, query_info).
    Uses Redis cache keyed by query + filters + page.
    """
    parsed = parse_query(query)
    if not parsed["text"] and not parsed["year"]:
        return [], 0, parsed

    cache_key = f"search:{query.lower().strip()}:{content_type}:{language}:{page}"
    if not force_refresh:
        cached = await cache_get(cache_key)
        if cached:
            return cached["results"], cached["total"], parsed

    db = await get_db()
    find_filter: dict = {"status": "active"}

    if content_type:
        find_filter["type"] = content_type
    if parsed["year"]:
        find_filter["year"] = parsed["year"]
    if language:
        find_filter["language"] = {"$in": [language, language.lower()]}

    if parsed["words"]:
        if len(parsed["words"]) == 1:
            word = parsed["words"][0]
            find_filter["$or"] = [
                {"normalized_title": {"$regex": word}},
                {"title": {"$regex": word, "$options": "i"}},
                {"alternative_titles": {"$regex": word, "$options": "i"}},
            ]
        else:
            # All words must appear (multi-word AND semantics)
            find_filter["$and"] = [
                {"normalized_title": {"$regex": w}} for w in parsed["words"]
            ]
    elif parsed["year"]:
        pass  # year-only search handled by filter above

    total = await db.contents.count_documents(find_filter)
    skip = (page - 1) * SEARCH_RESULTS_PER_PAGE

    cursor = (
        db.contents.find(find_filter)
        .sort([("created_at", -1)])
        .skip(skip)
        .limit(SEARCH_RESULTS_PER_PAGE)
    )
    results = await cursor.to_list(length=SEARCH_RESULTS_PER_PAGE)

    # In-memory ranking pass
    ranked = sorted(
        ({**r, "_score": score_result(r, parsed)} for r in results),
        key=lambda r: r["_score"],
        reverse=True,
    )

    await cache_set(cache_key, {"results": ranked, "total": total},
                    ttl=SEARCH_REDIS_CACHE_TTL_SECONDS)
    return ranked, total, parsed


async def get_db():
    from app.database.mongodb import get_db as _get_db
    return {"db": await _get_db()}
