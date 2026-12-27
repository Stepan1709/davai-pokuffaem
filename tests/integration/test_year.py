import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.year import service

from .conftest import Database
from .forms import login, logout
from .test_awards import crowd, user_id
from .test_follows import post
from .test_ingredients import sign_up
from .test_people import settings as edit_profile

pytestmark = pytest.mark.integration


class Clock:
    at = datetime(2026, 12, 25, 12, tzinfo=ZONE)

    def on(self, year: int, month: int, day: int) -> None:
        self.at = datetime(year, month, day, 12, tzinfo=ZONE)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(service, "now", lambda: clock.at)
    return clock


def anna(client: TestClient, database: Database, **fields: str) -> int:
    sign_up(client, database, "anna@example.com")
    edit_profile(client, handle="anna", **fields)
    database.fetch("UPDATE \"user\" SET created_at = '2026-03-01'")
    return user_id(database)


def dish(
    database: Database,
    title: str,
    author: int | None = None,
    *,
    cuisine: str = "italian",
    minutes: int = 30,
    visibility: str = "public",
    published: str = "2026-05-01",
) -> int:
    """A published recipe, without its products."""
    owner = author if author is not None else "NULL"
    [row] = database.fetch(
        "INSERT INTO recipe (author_id, slug, visibility, created_at)"
        f" VALUES ({owner}, '{title.lower()}', '{visibility}', '{published}') RETURNING id"
    )
    recipe = int(row["id"])
    database.fetch(
        "WITH v AS (INSERT INTO recipe_revision (recipe_id, number, status, title, cuisine_id,"
        " active_minutes, submitted_at)"
        f" SELECT {recipe}, 1, 'published', '{title}', id, {minutes}, '{published}'"
        f" FROM cuisine WHERE code = '{cuisine}' RETURNING id)"
        f" UPDATE recipe SET published_revision_id = v.id FROM v WHERE recipe.id = {recipe}"
    )
    return recipe


def cooked(database: Database, person: int, recipe: int, *days: str) -> None:
    for day in days:
        database.fetch(f"INSERT INTO cooked VALUES ({person}, {recipe}, '{day} 12:00+03')")


def year(client: TestClient, number: int | None = None) -> dict:  # type: ignore[type-arg]
    reply = client.get("/my/year", params={"year": number} if number else {})
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def test_the_year_of_one_who_cooks(client: TestClient, database: Database, clock: Clock) -> None:
    me = anna(client, database)
    pizza, pasta = dish(database, "Pizza", minutes=60), dish(database, "Pasta")
    soup = dish(database, "Soup", cuisine="russian")
    odd = dish(database, "Odd", cuisine="other")
    cooked(database, me, pizza, "2026-05-04", "2026-05-11", "2026-05-18")
    cooked(database, me, pasta, "2026-05-05")
    cooked(database, me, soup, "2026-07-01", "2025-12-31", "2027-01-01")
    cooked(database, me, odd, "2026-07-02", "2026-07-04")

    found = year(client)
    summary = found["summary"]

    assert found["year"] == 2026 and summary["full"] is True
    assert (summary["dishes"], summary["different"]) == (7, 4)
    assert summary["minutes"] == 3 * 60 + 4 * 30
    # «Other» is not a cuisine one can love.
    assert [(c["code"], c["times"]) for c in summary["cuisines"]] == [
        ("italian", 4),
        ("russian", 1),
    ]
    assert summary["favourite"] == {"title": "Pizza", "slug": "pizza", "times": 3}
    assert summary["month"] == {"number": 5, "dishes": 4}
    assert summary["weeks"] == 3
    assert summary["author"] is None and summary["ideas"] == []


def test_the_year_goes_by_the_time_of_the_site(
    client: TestClient, database: Database, clock: Clock
) -> None:
    me = anna(client, database)
    pizza, pasta = dish(database, "Pizza"), dish(database, "Pasta")
    # Half an hour into 2027 in Moscow, still 2026 by Greenwich.
    database.fetch(f"INSERT INTO cooked VALUES ({me}, {pizza}, '2026-12-31 21:30+00')")
    database.fetch(f"INSERT INTO cooked VALUES ({me}, {pasta}, '2026-12-31 20:30+00')")
    clock.on(2027, 1, 2)

    assert year(client, 2026)["summary"]["dishes"] == 1


