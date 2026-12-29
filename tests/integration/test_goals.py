import asyncio
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem.goals import service

from .conftest import Database
from .forms import logout
from .test_awards import user_id
from .test_boards import become, person
from .test_follows import post
from .test_for_you import kitchen

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def in_march(monkeypatch: pytest.MonkeyPatch) -> None:
    on(monkeypatch, 2027, 3, 1)


def on(monkeypatch: pytest.MonkeyPatch, year: int, month: int, day: int) -> None:
    monkeypatch.setattr(service, "today", lambda: date(year, month, day))


def cooked(database: Database, handle: str, *dishes: tuple[int, str]) -> None:
    person_id = user_id(database, handle)
    for recipe, at in dishes:
        database.fetch(
            "INSERT INTO cooked (user_id, recipe_id, cooked_at)"
            f" VALUES ({person_id}, {recipe}, '{at}+03')"
        )


def goal(client: TestClient) -> dict:  # type: ignore[type-arg]
    [found] = client.get("/my/goal").json()["goals"]
    return found  # type: ignore[no-any-return]


def worker(database: Database) -> None:
    async def run() -> None:
        engine = create_async_engine(database.settings.database_url.get_secret_value())
        async with async_sessionmaker(engine)() as db:
            await service.tell_all(db)
        await engine.dispose()

    asyncio.run(run())


def notices(database: Database, handle: str) -> list[str]:
    rows = database.fetch(
        "SELECT text FROM notification WHERE text LIKE '%кулинарн%' OR text LIKE '%Кулинарн%'"
        f" AND user_id = {user_id(database, handle)} ORDER BY id"
    )
    return [row["text"] for row in rows]


def test_only_a_dish_never_cooked_before_counts(client: TestClient, database: Database) -> None:
    dishes = [*kitchen(client, database).values()]
    person(client, database, "anna")
    cooked(
        database,
        "anna",
        # Of the year before, and again this year: not new.
        (dishes[0], "2026-05-01 12:00"),
        (dishes[0], "2027-01-10 12:00"),
        # New, and cooked twice: one.
        (dishes[1], "2027-01-11 12:00"),
        (dishes[1], "2027-02-11 12:00"),
        # The last minute of a year and the first of the next go by the time of the site.
        (dishes[2], "2026-12-31 23:59"),
        (dishes[3], "2027-01-01 00:01"),
    )
    assert client.get("/my/goal").json()["before"] == 2

    assert post(client, "/my/goal", target="10").status_code == 303

    found = goal(client)
    assert (found["year"], found["target"], found["count"]) == (2027, 10, 2)
    latest = [dish["title"] for dish in client.get("/my/goal").json()["latest"]]
    assert len(latest) == 2


