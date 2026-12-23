import json

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import logout
from .test_catalog import make, shelf
from .test_follows import post
from .test_ingredients import sign_up

pytestmark = pytest.mark.integration

PAGE = "/my/shopping"


def slug_of(address: str) -> str:
    return address.split("/")[2]


def reader(client: TestClient, database: Database) -> None:
    logout(client)
    sign_up(client, database, "reader@example.com")


def add(client: TestClient, slug: str, servings: str = "2"):  # type: ignore[no-untyped-def]
    return post(client, f"{PAGE}/recipe/{slug}/add", servings=servings)


def page(client: TestClient) -> dict:  # type: ignore[type-arg]
    return client.get(PAGE).json()["shopping"]  # type: ignore[no-any-return]


def rows(client: TestClient, part: str = "to_buy") -> dict[str, str]:
    return {row["name"]: row["amount"] for row in page(client)[part]}


def key(client: TestClient, name: str, part: str = "to_buy") -> str:
    return next(r["key"] for r in page(client)[part] if r["name"] == name)  # type: ignore[no-any-return]


def mark(client: TestClient, name: str, bought: bool = True) -> None:
    part = "to_buy" if bought else "bought"
    reply = post(client, f"{PAGE}/mark", key=key(client, name, part), bought="1" if bought else "0")
    assert reply.status_code == 200, reply.text


def two_recipes(client: TestClient, database: Database) -> tuple[str, str]:
    shelf(client, database)
    porridge = make(client, database, "Каша", [{"name": "Рис", "qty": "100"}])
    soup = make(
        client,
        database,
        "Суп",
        [
            {"name": "Рис", "qty": "200"},
            {"name": "Капуста", "qty": "1", "unit": "kg"},
            {"name": "Свекла", "qty": ""},
        ],
    )
    reader(client, database)
    return slug_of(porridge), slug_of(soup)


def test_products_of_recipes_are_summed(client: TestClient, database: Database) -> None:
    porridge, soup = two_recipes(client, database)

    assert add(client, porridge).status_code == 200
    assert rows(client) == {"Рис": "100 г"}
    add(client, soup)

    assert rows(client) == {"Рис": "300 г", "Капуста": "1 кг", "Свекла": "по вкусу"}
    rice = page(client)["to_buy"][0]
    assert rice["recipes"] == ["Каша", "Суп"]
    assert [(r["title"], r["servings"]) for r in page(client)["recipes"]] == [
        ("Каша", 2),
        ("Суп", 2),
    ]


def test_the_number_of_servings_counts_and_replaces_the_former(
    client: TestClient, database: Database
) -> None:
    porridge, _ = two_recipes(client, database)
    assert client.get(f"/recipe/{porridge}/").json()["shopping"] is None

    add(client, porridge, "4")
    add(client, porridge, "4")
    assert rows(client) == {"Рис": "200 г"}
    assert client.get(f"/recipe/{porridge}/").json()["shopping"] == 4

    add(client, porridge, "10")
    assert rows(client) == {"Рис": "500 г"}
    # Nonsense falls back to what the recipe is written for.
    add(client, porridge, "-5")
    assert rows(client) == {"Рис": "100 г"}


def test_different_measures_meet_in_grams(client: TestClient, database: Database) -> None:
    shelf(client, database)
    database.fetch(
        "INSERT INTO ingredient_unit (ingredient_id, unit_id, grams)"
        " SELECT i.id, u.id, 160 FROM ingredient i, unit u WHERE i.name = 'Мука' AND u.code = 'cup'"
    )
    cup = make(client, database, "Блины", [{"name": "Мука", "qty": "2", "unit": "cup"}])
    grams = make(client, database, "Хлеб", [{"name": "Мука", "qty": "180"}])
    reader(client, database)

    add(client, slug_of(cup))
    assert rows(client) == {"Мука": "2 стакан (≈ 320 г)"}
    add(client, slug_of(grams))
    assert rows(client) == {"Мука": "≈ 500 г"}


def test_bought_goes_aside_and_more_of_it_is_asked_for_again(
    client: TestClient, database: Database
) -> None:
    porridge, soup = two_recipes(client, database)
    add(client, porridge)
    mark(client, "Рис")
    assert rows(client) == {} and rows(client, "bought") == {"Рис": "100 г"}
    # All of it is bought: the recipe can be asked for anew.
    assert client.get(f"/recipe/{porridge}/").json()["shopping"] is None

    add(client, soup)
    assert rows(client)["Рис"] == "200 г" and rows(client, "bought") == {"Рис": "100 г"}
    mark(client, "Рис")
    assert rows(client, "bought") == {"Рис": "300 г"}
    mark(client, "Рис", bought=False)
    assert rows(client)["Рис"] == "300 г"

    mark(client, "Капуста")
    post(client, f"{PAGE}/clear", what="bought")
    assert rows(client, "bought") == {} and "Капуста" not in rows(client)
    post(client, f"{PAGE}/clear", what="all")
    assert page(client) == {"to_buy": [], "bought": [], "recipes": []}


