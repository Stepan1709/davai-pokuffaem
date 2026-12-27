from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import event
from sqlalchemy.engine import Engine

from davai_pokuffaem.shopping import service

from .conftest import Database
from .forms import login, logout
from .test_awards import user_id
from .test_boards import add, become, create, item_of, person
from .test_catalog import make, shelf
from .test_follows import post
from .test_shopping import page as own_page
from .test_shopping import slug_of

pytestmark = pytest.mark.integration


@pytest.fixture
def board(client: TestClient, database: Database) -> int:
    """Anna's board with a porridge and a soup, Boris is on it; Anna is signed in."""
    shelf(client, database)
    porridge = make(client, database, "Каша", [{"name": "Рис", "qty": "100"}])
    soup = make(
        client, database, "Суп", [{"name": "Рис", "qty": "200"}, {"name": "Капуста", "qty": "500"}]
    )
    make(client, database, "Салат", [{"name": "Капуста", "qty": "300"}])
    logout(client)
    for handle in ("vera", "boris", "anna"):
        person(client, database, handle)
        if handle != "anna":
            logout(client)
    board_id = create(client)
    database.fetch(
        "INSERT INTO board_member (board_id, user_id, status)"
        f" VALUES ({board_id}, {user_id(database, 'boris')}, 'active')"
    )
    for address in (porridge, soup):
        assert add(client, board_id, slug_of(address)).status_code == 200
    return board_id


def act(client: TestClient, board_id: int, action: str, **fields: str) -> Response:
    return post(client, f"/boards/{board_id}/shopping/{action}", **fields)


def collect(client: TestClient, board_id: int, servings: str = "") -> None:
    reply = act(client, board_id, "collect", servings=servings)
    assert reply.status_code == 200, reply.text


def page(client: TestClient, board_id: int) -> dict[str, Any]:
    reply = client.get(f"/boards/{board_id}/shopping")
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def rows(client: TestClient, board_id: int, part: str = "to_buy") -> dict[str, str]:
    return {row["name"]: row["amount"] for row in page(client, board_id)["shopping"][part]}


def key(client: TestClient, board_id: int, name: str, part: str = "to_buy") -> str:
    found = page(client, board_id)["shopping"][part]
    return next(row["key"] for row in found if row["name"] == name)  # type: ignore[no-any-return]


def salad(database: Database) -> str:
    [row] = database.fetch(
        "SELECT r.slug FROM recipe r JOIN recipe_revision v ON v.id = r.published_revision_id"
        " WHERE v.title = 'Салат'"
    )
    return str(row["slug"])


def test_one_list_of_all_the_dishes_by_any_member(
    client: TestClient, database: Database, board: int
) -> None:
    assert page(client, board)["missing"] == 2
    become(client, "boris")
    collect(client, board)

    assert rows(client, board) == {"Рис": "300 г", "Капуста": "500 г"}
    seen = page(client, board)
    assert seen["title"] == "Новогодний стол" and seen["missing"] == 0
    assert [r["title"] for r in seen["shopping"]["recipes"]] == ["Каша", "Суп"]
    become(client, "anna")
    assert rows(client, board) == {"Рис": "300 г", "Капуста": "500 г"}
    # Nobody's own list is touched.
    assert own_page(client) == {"to_buy": [], "bought": [], "recipes": []}


def test_what_one_buys_everyone_sees(client: TestClient, database: Database, board: int) -> None:
    collect(client, board)
    become(client, "boris")
    rice = key(client, board, "Рис")
    assert act(client, board, "mark", key=rice, bought="1").status_code == 200

    become(client, "anna")
    assert rows(client, board) == {"Капуста": "500 г"}
    assert rows(client, board, "bought") == {"Рис": "300 г"}
    act(client, board, "mark", key=rice, bought="0")
    assert rows(client, board, "bought") == {}


def test_collecting_again_adds_only_what_is_new(
    client: TestClient, database: Database, board: int
) -> None:
    collect(client, board)
    act(client, board, "mark", key=key(client, board, "Рис"), bought="1")
    # Tidied away, but not forgotten: it must not be bought twice.
    act(client, board, "clear", what="bought")
    add(client, board, salad(database))
    assert page(client, board)["missing"] == 1

    collect(client, board)

    assert rows(client, board) == {"Капуста": "800 г"}
    act(client, board, "clear", what="all")
    assert page(client, board)["missing"] == 3
    collect(client, board)
    assert rows(client, board) == {"Рис": "300 г", "Капуста": "800 г"}


def test_for_as_many_servings_as_are_wanted(
    client: TestClient, database: Database, board: int
) -> None:
    collect(client, board, servings="6")

    assert rows(client, board) == {"Рис": "900 г", "Капуста": "1,5 кг"}
    assert {r["servings"] for r in page(client, board)["shopping"]["recipes"]} == {6}


def test_a_dish_taken_off_the_board_leaves_the_list(
    client: TestClient, database: Database, board: int
) -> None:
    collect(client, board)
    act(client, board, "mark", key=key(client, board, "Капуста"), bought="1")
    item = item_of(client, board, "Суп")["id"]

    assert post(client, f"/boards/{board}/items/{item}/remove").status_code == 200

    # What is bought already stays bought.
    assert rows(client, board) == {"Рис": "100 г"}
    assert rows(client, board, "bought") == {"Капуста": "500 г"}


