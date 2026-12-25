import json

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.awards import service
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import login, logout
from .test_follows import post
from .test_ingredients import run, sign_up
from .test_people import settings as edit_profile

pytestmark = pytest.mark.integration


def user_id(database: Database, handle: str = "anna") -> int:
    [row] = database.fetch(f"SELECT id FROM \"user\" WHERE handle = '{handle}'")
    return int(row["id"])


def anna(client: TestClient, database: Database) -> int:
    sign_up(client, database, "anna@example.com")
    edit_profile(client, handle="anna")
    return user_id(database)


def crowd(database: Database, count: int) -> None:
    """People fan1, fan2 and so on, without visiting the site as each of them."""
    database.fetch(
        "INSERT INTO \"user\" (email, handle) SELECT 'fan' || n || '@example.com', 'fan' || n"
        f" FROM generate_series(1, {count}) n"
    )


def recipes(database: Database, author: str, count: int, visibility: str = "public") -> None:
    database.fetch(
        "WITH r AS (INSERT INTO recipe (author_id, slug, visibility)"
        f" SELECT {author}, 'dish-' || n || '-{visibility}', '{visibility}'"
        f" FROM generate_series(1, {count}) n RETURNING id),"
        " v AS (INSERT INTO recipe_revision (recipe_id, number, status, title)"
        " SELECT id, 1, 'published', 'Блюдо' FROM r RETURNING id, recipe_id)"
        " SELECT 1 FROM v"
    )
    database.fetch(
        "UPDATE recipe r SET published_revision_id = v.id FROM recipe_revision v"
        " WHERE v.recipe_id = r.id AND r.published_revision_id IS NULL"
    )


def posts(database: Database, author: int, count: int) -> None:
    database.fetch(
        f"INSERT INTO post (author_id, text) SELECT {author}, 'x' FROM generate_series(1, {count})"
    )


def give(settings: Settings) -> None:
    run(settings, service.give_all)


def earned(client: TestClient, handle: str = "anna") -> dict[str, int]:
    return {a["code"]: a["level"] for a in client.get(f"/u/{handle}").json()["awards"]}


def progress(client: TestClient, code: str) -> dict:  # type: ignore[type-arg]
    found = client.get("/u/anna").json()["progress"]
    return next(p for p in found if p["code"] == code)  # type: ignore[no-any-return]


def notices(database: Database, person: int) -> list[str]:
    rows = database.fetch(
        f"SELECT text FROM notification WHERE user_id = {person} AND kind = 'system' ORDER BY id"
    )
    return [r["text"] for r in rows]


def test_levels_of_popularity(client: TestClient, database: Database, settings: Settings) -> None:
    person = anna(client, database)
    crowd(database, 100)
    follow = (
        "INSERT INTO follow (follower_id, followee_id, status)"
        f" SELECT id, {person}, '%s' FROM \"user\" WHERE handle LIKE 'fan%%'"
        " ORDER BY id LIMIT %d OFFSET %d"
    )
    database.fetch(follow % ("active", 9, 0))
    # A request to a closed profile is not a follower yet.
    database.fetch(follow % ("pending", 1, 9))
    assert earned(client) == {}
    assert progress(client, "followers") | {"what": ""} == {
        "code": "followers", "title": "Популярность", "what": "",
        "value": 9, "level": 0, "next": 10,
    }  # fmt: skip

    database.fetch("UPDATE follow SET status = 'active'")
    assert earned(client) == {"followers": 1}
    database.fetch(follow % ("active", 90, 10))
    give(settings)
    assert earned(client) == {"followers": 2}
    assert progress(client, "followers")["next"] == 1000


def test_a_level_is_kept_for_good(
    client: TestClient, database: Database, settings: Settings
) -> None:
    person = anna(client, database)
    posts(database, person, 5)
    give(settings)
    assert earned(client) == {"posts": 1}

    database.fetch("DELETE FROM post")
    give(settings)

    assert earned(client) == {"posts": 1}
    assert progress(client, "posts")["value"] == 0


