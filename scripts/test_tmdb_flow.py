"""End-to-end test for the TMDB-powered search flow."""
import asyncio
import datetime

from app.database.mongodb import get_db
from app.services.redis_service import cache_delete
from app.services.tmdb import tmdb_top_results


async def main() -> None:
    db = await get_db()
    await cache_delete("tmdb:multi:avengers")

    # Simulate an admin-indexed movie present in the database
    await db.contents.insert_one({
        "title": "The Avengers",
        "normalized_title": "the avengers",
        "type": "movie",
        "year": "2012",
        "qualities": ["720p", "1080p"],
        "status": "active",
        "created_at": datetime.datetime.now(datetime.timezone.utc),
    })

    try:
        r = await tmdb_top_results("avengers", limit=5)
        avengers = [i for i in r if i["title"] == "The Avengers"]
        others = [i for i in r if i["title"] != "The Avengers"]
        assert avengers, "TMDB result 'The Avengers' missing"
        assert avengers[0]["has_file"], "has_file should be True for indexed title"
        assert avengers[0]["content_id"], "content_id missing for indexed title"
        assert not others[0]["has_file"], "unindexed title wrongly marked available"
        print("PASS: has_file=True with content_id for The Avengers")
        for i in others[:2]:
            print("     not available:", i["title"])
    finally:
        await db.contents.delete_many({"title": "The Avengers"})
        await cache_delete("tmdb:multi:avengers")
        print("cleanup done")


asyncio.run(main())
