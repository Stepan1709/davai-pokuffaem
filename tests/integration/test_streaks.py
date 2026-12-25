import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from redis import Redis

from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.settings import Settings
from davai_pokuffaem.streaks import service

from .conftest import Database
from .forms import login, logout
from .test_follows import post
from .test_ingredients import run, sign_up
from .test_people import settings as edit_profile

pytestmark = pytest.mark.integration

MONDAY = datetime(2027, 1, 4, 12, tzinfo=ZONE)


class Clock:
    at = MONDAY

    def go(self, week: int, day: int = 0) -> None:
        self.at = MONDAY + timedelta(weeks=week, days=day)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(service, "now", lambda: clock.at)
    return clock


def anna(client: TestClient, database: Database, **fields: str) -> None:
    sign_up(client, database, "anna@example.com")
    edit_profile(client, handle="anna", **fields)


def cook(database: Database, clock: Clock, *weeks: int) -> None:
    for week in weeks:
        clock.go(week, 2)
        database.fetch(
            "WITH r AS (INSERT INTO recipe (author_id)"
            " SELECT id FROM \"user\" WHERE handle = 'anna' RETURNING id, author_id)"
            " INSERT INTO cooked (user_id, recipe_id, cooked_at)"
            f" SELECT author_id, id, '{clock.at.isoformat()}' FROM r"
        )


def tick(settings: Settings) -> None:
    run(settings, service.tick)


def own(client: TestClient) -> dict:  # type: ignore[type-arg]
    return client.get("/u/anna").json()["cooking_streak"]  # type: ignore[no-any-return]


def visits(client: TestClient) -> tuple[int, int] | None:
    client.get("/api/session")
    found = client.get("/u/anna").json()["visits"]
    return (found["length"], found["best"]) if found else None


def told(database: Database) -> list[str]:
    rows = database.fetch("SELECT text FROM notification WHERE kind = 'system' ORDER BY id")
    return [r["text"] for r in rows if "подряд" in r["text"]]


# --- weeks with cooking


def test_what_was_cooked_before_counts_too(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)
    assert own(client) is None
    cook(database, clock, 0, 2, 3, 4, 4)

    found = own(client)

    assert (found["length"], found["best"], found["done"]) == (3, 3, True)
    clock.go(5)
    # The new week does not put it out while it lasts.
    assert (own(client)["length"], own(client)["done"]) == (3, False)
    clock.go(6)
    assert (own(client)["length"], own(client)["best"]) == (0, 3)


def test_the_worker_writes_it_down_and_it_goes_on_the_same(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    anna(client, database)
    cook(database, clock, 0, 1, 2)
    tick(settings)
    clock.go(3)
    tick(settings)
    tick(settings)
    assert own(client)["length"] == 3
    # Weeks once counted stay, whatever is deleted later.
    database.fetch("DELETE FROM cooked")
    assert own(client)["length"] == 3
    cook(database, clock, 3)
    assert own(client)["length"] == 4


def test_badges_come_from_the_record_and_stay(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    anna(client, database)
    cook(database, clock, 0, 1, 2)
    tick(settings)
    assert own(client)["badge"] is None and told(database) == []
    cook(database, clock, 3)
    tick(settings)
    tick(settings)
    assert own(client)["badge"] == 4
    [text] = told(database)
    assert "4 недели" in text

    clock.go(9)
    tick(settings)
    assert (own(client)["length"], own(client)["badge"]) == (0, 4)
    # Reached again, it is not told again.
    cook(database, clock, 9, 10, 11, 12)
    tick(settings)
    assert len(told(database)) == 1


def test_a_week_is_let_off_once_in_twelve(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    anna(client, database)
    assert post(client, "/my/streak/freeze", week="this").status_code == 422
    cook(database, clock, 0, 1)
    assert post(client, "/my/streak/freeze", week="next").status_code == 200
    assert own(client)["frozen"] == "next"
    post(client, "/my/streak/freeze", week="off")
    assert own(client)["frozen"] == ""

    clock.go(2)
    post(client, "/my/streak/freeze", week="this")
    clock.go(3)
    tick(settings)
    assert own(client)["length"] == 2
    assert post(client, "/my/streak/freeze", week="this").status_code == 422
    clock.go(4)
    assert own(client)["length"] == 0


def test_everyone_sees_the_flame_and_only_the_owner_its_switches(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database, closed="on")
    cook(database, clock, 0, 1)
    client.get("/api/session")
    assert own(client)["can_freeze_next"] is True
    logout(client)

    page = client.get("/u/anna").json()

    assert page["cooking"] is None and page["visits"] is None
    assert page["cooking_streak"]["length"] == 2
    assert (
        page["cooking_streak"]["can_freeze"] is page["cooking_streak"]["can_freeze_next"] is False
    )
    database.fetch('UPDATE "user" SET hidden = true')
    assert client.get("/u/anna").json()["cooking_streak"] is None


# --- days on the site


def test_days_in_a_row(client: TestClient, database: Database, clock: Clock) -> None:
    anna(client, database)
    seen = []
    for day in (0, 0, 1, 2):
        clock.go(0, day)
        seen.append(visits(client))
    assert seen == [(1, 1), (1, 1), (2, 2), (3, 3)]


def test_one_missed_day_a_week_is_forgiven(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)
    seen = {}
    for day in (0, 1, 3, 4, 6, 7, 8, 9, 10, 11, 13, 14, 17):
        clock.go(0, day)
        seen[day] = visits(client)
    assert seen[3] == (3, 3)
    # Day 5 is the second one missed within a week: from the start.
    assert seen[6] == (1, 4)
    # Day 12 is a week after the last one forgiven.
    assert seen[13] == (7, 7)
    # Two days at once are not forgiven.
    assert seen[17] == (1, 8)


def test_guests_and_other_people_have_no_counter(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)
    client.get("/api/session")
    logout(client)
    client.get("/api/session")
    sign_up(client, database, "boris@example.com")
    client.get("/api/session")
    assert client.get("/u/anna").json()["visits"] is None
    assert len(database.fetch("SELECT 1 FROM visit_streak")) == 2


def test_a_visit_is_written_once_a_day(
    client: TestClient, database: Database, redis: Redis, clock: Clock
) -> None:
    anna(client, database)
    client.get("/api/session")
    database.fetch("DELETE FROM visit_streak")
    client.get("/api/session")
    assert database.fetch("SELECT 1 FROM visit_streak") == []
    assert all(redis.ttl(key) > 0 for key in redis.keys("visited:*"))


def test_streaks_are_exported(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    anna(client, database)
    cook(database, clock, 0, 1)
    tick(settings)
    client.get("/api/session")
    logout(client)
    login(client, "anna@example.com")
    exported = json.loads(client.get("/profile/export").text)["streaks"]
    assert exported == {
        "weeks_with_cooking": {"length": 2, "best": 2},
        "days_on_the_site": {"length": 1, "best": 1},
    }
