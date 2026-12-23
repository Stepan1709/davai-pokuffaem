import json

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import logout
from .test_catalog import make, shelf
from .test_follows import post
from .test_ingredients import sign_up
from .test_posts import write
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def recipe(client: TestClient, database: Database) -> str:
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    logout(client)
    return address.split("/")[2]


def state(client: TestClient, slug: str) -> dict:  # type: ignore[type-arg]
    return client.get(f"/recipe/{slug}/").json()["cooked"]  # type: ignore[no-any-return]


def test_a_dish_is_marked_once_a_day_and_the_mark_is_taken_back(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    assert state(client, slug) == {"today": False, "times": 0}

    assert post(client, f"/cooked/{slug}/add").headers["location"] == f"/recipe/{slug}/"
    post(client, f"/cooked/{slug}/add")

    assert state(client, slug) == {"today": True, "times": 1}
    assert client.get(f"/cook/{slug}").json()["cooked"] == {"today": True, "times": 1}

    post(client, f"/cooked/{slug}/remove")
    assert state(client, slug) == {"today": False, "times": 0}


def test_another_day_is_another_time_and_stays_when_today_is_taken_back(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    post(client, f"/cooked/{slug}/add")
    database.fetch("UPDATE cooked SET day = day - 1")
    assert state(client, slug) == {"today": False, "times": 1}

    post(client, f"/cooked/{slug}/add")
    assert state(client, slug) == {"today": True, "times": 2}

    post(client, f"/cooked/{slug}/remove")
    assert state(client, slug) == {"today": False, "times": 1}


def test_a_post_with_the_recipe_counts_too_but_not_twice_on_the_same_day(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    sign_up(client, database, "reader@example.com")
    write(client, "Сварил кашу", recipe=slug)
    assert state(client, slug) == {"today": False, "times": 1}

    post(client, f"/cooked/{slug}/add")
    assert state(client, slug) == {"today": True, "times": 1}

    database.fetch("UPDATE post SET created_at = created_at - interval '3 days'")
    assert state(client, slug)["times"] == 2


def test_marks_are_personal_and_need_a_confirmed_account(
    client: TestClient, database: Database
) -> None:
    slug = recipe(client, database)
    assert "cooked" not in client.get(f"/recipe/{slug}/").json()
    assert client.post(f"/cooked/{slug}/add").status_code in (403, 422)

    sign_up(client, database, "reader@example.com")
    post(client, f"/cooked/{slug}/add")
    logout(client)
    sign_up(client, database, "other@example.com")
    assert state(client, slug) == {"today": False, "times": 0}

    database.fetch("UPDATE \"user\" SET email_confirmed_at = NULL WHERE email LIKE 'other%'")
    assert post(client, f"/cooked/{slug}/add").status_code == 403
    assert len(database.fetch("SELECT 1 FROM cooked")) == 1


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
    post(client, f"/cooked/{slug}/add")
    [row] = database.fetch("SELECT day FROM cooked")

    exported = json.loads(client.get("/profile/export").text)

    assert exported["cooked"] == [{"recipe": slug, "day": row["day"].isoformat()}]

    database.fetch("DELETE FROM \"user\" WHERE email = 'reader@example.com'")
    assert database.fetch("SELECT 1 FROM cooked") == []
