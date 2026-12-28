from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from .conftest import Database
from .forms import csrf_token, logout
from .test_ingredients import sign_up
from .test_profiles import fill
from .test_recipes import cook, form, new_recipe, send
from .test_substitutions import lines, product, swap

pytestmark = pytest.mark.integration


def make(
    client: TestClient,
    database: Database,
    title: str,
    rows: list[dict[str, str]],
    **fields: str,
) -> str:
    """Publish a recipe through the real flow; returns its address."""
    edit = new_recipe(client)
    response = send(
        client, edit, form(database, rows, ["Смешать."], title=title, **fields), "submit"
    )
    assert response.status_code == 303, response.text
    database.run_jobs()
    [row] = database.fetch("SELECT slug FROM recipe ORDER BY id DESC LIMIT 1")
    assert row["slug"], f"{title} was not published"
    return f"/recipe/{row['slug']}/"


def shelf(client: TestClient, database: Database) -> None:
    """A cook and a small directory."""
    cook(client, database)
    product(database, "Курица", 200, 20, 0, ("poultry",))
    product(database, "Рис", 350, 7, 78)
    product(database, "Капуста", 28, 1, 5)
    product(database, "Свекла", 43, 2, 10)
    product(database, "Грецкий орех", 650, 15, 14, ("nuts",))
    product(database, "Семечки", 550, 20, 20)
    product(database, "Молоко", 60, 3, 5, ("milk",))
    product(database, "Мука", 360, 10, 76)


def titles(response) -> list[str]:  # type: ignore[no-untyped-def]
    return [card["title"] for card in response.json()["found"]["cards"]]


def search(client: TestClient, **params: str):  # type: ignore[no-untyped-def]
    return client.get("/catalog", params=params)


def seeded(client: TestClient, database: Database) -> None:
    shelf(client, database)
    make(
        client,
        database,
        "Курица с рисом",
        lines(("Курица", "300"), ("Рис", "100")),
        cuisine="russian",
        dish_type="lunch",
        difficulty="easy",
        total_minutes="40",
    )
    make(
        client,
        database,
        "Борщ",
        lines(("Свекла", "200"), ("Капуста", "200")),
        cuisine="russian",
        dish_type="lunch",
        difficulty="medium",
        total_minutes="90",
    )
    make(
        client,
        database,
        "Ореховый пирог",
        lines(("Мука", "200"), ("Грецкий орех", "100")),
        cuisine="french",
        dish_type="dessert",
        difficulty="hard",
        total_minutes="60",
    )


def test_search_finds_word_forms_ingredients_and_tags(
    client: TestClient, database: Database
) -> None:
    seeded(client, database)

    assert titles(search(client, q="курицей")) == ["Курица с рисом"]
    assert titles(search(client, q="свекла")) == ["Борщ"]
    assert titles(search(client, q="ЁЛКА курицы")) == []
    assert titles(search(client, q="орехи")) == ["Ореховый пирог"]
    assert titles(search(client, q="мука")) == ["Ореховый пирог"]


def test_search_survives_one_typo_from_four_letters(client: TestClient, database: Database) -> None:
    seeded(client, database)

    assert titles(search(client, q="курнца")) == ["Курица с рисом"]
    assert titles(search(client, q="капутса")) == ["Борщ"]
    assert titles(search(client, q="борш")) == ["Борщ"]
    assert titles(search(client, q="квантовый")) == []


def test_sporty_filter_keeps_only_sporty_recipes(client: TestClient, database: Database) -> None:
    seeded(client, database)
    # 200 kcal, 20 g of protein and no carbohydrates in 100 g: within the default limits.
    make(client, database, "Курица на пару", lines(("Курица", "300")), dish_type="dinner")

    assert titles(search(client, sporty="1")) == ["Курица на пару"]
    assert "Курица на пару" in titles(search(client, sporty="1", q="курица"))
    assert len(titles(search(client))) == 4


