import asyncio

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem.feed import service as feed
from davai_pokuffaem.popularity import trend, views

from .conftest import Database
from .forms import login, logout
from .test_catalog import make
from .test_follows import post
from .test_ingredients import sign_up
from .test_people import settings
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


def test_a_guest_counts_by_the_address(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)

    seen(client, f"/views/recipe/{slug}")
    seen(client, f"/views/recipe/{slug}")
    # A new session is easy to get, so it does not make a new visitor.
    client.cookies.clear()
    seen(client, f"/views/recipe/{slug}")
    worker(database)

    assert recipe(database)["view_count"] == 1


def test_the_address_of_a_guest_is_not_kept(
    client: TestClient, database: Database, redis: Redis
) -> None:
    slug = a_recipe(client, database)
    seen(client, f"/views/recipe/{slug}")

    keys = [key.decode() for key in redis.keys("view:*")]
    assert len(keys) == 1 and ":a" in keys[0] and "testclient" not in keys[0]


def test_a_post_that_one_may_not_see_gets_no_view(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna", closed="on")
    created = post_id(write(client, "Только для своих"))
    logout(client)

    assert post(client, "/feed/seen", items=f"post:{created}").status_code == 204
    worker(database)

    assert database.fetch("SELECT view_count FROM post")[0]["view_count"] == 0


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


def trends(database: Database) -> dict[str, tuple[float, str | None]]:
    """Text of a post -> its score and what it is popular over."""
    rows = database.fetch("SELECT text, trend_score, trend_label FROM post")
    return {r["text"]: (r["trend_score"], r["trend_label"]) for r in rows}


def attention(database: Database, text: str, *views: tuple[int, int]) -> None:
    """Views of a post: so many, so many hours ago."""
    for count, hours in views:
        database.fetch(
            "INSERT INTO view_hour (target_type, target_id, hour, views)"
            f" SELECT 'post', id, date_trunc('hour', now()) - interval '{hours} hours', {count}"
            f" FROM post WHERE text = '{text}'"
        )


def three_posts(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")
    for text in ("Старый", "Ровный", "Новый"):
        post_id(write(client, text))
    logout(client)
    database.fetch("UPDATE post SET created_at = now() - interval '60 days' WHERE text <> 'Новый'")


def test_what_grows_now_is_above_the_old_and_famous(client: TestClient, database: Database) -> None:
    three_posts(client, database)
    database.fetch("UPDATE post SET view_count = 90000, like_count = 5000 WHERE text = 'Старый'")
    # The same few views every day against a post that takes off.
    attention(database, "Ровный", *[(20, 24 * day + 3) for day in range(7)])
    attention(database, "Новый", (4, 0), (12, 5))

    worker(database, recount=True)

    found = trends(database)
    assert found["Старый"] == (0, None)
    assert found["Новый"][0] > found["Ровный"][0] > 0


def test_an_old_dish_may_become_popular_again(client: TestClient, database: Database) -> None:
    three_posts(client, database)
    attention(database, "Старый", (1, 100), (30, 1))
    attention(database, "Ровный", *[(20, 24 * day + 3) for day in range(7)])

    worker(database, recount=True)

    found = trends(database)
    assert found["Старый"][0] > found["Ровный"][0]


def test_it_is_said_whether_it_is_the_hour_the_day_or_the_week(
    client: TestClient, database: Database
) -> None:
    three_posts(client, database)
    attention(database, "Новый", (12, 0))
    attention(database, "Ровный", (25, 10))
    attention(database, "Старый", (45, 90))

    worker(database, recount=True)

    assert {text: label for text, (_, label) in trends(database).items()} == {
        "Новый": "hour", "Ровный": "day", "Старый": "week",
    }  # fmt: skip
    database.fetch("UPDATE view_hour SET hour = hour - interval '8 days'")
    worker(database, recount=True)
    assert set(trends(database).values()) == {(0, None)}
    assert database.fetch("SELECT * FROM view_hour") == []


def test_the_author_and_one_talkative_reader_do_not_make_a_trend(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    login(client, "cook@example.com")
    post(client, f"/recipe/{slug}/like")
    post(client, f"/recipe/{slug}/comments", text="Моё лучшее")
    worker(database, recount=True)
    assert recipe(database)["trend_score"] == 0
    logout(client)

    sign_up(client, database, "anna@example.com")
    post(client, f"/recipe/{slug}/comments", text="Вкусно")
    worker(database, recount=True)
    once = recipe(database)["trend_score"]
    for n in range(4):
        post(client, f"/recipe/{slug}/comments", text=f"И ещё {n}")
    worker(database, recount=True)
    assert recipe(database)["trend_score"] == pytest.approx(once, rel=0.01) and once > 0

    # To cook it says more than to like it.
    post(client, f"/cooked/{slug}/add")
    worker(database, recount=True)
    assert recipe(database)["trend_score"] > 2 * once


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
