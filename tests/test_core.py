"""Unit tests: parser, secure tokens, search ranking."""

import time
from unittest.mock import AsyncMock, MagicMock, patch

from app.utils.parser import normalize_title, parse_content, detect_language
from app.utils.tokens import TokenRecord, generate_secure_token


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def test_normalize_title():
    assert normalize_title("Avengers: Endgame.2019.1080p.BluRay") == "avengers endgame 2019"
    assert normalize_title("Avengers: Endgame.2019.1080p.BluRay") == "avengers endgame 2019"
    assert normalize_title("Stranger_Things S01E01 720p") == "stranger things"
    assert normalize_title("  The   Inception   ") == "the inception"


def test_parse_movie():
    parsed = parse_content("Avengers Endgame 2019 1080p English BluRay")
    assert parsed.content_type == "movie"
    assert parsed.year == 2019
    assert "1080p" in parsed.qualities
    assert "English" in parsed.languages


def test_parse_episode():
    parsed = parse_content("Stranger.Things.S01E05.720p.Hindi")
    assert parsed.content_type == "episode"
    assert parsed.season == 1
    assert parsed.episode == 5
    assert "720p" in parsed.qualities
    assert "Hindi" in parsed.languages


def test_parse_season_only():
    parsed = parse_content("Breaking Bad Season 2 480p")
    assert parsed.content_type == "series"
    assert parsed.season == 2


def test_parse_empty():
    parsed = parse_content("")
    assert parsed.content_type == "unknown"


def test_detect_language():
    assert detect_language("English 720p") == ["English"]
    assert "Bangla" in detect_language("dual audio Bangla Eng")


# ---------------------------------------------------------------------------
# Secure tokens
# ---------------------------------------------------------------------------

def test_token_randomness():
    a, b = generate_secure_token(), generate_secure_token()
    assert a != b
    assert len(a) > 32


def test_token_record_expiry():
    rec = TokenRecord("tok", user_id=123, ttl_seconds=1)
    assert rec.is_valid
    with patch("app.utils.tokens.time") as t:
        t.time.return_value = time.time() + 10
        assert rec.is_expired
        assert not rec.is_valid
    rec.mark_used()
    assert rec.used


# ---------------------------------------------------------------------------
# Search ranking
# ---------------------------------------------------------------------------

def test_search_ranking_exact_beats_partial():
    from app.services.search import parse_query, score_result

    query = parse_query("avengers")
    exact = {"title": "Avengers", "normalized_title": "avengers",
             "alternative_titles": [], "rating": 8.0, "created_at": None}
    partial = {"title": "The Avengers Legacy", "normalized_title": "avengers legacy",
               "alternative_titles": [], "rating": 8.0, "created_at": None}
    assert score_result(exact, query) > score_result(partial, query)


def test_search_multi_word():
    from app.services.search import parse_query, score_result

    query = parse_query("avengers endgame")
    doc = {"title": "Avengers: Endgame", "normalized_title": "avengers endgame",
           "alternative_titles": [], "rating": 8.4, "created_at": None}
    assert score_result(doc, query) > 90  # exact match for multi-word


def test_year_detection():
    from app.services.search import parse_query
    q = parse_query("inception 2010")
    assert q["year"] == 2010
    assert "inception" in q["text"]


def test_language_hint():
    from app.services.search import parse_query
    q = parse_query("avengers lang:hindi")
    assert q["text"] == "avengers"


# ---------------------------------------------------------------------------
# Search service (mocked DB)
# ---------------------------------------------------------------------------

def test_search_empty_query():
    from app.services.search import search_contents
    import asyncio
    results, total, parsed = asyncio.get_event_loop().run_until_complete(search_contents(""))
    assert results == [] and total == 0


def test_search_cache_hit():
    from app.services.search import search_contents
    import asyncio

    loop = asyncio.get_event_loop()
    fake_docs = [
        {"_id": "abc", "title": "Inception", "normalized_title": "inception",
         "type": "movie", "year": 2010, "language": ["English"], "genres": [],
         "rating": 8.8, "status": "active", "created_at": None}
    ]
    with patch("app.services.search.cache_get", new_callable=AsyncMock,
               return_value={"results": fake_docs, "total": 1}):
        results, total, _ = loop.run_until_complete(search_contents("inception"))
    assert total == 1
    assert results[0]["title"] == "Inception"