def test_filters_by_cuisine_dish_type_time_and_difficulty(
    client: TestClient, database: Database
) -> None:
    seeded(client, database)

    assert sorted(titles(search(client, cuisine="russian"))) == ["Борщ", "Курица с рисом"]
    assert titles(search(client, dish_type="dessert")) == ["Ореховый пирог"]
    assert titles(search(client, max_minutes="45")) == ["Курица с рисом"]
    assert titles(search(client, difficulty="hard")) == ["Ореховый пирог"]
    assert titles(search(client, q="пирог", cuisine="russian")) == []


def test_filters_by_nutrition_per_serving(client: TestClient, database: Database) -> None:
    seeded(client, database)

    # Borscht: 200 g of beet and cabbage, 2 servings, about 71 kcal each.
    assert titles(search(client, kcal_max="100")) == ["Борщ"]
    assert "Борщ" not in titles(search(client, kcal_min="100"))
    assert titles(search(client, protein_min="30")) == ["Курица с рисом"]


def test_filters_by_excluded_products_diet_and_variant(
    client: TestClient, database: Database
) -> None:
    seeded(client, database)

    assert "Курица с рисом" not in titles(search(client, exclude="Курица"))
    assert titles(search(client, exclude="курица\nрис\nмука")) == ["Борщ"]
    assert sorted(titles(search(client, diet="vegan"))) == ["Борщ", "Ореховый пирог"]
    assert titles(search(client, diet="vegetarian", exclude="Мука")) == ["Борщ"]


def test_filter_for_a_variant_without_an_ingredient(client: TestClient, database: Database) -> None:
    shelf(client, database)
    edit = new_recipe(client)
    nuts = lines(("Мука", "200"), ("Грецкий орех", "100"))
    send(
        client,
        edit,
        form(database, nuts, ["Смешать."], title="Пирог", **swap(1, name="Семечки")),
        "submit",
    )
    database.run_jobs()
    make(client, database, "Кекс", lines(("Мука", "200"), ("Грецкий орех", "100")))

    assert titles(search(client, without="nut_free")) == ["Пирог"]


def test_profile_exclusions_apply_by_default_and_can_be_switched_off(
    client: TestClient, database: Database
) -> None:
    seeded(client, database)
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["nuts"], dislikes="Свекла")

    mine = search(client, cuisine="french")
    assert titles(mine) == [] and mine.json()["found"]["personal"] is True
    assert titles(search(client, cuisine="russian")) == ["Курица с рисом"]
    assert "private" in mine.headers["cache-control"]

    everything = search(client, cuisine="french", all="1")
    assert titles(everything) == ["Ореховый пирог"]
    problems = [p for card in everything.json()["found"]["cards"] for p in card["problems"]]
    assert any("аллерген" in problem for problem in problems)


def test_guest_gets_no_personal_filtering(client: TestClient, database: Database) -> None:
    seeded(client, database)
    logout(client)

    assert len(titles(search(client))) == 3


