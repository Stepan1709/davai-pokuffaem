import pytest
from fastapi.testclient import TestClient
from redis import Redis
from redis.asyncio import Redis as AsyncRedis

from davai_pokuffaem.core import cache

from .conftest import Database
from .forms import login, logout
from .test_catalog import counted, make, search, seeded, shelf, titles
from .test_ingredients import sign_up
from .test_profiles import fill
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def test_repeated_catalog_request_is_answered_from_the_cache(
    client: TestClient, database: Database
) -> None:
    seeded(client, database)
    logout(client)
    first = titles(search(client, cuisine="russian"))

    # Only the version of the public data is read.
    assert counted(client, lambda: search(client, cuisine="russian")) == 1
    assert titles(search(client, cuisine="russian")) == first
    assert counted(client, lambda: search(client, cuisine="french")) > 1


def test_repeated_recipe_page_is_answered_from_the_cache(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    page = make(client, database, "Каша", lines(("Рис", "100")))
    logout(client)
    first = client.get(page).text

    assert counted(client, lambda: client.get(page)) == 1
    assert client.get(page).text == first
    assert counted(client, lambda: client.get(page + "?servings=8")) > 1


def test_publishing_and_hiding_reset_the_cached_list_and_page(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    page = make(client, database, "Каша", lines(("Рис", "100")))
    assert titles(search(client)) == ["Каша"]
    assert client.get(page).status_code == 200

    make(client, database, "Плов", lines(("Рис", "100")))
    assert titles(search(client)) == ["Плов", "Каша"]

    database.fetch("UPDATE recipe SET hidden = true WHERE slug IS NOT NULL")
    assert titles(search(client)) == []
    assert client.get(page).status_code == 404


def test_a_change_in_the_directory_resets_the_cached_page(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    page = make(client, database, "Каша", lines(("Рис", "100")))
    assert "Рис" in client.get(page).text

    database.fetch("UPDATE ingredient SET name = 'Рис басмати' WHERE name = 'Рис'")

    assert "Рис басмати" in client.get(page).text


def test_personal_lists_neither_read_nor_fill_the_shared_cache(
    client: TestClient, database: Database, redis: Redis
) -> None:
    seeded(client, database)
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["nuts"])

    assert "Ореховый пирог" not in titles(search(client))
    assert redis.keys("catalog:*") == []

    logout(client)
    assert "Ореховый пирог" in titles(search(client))
    login(client, email="reader@example.com")
    assert "Ореховый пирог" not in titles(search(client))


def test_signed_in_without_exclusions_shares_the_public_list(
    client: TestClient, database: Database, redis: Redis
) -> None:
    seeded(client, database)

    search(client)
    search(client, have="Рис")

    # The list is public and cached once; names typed by a signed-in user may be private.
    assert len(redis.keys("catalog:*")) == 1


def test_without_the_cache_server_the_data_is_still_loaded() -> None:
    import asyncio

    async def run() -> int:
        broken = AsyncRedis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)

        async def load() -> int:
            return 7

        try:
            return await cache.cached(broken, cache.adapter(int), "key", load)
        finally:
            await broken.aclose()

    assert asyncio.run(run()) == 7
