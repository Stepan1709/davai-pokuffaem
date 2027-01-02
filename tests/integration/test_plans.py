import random
from collections.abc import Callable
from datetime import date, timedelta
from itertools import pairwise
from typing import Any

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.plans import service

from .conftest import Database
from .forms import logout
from .test_awards import user_id
from .test_boards import become, person
from .test_follows import post
from .test_for_you import RUSSIAN, kitchen, made_anew  # noqa: F401 - a fixture for all
from .test_match import allergy, fond_of_italy, slug_of
from .test_shopping import rows

pytestmark = pytest.mark.integration

MONDAY = date(2027, 3, 1)
Turn = Callable[[int], None]


@pytest.fixture(autouse=True)
def turn(monkeypatch: pytest.MonkeyPatch) -> Turn:
    """It is Wednesday, the 3rd of March 2027; a test may turn to another day."""

    def to(day: int) -> None:
        on = MONDAY + timedelta(days=day)
        monkeypatch.setattr(service, "today", lambda: on)

    to(2)
    return to


def on(day: int) -> str:
    return (MONDAY + timedelta(days=day)).isoformat()


def plan(client: TestClient, week: int = 0) -> dict[str, Any]:
    reply = client.get("/my/plan", params={"week": on(7 * week)})
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def dishes(client: TestClient, week: int = 0) -> list[tuple[int, str, int]]:
    """(number of the day, title, servings)."""
    return [
        (n, dish["card"]["title"], dish["servings"])
        for n, day in enumerate(plan(client, week)["days"])
        for dish in day["dishes"]
    ]


def add(client: TestClient, database: Database, title: str, day: int, servings: str = "2") -> None:
    reply = post(
        client, "/my/plan/add", slug=slug_of(database, title), day=on(day), servings=servings
    )
    assert reply.status_code == 200, reply.text


def first_id(client: TestClient) -> int:
    return next(d["id"] for day in plan(client)["days"] for d in day["dishes"])  # type: ignore[no-any-return]


def press(client: TestClient, what: str, week: int = 0) -> int:
    reply = post(client, f"/my/plan/{what}", week=on(7 * week))
    assert reply.status_code == 200, reply.text
    return next(iter(reply.json().values()))  # type: ignore[no-any-return]


@pytest.fixture
def anna(client: TestClient, database: Database) -> dict[str, int]:
    known = kitchen(client, database)
    person(client, database, "anna")
    return known


def test_dishes_are_put_on_days_moved_and_taken_away(
    client: TestClient, database: Database, anna: dict[str, int]
) -> None:
    add(client, database, "Щи", 2)
    add(client, database, "Борщ", 2, "4")
    add(client, database, "Щи", 8)
    assert dishes(client) == [(2, "Щи", 2), (2, "Борщ", 4)]
    assert dishes(client, 1) == [(1, "Щи", 2)]
    # The same recipe on the same day is one dish with other servings.
    add(client, database, "Щи", 2, "3")
    assert dishes(client)[0] == (2, "Щи", 3)

    dish = first_id(client)
    assert post(client, f"/my/plan/dishes/{dish}/edit", day=on(4), servings="5").status_code == 200
    assert dishes(client) == [(2, "Борщ", 4), (4, "Щи", 5)]
    taken = post(client, f"/my/plan/dishes/{dish}/edit", day=on(8), servings="5")
    assert taken.status_code == 422 and "уже стоит" in taken.json()["error"]
    assert post(client, f"/my/plan/dishes/{dish}/remove").status_code == 200
    assert dishes(client) == [(2, "Борщ", 4)]


