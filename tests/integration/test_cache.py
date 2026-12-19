from collections.abc import Callable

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
from .test_recipes import form, new_recipe, send
from .test_substitutions import lines, product, swap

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


def two_recipes(client: TestClient, database: Database) -> tuple[str, str]:
    """A cached guest's view of two pages and of the list; the cook is signed out."""
    shelf(client, database)
    porridge = make(client, database, "Каша", lines(("Рис", "100")))
    soup = make(client, database, "Щи", lines(("Капуста", "300")))
    logout(client)
    warm(client, porridge, soup)
    return porridge, soup


def warm(client: TestClient, *pages: str) -> None:
    for page in pages:
        client.get(page)
    search(client)


def is_cached(client: TestClient, request: Callable[[], object]) -> bool:
    """Only the versions are read from the database."""
    return counted(client, request) == 1


def test_a_change_of_one_recipe_keeps_the_pages_of_the_others(
    client: TestClient, database: Database
) -> None:
    porridge, soup = two_recipes(client, database)

    database.fetch("UPDATE recipe SET hidden = true WHERE slug LIKE 'kasha%'")

    assert client.get(porridge).status_code == 404
    assert is_cached(client, lambda: client.get(soup))
    assert titles(search(client)) == ["Щи"]


def test_a_change_of_a_product_resets_only_the_pages_that_use_it(
    client: TestClient, database: Database
) -> None:
    porridge, soup = two_recipes(client, database)

    database.fetch("UPDATE ingredient SET name = 'Рис басмати' WHERE name = 'Рис'")

    assert is_cached(client, lambda: client.get(soup))
    assert is_cached(client, lambda: search(client))
    assert "Рис басмати" in client.get(porridge).text


def test_what_a_guest_does_not_see_resets_nothing(client: TestClient, database: Database) -> None:
    porridge, soup = two_recipes(client, database)
    sign_up(client, database, "writer@example.com")
    draft = new_recipe(client)
    nuts = lines(("Мука", "200"), ("Грецкий орех", "100"))
    send(client, draft, form(database, nuts, ["Смешать."], **swap(1, name="Семечки")))
    product(database, "Новый продукт", status="pending")
    logout(client)

    assert is_cached(client, lambda: client.get(porridge))
    assert is_cached(client, lambda: client.get(soup))
    assert is_cached(client, lambda: search(client))


def test_a_new_publication_resets_the_lists_and_keeps_the_pages(
    client: TestClient, database: Database
) -> None:
    porridge, soup = two_recipes(client, database)
    sign_up(client, database, "writer@example.com")
    make(client, database, "Плов", lines(("Рис", "100")))
    logout(client)

    assert is_cached(client, lambda: client.get(porridge))
    assert is_cached(client, lambda: client.get(soup))
    assert titles(search(client)) == ["Плов", "Щи", "Каша"]


def test_lists_searched_by_product_names_are_not_kept(
    client: TestClient, database: Database, redis: Redis
) -> None:
    two_recipes(client, database)
    redis.flushdb()

    search(client, have="Рис")
    search(client, exclude="Рис")

    assert redis.keys("catalog:*") == []
