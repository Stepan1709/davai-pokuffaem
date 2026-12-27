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
    recipe = page.json()["recipe"]
    assert page.json()["slug"] == slug
    assert [(step["text"], step["seconds"]) for step in recipe["steps"]] == [("Смешать.", 600)]
    assert {line["name"] for line in recipe["lines"]} == {"Рис", "Грецкий орех"}
    assert page.json()["verdict"] is None


def test_ingredients_are_recounted_for_other_servings(
    client: TestClient, database: Database
) -> None:
    slug = porridge(client, database)

    doubled = client.get(f"/cook/{slug}?servings=4").json()["recipe"]

    assert doubled["servings"] == 4
    assert {(line["name"], line["quantity"], line["unit"]) for line in doubled["lines"]} == {
        ("Рис", "200", "г"),
        ("Грецкий орех", "100", "г"),
    }


def test_cooking_page_warns_the_user_it_does_not_suit(
    client: TestClient, database: Database
) -> None:
    slug = porridge(client, database)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["nuts"])

    page = client.get(f"/cook/{slug}")

    problems = page.json()["verdict"]["problems"]
    assert [p["line"] for p in problems] == ["Грецкий орех"]
    assert "private" in page.headers["cache-control"]


def test_there_is_no_cooking_page_for_a_missing_or_hidden_recipe(
    client: TestClient, database: Database
) -> None:
    slug = porridge(client, database)

    assert client.get("/cook/net-takogo").status_code == 404
    database.fetch("UPDATE recipe SET hidden = true")
    assert client.get(f"/cook/{slug}").status_code == 404