def test_a_short_year_offers_what_to_cook(
    client: TestClient, database: Database, clock: Clock
) -> None:
    me = anna(client, database)
    ids = [dish(database, name) for name in ("One", "Two", "Three", "Four", "Five")]
    database.reindex()
    cooked(database, me, ids[0], "2026-05-04", "2026-05-06", "2026-05-08", "2026-05-10")

    summary = year(client)["summary"]

    assert summary["full"] is False and summary["dishes"] == 4
    ideas = [card["slug"] for card in summary["ideas"]]
    assert len(ideas) == 3 and "one" not in ideas

    cooked(database, me, ids[0], "2026-05-12")
    assert year(client)["summary"]["full"] is True


def test_what_others_did_with_the_recipes_of_an_author(
    client: TestClient, database: Database, clock: Clock
) -> None:
    me = anna(client, database)
    crowd(database, 3)
    fans = [user_id(database, f"fan{n}") for n in (1, 2, 3)]
    pie, cake = dish(database, "Pie", me), dish(database, "Cake", me)
    dish(database, "Old", me, published="2025-02-01")
    cooked(database, me, pie, "2026-06-01")
    cooked(database, fans[0], cake, "2026-06-01", "2026-06-03", "2025-06-03")
    cooked(database, fans[1], cake, "2026-06-01")
    cooked(database, fans[2], pie, "2026-06-01")
    for fan, day in zip(fans, ("2026-02-01", "2026-03-01", "2025-03-01"), strict=True):
        database.fetch(
            "INSERT INTO follow (follower_id, followee_id, status, created_at)"
            f" VALUES ({fan}, {me}, 'active', '{day}')"
        )
    database.fetch(
        f"INSERT INTO author_day VALUES ({me}, '2026-02-01', 40), ({me}, '2025-02-01', 5)"
    )

    author = year(client)["summary"]["author"]

    assert author == {
        "recipes": 2,
        "cooked": 4,
        "followers": 2,
        "views": 40,
        "best": {"title": "Cake", "slug": "cake", "times": 3},
    }


def test_posts_challenges_and_awards(client: TestClient, database: Database, clock: Clock) -> None:
    me = anna(client, database)
    crowd(database, 2)
    pizza = dish(database, "Pizza")
    database.fetch(
        "INSERT INTO post (author_id, text, created_at) VALUES"
        f" ({me}, 'quiet', '2026-04-01'), ({me}, 'loud', '2026-04-02'),"
        f" ({me}, 'no recipe', '2026-04-03'), ({me}, 'old', '2025-04-02')"
    )
    database.fetch(
        f"INSERT INTO post_recipe SELECT id, 0, {pizza} FROM post WHERE text <> 'no recipe'"
    )
    database.fetch(
        'INSERT INTO post_like (user_id, post_id) SELECT u.id, p.id FROM "user" u, post p'
        " WHERE u.handle LIKE 'fan%' AND p.text <> 'quiet' OR u.handle = 'anna'"
    )
    database.fetch(
        "INSERT INTO challenge (title, badge, target, starts, ends, settled_at) VALUES"
        " ('Won', 'soup', 1, '2026-05-01', '2026-05-07', '2026-05-08'),"
        " ('Lost', 'soup', 1, '2026-05-01', '2026-05-07', '2026-05-08'),"
        " ('Before', 'soup', 1, '2025-05-01', '2025-05-07', '2025-05-08')"
    )
    database.fetch(
        "INSERT INTO challenge_result (challenge_id, user_id, dishes, reached_at, done)"
        f" SELECT id, {me}, 1, now(), title <> 'Lost' FROM challenge"
    )
    database.fetch(
        "INSERT INTO award (user_id, code, level, reached_at) VALUES"
        f" ({me}, 'cooked', 2, '2026-05-01'), ({me}, 'posts', 1, '2025-05-01')"
    )

    summary = year(client)["summary"]

    assert (summary["post"]["text"], summary["post"]["likes"]) == ("loud", 2)
    assert [c["title"] for c in summary["challenges"]] == ["Won"]
    assert [(a["code"], a["level"]) for a in summary["awards"]] == [("cooked", 2)]


