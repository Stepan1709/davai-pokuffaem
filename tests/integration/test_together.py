import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.settings import Settings
from davai_pokuffaem.together import service

from .conftest import Database
from .forms import login, logout
from .test_follows import post
from .test_ingredients import run, sign_up
from .test_people import settings as edit_profile

pytestmark = pytest.mark.integration

PAGE = "/my/together"
MONDAY = datetime(2027, 1, 4, 12, tzinfo=ZONE)


class Clock:
    def __init__(self) -> None:
        self.at = MONDAY

    def go(self, week: int, day: int = 0, hour: int = 12) -> None:
        """To a day (0 is Monday) of a week counted from the first one."""
        self.at = MONDAY.replace(hour=hour) + timedelta(weeks=week, days=day)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(service, "now", lambda: clock.at)
    return clock


def enter(client: TestClient, handle: str) -> None:
    logout(client)
    login(client, f"{handle}@example.com")


def person(client: TestClient, database: Database, handle: str, **fields: str) -> None:
    logout(client)
    sign_up(client, database, f"{handle}@example.com")
    edit_profile(client, handle=handle, **fields)


def follow(database: Database, who: str, whom: str, status: str = "active") -> None:
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status)"
        f' SELECT a.id, b.id, \'{status}\' FROM "user" a, "user" b'
        f" WHERE a.handle = '{who}' AND b.handle = '{whom}'"
        " ON CONFLICT (follower_id, followee_id) DO UPDATE SET status = excluded.status"
    )


def friends(client: TestClient, database: Database, *handles: str) -> None:
    """People who all follow each other."""
    for handle in handles:
        person(client, database, handle)
    for one in handles:
        for other in handles:
            if one != other:
                follow(database, one, other)


def page(client: TestClient) -> dict:  # type: ignore[type-arg]
    return client.get(PAGE).json()  # type: ignore[no-any-return]


def invite(client: TestClient, handle: str):  # type: ignore[no-untyped-def]
    return post(client, f"{PAGE}/invite", handle=handle)


def pair(client: TestClient, database: Database) -> int:
    """Anna and Boris have begun a streak; Anna is signed in."""
    friends(client, database, "boris", "anna")
    assert invite(client, "boris").status_code == 200
    enter(client, "boris")
    [waiting] = page(client)["incoming"]
    assert post(client, f"{PAGE}/{waiting['id']}/accept").status_code == 200
    enter(client, "anna")
    return int(waiting["id"])


def cook(database: Database, clock: Clock, *handles: str) -> None:
    for handle in handles:
        database.fetch(
            "WITH r AS (INSERT INTO recipe (author_id)"
            f" SELECT id FROM \"user\" WHERE handle = '{handle}' RETURNING id, author_id)"
            " INSERT INTO cooked (user_id, recipe_id, cooked_at)"
            f" SELECT author_id, id, '{clock.at.isoformat()}' FROM r"
        )


def tick(settings: Settings) -> None:
    run(settings, service.tick)


def streak(client: TestClient) -> dict:  # type: ignore[type-arg]
    [found] = page(client)["streaks"]
    return found  # type: ignore[no-any-return]


def told(database: Database, handle: str) -> list[str]:
    rows = database.fetch(
        'SELECT n.text FROM notification n JOIN "user" u ON u.id = n.user_id'
        f" WHERE u.handle = '{handle}' ORDER BY n.id"
    )
    return [r["text"] for r in rows]


def weeks(settings: Settings, database: Database, clock: Clock, first: int, last: int) -> None:
    """Both cook in each of these weeks; then it is the Monday after."""
    for week in range(first, last + 1):
        clock.go(week, 2)
        cook(database, clock, "anna", "boris")
        clock.go(week + 1)
        tick(settings)