def test_every_award_counts_its_own(
    client: TestClient, database: Database, settings: Settings
) -> None:
    person = anna(client, database)
    crowd(database, 25)
    fan = user_id(database, "fan1")
    recipes(database, str(person), 1)
    recipes(database, str(fan), 25, "followers")
    foreign = f"(SELECT id FROM recipe WHERE author_id = {fan} ORDER BY id LIMIT %d)"
    database.fetch(
        "INSERT INTO cooked (user_id, recipe_id, cooked_at)"
        f" SELECT {person}, id, now() FROM {foreign % 5} r"
    )
    database.fetch(
        f"INSERT INTO comment (author_id, recipe_id, text) SELECT {person}, id, 'Вкусно'"
        f" FROM {foreign % 10} r"
    )
    database.fetch(
        f"INSERT INTO recipe_like (user_id, recipe_id) SELECT {person}, id FROM {foreign % 25} r"
    )
    database.fetch(
        'INSERT INTO recipe_like (user_id, recipe_id) SELECT u.id, r.id FROM "user" u, recipe r'
        f" WHERE u.handle LIKE 'fan%' AND r.author_id = {person}"
    )
    database.fetch(f"UPDATE recipe SET view_count = 100 WHERE author_id = {person}")
    database.fetch(
        "WITH c AS (INSERT INTO challenge (title, badge, target, starts, ends, settled_at)"
        " VALUES ('Марафон', 'apple', 1, current_date, current_date, now()) RETURNING id)"
        " INSERT INTO challenge_result (challenge_id, user_id, dishes, reached_at, done)"
        f" SELECT id, {person}, 1, now(), true FROM c"
    )

    give(settings)

    assert earned(client) == {
        "recipes": 1, "cooked": 1, "comments": 1, "likes_given": 1, "likes_received": 1,
        "views": 1, "challenges": 1,
    }  # fmt: skip


def test_tricks_do_not_count(client: TestClient, database: Database, settings: Settings) -> None:
    person = anna(client, database)
    crowd(database, 1)
    fan = user_id(database, "fan1")
    recipes(database, str(person), 25, "hidden")
    recipes(database, str(fan), 1)
    [other] = database.fetch(f"SELECT id FROM recipe WHERE author_id = {fan}")
    # Likes and comments of one's own, many comments under one recipe, one dish again and again.
    database.fetch(f"INSERT INTO recipe_like (user_id, recipe_id) SELECT {person}, id FROM recipe")
    database.fetch(
        f"INSERT INTO comment (author_id, recipe_id, text) SELECT {person}, id, 'я' FROM recipe"
    )
    database.fetch(
        f"INSERT INTO comment (author_id, recipe_id, text) SELECT {person}, {other['id']}, 'ещё'"
        " FROM generate_series(1, 20)"
    )
    database.fetch(
        "INSERT INTO cooked (user_id, recipe_id, cooked_at)"
        f" SELECT {person}, {other['id']}, now() - n * interval '1 day'"
        " FROM generate_series(1, 20) n"
    )
    posts(database, person, 6)
    database.fetch("UPDATE post SET hidden = true")

    give(settings)

    assert earned(client) == {}
    values = {p["code"]: p["value"] for p in client.get("/u/anna").json()["progress"]}
    assert values == {
        "posts": 0, "recipes": 0, "cooked": 1, "comments": 1, "likes_given": 1,
        "likes_received": 0, "views": 0, "followers": 0, "challenges": 0,
    }  # fmt: skip


def test_one_notice_tells_of_everything_new(
    client: TestClient, database: Database, settings: Settings
) -> None:
    person = anna(client, database)
    posts(database, person, 25)
    recipes(database, str(person), 1)

    give(settings)
    give(settings)

    [told] = notices(database, person)
    assert "«Рассказчик» (серебро)" in told and "«Автор рецептов» (бронза)" in told

    posts(database, person, 75)
    # One's own page gives it at once, and the worker does not tell of it again.
    assert earned(client)["posts"] == 3
    give(settings)
    assert len(notices(database, person)) == 2
    assert "«Рассказчик» (золото)" in notices(database, person)[1]


def test_awards_are_seen_by_all_and_progress_by_its_owner(
    client: TestClient, database: Database, settings: Settings
) -> None:
    person = anna(client, database)
    edit_profile(client, handle="anna", closed="on")
    posts(database, person, 5)
    give(settings)
    logout(client)

    page = client.get("/u/anna").json()
    assert [a["code"] for a in page["awards"]] == ["posts"] and page["progress"] == []

    database.fetch('UPDATE "user" SET hidden = true')
    assert client.get("/u/anna").json()["awards"] == []


def test_looking_at_a_page_of_another_gives_nothing(client: TestClient, database: Database) -> None:
    person = anna(client, database)
    posts(database, person, 5)
    logout(client)

    assert earned(client) == {} and database.fetch("SELECT 1 FROM award") == []


def test_awards_are_exported_and_leave_with_the_account(
    client: TestClient, database: Database, settings: Settings
) -> None:
    person = anna(client, database)
    posts(database, person, 5)
    give(settings)

    exported = json.loads(client.get("/profile/export").text)["awards"]

    assert exported == [{"title": "Рассказчик", "level": "бронза"}]
    post(client, "/auth/logout")
    login(client, "anna@example.com")
    database.fetch(f'DELETE FROM "user" WHERE id = {person}')
    assert database.fetch("SELECT 1 FROM award") == []
