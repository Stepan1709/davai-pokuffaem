import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.challenges import service
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import login, logout
from .test_catalog import make, shelf
from .test_follows import post
from .test_ingredients import run, sign_up
from .test_people import settings as edit_profile
from .test_posts import post_id, write
from .test_substitutions import lines

pytestmark = pytest.mark.integration

ADMIN = "/admin/challenges"


def day(shift: int) -> str:
    return (datetime.now(ZONE).date() + timedelta(days=shift)).isoformat()


def launch(client: TestClient, **fields: str):  # type: ignore[no-untyped-def]
    """Save a challenge as the administrator, who must be signed in."""
    data = {
        "title": "Пять новых блюд",
        "description": "Готовим и показываем.",
        "badge": "apple",
        "goal": "personal",
        "target": "2",
        "starts": day(-1),
        "ends": day(5),
    } | fields
    return post(client, ADMIN, **data)


def challenge(client: TestClient, database: Database, **fields: str) -> int:
    """An administrator starts a challenge and leaves."""
    logout(client)
    if database.fetch("SELECT 1 FROM \"user\" WHERE email = 'boss@example.com'"):
        login(client, "boss@example.com")
    else:
        sign_up(client, database, "boss@example.com", "admin")
    response = launch(client, **fields)
    assert response.status_code == 303, response.text
    logout(client)
    [row] = database.fetch("SELECT max(id) AS id FROM challenge")
    return int(row["id"])


def dishes(client: TestClient, database: Database) -> dict[str, str]:
    """Three published recipes: name -> address."""
    shelf(client, database)
    rows = {
        "Каша": lines(("Рис", "100")),
        "Плов": lines(("Рис", "100"), ("Курица", "200")),
        "Борщ": lines(("Свекла", "200"), ("Капуста", "100")),
    }
    return {title: make(client, database, title, r).split("/")[2] for title, r in rows.items()}


def reader(client: TestClient, database: Database, handle: str = "anna", **fields: str) -> None:
    logout(client)
    sign_up(client, database, f"{handle}@example.com")
    edit_profile(client, handle=handle, **fields)


def cook(client: TestClient, slug: str, photos: int = 1) -> int:
    return post_id(write(client, "Приготовила", photos=photos, recipe=slug))


def view(client: TestClient, number: int) -> dict:  # type: ignore[type-arg]
    response = client.get(f"/challenges/{number}")
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def mine(client: TestClient, number: int) -> int:
    found = view(client, number)["mine"]
    return found["dishes"] if found else 0


def recount(settings: Settings) -> None:
    run(settings, service.recount_all)


def end(database: Database, number: int) -> None:
    database.fetch(
        f"UPDATE challenge SET starts = starts - 10, ends = current_date - 2 WHERE id = {number}"
    )
    database.fetch("UPDATE post SET created_at = created_at - interval '5 days'")


def test_a_fitting_post_makes_one_a_participant(client: TestClient, database: Database) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database, mode="with", products="Рис")
    reader(client, database)
    assert view(client, number)["mine"] is None

    cook(client, recipes["Борщ"])
    cook(client, recipes["Каша"], photos=0)
    assert mine(client, number) == 0
    cook(client, recipes["Каша"])
    # The same recipe again adds nothing.
    cook(client, recipes["Каша"])
    assert mine(client, number) == 1

    cook(client, recipes["Плов"])
    found = view(client, number)
    assert found["mine"]["dishes"] == 2 and found["mine"]["done"] is True
    assert {d["title"] for d in found["counted"]} == {"Каша", "Плов"}
    assert {r["title"] for r in found["recipes"]} == {"Каша", "Плов"}