def test_own_lines_and_taking_things_out(
    client: TestClient, database: Database, board: int
) -> None:
    collect(client, board)
    become(client, "boris")
    assert act(client, board, "own", name="Салфетки").status_code == 200
    assert act(client, board, "own", name=" ").status_code == 422
    become(client, "anna")
    assert rows(client, board)["Салфетки"] == ""
    act(client, board, "drop", key=key(client, board, "Салфетки"), bought="0")
    [soup] = [r["slug"] for r in page(client, board)["shopping"]["recipes"] if r["title"] == "Суп"]
    assert act(client, board, "remove", slug=soup).status_code == 200
    assert rows(client, board) == {"Рис": "100 г"}


def test_the_list_is_for_the_people_on_the_board(
    client: TestClient, database: Database, board: int
) -> None:
    collect(client, board)
    post(client, f"/boards/{board}/open", on="1")
    rice = key(client, board, "Рис")
    mine = create(client, "Другая")
    # A line of one list is not reached through another, nor through one's own.
    act(client, mine, "mark", key=rice, bought="1")
    post(client, "/my/shopping/mark", key=rice, bought="1")
    post(client, "/my/shopping/clear", what="all")
    assert rows(client, board)["Рис"] == "300 г"

    become(client, "vera")
    assert client.get(f"/boards/{board}/shopping").status_code == 404
    for action in ("collect", "own", "mark", "drop", "clear", "remove"):
        reply = act(client, board, action, key=rice, bought="1", name="x", what="all")
        assert reply.status_code == 404, action
    logout(client)
    assert client.get(f"/boards/{board}/shopping").status_code == 403


def test_a_recipe_not_shown_to_the_collector_waits_for_who_sees_it(
    client: TestClient, database: Database, board: int
) -> None:
    anna = user_id(database, "anna")
    database.fetch(
        f"UPDATE recipe SET author_id = {anna}, visibility = 'followers' FROM recipe_revision v"
        " WHERE v.id = published_revision_id AND v.title = 'Каша'"
    )
    become(client, "boris")
    assert page(client, board)["missing"] == 1
    collect(client, board)
    assert rows(client, board)["Рис"] == "200 г"

    become(client, "anna")
    assert page(client, board)["missing"] == 1
    collect(client, board)
    become(client, "boris")
    reply = client.get(f"/boards/{board}/shopping")
    assert rows(client, board)["Рис"] == "300 г" and "Каша" not in reply.text


def test_the_list_goes_with_the_board_and_not_with_a_person(
    client: TestClient, database: Database, board: int
) -> None:
    become(client, "boris")
    collect(client, board)
    post(client, "/profile/delete", confirm="on")
    login(client, "anna@example.com")
    assert rows(client, board) == {"Рис": "300 г", "Капуста": "500 г"}
    post(client, f"/boards/{board}/delete", confirm="on")
    assert database.fetch("SELECT 1 FROM shopping_line") == []
    assert database.fetch("SELECT 1 FROM shopping_recipe") == []


def test_the_list_of_a_board_has_a_limit(
    client: TestClient, database: Database, board: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MAX_BOARD_LINES", 2)
    reply = act(client, board, "collect")
    assert reply.status_code == 422 and "2" in reply.json()["error"]
    # All or nothing: half a feast would go unnoticed.
    assert rows(client, board) == {}


def test_many_dishes_are_collected_at_once(
    client: TestClient, database: Database, board: int
) -> None:
    cook = user_id(database, "anna")
    database.fetch(
        "WITH r AS (INSERT INTO recipe (author_id, slug)"
        f" SELECT {cook}, 'many-' || n FROM generate_series(1, 60) n RETURNING id),"
        " v AS (INSERT INTO recipe_revision (recipe_id, number, status, title, servings)"
        " SELECT id, 1, 'published', 'Блюдо', 2 FROM r RETURNING id, recipe_id), l AS"
        " (INSERT INTO recipe_ingredient (revision_id, position, ingredient_id, quantity, unit_id,"
        " grams, line_key) SELECT v.id, 0, i.id, q.much, u.id, q.much, gen_random_uuid()"
        " FROM v, ingredient i, unit u, (VALUES (100), (NULL)) q (much)"
        " WHERE i.name = 'Рис' AND u.code = 'g')"
        f" INSERT INTO board_recipe (board_id, recipe_id) SELECT {board}, id FROM r"
    )
    database.fetch(
        "UPDATE recipe r SET published_revision_id = v.id FROM recipe_revision v"
        " WHERE v.recipe_id = r.id AND r.published_revision_id IS NULL"
    )
    asked = []
    count = lambda *_: asked.append(1)  # noqa: E731
    event.listen(Engine, "before_cursor_execute", count)
    try:
        collect(client, board)
    finally:
        event.remove(Engine, "before_cursor_execute", count)

    assert rows(client, board)["Рис"] == "6,3 кг"
    # As many questions to the database as for two dishes.
    assert len(asked) < 30
