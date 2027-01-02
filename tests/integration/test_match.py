import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import login, logout
from .test_boards import become, person
from .test_catalog import make, shelf
from .test_follows import post
from .test_for_you import kitchen
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def slug_of(database: Database, title: str) -> str:
    rows = database.fetch(
        "SELECT r.slug FROM recipe r JOIN recipe_revision v ON v.id = r.published_revision_id"
        f" WHERE v.title = '{title}'"
    )
    return str(rows[0]["slug"])


def page(client: TestClient, slug: str) -> dict:  # type: ignore[type-arg]
    reply = client.get(f"/recipe/{slug}/")
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def cards(client: TestClient, **params: str) -> list[tuple[str, int | None]]:
    found = client.get("/catalog", params=params).json()["found"]["cards"]
    return [(card["title"], card["match"]) for card in found]


def ids(database: Database, table: str, *names: str) -> list[int]:
    return [
        database.fetch(f"SELECT id FROM {table} WHERE code = '{name}'")[0]["id"] for name in names
    ]


def fond_of_italy(client: TestClient, database: Database) -> None:
    """Five marks by hand: enough for a percent at once."""
    italian, russian = ids(database, "cuisine", "italian", "russian")
    reply = post(
        client,
        "/my/taste",
        **{f"cuisine_{italian}": "1", f"cuisine_{russian}": "-1"},
        likes="Курица; Рис",
        dislikes="Свекла",
    )
    assert reply.status_code == 303, reply.text


def allergy(database: Database, handle: str, product: str) -> None:
    person_id = f"(SELECT id FROM \"user\" WHERE handle = '{handle}')"
    database.fetch(
        f"INSERT INTO consent (user_id, kind, version) VALUES ({person_id}, 'health_data', 'v1')"
    )
    database.fetch(f"INSERT INTO health_profile (user_id, kcal) VALUES ({person_id}, 2000)")
    database.fetch(
        "INSERT INTO dietary_exclusion (user_id, ingredient_id, reason)"
        f" SELECT {person_id}, id, 'dislike' FROM ingredient WHERE name = '{product}'"
    )