def test_a_post_with_a_recipe_counts_and_an_undone_mark_does_not(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    known = kitchen(client, database)
    slugs = {row["id"]: row["slug"] for row in database.fetch("SELECT id, slug FROM recipe")}
    year = database.fetch("SELECT extract(year FROM now())::int AS y")[0]["y"]
    on(monkeypatch, year, 6, 1)
    person(client, database, "anna")
    post(client, "/my/goal", target="10")
    first, second = slugs[known["Щи"]], slugs[known["Борщ"]]

    post(client, f"/cooked/{first}/add")
    assert post(client, "/posts", text="Борщ удался", recipe=second).status_code == 303
    assert goal(client)["count"] == 2
    post(client, f"/cooked/{first}/remove")
    assert goal(client)["count"] == 1


def test_the_plan_goes_evenly_from_the_day_the_number_was_set(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    dishes = [*kitchen(client, database).values()]
    person(client, database, "anna")
    cooked(database, "anna", *((dish, "2027-01-15 12:00") for dish in dishes[:3]))

    # Set in July with three dishes: nobody is behind on the first day.
    on(monkeypatch, 2027, 7, 1)
    post(client, "/my/goal", target="21")
    assert goal(client)["lead"] == 0
    # 184 days for the other 18; half of them have gone.
    on(monkeypatch, 2027, 10, 1)
    assert goal(client)["lead"] == -9
    # A new number, a new plan from today; the same number again changes nothing.
    post(client, "/my/goal", target="21", hidden="on")
    assert goal(client)["lead"] == -9 and goal(client)["hidden"] is True
    post(client, "/my/goal", target="30")
    assert goal(client)["lead"] == 0
    on(monkeypatch, 2027, 12, 31)
    assert goal(client)["lead"] < -20


def test_a_goal_from_the_new_year(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    dishes = [*kitchen(client, database).values()]
    person(client, database, "anna")
    on(monkeypatch, 2026, 12, 19)
    post(client, "/my/goal", target="5")
    on(monkeypatch, 2026, 12, 29)
    assert client.get("/my/goal").json()["year"] == 2027
    cooked(database, "anna", (dishes[0], "2026-12-30 12:00"))
    post(client, "/my/goal", target="52")

    old, new = client.get("/my/goal").json()["goals"]
    assert (old["year"], old["count"], old["ahead"]) == (2026, 1, False)
    assert (new["year"], new["count"], new["ahead"], new["lead"]) == (2027, 0, True, 0)
    # The first of January is a beginning, not a debt.
    on(monkeypatch, 2027, 1, 1)
    assert goal(client)["lead"] == 0 and goal(client)["ahead"] is False

    assert post(client, "/my/goal/drop").status_code == 303
    assert client.get("/my/goal").json()["goals"] == []


def test_others_see_how_many_but_not_the_plan(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    dishes = [*kitchen(client, database).values()]
    person(client, database, "anna")
    post(client, "/my/goal", target="2")
    cooked(database, "anna", (dishes[0], "2027-02-01 12:00"))
    assert client.get("/u/anna").json()["own_goals"][0]["lead"] < 2
    logout(client)

    seen = client.get("/u/anna").json()
    assert seen["goal"]["count"] == 1 and seen["goal"]["target"] == 2
    assert seen["own_goals"] == [] and "lead" not in seen["goal"]
    assert seen["goals_reached"] == []

    # Reached: a sign in the profile, that year and later.
    cooked(database, "anna", (dishes[1], "2027-02-02 12:00"))
    on(monkeypatch, 2028, 5, 1)
    seen = client.get("/u/anna").json()
    assert seen["goal"] is None and [g["year"] for g in seen["goals_reached"]] == [2027]

    on(monkeypatch, 2027, 3, 1)
    database.fetch("UPDATE \"user\" SET closed = true WHERE handle = 'anna'")
    seen = client.get("/u/anna").json()
    assert seen["goal"] is None and seen["goals_reached"] == []
    database.fetch('UPDATE "user" SET closed = false')
    database.fetch("UPDATE year_goal SET hidden = true")
    seen = client.get("/u/anna").json()
    assert seen["goal"] is None and seen["goals_reached"] == []
    become(client, "anna")
    assert client.get("/u/anna").json()["goals_reached"][0]["year"] == 2027


def test_friends_are_those_one_follows_who_do_not_hide_it(
    client: TestClient, database: Database
) -> None:
    dishes = [*kitchen(client, database).values()]
    for handle, target, hidden in (("anna", "10", ""), ("boris", "4", ""), ("vera", "5", "on")):
        person(client, database, handle)
        post(client, "/my/goal", target=target, **({"hidden": hidden} if hidden else {}))
        cooked(database, handle, (dishes[0], "2027-02-01 12:00"))
        logout(client)
    person(client, database, "reader")
    # Not followed yet: nobody is there.
    assert client.get("/my/goal").json()["friends"] == []
    for handle in ("anna", "boris", "vera"):
        post(client, f"/u/{handle}/follow")

    friends = client.get("/my/goal").json()["friends"]

    assert [(f["face"]["handle"], f["count"], f["target"]) for f in friends] == [
        ("boris", 1, 4),
        ("anna", 1, 10),
    ]
    assert all(set(friend) == {"face", "count", "target"} for friend in friends)
    # A closed profile stops telling those it has not let in.
    database.fetch("UPDATE follow SET status = 'pending'")
    assert client.get("/my/goal").json()["friends"] == []


def test_only_good_news_is_told_and_once(client: TestClient, database: Database) -> None:
    dishes = [*kitchen(client, database).values()]
    person(client, database, "anna")
    post(client, "/my/goal", target="4")
    worker(database)
    assert notices(database, "anna") == []

    cooked(database, "anna", *((dish, "2027-02-01 12:00") for dish in dishes[:2]))
    worker(database)
    worker(database)
    assert notices(database, "anna") == ["Половина кулинарной цели 2027 позади: 2 из 4."]
    cooked(database, "anna", *((dish, "2027-02-02 12:00") for dish in dishes[2:4]))
    worker(database)
    worker(database)
    assert notices(database, "anna")[1:] == [
        "Кулинарная цель 2027 достигнута! Новых блюд: 4. Значок в профиле."
    ]
    # A number that is behind already is no news; a farther one will be told again.
    post(client, "/my/goal", target="3")
    worker(database)
    assert len(notices(database, "anna")) == 2
    post(client, "/my/goal", target="5")
    cooked(database, "anna", (dishes[4], "2027-02-03 12:00"))
    worker(database)
    assert len(notices(database, "anna")) == 3


def test_the_number_is_checked(client: TestClient, database: Database) -> None:
    person(client, database, "anna")
    for wrong in ("", "0", "-5", "много", "1001", "12.5", "99999999999", "٣"):
        reply = post(client, "/my/goal", target=wrong)
        assert reply.status_code == 422 and "от 1 до 1000" in reply.json()["error"], wrong
    assert database.fetch("SELECT 1 FROM year_goal") == []
    logout(client)
    assert client.get("/my/goal").status_code == 403


def test_the_goal_is_in_the_story_of_the_year_and_in_the_export(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from davai_pokuffaem.year import service as year

    person(client, database, "anna")
    current = year.now().year
    on(monkeypatch, current, 3, 1)
    post(client, "/my/goal", target="7")
    assert client.get("/profile/export").json()["year_goals"] == [
        {"year": current, "target": 7, "cooked": 0}
    ]
    monkeypatch.setattr(year, "now", lambda: year.datetime(current, 12, 25, tzinfo=year.ZONE))
    mine = client.get("/my/year").json()
    assert mine["summary"]["goal"]["target"] == 7
    token = post(client, "/my/year/share", year=str(current)).json()["shared"]
    assert client.get(f"/year/{token}").json()["summary"]["goal"]["target"] == 7
    post(client, "/my/goal", target="7", hidden="on")
    assert client.get(f"/year/{token}").json()["summary"]["goal"] is None