def test_the_flame_grows_when_both_have_cooked(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    pair(client, database)
    assert "Борис" not in str(told(database, "anna")) and len(told(database, "anna")) == 1
    cook(database, clock, "anna")
    now = streak(client)
    assert (now["length"], now["me_done"], now["partner_done"]) == (0, True, False)

    cook(database, clock, "boris")
    # At once, without waiting for the end of the week, and once a week.
    assert streak(client)["length"] == 1
    cook(database, clock, "anna", "boris")
    assert streak(client)["length"] == 1

    clock.go(1)
    tick(settings)
    assert streak(client)["length"] == 1 and streak(client)["me_done"] is False
    cook(database, clock, "anna", "boris")
    assert streak(client)["length"] == 2


def test_a_missed_week_puts_it_out_and_the_best_is_remembered(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    pair(client, database)
    weeks(settings, database, clock, 0, 2)
    assert streak(client)["length"] == 3
    cook(database, clock, "anna")
    clock.go(4)
    tick(settings)

    now = streak(client)

    assert (now["length"], now["best"]) == (0, 3)
    assert "погасла" in told(database, "anna")[-1] and "погасла" in told(database, "boris")[-1]
    cook(database, clock, "anna", "boris")
    assert (streak(client)["length"], streak(client)["best"]) == (1, 3)


def test_weeks_nobody_looked_at_are_counted_one_by_one(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    pair(client, database)
    for week in (0, 1, 3):
        clock.go(week, 6, 23)
        cook(database, clock, "anna", "boris")
    clock.go(4)
    # The worker did not run for a month: the second week off put the flame out all the same.
    assert (streak(client)["length"], streak(client)["best"]) == (1, 2)
    tick(settings)
    assert (streak(client)["length"], streak(client)["best"]) == (1, 2)


def test_the_first_week_is_forgiven(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    clock.go(0, 5)
    pair(client, database)
    clock.go(1)
    tick(settings)
    assert not any("погасла" in text for text in told(database, "anna"))
    weeks(settings, database, clock, 1, 1)
    assert streak(client)["length"] == 1


def test_a_frozen_week_neither_adds_nor_puts_out(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    number = pair(client, database)
    weeks(settings, database, clock, 0, 1)
    assert post(client, f"{PAGE}/{number}/freeze", week="this").status_code == 200
    assert streak(client)["frozen"] == "this"
    clock.go(3)
    tick(settings)
    now = streak(client)
    assert now["length"] == 2 and now["can_freeze"] is False

    # The next one is twelve weeks after the former.
    assert post(client, f"{PAGE}/{number}/freeze", week="this").status_code == 422
    weeks(settings, database, clock, 3, 13)
    assert streak(client)["can_freeze"] is True
    assert post(client, f"{PAGE}/{number}/freeze", week="this").status_code == 200


def test_a_freeze_ahead_taken_back_or_not_needed_is_not_spent(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    number = pair(client, database)
    post(client, f"{PAGE}/{number}/freeze", week="next")
    assert streak(client)["frozen"] == "next"
    post(client, f"{PAGE}/{number}/freeze", week="off")
    assert streak(client)["frozen"] == "" and streak(client)["can_freeze"] is True

    post(client, f"{PAGE}/{number}/freeze", week="next")
    weeks(settings, database, clock, 0, 1)
    assert streak(client)["length"] == 2 and streak(client)["can_freeze"] is True


def test_a_burnt_week_cannot_be_frozen_afterwards(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    number = pair(client, database)
    weeks(settings, database, clock, 0, 0)
    clock.go(2, 0, 0)
    # The worker has not come yet, but the week is over.
    post(client, f"{PAGE}/{number}/freeze", week="this")
    tick(settings)
    assert streak(client)["length"] == 0


def test_at_the_end_of_the_week_the_late_one_is_reminded_once(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    number = pair(client, database)
    weeks(settings, database, clock, 0, 0)
    cook(database, clock, "anna")
    before = len(told(database, "boris"))
    tick(settings)
    assert len(told(database, "boris")) == before and streak(client)["at_risk"] is False

    clock.go(1, 5)
    tick(settings)
    tick(settings)
    assert len(told(database, "boris")) == before + 1
    assert "@anna" in told(database, "boris")[-1]
    assert not any("заканчивается" in text for text in told(database, "anna"))
    assert streak(client)["at_risk"] is True

    # Anna may cheer him up, once a week.
    assert streak(client)["can_cheer"] is True
    assert post(client, f"{PAGE}/{number}/cheer").status_code == 200
    assert post(client, f"{PAGE}/{number}/cheer").status_code == 422
    assert len(told(database, "boris")) == before + 2
    cook(database, clock, "boris")
    assert streak(client)["at_risk"] is False


def test_badges_for_round_numbers_stay_after_the_end(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    number = pair(client, database)
    weeks(settings, database, clock, 0, 2)
    assert client.get("/u/anna").json()["streak_badges"] == []
    weeks(settings, database, clock, 3, 11)

    [badge] = client.get("/u/anna").json()["streak_badges"]
    assert badge["weeks"] == 12 and badge["partner"]["handle"] == "boris"
    assert sum("Значок" in text for text in told(database, "boris")) == 2

    post(client, f"{PAGE}/{number}/end")
    assert page(client)["streaks"] == []
    assert len(client.get("/u/anna").json()["streak_badges"]) == 1
    database.fetch("DELETE FROM \"user\" WHERE handle = 'boris'")
    [badge] = client.get("/u/anna").json()["streak_badges"]
    assert badge == {"weeks": 12, "partner": None}


def test_unfollowing_ends_it(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    pair(client, database)
    weeks(settings, database, clock, 0, 0)
    post(client, "/u/boris/unfollow")
    assert page(client)["streaks"] == [] and client.get("/u/anna").json()["streaks"] == []
    tick(settings)
    follow(database, "anna", "boris")
    assert page(client)["streaks"] == []
    # They may begin again, from nothing.
    assert invite(client, "boris").status_code == 200


def test_only_mutual_followers_may_be_invited(
    client: TestClient, database: Database, clock: Clock
) -> None:
    person(client, database, "boris")
    person(client, database, "anna")
    follow(database, "anna", "boris")
    assert page(client)["friends"] == []
    assert invite(client, "boris").status_code == 422
    follow(database, "boris", "anna", "pending")
    assert invite(client, "boris").status_code == 422
    follow(database, "boris", "anna")
    assert [f["handle"] for f in page(client)["friends"]] == ["boris"]
    assert invite(client, "anna").status_code == 422
    assert invite(client, "nobody").status_code == 422
    assert invite(client, "boris").status_code == 200
    # Once asked, neither of them asks again.
    assert invite(client, "boris").status_code == 422
    enter(client, "boris")
    assert invite(client, "anna").status_code == 422
    assert page(client)["friends"] == []


def test_an_invitation_is_answered_by_the_one_invited(
    client: TestClient, database: Database, clock: Clock
) -> None:
    friends(client, database, "carol", "boris", "anna")
    invite(client, "boris")
    [sent] = page(client)["outgoing"]
    address = f"{PAGE}/{sent['id']}"
    assert post(client, f"{address}/accept").status_code == 404
    enter(client, "carol")
    for action in ("accept", "decline", "end", "cheer", "freeze"):
        assert post(client, f"{address}/{action}").status_code == 404
    enter(client, "boris")
    assert post(client, f"{address}/decline").status_code == 200
    assert page(client)["incoming"] == []
    # A refusal is not announced.
    assert told(database, "anna") == []


def test_ten_streaks_at_most(client: TestClient, database: Database, clock: Clock) -> None:
    names = [f"friend{n}" for n in range(11)]
    person(client, database, "anna")
    for name in names:
        database.fetch(
            f"INSERT INTO \"user\" (email, handle) VALUES ('{name}@example.com', '{name}')"
        )
        follow(database, "anna", name)
        follow(database, name, "anna")
    answers = [invite(client, name).status_code for name in names]
    assert answers == [200] * 10 + [422]


def test_a_profile_shows_streaks_to_everyone(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    pair(client, database)
    enter(client, "boris")
    edit_profile(client, handle="boris", display_name="Борис Борисов", closed="on")
    weeks(settings, database, clock, 0, 1)
    logout(client)

    for handle, partner in (("anna", "boris"), ("boris", "anna")):
        [shown] = client.get(f"/u/{handle}").json()["streaks"]
        assert (shown["length"], shown["best"]) == (2, 2)
        assert shown["partner"]["handle"] == partner
    # The name of a closed profile is for its followers.
    assert client.get("/u/anna").json()["streaks"][0]["partner"]["name"] == "boris"


def test_streaks_are_exported(
    client: TestClient, database: Database, settings: Settings, clock: Clock
) -> None:
    pair(client, database)
    weeks(settings, database, clock, 0, 0)
    exported = json.loads(client.get("/profile/export").text)["cooking_together"]
    assert exported == [{"with": "boris", "status": "active", "weeks": 1, "best": 1}]