def test_a_newcomer_is_told_how_many_marks_are_missing(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    slug = slug_of(database, "Ризотто")
    assert "match" not in page(client, slug)
    assert all(match is None for _, match in cards(client))

    person(client, database, "anna")
    assert page(client, slug)["match"]["percent"] is None
    assert page(client, slug)["match"]["left"] == 5
    # The same dish marked twice is one mark.
    post(client, f"/recipe/{slug}/like")
    post(client, f"/cooked/{slug}/add")
    assert page(client, slug)["match"]["left"] == 4
    assert all(match is None for _, match in cards(client))
    assert client.get("/catalog", params={"sort": "match"}).json()["taste_left"] == 4


def test_the_taste_gives_a_percent_with_reasons_on_the_page_and_on_cards(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    person(client, database, "anna")
    fond_of_italy(client, database)

    close = page(client, slug_of(database, "Паста с курицей"))["match"]
    far = page(client, slug_of(database, "Борщ"))["match"]

    assert close["percent"] >= 70 > 40 > far["percent"]
    good = [r["text"] for r in close["reasons"] if r["good"]]
    against = [r["text"] for r in far["reasons"] if not r["good"]]
    assert "вам близка кухня: итальянская" in good
    assert "есть то, что вы любите: Курица" in good
    assert "не ваша кухня: русская" in against
    assert any(text.startswith("есть то, что вы не любите: Св") for text in against)

    shown = dict(cards(client))
    assert shown["Паста с курицей"] == close["percent"] and shown["Борщ"] == far["percent"]
    # In order, the best first, over the edges of pages too.
    ordered = [match for _, match in cards(client, sort="match")]
    assert ordered == sorted(ordered, key=lambda m: -(m or 0)) and ordered[0] == close["percent"]

    # On one's own recipes there is nothing to tell, and in this order they come last.
    become(client, "cook")
    fond_of_italy(client, database)
    assert page(client, slug_of(database, "Лазанья"))["match"] is None
    assert all(match is None for _, match in cards(client, sort="match"))

    # Nobody else sees it.
    logout(client)
    assert all(match is None for _, match in cards(client))
    person(client, database, "boris")
    assert all(match is None for _, match in cards(client))


def test_the_order_goes_on_over_pages(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from davai_pokuffaem.catalog import search

    kitchen(client, database)
    person(client, database, "anna")
    fond_of_italy(client, database)
    whole = cards(client, sort="match")
    monkeypatch.setattr(search, "PAGE", 2)

    seen, address = [], "/catalog?sort=match"
    while address:
        reply = client.get(address).json()
        seen += [(card["title"], card["match"]) for card in reply["found"]["cards"]]
        address = reply["next_url"]

    assert seen == whole and len(seen) == 6


def test_the_opinion_of_a_cooked_dish_is_private_and_counts(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    person(client, database, "anna")
    fond_of_italy(client, database)
    slug = slug_of(database, "Паста с курицей")
    before = page(client, slug)["match"]["percent"]

    # Of a dish never cooked there is nothing to say.
    assert post(client, f"/cooked/{slug}/opinion", value="yes").status_code == 404
    post(client, f"/cooked/{slug}/add")
    assert post(client, f"/cooked/{slug}/opinion", value="great").status_code == 422
    assert post(client, f"/cooked/{slug}/opinion", value="no").json()["opinion"] == "no"

    after = page(client, slug)
    assert after["cooked"]["opinion"] == "no"
    assert after["match"]["percent"] <= 10 < before
    assert after["match"]["reasons"] == [{"good": False, "text": "В прошлый раз не понравилось"}]
    # Another answer takes its place at once, an empty one takes it back.
    post(client, f"/cooked/{slug}/opinion", value="yes")
    assert page(client, slug)["match"]["percent"] >= 90
    assert post(client, f"/cooked/{slug}/opinion", value="").json()["opinion"] is None

    post(client, f"/cooked/{slug}/opinion", value="no")
    logout(client)
    login(client, "cook@example.com")
    assert "opinion" not in client.get("/u/anna").text
    assert page(client, slug)["cooked"]["opinion"] is None

    # The mark taken back takes the opinion with it.
    become(client, "anna")
    post(client, f"/cooked/{slug}/remove")
    assert database.fetch("SELECT 1 FROM dish_opinion") == []


def test_what_is_forbidden_is_nothing_and_tells_the_percent_with_a_replacement(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    person(client, database, "anna")
    allergy(database, "anna", "Рис")
    slug = slug_of(database, "Ризотто")

    # Known at once, before any mark of the taste.
    found = page(client, slug)["match"]
    assert found["percent"] == 0 and found["instead"] is None

    fond_of_italy(client, database)
    database.fetch(
        "INSERT INTO substitution (revision_id, line_key, kind, status, origin, line_sig,"
        " ingredient_id) SELECT ri.revision_id, ri.line_key, 'other', 'active', 'author', '',"
        " (SELECT id FROM ingredient WHERE name = 'Курица')"
        " FROM recipe_ingredient ri JOIN ingredient i ON i.id = ri.ingredient_id"
        " WHERE i.name = 'Рис'"
    )
    found = page(client, slug)
    assert found["verdict"]["instead"] == [{"old": "Рис", "new": "Курица"}]
    assert found["match"]["percent"] == 0 and found["match"]["instead"] >= 50

    database.fetch("DELETE FROM substitution")
    # Hidden in the catalog as before; with everything shown it is 0%.
    assert "Ризотто" not in dict(cards(client))
    assert dict(cards(client, all="1"))["Ризотто"] == 0


def test_the_goals_of_the_day_are_told_apart(client: TestClient, database: Database) -> None:
    kitchen(client, database)
    person(client, database, "anna")
    slug = slug_of(database, "Паста с курицей")
    assert page(client, slug)["fit"] is None
    allergy(database, "anna", "Свекла")
    kcal = database.fetch(
        "SELECT s.kcal FROM recipe_search s JOIN recipe r ON r.id = s.recipe_id"
        f" WHERE r.slug = '{slug}'"
    )[0]["kcal"]

    fit = page(client, slug)["fit"]
    assert fit == {"parts": [["калории", round(kcal * 100 / 2000)]], "fits": True}
    database.fetch(f"UPDATE health_profile SET kcal = {int(kcal * 2)}")
    assert page(client, slug)["fit"] == {"parts": [["калории", 50]], "fits": False}
    database.fetch("UPDATE consent SET revoked_at = now() WHERE kind = 'health_data'")
    assert page(client, slug)["fit"] is None


def test_the_page_of_taste_keeps_the_marks(client: TestClient, database: Database) -> None:
    shelf(client, database)
    logout(client)
    assert client.get("/my/taste").status_code == 403
    person(client, database, "anna")
    fond_of_italy(client, database)

    found = client.get("/my/taste").json()
    marked = {one["name"]: one["mark"] for one in found["cuisines"] if one["mark"]}
    assert marked == {"итальянская": 1, "русская": -1}
    assert found["likes"] == ["Курица", "Рис"] and len(found["dislikes"]) == 1
    assert found["left"] == 0 and found["marks"] == 5
    assert "другая" not in {one["name"] for one in found["cuisines"]}

    refused = post(client, "/my/taste", likes="Рис; Единорог", dislikes="рис")
    assert refused.status_code == 422
    errors = refused.json()["errors"]
    assert "Единорог" in errors["likes"] and "и любимое, и нелюбимое" in errors["dislikes"]
    # Nothing was lost by the refusal; an empty form clears everything.
    assert client.get("/my/taste").json()["marks"] == 5
    post(client, "/my/taste")
    assert client.get("/my/taste").json()["marks"] == 0


def test_the_taste_is_in_the_export_and_goes_with_the_account(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    person(client, database, "anna")
    fond_of_italy(client, database)
    slug = slug_of(database, "Щи")
    post(client, f"/cooked/{slug}/add")
    post(client, f"/cooked/{slug}/opinion", value="ok")

    taste = client.get("/profile/export").json()["taste"]
    assert taste["opinions"] == [{"recipe": slug, "liked": "so-so", "place": None}]
    assert {"name": "итальянская", "likes": True} in taste["choices"]

    assert post(client, "/profile/delete", confirm="on").status_code == 303
    assert database.fetch("SELECT 1 FROM taste_choice") == []
    assert database.fetch("SELECT 1 FROM dish_opinion") == []


def test_the_recommendations_know_the_marks_and_the_opinions(
    client: TestClient, database: Database
) -> None:
    kitchen(client, database)
    person(client, database, "anna")
    fond_of_italy(client, database)

    found = client.get("/feed", params={"tab": "for_you"}).json()["feed"]
    titles = [i["recipe"]["title"] for i in found["items"] if i["recipe"]]

    # Not a word was cooked, but the taste is known: no Russian dishes, and not a cold start.
    assert found["cold"] is False
    assert set(titles) == {"Паста с курицей", "Ризотто", "Лазанья"}
    assert all(i["recipe"]["match"] for i in found["items"] if i["recipe"])


def test_optional_products_do_not_make_a_dish_unsuitable(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Каша", lines(("Рис", "100"), ("Молоко", "50")))
    logout(client)
    database.fetch(
        "UPDATE recipe_ingredient SET optional = true"
        " WHERE ingredient_id = (SELECT id FROM ingredient WHERE name = 'Молоко')"
    )
    database.reindex()
    person(client, database, "anna")
    fond_of_italy(client, database)
    allergy(database, "anna", "Молоко")

    found = page(client, slug_of(database, "Каша"))
    assert found["verdict"]["problems"][0]["optional"] is True
    assert found["match"]["percent"] > 0
    assert dict(cards(client))["Каша"] == found["match"]["percent"]
