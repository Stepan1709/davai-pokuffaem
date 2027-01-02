import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import login, logout
from .test_catalog import make, shelf
from .test_follows import post
from .test_ingredients import sign_up
from .test_people import settings
from .test_posts import write
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def recipe(client: TestClient, database: Database, title: str = "Рисовая каша") -> str:
    shelf(client, database)
    address = make(client, database, title, lines(("Рис", "100")))
    logout(client)
    return address.split("/")[2]


def state(client: TestClient, slug: str) -> dict:  # type: ignore[type-arg]
    return client.get(f"/recipe/{slug}/").json()["cooked"]  # type: ignore[no-any-return]


def cook(client: TestClient, slug: str) -> dict:  # type: ignore[type-arg]
    reply = post(client, f"/cooked/{slug}/add")
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def age(database: Database, hours: float) -> None:
    """Let this many hours pass for every mark and post."""
    database.fetch(f"UPDATE cooked SET cooked_at = cooked_at - interval '{hours} hours'")
    database.fetch(f"UPDATE post SET created_at = created_at - interval '{hours} hours'")


def stats(client: TestClient, handle: str) -> dict | None:  # type: ignore[type-arg]
    return client.get(f"/u/{handle}").json()["cooking"]  # type: ignore[no-any-return]


def test_pressing_many_times_counts_once(client: TestClient, database: Database) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    assert state(client, slug) == {
        "recent": False,
        "until": None,
        "undo": False,
        "times": 0,
        "opinion": None,
        "placed": False,
        "shown": False,
    }

    answers = [cook(client, slug) for _ in range(3)]

    assert [a["times"] for a in answers] == [1, 1, 1] and answers[-1]["recent"] is True
    left = datetime.fromisoformat(answers[-1]["until"]) - datetime.now(UTC)
    assert timedelta(hours=11, minutes=58) < left <= timedelta(hours=12)
    assert len(database.fetch("SELECT 1 FROM cooked")) == 1
    assert client.get(f"/cook/{slug}").json()["cooked"] == state(client, slug)


def test_the_same_dish_counts_again_after_twelve_hours(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    cook(client, slug)

    age(database, 11.9)
    assert cook(client, slug)["times"] == 1

    age(database, 0.2)
    assert state(client, slug)["recent"] is False
    assert cook(client, slug)["times"] == 2


def test_only_the_last_mark_is_taken_back_and_not_later(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    cook(client, slug)
    age(database, 13)
    cook(client, slug)

    assert state(client, slug)["undo"] is True
    assert post(client, f"/cooked/{slug}/remove").json()["times"] == 1
    # The older one stays, however often it is asked.
    assert post(client, f"/cooked/{slug}/remove").json()["times"] == 1


def test_posts_count_by_the_same_rule(client: TestClient, database: Database) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    for number in range(3):
        write(client, f"Сварил кашу {number}", recipe=slug)
    # There is no mark to take back: the post itself says so.
    found = state(client, slug)
    assert (found["recent"], found["undo"], found["times"]) == (True, False, 1)
    assert cook(client, slug)["times"] == 1
    assert database.fetch("SELECT 1 FROM cooked") == []

    age(database, 13)
    assert cook(client, slug)["times"] == 2


def test_marks_need_a_confirmed_account(client: TestClient, database: Database) -> None:
    slug = recipe(client, database)
    assert "cooked" not in client.get(f"/recipe/{slug}/").json()
    assert client.post(f"/cooked/{slug}/add").status_code in (403, 422)

    sign_up(client, database, "reader@example.com")
    database.fetch("UPDATE \"user\" SET email_confirmed_at = NULL WHERE email LIKE 'reader%'")
    assert post(client, f"/cooked/{slug}/add").status_code == 403
    assert database.fetch("SELECT 1 FROM cooked") == []


def test_a_recipe_one_may_not_see_is_not_marked(client: TestClient, database: Database) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    database.fetch("UPDATE recipe SET hidden = true")

    assert post(client, f"/cooked/{slug}/add").status_code == 404
    assert post(client, "/cooked/no-such-recipe/add").status_code == 404
    assert database.fetch("SELECT 1 FROM cooked") == []


def test_marks_are_in_the_export_and_leave_with_the_account(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    cook(client, slug)
    [row] = database.fetch("SELECT cooked_at FROM cooked")

    exported = json.loads(client.get("/profile/export").text)

    assert exported["cooked"] == [{"recipe": slug, "cooked_at": row["cooked_at"].isoformat()}]
    database.fetch("DELETE FROM \"user\" WHERE email = 'reader@example.com'")
    assert database.fetch("SELECT 1 FROM cooked") == []


def test_a_profile_tells_what_the_person_cooks(client: TestClient, database: Database) -> None:
    porridge = recipe(client, database)
    login(client, "cook@example.com")
    soup = make(client, database, "Рисовый суп", lines(("Рис", "50"))).split("/")[2]
    logout(client)
    database.fetch("UPDATE recipe_revision SET cuisine_id = 1")
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    assert stats(client, "anna") == {
        "dishes": 0, "different": 0, "per_day": 0, "cuisine": None, "favourite": None
    }  # fmt: skip
    cook(client, porridge)
    age(database, 48)
    cook(client, porridge)
    cook(client, soup)
    logout(client)

    found = stats(client, "anna")

    [cuisine] = database.fetch("SELECT name FROM cuisine WHERE id = 1")
    assert found is not None
    assert (found["dishes"], found["different"]) == (3, 2)
    # Three dishes in three days, the first and the last included.
    assert found["per_day"] == 1.0
    assert found["cuisine"] == cuisine["name"]
    assert found["favourite"] == {"title": "Рисовая каша", "slug": porridge, "times": 2}


def test_a_favourite_dish_is_named_only_to_those_who_may_see_it(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    cook(client, slug)
    age(database, 13)
    cook(client, slug)
    logout(client)
    database.fetch("UPDATE recipe SET visibility = 'followers'")

    found = stats(client, "anna")

    assert found is not None and found["dishes"] == 2 and found["favourite"] is None


def test_a_closed_profile_keeps_its_cooking_to_itself(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna", closed="on")
    cook(client, slug)
    assert stats(client, "anna") is not None
    logout(client)

    assert stats(client, "anna") is None