def test_what_to_cook_from_what_there_is_sorts_by_the_share_of_what_is_at_hand(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Рис с курицей", lines(("Курица", "300"), ("Рис", "100")))
    make(
        client,
        database,
        "Пудинг",
        lines(("Рис", "100"), ("Молоко", "200"), ("Мука", "20"), ("Семечки", "5")),
    )
    make(client, database, "Курица", lines(("Курица", "400")))

    response = search(client, have="рис\nкурица")

    assert titles(response) == ["Рис с курицей", "Курица", "Пудинг"]
    assert "1 из 4" in response.text and "2 из 2" in response.text and "1 из 1" in response.text
    assert titles(search(client, have="кефир")) == []


def test_unpublished_and_hidden_recipes_are_not_listed(
    client: TestClient, database: Database
) -> None:
    seeded(client, database)
    new_recipe(client)

    assert len(titles(search(client))) == 3
    database.fetch("UPDATE recipe SET hidden = true WHERE slug IS NOT NULL")
    assert titles(search(client)) == []


def test_edit_of_a_published_recipe_shows_in_search_after_it_is_published(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    page = make(client, database, "Каша", lines(("Рис", "100")))
    assert titles(search(client, q="пюре")) == []
    [row] = database.fetch("SELECT id FROM recipe")
    draft = client.post(
        f"/my/recipes/{row['id']}/revise",
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    ).headers["location"]
    send(client, draft, form(database, lines(("Рис", "100")), ["Смешать."], title="Пюре"), "submit")
    database.run_jobs()

    assert titles(search(client, q="пюре")) == ["Пюре"]
    assert titles(search(client, q="каша")) == []
    assert page


def counted(client: TestClient, action: Callable[[], object]) -> int:
    """How many statements the application sent to the database while doing this."""
    engine = client.app.state.engine.sync_engine  # type: ignore[attr-defined]
    total = []
    listener = lambda *args: total.append(1)  # noqa: E731
    event.listen(engine, "before_cursor_execute", listener)
    try:
        action()
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    return len(total)


def bulk(database: Database, count: int, start: int = 1) -> None:
    database.fetch(
        "INSERT INTO recipe (slug, author_id) SELECT 'seed-' || n, NULL FROM generate_series("
        f"{start}, {start + count - 1}) n"
    )
    database.fetch(
        "INSERT INTO recipe_revision (recipe_id, number, status, title, servings, total_minutes,"
        " kcal_total) SELECT id, 1, 'published', 'Салат ' || id || ' с огурцом', 2, id % 120,"
        " 400 FROM recipe WHERE slug LIKE 'seed-%' AND published_revision_id IS NULL"
    )
    database.fetch(
        "UPDATE recipe SET published_revision_id = (SELECT id FROM recipe_revision rr"
        " WHERE rr.recipe_id = recipe.id) WHERE slug LIKE 'seed-%'"
    )


def pages(client: TestClient, **params: str) -> list[list[str]]:
    result: list[list[str]] = []
    response = search(client, **params)
    while True:
        result.append(titles(response))
        link = response.json()["next_url"]
        if not link:
            return result
        response = client.get(link)


def test_pagination_by_key_has_no_gaps_or_repeats_in_every_sort(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    bulk(database, 95)
    database.reindex()

    for sort in ("new", "fast", "relevance"):
        params = {"sort": sort} | ({"q": "огурцом"} if sort == "relevance" else {})
        got = pages(client, **params)
        flat = [title for page in got for title in page]
        assert len(got) == 5 and len(flat) == 95, sort
        assert len(set(flat)) == 95, sort
    assert pages(client, sort="new")[0][0] == "Салат 95 с огурцом"
    fast = [t for p in pages(client, sort="fast") for t in p]
    minutes = [int(t.split()[1]) % 120 for t in fast]
    assert minutes == sorted(minutes)


def test_number_of_queries_does_not_grow_with_the_number_of_recipes(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    bulk(database, 50)
    database.reindex()
    scenarios = {
        "words": lambda: search(client, q="огурцом"),
        "typo": lambda: search(client, q="огурцм", cuisine="russian"),
        "all": lambda: search(client, sort="fast"),
        "have": lambda: search(client, have="рис"),
    }
    # The taste of the reader is learnt once and kept: not a part of the searches.
    search(client, q="рис")
    before = {name: counted(client, action) for name, action in scenarios.items()}
    bulk(database, 2950, start=51)
    database.reindex()

    after = {name: counted(client, action) for name, action in scenarios.items()}

    assert after == before, (before, after)
    assert max(after.values()) <= 14, after
    big = search(client, q="огурцом", sort="new")
    assert big.status_code == 200 and len(titles(big)) == 20


def test_product_hints_start_with_the_typed_letters(client: TestClient, database: Database) -> None:
    shelf(client, database)
    database.fetch(
        "INSERT INTO ingredient_synonym (ingredient_id, name, name_normalized)"
        " SELECT id, 'Кура', 'кура' FROM ingredient WHERE name = 'Курица' RETURNING ingredient_id"
    )
    product(database, "Кумкват", status="pending")
    logout(client)

    hints = client.get("/api/ingredients/suggest", params={"q": "ку"})

    assert hints.status_code == 200
    # By the beginning of a name or a synonym, each product once; unchecked products are not hinted.
    assert hints.json() == ["Курица"]
    assert client.get("/api/ingredients/suggest", params={"q": "ап"}).json() == []
    assert client.get("/api/ingredients/suggest", params={"q": "  "}).json() == []
    assert client.get("/api/ingredients/suggest", params={"q": "М"}).json() == ["Молоко", "Мука"]


def test_product_hints_are_at_most_ten(client: TestClient, database: Database) -> None:
    for n in range(12):
        product(database, f"Сыр {n:02}")

    assert len(client.get("/api/ingredients/suggest", params={"q": "сыр"}).json()) == 10


def test_a_product_both_at_hand_and_excluded_is_only_excluded(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Рис с курицей", lines(("Курица", "300"), ("Рис", "100")))
    make(client, database, "Рис", lines(("Рис", "100")))

    response = search(client, have="рис; курица", exclude="курица")

    assert titles(response) == ["Рис"]
    assert response.json()["found"]["conflicts"] == ["Курица"]


def test_a_recipe_with_a_safe_replacement_is_found_by_those_who_exclude_the_product(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    product(database, "Молоко", 60, 3, 5, ("milk", "lactose"))
    product(database, "Соевое молоко", 54, 3, 6)
    edit = new_recipe(client)
    rows = lines(("Мука", "200"), ("Молоко", "300"))
    send(
        client,
        edit,
        form(
            database,
            rows,
            ["Влить молоко."],
            title="Блины",
            **swap(1, "lactose_free", name="Соевое молоко"),
        ),
        "submit",
    )
    database.run_jobs()
    make(client, database, "Каша", lines(("Рис", "100"), ("Молоко", "300")))

    found = search(client, exclude="Молоко")

    assert titles(found) == ["Блины"]
    [card] = found.json()["found"]["cards"]
    assert card["swaps"] == ["Молоко → Соевое молоко"]
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["milk"])
    mine = search(client)
    assert titles(mine) == ["Блины"]
    assert mine.json()["found"]["cards"][0]["swaps"] == ["Молоко → Соевое молоко"]


def test_a_product_at_hand_lifts_the_profile_ban_on_it_only(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    product(database, "Сыр", 350, 25, 0, ("milk",))
    make(client, database, "Каша", lines(("Рис", "100"), ("Молоко", "300")))
    make(client, database, "Рис с сыром", lines(("Рис", "100"), ("Сыр", "50")))
    make(client, database, "Сырники", lines(("Молоко", "100"), ("Сыр", "100")))
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["milk"], dislikes="Мука")

    assert titles(search(client, have="Рис")) == []
    # Cooking for someone else: what is at hand counts, the rest of the profile still does.
    assert titles(search(client, have="Рис; Молоко")) == ["Каша"]
    assert titles(search(client, have="Молоко")) == ["Каша"]


def test_a_product_at_hand_does_not_lift_the_diet_or_an_exclusion_of_the_same_search(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Каша", lines(("Рис", "100"), ("Молоко", "300")))
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["milk"])

    assert titles(search(client, have="Молоко", diet="vegan")) == []
    assert titles(search(client, have="Молоко", exclude="Молоко")) == []


def optional(name: str, qty: str) -> dict[str, str]:
    return {"name": name, "qty": qty, "optional": "1"}


def test_an_optional_line_does_not_count_in_exclusions_diets_and_the_profile(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Салат", [*lines(("Капуста", "200")), optional("Грецкий орех", "30")])
    make(client, database, "Ореховый салат", lines(("Капуста", "200"), ("Грецкий орех", "30")))
    make(client, database, "Каша", [*lines(("Рис", "100")), optional("Молоко", "100")])

    found = search(client, exclude="Грецкий орех")
    assert titles(found) == ["Каша", "Салат"]
    salad = next(c for c in found.json()["found"]["cards"] if c["title"] == "Салат")
    assert salad["swaps"] == ["без «Грецкий орех» (по желанию)"]
    assert titles(search(client, diet="vegan")) == ["Каша", "Ореховый салат", "Салат"]
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["nuts"])
    assert titles(search(client)) == ["Каша", "Салат"]


def test_a_product_at_hand_lifts_the_diet_of_the_profile_for_it(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Каша", lines(("Рис", "100"), ("Молоко", "300")))
    make(client, database, "Курица с молоком", lines(("Курица", "100"), ("Молоко", "300")))
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, diet="vegan")

    assert titles(search(client)) == []
    assert titles(search(client, have="Молоко")) == ["Каша"]