def test_days_servings_and_recipes_are_checked(
    client: TestClient, database: Database, anna: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    slug = slug_of(database, "Щи")
    for wrong in (
        {"day": on(1)},
        {"day": on(14)},
        {"day": "завтра"},
        {"day": on(2), "servings": "0"},
        {"day": on(2), "servings": "101"},
        {"day": on(2), "slug": "net-takogo"},
    ):
        reply = post(client, "/my/plan/add", **{"slug": slug, **wrong})
        assert reply.status_code == 422 and reply.json()["error"], wrong
    monkeypatch.setattr(service, "MAX_DISHES", 1)
    add(client, database, "Щи", 2)
    full = post(client, "/my/plan/add", slug=slug_of(database, "Борщ"), day=on(2))
    assert full.status_code == 422 and "не больше 1" in full.json()["error"]


def test_the_plan_is_of_one_person_alone(
    client: TestClient, database: Database, anna: dict[str, int]
) -> None:
    add(client, database, "Щи", 2)
    dish = first_id(client)
    logout(client)
    assert client.get("/my/plan").status_code == 403
    person(client, database, "boris")
    assert dishes(client) == []
    assert post(client, f"/my/plan/dishes/{dish}/edit", servings="9").status_code == 404
    assert post(client, f"/my/plan/dishes/{dish}/remove").status_code == 404
    logout(client)
    become(client, "anna")
    assert dishes(client) == [(2, "Щи", 2)]
    days = client.get(f"/my/plan/days/{slug_of(database, 'Щи')}").json()["days"]
    assert days[0] == {"day": on(2), "dishes": 1, "has": True} and len(days) == 12
    assert client.get("/profile/export").json()["plan"] == [
        {"day": on(2), "recipe": slug_of(database, "Щи"), "servings": 2}
    ]


def test_a_recipe_that_was_hidden_since_is_not_told(
    client: TestClient, database: Database, anna: dict[str, int]
) -> None:
    add(client, database, "Щи", 2)
    database.fetch(f"UPDATE recipe SET hidden = true WHERE id = {anna['Щи']}")
    found = plan(client)
    assert found["days"][2]["dishes"][0]["card"] is None
    assert found["days"][2]["total"] == {} and found["to_buy"] == 0
    assert press(client, "collect") == 0 and rows(client) == {}


def test_products_are_collected_once(
    client: TestClient, database: Database, anna: dict[str, int], turn: Turn
) -> None:
    turn(0)
    add(client, database, "Борщ", 0)
    turn(2)
    # One dish on two days goes as one, for all the servings; what has passed is not bought.
    add(client, database, "Щи", 2, "2")
    add(client, database, "Щи", 4, "4")
    assert plan(client)["to_buy"] == 2
    usual = database.fetch(
        "SELECT v.servings FROM recipe r JOIN recipe_revision v ON v.id = r.published_revision_id"
        f" WHERE r.id = {anna['Щи']}"
    )[0]["servings"]

    press(client, "collect")
    assert rows(client) == {"Капуста": f"{100 * 6 // usual} г"}
    assert plan(client)["to_buy"] == 0

    # What was bought does not come back.
    database.fetch("DELETE FROM shopping_line")
    database.fetch("DELETE FROM shopping_recipe")
    press(client, "collect")
    assert rows(client) == {}
    # Two servings more: only they are to be bought.
    post(client, f"/my/plan/dishes/{first_id_of(client, 2)}/edit", servings="4")
    assert plan(client)["to_buy"] == 1
    press(client, "collect")
    assert rows(client) == {"Капуста": f"{100 * 2 // usual} г"}


def first_id_of(client: TestClient, day: int) -> int:
    return plan(client)["days"][day]["dishes"][0]["id"]  # type: ignore[no-any-return]


def test_the_week_before_is_repeated_from_today_on(
    client: TestClient, database: Database, anna: dict[str, int], turn: Turn
) -> None:
    turn(0)
    add(client, database, "Щи", 0)
    add(client, database, "Борщ", 3, "4")
    add(client, database, "Окрошка", 5)
    add(client, database, "Борщ", 10)
    turn(8)
    assert plan(client, 1)["can_copy"] is True

    # Monday has passed, the soup of Thursday is there already.
    assert press(client, "copy", 1) == 1
    assert dishes(client, 1) == [(3, "Борщ", 2), (5, "Окрошка", 2)]
    assert press(client, "copy", 1) == 0
    # A week that is over is only looked at.
    past = plan(client, 0)
    assert past["can_copy"] is False and past["can_fill"] is False
    assert press(client, "fill", 0) == 0 and press(client, "collect", 0) == 0


def all_are(database: Database, kind: str) -> None:
    database.fetch(
        "UPDATE recipe_search SET total_minutes = 40, dish_type_id = d.id"
        f" FROM dish_type d WHERE d.code = '{kind}'"
    )


def test_empty_days_are_filled_by_the_taste(
    client: TestClient, database: Database, anna: dict[str, int], turn: Turn
) -> None:
    all_are(database, "dessert")
    assert press(client, "fill") == 0
    all_are(database, "dinner")
    fond_of_italy(client, database)
    allergy(database, "anna", "Рис")
    # Cooked lately and planned already: neither comes again.
    database.fetch(
        "INSERT INTO cooked (user_id, recipe_id, cooked_at)"
        f" VALUES ({user_id(database, 'anna')}, {anna['Лазанья']}, '2027-02-25 12:00+03')"
    )
    add(client, database, "Щи", 3)

    filled = press(client, "fill")

    found = dishes(client)
    assert found[1] == (3, "Щи", 2)
    titles = [title for _, title, _ in found]
    assert filled == 3 and len(titles) == len(set(titles)) == 4
    assert "Ризотто" not in titles and "Лазанья" not in titles
    # Only from today on, a dish a day.
    assert [day for day, _, _ in found] == [2, 3, 4, 5]


def test_cuisines_take_turns(
    client: TestClient, database: Database, anna: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    all_are(database, "dinner")
    monkeypatch.setattr(random.Random, "choice", lambda _, of: of[0])
    assert press(client, "fill", 1) == 6
    russian = [title in RUSSIAN for _, title, _ in dishes(client, 1)]
    assert all(one != other for one, other in pairwise(russian))


def test_the_day_is_summed_beside_the_goals_with_consent_alone(
    client: TestClient, database: Database, anna: dict[str, int]
) -> None:
    add(client, database, "Щи", 2, "2")
    add(client, database, "Борщ", 2, "6")
    kcal = sum(
        row["kcal"]
        for row in database.fetch(
            f"SELECT kcal FROM recipe_search WHERE recipe_id IN ({anna['Щи']}, {anna['Борщ']})"
        )
    )
    found = plan(client)
    assert found["days"][2]["total"]["kcal"] == round(kcal) and found["goals"] == {}
    allergy(database, "anna", "Свекла")
    found = plan(client)
    assert found["goals"] == {"kcal": 2000}
    assert [bool(d["card"]["problems"]) for d in found["days"][2]["dishes"]] == [False, True]
    database.fetch("UPDATE consent SET revoked_at = now() WHERE kind = 'health_data'")
    assert plan(client)["goals"] == {}


def test_a_dish_cooked_once_is_done_on_one_day(
    client: TestClient, database: Database, anna: dict[str, int]
) -> None:
    add(client, database, "Щи", 2)
    add(client, database, "Щи", 4)
    database.fetch(
        "INSERT INTO cooked (user_id, recipe_id, cooked_at)"
        f" VALUES ({user_id(database, 'anna')}, {anna['Щи']}, '2027-03-03 19:00+03')"
    )
    days = plan(client)["days"]
    assert [days[n]["dishes"][0]["cooked"] for n in (2, 4)] == [True, False]
