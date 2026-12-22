import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import login, logout
from .test_follows import post
from .test_ingredients import sign_up
from .test_people import settings
from .test_popularity import worker
from .test_posts import post_id, write
from .test_talk import a_recipe, comment

pytestmark = pytest.mark.integration


def stats(client: TestClient, period: str = "week") -> dict:  # type: ignore[type-arg]
    reply = client.get("/my/stats", params={"period": period})
    assert reply.status_code == 200, reply.text
    return reply.json()["stats"]  # type: ignore[no-any-return]


def test_the_owner_sees_what_others_did_this_week(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    post(client, "/u/cook/follow")
    post(client, f"/recipe/{slug}/like")
    comment(client, f"/recipe/{slug}/comments", "Вкусно")
    assert post(client, f"/views/recipe/{slug}").status_code == 204
    logout(client)
    worker(database)
    login(client, "cook@example.com")
    # The author's own acts count for nothing.
    comment(client, f"/recipe/{slug}/comments", "Спасибо")

    found = stats(client)

    assert found["totals"] | {"label": ""} == {
        "label": "",
        "followers": 1,
        "views": 1,
        "likes": 1,
        "comments": 1,
    }
    assert len(found["buckets"]) == 7
    assert found["buckets"][-1]["views"] == 1


def test_a_month_has_days_and_a_year_has_months(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")

    month, year = stats(client, "month"), stats(client, "year")

    assert len(month["buckets"]) == 30
    assert len(year["buckets"]) in (12, 13)
    assert stats(client, "decade")["period"] == "week"


def test_older_events_leave_the_week_but_stay_in_the_year(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    created = post_id(write(client, "Пост"))
    logout(client)
    sign_up(client, database, "boris@example.com")
    post(client, f"/p/{created}/like")
    logout(client)
    database.fetch("UPDATE post_like SET created_at = now() - interval '40 days'")
    database.fetch(
        "INSERT INTO author_day (user_id, day, views)"
        " SELECT id, current_date - 40, 7 FROM \"user\" WHERE handle = 'anna'"
    )
    login(client, "anna@example.com")

    assert stats(client)["totals"]["likes"] == 0
    year = stats(client, "year")["totals"]
    assert (year["likes"], year["views"]) == (1, 7)


def test_statistics_are_for_their_owner_only(client: TestClient, database: Database) -> None:
    assert client.get("/my/stats").status_code in (401, 403)
