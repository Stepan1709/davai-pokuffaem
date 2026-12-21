import json

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, logout
from .test_catalog import make, shelf
from .test_ingredients import sign_up
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def recipe(client: TestClient, database: Database) -> str:
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    logout(client)
    return address.split("/")[2]


def add(client: TestClient, slug: str, page: str | None = None):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client, page or f"/recipe/{slug}/")}
    return client.post(f"/favorites/{slug}/add", data=data, follow_redirects=False)


def remove(client: TestClient, slug: str, back: str = "list"):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client, "/favorites"), "back": back}
    return client.post(f"/favorites/{slug}/remove", data=data, follow_redirects=False)


def rows(database: Database) -> list[dict]:  # type: ignore[type-arg]
    return [dict(r) for r in database.fetch("SELECT * FROM favorite")]


def test_recipe_is_added_and_removed_and_adding_twice_changes_nothing(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")

    assert add(client, slug).status_code == 303
    assert add(client, slug).status_code == 303
    assert len(rows(database)) == 1
    assert "Рисовая каша" in client.get("/favorites").text
    assert f'action="/favorites/{slug}/remove"' in client.get(f"/recipe/{slug}/").text

    assert remove(client, slug).status_code == 303
    assert remove(client, slug).status_code == 303
    assert rows(database) == [] and "Рисовая каша" not in client.get("/favorites").text


def test_the_list_is_private_to_its_owner(client: TestClient, database: Database) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    add(client, slug)
    logout(client)
    sign_up(client, database, "other@example.com")

    page = client.get("/favorites")

    assert "Рисовая каша" not in page.text and "private" in page.headers["cache-control"]
    # Another user cannot remove it either.
    remove(client, slug)
    assert len(rows(database)) == 1


def test_guest_is_offered_to_sign_in_instead(client: TestClient, database: Database) -> None:
    slug = recipe(client, database)

    page = client.get(f"/recipe/{slug}/")

    assert f"/favorites/{slug}/add" not in page.text and 'href="/auth/login"' in page.text
    assert client.get("/favorites").status_code == 403
    assert client.post(f"/favorites/{slug}/add").status_code in (403, 422)
    assert rows(database) == []


def test_a_hidden_recipe_stays_in_the_list_but_does_not_open(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    add(client, slug)

    database.fetch("UPDATE recipe SET hidden = true")
    page = client.get("/favorites").text

    assert "Рисовая каша" in page and f'href="/recipe/{slug}/"' not in page and "скрыт" in page
    assert client.get(f"/recipe/{slug}/").status_code == 404
    assert remove(client, slug).status_code == 303 and rows(database) == []


def test_only_published_recipes_can_be_added(client: TestClient, database: Database) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    database.fetch("UPDATE recipe SET hidden = true")

    assert add(client, slug, "/favorites").status_code == 404
    assert add(client, "net-takogo", "/favorites").status_code == 404
    assert rows(database) == []


def test_favorites_go_with_the_data_export_and_the_account(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    add(client, slug)

    exported = json.loads(client.get("/profile/export").text)

    assert exported["favorites"] == [slug]
    database.fetch('DELETE FROM "user"')
    assert rows(database) == []
