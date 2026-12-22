import asyncio

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem.feed import service as feed
from davai_pokuffaem.popularity import trend, views

from .conftest import Database
from .forms import login, logout
from .test_catalog import make
from .test_follows import post
from .test_ingredients import sign_up
from .test_posts import post_id, write
from .test_substitutions import lines
from .test_talk import a_recipe

pytestmark = pytest.mark.integration


def worker(database: Database, recount: bool = False) -> None:
    """What the worker does: move views from Redis into the database, recount trends."""

    async def run() -> None:
        engine = create_async_engine(database.settings.database_url.get_secret_value())
        redis = AsyncRedis.from_url(database.settings.redis_url.get_secret_value())
        try:
            async with async_sessionmaker(engine)() as db:
                await views.flush(redis, db)
                if recount:
                    await trend.recount(db)
                    await feed.forget_old(db)
        finally:
            await redis.aclose()
            await engine.dispose()

    asyncio.run(run())


def seen(client: TestClient, path: str) -> None:
    assert post(client, path).status_code == 204


def recipe(database: Database) -> dict:  # type: ignore[type-arg]
    return database.fetch("SELECT view_count, trend_score FROM recipe ORDER BY id LIMIT 1")[0]


def test_one_person_counts_once_a_day_and_the_author_not_at_all(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    login(client, "cook@example.com")
    seen(client, f"/views/recipe/{slug}")
    logout(client)
    sign_up(client, database, "anna@example.com")
    seen(client, f"/views/recipe/{slug}")
    seen(client, f"/views/recipe/{slug}")
    logout(client)

    worker(database)

    assert recipe(database)["view_count"] == 1


def test_a_guest_counts_by_the_session(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)

    seen(client, f"/views/recipe/{slug}")
    seen(client, f"/views/recipe/{slug}")
    client.cookies.clear()
    seen(client, f"/views/recipe/{slug}")
    worker(database)

    assert recipe(database)["view_count"] == 2


def test_views_wait_in_redis_until_the_worker_moves_them(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    seen(client, f"/views/recipe/{slug}")

    assert recipe(database)["view_count"] == 0
    worker(database)
    worker(database)
    assert recipe(database)["view_count"] == 1


def test_a_post_counts_views_too(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")
    created = post_id(write(client, "Пост"))
    logout(client)

    seen(client, f"/views/post/{created}")
    worker(database)

    assert database.fetch("SELECT view_count FROM post")[0]["view_count"] == 1
    assert client.get(f"/p/{created}").json()["talk"]["views"] == 1


def test_a_recipe_one_may_not_see_gets_no_view(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)
    database.fetch("UPDATE recipe SET visibility = 'followers'")

    seen(client, f"/views/recipe/{slug}")
    worker(database)

    assert recipe(database)["view_count"] == 0


def test_fresh_attention_raises_the_trend_and_old_fades(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    seen(client, f"/views/recipe/{slug}")
    post(client, f"/recipe/{slug}/like")
    worker(database, recount=True)
    fresh = recipe(database)["trend_score"]

    database.fetch("UPDATE recipe_like SET created_at = now() - interval '24 hours'")
    database.fetch("UPDATE view_hour SET hour = now() - interval '24 hours'")
    worker(database, recount=True)
    faded = recipe(database)["trend_score"]
    database.fetch("UPDATE recipe_like SET created_at = now() - interval '3 days'")
    database.fetch("UPDATE view_hour SET hour = now() - interval '3 days'")
    worker(database, recount=True)

    assert fresh == pytest.approx(4.0, abs=0.1)
    assert faded == pytest.approx(1.0, rel=0.01)
    assert recipe(database)["trend_score"] == 0
    assert database.fetch("SELECT * FROM view_hour") == []


def test_the_catalog_sorts_by_views_and_by_likes(client: TestClient, database: Database) -> None:
    a_recipe(client, database)
    login(client, "cook@example.com")
    make(client, database, "Гречневая каша", lines(("Рис", "100")))
    logout(client)
    database.fetch(
        "UPDATE recipe SET view_count = 10, like_count = 1 WHERE id = (SELECT min(id) FROM recipe)"
    )
    database.fetch(
        "UPDATE recipe SET view_count = 2, like_count = 5 WHERE id = (SELECT max(id) FROM recipe)"
    )

    def titles(sort: str) -> list[str]:
        cards = client.get("/catalog", params={"sort": sort}).json()["found"]["cards"]
        return [card["title"] for card in cards]

    assert titles("popular") == ["Рисовая каша", "Гречневая каша"]
    assert titles("liked") == ["Гречневая каша", "Рисовая каша"]