@pytest.mark.parametrize(
    ("fields", "fitting"),
    [
        ({"mode": "without", "products": "Рис"}, {"Борщ"}),
        ({"mode": "with", "products": "Курица\nСвекла"}, {"Плов", "Борщ"}),
        ({"mode": "only", "products": "Рис\nКурица"}, {"Каша", "Плов"}),
        ({"mode": "without", "tags": "poultry"}, {"Каша", "Борщ"}),
        ({"words": "борщ, каш"}, {"Каша", "Борщ"}),
        ({"cuisines": "italian"}, {"Каша"}),
        ({"dish_types": "dinner"}, {"Плов"}),
        ({}, {"Каша", "Плов", "Борщ"}),
    ],
)
def test_the_conditions(
    client: TestClient, database: Database, fields: dict[str, str], fitting: set[str]
) -> None:
    dishes(client, database)
    for title, column, table, code in (
        ("Каша", "cuisine_id", "cuisine", "italian"),
        ("Плов", "dish_type_id", "dish_type", "dinner"),
    ):
        database.fetch(
            f"UPDATE recipe_revision SET {column} = (SELECT id FROM {table} WHERE code = '{code}')"
            f" WHERE title = '{title}'"
        )
    number = challenge(client, database, **fields)

    found = view(client, number)

    assert {r["title"] for r in found["recipes"]} == fitting
    assert bool(found["rules"]) == bool(fields)


def test_products_count_with_their_kinds(client: TestClient, database: Database) -> None:
    dishes(client, database)
    database.fetch(
        "UPDATE ingredient SET parent_id = (SELECT id FROM ingredient WHERE name = 'Мука')"
        " WHERE name = 'Рис'"
    )
    number = challenge(client, database, mode="without", products="Мука")

    assert {r["title"] for r in view(client, number)["recipes"]} == {"Борщ"}


def test_only_recipes_everyone_sees_count(client: TestClient, database: Database) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database)
    login(client)
    database.fetch("UPDATE recipe SET visibility = 'followers'")

    cook(client, recipes["Каша"])

    assert mine(client, number) == 0 and view(client, number)["recipes"] == []


def test_the_badge_comes_at_once_with_one_notice_and_goes_with_the_post(
    client: TestClient, database: Database
) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database)
    reader(client, database)
    cook(client, recipes["Каша"])
    assert client.get("/u/anna").json()["badges"] == []
    last = cook(client, recipes["Плов"])
    cook(client, recipes["Борщ"])

    [badge] = client.get("/u/anna").json()["badges"]
    assert (badge["title"], badge["badge"], badge["id"]) == ("Пять новых блюд", "apple", number)
    told = database.fetch("SELECT text, link FROM notification WHERE text LIKE '%Пять новых блюд%'")
    assert len(told) == 1 and told[0]["link"] == f"/challenges/{number}"

    post(client, f"/p/{last}/delete")
    assert mine(client, number) == 2
    database.fetch("UPDATE challenge SET target = 3")
    cook(client, recipes["Борщ"])
    assert client.get("/u/anna").json()["badges"] == []


def test_leaders_are_those_who_cooked_most(client: TestClient, database: Database) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database, target="1")
    for handle, titles in (("anna", ["Каша"]), ("boris", ["Каша", "Плов"]), ("vera", ["Борщ"])):
        reader(client, database, handle)
        for title in titles:
            cook(client, recipes[title])

    found = view(client, number)

    # Vera did as much as Anna, but later.
    assert [(r["place"], r["face"]["handle"], r["dishes"]) for r in found["leaders"]] == [
        (1, "boris", 2),
        (2, "anna", 1),
        (3, "vera", 1),
    ]
    assert found["mine"]["place"] == 3 and found["people"] == 3


def test_a_closed_profile_shows_its_nickname_only(client: TestClient, database: Database) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database, target="1")
    reader(client, database, display_name="Анна Каренина", closed="on")
    cook(client, recipes["Каша"])
    assert view(client, number)["leaders"][0]["face"]["name"] == "Анна Каренина"
    logout(client)

    [row] = view(client, number)["leaders"]

    assert (
        row["face"]["name"] == "anna" and "Каренина" not in client.get(f"/challenges/{number}").text
    )
    # Badges are seen by everyone, even in a closed profile.
    assert len(client.get("/u/anna").json()["badges"]) == 1


def test_a_shared_goal_shows_the_total_alone(client: TestClient, database: Database) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database, goal="shared", target="2")
    reader(client, database)
    cook(client, recipes["Каша"])
    assert client.get("/u/anna").json()["badges"] == []
    reader(client, database, "boris")
    cook(client, recipes["Каша"])

    found = view(client, number)

    assert found["challenge"]["total"] == 2 and found["leaders"] == []
    # Everyone who added a dish gets the badge once the goal is reached.
    for handle in ("anna", "boris"):
        assert len(client.get(f"/u/{handle}").json()["badges"]) == 1


