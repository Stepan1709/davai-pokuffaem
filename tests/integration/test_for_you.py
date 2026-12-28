from itertools import pairwise
from typing import Any

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.feed import taste

from .conftest import Database
from .forms import login, logout
from .test_catalog import make, shelf
from .test_feed import author, follow
from .test_ingredients import sign_up
from .test_people import settings
from .test_popularity import worker
from .test_substitutions import lines

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def made_anew(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests change what the list is made of and look at once."""
    monkeypatch.setattr(taste, "MEMBERS_SECONDS", 0)


ITALIAN = ("Паста с курицей", "Ризотто", "Лазанья")
RUSSIAN = ("Щи", "Борщ", "Окрошка")


def kitchen(client: TestClient, database: Database) -> dict[str, int]:
    """Six recipes of one author in two cuisines: title -> id. Nobody is signed in."""
    shelf(client, database)
    database.fetch("INSERT INTO site_setting (key, value) VALUES ('post_attempts', '100')")
    for title, product in zip(ITALIAN, ("Курица", "Рис", "Мука"), strict=True):
        make(client, database, title, lines((product, "100")), cuisine="italian")
    for title, product in zip(RUSSIAN, ("Капуста", "Свекла", "Молоко"), strict=True):
        make(client, database, title, lines((product, "100")), cuisine="russian")
    logout(client)
    rows = database.fetch(
        "SELECT r.id, v.title FROM recipe r"
        " JOIN recipe_revision v ON v.id = r.published_revision_id"
    )
    return {row["title"]: row["id"] for row in rows}


def reader(client: TestClient, database: Database) -> int:
    sign_up(client, database, "reader@example.com")
    settings(client, handle="reader")
    return int(database.fetch("SELECT id FROM \"user\" WHERE handle = 'reader'")[0]["id"])


def cooked(database: Database, person: int, *recipes: int) -> None:
    for recipe in recipes:
        database.fetch(
            "INSERT INTO cooked (user_id, recipe_id, cooked_at)"
            f" VALUES ({person}, {recipe}, now() - interval '1 day')"
        )


def for_you(client: TestClient, **params: str) -> dict:  # type: ignore[type-arg]
    reply = client.get("/feed", params={"tab": "for_you", **params})
    assert reply.status_code == 200, reply.text
    return reply.json()["feed"]  # type: ignore[no-any-return]


def titles(found: dict) -> list[str]:  # type: ignore[type-arg]
    return [i["recipe"]["title"] for i in found["items"] if i["recipe"]]


def test_the_cuisine_one_cooks_comes_first(client: TestClient, database: Database) -> None:
    known = kitchen(client, database)
    person = reader(client, database)
    cooked(database, person, known["Паста с курицей"])

    found = for_you(client)

    assert set(titles(found)[:2]) == {"Ризотто", "Лазанья"}
    # What is cooked already is known without us.
    assert "Паста с курицей" not in titles(found)
    assert found["cold"] is False


def test_products_matter_across_cuisines(client: TestClient, database: Database) -> None:
    known = kitchen(client, database)
    login(client)
    make(client, database, "Плов с курицей", lines(("Курица", "100")), cuisine="korean")
    make(client, database, "Каша", lines(("Семечки", "100")), cuisine="korean")
    logout(client)
    person = reader(client, database)
    cooked(database, person, known["Паста с курицей"])

    found = for_you(client)

    order = titles(found)
    assert order.index("Плов с курицей") < order.index("Каша")


def test_likes_and_favourites_tell_the_taste_and_leave_the_list(
    client: TestClient, database: Database
) -> None:
    known = kitchen(client, database)
    person = reader(client, database)
    database.fetch(f"INSERT INTO recipe_like (user_id, recipe_id) VALUES ({person}, {known['Щи']})")
    database.fetch(f"INSERT INTO favorite (user_id, recipe_id) VALUES ({person}, {known['Борщ']})")

    order = titles(for_you(client))

    assert order[0] == "Окрошка" and "Щи" not in order and "Борщ" not in order


def test_what_the_questionnaire_forbids_is_left_out(client: TestClient, database: Database) -> None:
    kitchen(client, database)
    person = reader(client, database)
    database.fetch(
        "INSERT INTO consent (user_id, kind, version, granted_at)"
        f" VALUES ({person}, 'health_data', '1', now())"
    )
    database.fetch(f"INSERT INTO health_profile (user_id) VALUES ({person})")
    database.fetch(
        "INSERT INTO dietary_exclusion (user_id, tag_id, reason)"
        f" SELECT {person}, id, 'allergy' FROM tag WHERE code IN ('milk', 'poultry')"
    )

    assert set(titles(for_you(client))) == {"Ризотто", "Лазанья", "Щи", "Борщ"}


def test_without_a_taste_it_says_so_and_shows_what_is_liked_now(
    client: TestClient, database: Database
) -> None:
    known = kitchen(client, database)
    database.fetch(f"UPDATE recipe SET trend_score = 50 WHERE id = {known['Борщ']}")
    reader(client, database)

    found = for_you(client)

    assert found["cold"] is True and titles(found)[0] == "Борщ"
    logout(client)
    guest = for_you(client)
    assert guest["cold"] is True and titles(guest)[0] == "Борщ"


def test_every_fifth_is_from_an_unfamiliar_cuisine(client: TestClient, database: Database) -> None:
    italian = many(database, "italian", 30)
    many(database, "russian", 60)
    database.reindex()
    person = reader(client, database)
    cooked(database, person, *italian[:10])

    items = for_you(client)["items"]

    cuisines = [i["recipe"]["title"].split("-")[0] for i in items[:10]]
    assert cuisines == (["italian"] * 4 + ["russian"]) * 2


def test_one_author_does_not_take_three_places_in_a_row(
    client: TestClient, database: Database
) -> None:
    author(client, database, "anna", [f"Анна {n}" for n in range(6)])
    author(client, database, "boris", [f"Борис {n}" for n in range(3)])
    # Anna is on everyone's lips.
    database.fetch("UPDATE post SET trend_score = 90 WHERE text LIKE 'Анна%'")
    reader(client, database)

    who = [i["post"]["author"]["handle"] for i in for_you(client)["items"]]

    assert len(who) == 9
    assert who[:6] == ["anna", "anna", "boris", "anna", "anna", "boris"]


def test_pages_keep_the_order_they_began_with(client: TestClient, database: Database) -> None:
    kitchen(client, database)
    author(client, database, "anna", [f"Пост {n}" for n in range(24)])
    reader(client, database)

    first = for_you(client)
    # Everything changes while the reader scrolls.
    database.fetch("UPDATE post SET trend_score = id")
    second = for_you(client, cursor=first["next_cursor"])

    keys = [(i["kind"], i["id"]) for page in (first, second) for i in page["items"]]
    assert len(first["items"]) == 20 and len(keys) == len(set(keys)) == 30
    assert second["next_cursor"] == ""


def test_seen_goes_below_and_ones_own_is_not_recommended(
    client: TestClient, database: Database
) -> None:
    known = kitchen(client, database)
    person = reader(client, database)
    cooked(database, person, known["Паста с курицей"])
    database.fetch(
        "INSERT INTO feed_seen (user_id, target_type, target_id, seen_at)"
        f" VALUES ({person}, 'recipe', {known['Ризотто']}, now() - interval '1 hour')"
    )
    database.fetch(f"UPDATE recipe SET author_id = {person} WHERE id = {known['Щи']}")

    order = titles(for_you(client))

    assert order[-1] == "Ризотто" and "Щи" not in order


def test_followers_only_and_closed_profiles_stay_out(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    author(client, database, "anna", ["Для своих"])
    database.fetch("UPDATE \"user\" SET closed = true WHERE handle = 'anna'")
    database.fetch("UPDATE recipe SET visibility = 'followers'")
    reader(client, database)
    assert for_you(client)["items"] == []

    follow(client, "cook")
    assert len(titles(for_you(client))) == 6


def test_the_reader_who_scrolls_later_gets_a_fresh_list(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    reader(client, database)
    # A cursor of long ago, or made up: from what is there now, without an error.
    assert for_you(client, cursor="fy_1000_0")["items"]
    assert for_you(client, cursor="fy_1000_999")["items"] == []
    assert for_you(client, cursor="junk")["items"]
    worker(database, recount=True)


def many(database: Database, cuisine: str, count: int, dish_type: str = "dinner") -> list[int]:
    """Published recipes of one cuisine by people of whom each has a few."""
    database.fetch(
        "INSERT INTO \"user\" (email, handle) SELECT 'chef' || n || '@example.com', 'chef' || n"
        " FROM generate_series(1, 40) n ON CONFLICT DO NOTHING"
    )
    database.fetch(
        "INSERT INTO recipe (author_id, slug, visibility, created_at)"
        f" SELECT u.id, '{cuisine}-{dish_type}-' || n, 'public', now() - interval '90 days'"
        f" FROM generate_series(1, {count}) n JOIN \"user\" u ON u.handle = 'chef' || (n % 40 + 1)"
    )
    database.fetch(
        "INSERT INTO recipe_revision (recipe_id, number, status, title, cuisine_id, dish_type_id)"
        " SELECT id, 1, 'published', slug,"
        f" (SELECT id FROM cuisine WHERE code = '{cuisine}'),"
        f" (SELECT id FROM dish_type WHERE code = '{dish_type}')"
        f" FROM recipe WHERE slug LIKE '{cuisine}-{dish_type}-%'"
    )
    database.fetch(
        "UPDATE recipe r SET published_revision_id = v.id FROM recipe_revision v"
        " WHERE v.recipe_id = r.id AND r.published_revision_id IS NULL"
    )
    rows = database.fetch(
        f"SELECT id FROM recipe WHERE slug LIKE '{cuisine}-{dish_type}-%' ORDER BY id"
    )
    return [row["id"] for row in rows]


def test_a_large_cuisine_does_not_drown_a_small_favourite(
    client: TestClient, database: Database
) -> None:
    # Of 150 Russian recipes the reader took 12, of 20 German ones 8: they love the German.
    russian, german = many(database, "russian", 150), many(database, "german", 20)
    database.reindex()
    person = reader(client, database)
    cooked(database, person, *russian[:12], *german[:8])

    first = titles(for_you(client))[:9]

    assert sum(title.startswith("german") for title in first) >= 7


def test_other_is_not_a_cuisine_one_can_love(client: TestClient, database: Database) -> None:
    other, german = many(database, "other", 60), many(database, "german", 30)
    database.reindex()
    person = reader(client, database)
    # Twice as much of "other", yet only the German dishes have something in common.
    cooked(database, person, *other[:20], *german[:12])

    first = titles(for_you(client))[:4]

    assert all(title.startswith("german") for title in first)


def test_a_kind_of_dish_may_be_the_taste(client: TestClient, database: Database) -> None:
    drinks = [i for c in ("russian", "italian") for i in many(database, c, 12, "drink")]
    many(database, "russian", 60)
    many(database, "italian", 60)
    database.reindex()
    person = reader(client, database)
    cooked(database, person, *drinks[::3])

    found = for_you(client)

    assert sum("drink" in title for title in titles(found)[:8]) >= 6


def test_one_recipe_does_not_come_back_at_once(client: TestClient, database: Database) -> None:
    ids = many(database, "russian", 30)
    database.fetch(
        'INSERT INTO post (author_id, text) SELECT id, handle FROM "user" WHERE handle IN'
        " ('chef11', 'chef12', 'chef13', 'chef14')"
    )
    database.fetch(f"INSERT INTO post_recipe SELECT id, 0, {ids[0]} FROM post")
    database.reindex()
    reader(client, database)

    items = for_you(client)["items"]
    about = [
        n for n, i in enumerate(items)
        if i["post"] or i["recipe"]["title"] == "russian-dinner-1"
    ]  # fmt: skip

    assert all(later - earlier > 10 for earlier, later in pairwise(about))


def test_guests_share_a_list_and_never_see_what_was_hidden_since(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    kitchen(client, database)
    author(client, database, "anna", ["Первый", "Второй", "Третий"])
    logout(client)
    made = []
    ranked = taste.ranked

    async def counting(*args: Any) -> Any:
        made.append(1)
        return await ranked(*args)

    monkeypatch.setattr(taste, "ranked", counting)
    # The clock may pass from one five minutes to the next in between.
    monkeypatch.setattr(taste, "GUESTS_SECONDS", 10**9)

    first = for_you(client)
    client.cookies.clear()
    assert for_you(client)["items"] == first["items"] and len(made) == 1

    database.fetch("UPDATE post SET hidden = true WHERE text = 'Первый'")
    database.fetch("UPDATE \"user\" SET closed = true WHERE handle = 'cook'")
    texts = [i["post"]["text"] for i in for_you(client)["items"] if i["post"]]
    assert sorted(texts) == ["Второй", "Третий"] and len(made) == 1

    # A person has a list of their own, made for them.
    reader(client, database)
    for_you(client)
    for_you(client)
    assert len(made) == 3


def test_a_list_is_kept_for_a_while_but_not_what_became_forbidden(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    known = kitchen(client, database)
    person = reader(client, database)
    # The clock may pass from one ten minutes to the next in between.
    monkeypatch.setattr(taste, "MEMBERS_SECONDS", 10**9)
    first = titles(for_you(client))
    assert "Паста с курицей" in first

    cooked(database, person, known["Щи"])
    assert titles(for_you(client)) == first

    # Hidden is hidden at once, and so is what the questionnaire forbids from now on.
    database.fetch(f"UPDATE recipe SET hidden = true WHERE id = {known['Борщ']}")
    assert "Борщ" not in titles(for_you(client))
    database.fetch(
        f"INSERT INTO consent (user_id, kind, version) VALUES ({person}, 'health_data', 'v1')"
    )
    database.fetch(f"INSERT INTO health_profile (user_id) VALUES ({person})")
    database.fetch(
        "INSERT INTO dietary_exclusion (user_id, ingredient_id, reason)"
        f" SELECT {person}, id, 'dislike' FROM ingredient WHERE name = 'Курица'"
    )
    assert "Паста с курицей" not in titles(for_you(client))


def test_of_the_posts_the_newest_and_the_popular_are_considered(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    author(client, database, "anna", ["Старый", "Старый, но популярный", "Новый", "Новее"])
    database.fetch("UPDATE post SET created_at = now() - (10 - id) * interval '1 day'")
    database.fetch("UPDATE post SET trend_score = 5 WHERE text LIKE '%популярный'")
    monkeypatch.setattr(taste, "RECENT_POSTS", 2)
    reader(client, database)

    texts = {i["post"]["text"] for i in for_you(client)["items"] if i["post"]}

    assert texts == {"Старый, но популярный", "Новый", "Новее"}