def test_a_recipe_leaves_with_its_products_only(client: TestClient, database: Database) -> None:
    porridge, soup = two_recipes(client, database)
    add(client, porridge)
    add(client, soup)

    assert post(client, f"{PAGE}/recipe/{soup}/remove").status_code == 200
    assert rows(client) == {"Рис": "100 г"}
    # The last product dropped by hand takes the recipe with it.
    post(client, f"{PAGE}/drop", key=key(client, "Рис"), bought="0")
    assert page(client) == {"to_buy": [], "bought": [], "recipes": []}


def test_own_lines(client: TestClient, database: Database) -> None:
    sign_up(client, database, "reader@example.com")
    assert post(client, f"{PAGE}/own", name="  Бумажные   полотенца ").status_code == 200
    assert post(client, f"{PAGE}/own", name="Хлеб").status_code == 200
    assert post(client, f"{PAGE}/own", name="   ").status_code == 422
    assert post(client, f"{PAGE}/own", name="я" * 101).status_code == 422

    assert list(rows(client)) == ["Бумажные полотенца", "Хлеб"]
    mark(client, "Хлеб")
    assert list(rows(client, "bought")) == ["Хлеб"]


def test_the_list_has_a_limit(client: TestClient, database: Database) -> None:
    porridge, _ = two_recipes(client, database)
    database.fetch(
        "INSERT INTO shopping_line (user_id, name)"
        " SELECT u.id, 'x' || n FROM \"user\" u, generate_series(1, 300) n"
        " WHERE u.email = 'reader@example.com'"
    )
    assert post(client, f"{PAGE}/own", name="Хлеб").status_code == 422
    assert add(client, porridge).status_code == 422
    assert len(rows(client)) == 300


def test_everyone_has_their_own_list(client: TestClient, database: Database) -> None:
    porridge, _ = two_recipes(client, database)
    add(client, porridge)
    post(client, f"{PAGE}/own", name="Хлеб")
    foreign = key(client, "Хлеб")
    logout(client)
    assert client.get(PAGE).status_code in (401, 403)

    sign_up(client, database, "other@example.com")
    assert rows(client) == {}
    post(client, f"{PAGE}/mark", key=foreign, bought="1")
    post(client, f"{PAGE}/drop", key=foreign, bought="0")
    assert post(client, f"{PAGE}/mark", key="nonsense", bought="1").status_code == 422
    post(client, f"{PAGE}/clear", what="all")
    assert len(database.fetch("SELECT 1 FROM shopping_line WHERE NOT bought")) == 2


def test_only_recipes_one_may_see(client: TestClient, database: Database) -> None:
    porridge, soup = two_recipes(client, database)
    add(client, porridge)
    database.fetch("UPDATE recipe SET hidden = true")

    assert add(client, soup).status_code == 404
    # What was put there stays, but the hidden recipe is not named.
    [listed] = page(client)["recipes"]
    assert listed["title"] is None
    assert rows(client) == {"Рис": "100 г"} and page(client)["to_buy"][0]["recipes"] == []
    assert post(client, f"{PAGE}/recipe/{porridge}/remove").status_code == 200
    assert rows(client) == {}


def test_a_confirmed_account_is_needed_to_add(client: TestClient, database: Database) -> None:
    porridge, _ = two_recipes(client, database)
    database.fetch("UPDATE \"user\" SET email_confirmed_at = NULL WHERE email LIKE 'reader%'")
    assert add(client, porridge).status_code == 403
    assert post(client, f"{PAGE}/own", name="Хлеб").status_code == 403


def test_the_list_is_exported_and_leaves_with_the_account(
    client: TestClient, database: Database
) -> None:
    porridge, _ = two_recipes(client, database)
    add(client, porridge)
    post(client, f"{PAGE}/own", name="Хлеб")

    exported = json.loads(client.get("/profile/export").text)["shopping"]

    assert exported == [
        {"name": "Рис", "amount": "100 г", "bought": False},
        {"name": "Хлеб", "amount": "", "bought": False},
    ]
    database.fetch("DELETE FROM \"user\" WHERE email = 'reader@example.com'")
    assert database.fetch("SELECT 1 FROM shopping_line") == []
