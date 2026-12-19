import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import logout
from .test_catalog import make, shelf
from .test_ingredients import sign_up
from .test_profiles import fill
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def porridge(client: TestClient, database: Database) -> str:
    shelf(client, database)
    address = make(client, database, "Ореховая каша", lines(("Рис", "100"), ("Грецкий орех", "50")))
    database.fetch("UPDATE recipe_step SET timer_seconds = 600")
    logout(client)
    return address.split("/")[2]


def test_cooking_page_has_the_steps_timers_and_ingredients(
    client: TestClient, database: Database
) -> None:
    slug = porridge(client, database)

    page = client.get(f"/cook/{slug}")

    assert page.status_code == 200
    assert 'class="cook-step"' in page.text and "Смешать." in page.text
    assert 'data-minutes="10"' in page.text
    assert "Грецкий орех" in page.text and 'type="checkbox"' in page.text
    assert "/static/cook.js" in page.text and "noindex" in page.text
    assert f'href="/cook/{slug}' in client.get(f"/recipe/{slug}/").text


def test_ingredients_are_recounted_for_other_servings(
    client: TestClient, database: Database
) -> None:
    slug = porridge(client, database)

    doubled = client.get(f"/cook/{slug}?servings=4").text

    assert "200 г" in doubled and "100 г" in doubled
    assert f'href="/cook/{slug}' in client.get(f"/recipe/{slug}/?servings=4").text
    assert "servings=4" in client.get(f"/recipe/{slug}/?servings=4").text


def test_cooking_page_warns_the_user_it_does_not_suit(
    client: TestClient, database: Database
) -> None:
    slug = porridge(client, database)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["nuts"])

    page = client.get(f"/cook/{slug}")

    assert "Вам не подходит" in page.text and "private" in page.headers["cache-control"]


def test_there_is_no_cooking_page_for_a_missing_or_hidden_recipe(
    client: TestClient, database: Database
) -> None:
    slug = porridge(client, database)

    assert client.get("/cook/net-takogo").status_code == 404
    database.fetch("UPDATE recipe SET hidden = true")
    assert client.get(f"/cook/{slug}").status_code == 404