def test_the_season_and_the_years_before(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)

    def seen() -> tuple[int | None, int | None]:
        user = client.get("/api/session").json()["user"]
        return user["year"]["season"], user["year"]["latest"]

    clock.on(2026, 12, 19)
    assert seen() == (None, None)
    assert client.get("/my/year").status_code == 404
    clock.on(2026, 12, 20)
    assert seen() == (2026, 2026)
    clock.on(2027, 1, 31)
    assert seen() == (2026, 2026)
    clock.on(2027, 2, 1)
    assert seen() == (None, 2026)
    clock.on(2027, 12, 20)
    assert seen() == (2027, 2027)
    assert year(client)["years"] == [2027, 2026]
    assert year(client, 2026)["year"] == 2026
    for number in (2025, 2028):
        assert client.get("/my/year", params={"year": number}).status_code == 404


def test_only_the_person_sees_the_year_until_it_is_shared(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)
    assert year(client)["shared"] is None

    token = post(client, "/my/year/share", year="2026").json()["shared"]
    # Asked again, the link is the same.
    assert post(client, "/my/year/share", year="2026").json()["shared"] == token
    assert year(client)["shared"] == token
    logout(client)

    assert client.get("/my/year").status_code == 403
    page = client.get(f"/year/{token}")
    assert page.status_code == 200 and page.json()["person"]["handle"] == "anna"
    assert "no-store" in page.headers["Cache-Control"]
    assert "anna@example.com" not in page.text and "ideas" not in page.json()["summary"]
    assert client.get("/year/" + "x" * 22).status_code == 404

    login(client, "anna@example.com")
    assert post(client, "/my/year/unshare", year="2026").status_code == 200
    assert client.get(f"/year/{token}").status_code == 404
    # The old link does not come back to life.
    assert post(client, "/my/year/share", year="2026").json()["shared"] != token


def test_a_year_that_is_not_there_is_not_shared(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)

    assert post(client, "/my/year/share", year="2025").status_code == 404
    assert post(client, "/my/year/share", year="none").status_code == 422
    assert database.fetch("SELECT 1 FROM year_share") == []


def test_the_link_does_not_tell_what_strangers_may_not_see(
    client: TestClient, database: Database, clock: Clock
) -> None:
    me = anna(client, database, closed="on")
    crowd(database, 1)
    secret = dish(database, "Secret", me, visibility="hidden")
    friends = dish(database, "Friends", me, visibility="followers")
    pizza = dish(database, "Pizza")
    cooked(database, me, secret, "2026-05-01", "2026-05-03", "2026-05-05", "2026-05-07")
    cooked(database, me, pizza, "2026-05-01", "2026-05-03")
    cooked(database, user_id(database, "fan1"), friends, "2026-05-01")
    database.fetch(
        f"INSERT INTO post (author_id, text, created_at) VALUES ({me}, 'inner', '2026-04-02')"
    )
    database.fetch(f"INSERT INTO post_recipe SELECT id, 0, {pizza} FROM post")
    database.fetch(
        "INSERT INTO post_like (user_id, post_id)"
        " SELECT u.id, p.id FROM \"user\" u, post p WHERE u.handle = 'fan1'"
    )

    mine = year(client)["summary"]
    token = post(client, "/my/year/share", year="2026").json()["shared"]
    logout(client)
    page = client.get(f"/year/{token}")
    theirs = page.json()["summary"]

    assert mine["favourite"]["title"] == "Secret" and mine["post"]["text"] == "inner"
    assert mine["author"]["best"]["title"] == "Friends"
    assert theirs["favourite"]["title"] == "Pizza" and theirs["dishes"] == mine["dishes"]
    assert theirs["post"] is None and theirs["author"]["best"] is None
    for word in ("Secret", "secret", "Friends", "friends", "inner"):
        assert word not in page.text


def test_the_link_of_a_hidden_person_is_closed(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)
    token = post(client, "/my/year/share", year="2026").json()["shared"]
    database.fetch('UPDATE "user" SET hidden = true')

    assert client.get(f"/year/{token}").status_code == 404


def test_the_links_are_in_the_download_of_ones_data(
    client: TestClient, database: Database, clock: Clock
) -> None:
    anna(client, database)
    token = post(client, "/my/year/share", year="2026").json()["shared"]

    data = json.loads(client.get("/profile/export").text)

    assert data["shared_years"] == [{"year": 2026, "link": f"/year/{token}"}]
