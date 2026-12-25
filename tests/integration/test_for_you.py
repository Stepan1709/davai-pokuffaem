import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import login, logout
from .test_catalog import make, shelf
from .test_feed import author, follow
from .test_ingredients import sign_up
from .test_people import settings
from .test_popularity import worker
from .test_substitutions import lines

pytestmark = pytest.mark.integration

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


def test_the_cuisine_one_cooks_comes_first_and_says_why(
    client: TestClient, database: Database
) -> None:
    known = kitchen(client, database)
    person = reader(client, database)
    cooked(database, person, known["Паста с курицей"])

    found = for_you(client)

    assert set(titles(found)[:2]) == {"Ризотто", "Лазанья"}
    assert "итальянская" in found["items"][0]["reason"]
    # What is cooked already is known without us.
    assert "Паста с курицей" not in titles(found)
    assert found["cold"] is False


def test_products_matter_across_cuisines(client: TestClient, database: Database) -> None:
    known = kitchen(client, database)
    login(client)
    make(client, database, "Плов с курицей", lines(("Курица", "100")), cuisine="korean")
    make(client, database, "Каша", lines(("Семечки", "100")), cuisine="korean")
    logout(client)
    # A group of products is not named next to its product.
    database.fetch(
        "WITH g AS (INSERT INTO ingredient (name, name_normalized, source, status)"
        " VALUES ('Птица', 'птица', 'label', 'verified') RETURNING id)"
        " UPDATE ingredient SET parent_id = (SELECT id FROM g) WHERE name = 'Курица'"
    )
    database.reindex()
    person = reader(client, database)
    cooked(database, person, known["Паста с курицей"])

    found = for_you(client)

    order = titles(found)
    assert order.index("Плов с курицей") < order.index("Каша")
    [item] = [i for i in found["items"] if i["recipe"]["title"] == "Плов с курицей"]
    assert item["reason"] == "Вы часто выбираете: курица"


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
    known = kitchen(client, database)
    database.fetch(
        "INSERT INTO recipe (author_id, slug, visibility)"
        " SELECT author_id, 'extra-' || n, 'public' FROM recipe, generate_series(1, 12) n"
        f" WHERE id = {known['Ризотто']}"
    )
    database.fetch(
        "INSERT INTO recipe_revision (recipe_id, number, status, title, cuisine_id)"
        " SELECT id, 1, 'published', slug, (SELECT id FROM cuisine WHERE code = 'italian')"
        " FROM recipe WHERE slug LIKE 'extra-%'"
    )
    database.fetch(
        "UPDATE recipe r SET published_revision_id = v.id FROM recipe_revision v"
        " WHERE v.recipe_id = r.id AND r.slug LIKE 'extra-%'"
    )
    database.reindex()
    person = reader(client, database)
    cooked(database, person, known["Паста с курицей"])

    order = titles(for_you(client))

    assert order[4] in RUSSIAN and not set(order[:4]) & set(RUSSIAN)
    assert order[9] in RUSSIAN
    assert "новое" in for_you(client)["items"][4]["reason"].lower()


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