def test_a_finished_challenge_is_settled_for_good(
    client: TestClient, database: Database, settings: Settings
) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database, target="1")
    reader(client, database)
    written = cook(client, recipes["Каша"])
    end(database, number)
    recount(settings)
    assert database.fetch("SELECT settled_at FROM challenge")[0]["settled_at"] is not None

    post(client, f"/p/{written}/delete")
    recount(settings)

    assert len(client.get("/u/anna").json()["badges"]) == 1 and mine(client, number) == 1
    listed = client.get("/challenges").json()
    assert [c["id"] for c in listed["past"]] == [number] and listed["current"] == []


def test_the_worker_notices_what_moderators_and_authors_changed(
    client: TestClient, database: Database, settings: Settings
) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database, target="1")
    reader(client, database)
    cook(client, recipes["Каша"])
    database.fetch("UPDATE post SET hidden = true")

    recount(settings)

    assert view(client, number)["mine"] is None and client.get("/u/anna").json()["badges"] == []


def test_the_list_keeps_current_and_future_apart(client: TestClient, database: Database) -> None:
    now = challenge(client, database)
    later = challenge(client, database, title="Масленица", starts=day(3), ends=day(10))

    listed = client.get("/challenges").json()

    assert [c["id"] for c in listed["current"]] == [now]
    assert [c["id"] for c in listed["upcoming"]] == [later]
    assert [c["id"] for c in client.get("/feed").json()["challenges"]] == [now]
    assert client.get("/challenges/999").status_code == 404


def test_only_an_administrator_plans_challenges(client: TestClient, database: Database) -> None:
    sign_up(client, database, "reader@example.com")
    assert client.get(ADMIN).status_code == 403
    assert launch(client).status_code == 403
    assert database.fetch("SELECT 1 FROM challenge") == []


@pytest.mark.parametrize(
    "wrong",
    [
        {"title": ""},
        {"target": "0"},
        {"target": "много"},
        {"starts": "вчера"},
        {"starts": day(5), "ends": day(1)},
        {"starts": day(-9), "ends": day(-3)},
        {"badge": "skull"},
        {"mode": "with"},
        {"mode": "with", "products": "Единорог"},
    ],
)
def test_mistakes_in_the_form_are_named(
    client: TestClient, database: Database, wrong: dict[str, str]
) -> None:
    sign_up(client, database, "boss@example.com", "admin")

    response = launch(client, **wrong)

    assert response.status_code == 422 and response.json()["error"]
    assert database.fetch("SELECT 1 FROM challenge") == []


def test_an_administrator_corrects_and_deletes(client: TestClient, database: Database) -> None:
    recipes = dishes(client, database)
    number = challenge(client, database, target="1", mode="with", products="Рис")
    reader(client, database)
    cook(client, recipes["Каша"])
    logout(client)
    login(client, "boss@example.com")
    draft = client.get(f"{ADMIN}?edit={number}").json()["draft"]
    assert (draft["products"], draft["mode"], draft["target"]) == ("Рис", "with", "1")

    assert launch(client, id=str(number), target="1", words="борщ").status_code == 303
    # The new conditions apply at once: porridge does not count any more.
    assert view(client, number)["people"] == 0

    assert launch(client, id=str(number), target="1").status_code == 303
    assert view(client, number)["people"] == 1
    # Put off to a later day, it starts from nothing.
    launch(client, id=str(number), target="1", starts=day(2))
    assert view(client, number)["people"] == 0

    database.fetch("UPDATE challenge SET settled_at = now()")
    assert launch(client, id=str(number)).status_code == 422
    assert post(client, f"{ADMIN}/{number}/delete").status_code == 303
    assert client.get(f"/challenges/{number}").status_code == 404
    actions = [r["action"] for r in database.fetch("SELECT action FROM audit_log ORDER BY id")]
    assert actions[-5:] == ["challenge.created", *["challenge.updated"] * 3, "challenge.deleted"]


def test_results_are_exported(client: TestClient, database: Database) -> None:
    recipes = dishes(client, database)
    challenge(client, database, target="1")
    reader(client, database)
    cook(client, recipes["Каша"])

    exported = json.loads(client.get("/profile/export").text)["challenges"]

    assert exported == [{"title": "Пять новых блюд", "dishes": 1, "badge": True}]
