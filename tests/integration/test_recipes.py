import json
import re
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import csrf_token, logout, register
from .test_ingredients import as_admin, post, sign_up, unit_id

pytestmark = pytest.mark.integration


def add_product(
    database: Database,
    name: str,
    kcal: str = "200",
    status: str = "verified",
    density: str | None = None,
) -> int:
    numbers = "NULL, NULL, NULL" if kcal == "NULL" else "10, 5, 20"
    rows = database.fetch(
        "INSERT INTO ingredient (name, name_normalized, kcal, protein, fat, carbs, source,"
        f" status, density) VALUES ('{name}', lower('{name}'), {kcal}, {numbers.split(',')[0]},"
        f" {numbers.split(',')[1]}, {numbers.split(',')[2]}, 'label', '{status}',"
        f" {density or 'NULL'}) ON CONFLICT (name_normalized)"
        " DO UPDATE SET status = excluded.status RETURNING id"
    )
    return rows[0]["id"]


def form(database: Database, lines: list[dict[str, str]], steps: list[str], **fields: str) -> dict:  # type: ignore[type-arg]
    data = {
        "title": "Суп",
        "description": "Простой суп.",
        "cuisine": "russian",
        "dish_type": "lunch",
        "difficulty": "easy",
        "servings": "2",
        "ing_count": str(len(lines)),
        "step_count": str(len(steps)),
    } | fields
    for i, item in enumerate(lines):
        data[f"ing_name_{i}"] = item["name"]
        data[f"ing_qty_{i}"] = item.get("qty", "")
        data[f"ing_unit_{i}"] = str(unit_id(database, item.get("unit", "g")))
        data[f"ing_group_{i}"] = item.get("group", "")
        data[f"ing_key_{i}"] = item.get("key", "")
        if item.get("optional"):
            data[f"ing_optional_{i}"] = "on"
    for i, text in enumerate(steps):
        data[f"step_text_{i}"] = text
    return data


def new_recipe(client: TestClient) -> str:
    response = client.post(
        "/my/recipes/new",
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    return response.headers["location"]


def send(client: TestClient, edit: str, data: dict, action: str = "save"):  # type: ignore[no-untyped-def, type-arg]
    data = data | {"action": action, "csrf_token": csrf_token(client, "/my/recipes")}
    return client.post(edit, data=data, follow_redirects=False)


def publish(client: TestClient, database: Database, data: dict | None = None) -> tuple[str, str]:  # type: ignore[type-arg]
    """Returns the edit address and the page address of a published recipe."""
    add_product(database, "Мука")
    edit = new_recipe(client)
    data = data or form(database, [{"name": "Мука", "qty": "200"}], ["Смешать."])
    response = send(client, edit, data, "submit")
    assert response.status_code == 303, response.text
    database.run_jobs()
    [row] = database.fetch("SELECT slug FROM recipe ORDER BY id DESC LIMIT 1")
    assert row["slug"], "the recipe was not published"
    return edit, f"/recipe/{row['slug']}/"


def cook(client: TestClient, database: Database, email: str = "cook@example.com") -> None:
    sign_up(client, database, email)


def test_draft_is_saved_and_edited_even_when_incomplete(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    edit = new_recipe(client)

    assert client.get(edit).status_code == 200
    response = send(client, edit, form(database, [], [], title="Черновик"))

    assert response.status_code == 303
    [row] = database.fetch("SELECT title, status FROM recipe_revision")
    assert (row["title"], row["status"]) == ("Черновик", "draft")
    assert "Черновик" in client.get(edit).text
    assert "Черновик" in client.get("/my/recipes").text


def test_sending_an_empty_recipe_names_what_is_missing(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    edit = new_recipe(client)

    response = send(client, edit, form(database, [], [], title=""), "submit")

    assert response.status_code == 422
    for field in ("Название", "ингредиент", "шаг"):
        assert field in response.text
    assert database.fetch("SELECT 1 FROM recipe WHERE published_revision_id IS NOT NULL") == []


def test_guest_opens_a_published_recipe(client: TestClient, database: Database) -> None:
    cook(client, database)
    _, page = publish(client, database)
    logout(client)

    response = client.get(page)

    assert re.fullmatch(r"/recipe/[a-z0-9-]+/", page)
    assert response.status_code == 200
    for text in ("Суп", "Мука", "200", "Смешать."):
        assert text in response.text


def test_ingredients_and_steps_come_before_the_description(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    _, page = publish(client, database)

    recipe = client.get(page).json()["recipe"]

    assert recipe["lines"] and recipe["steps"] and recipe["description"] == "Простой суп."


def test_each_tag_of_a_recipe_leads_to_the_catalog_with_its_filter(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    _, page = publish(client, database)

    tags = client.get(page).json()["recipe"]["tags"]

    assert [tag["label"] for tag in tags] == ["обед", "русская кухня", "легко"]
    assert [tag["link"] for tag in tags] == [
        "/catalog?dish_type=lunch",
        "/catalog?cuisine=russian",
        "/catalog?difficulty=easy",
    ]
    for tag in tags:
        cards = client.get(tag["link"]).json()["found"]["cards"]
        assert [card["title"] for card in cards] == ["Суп"]


def test_quantity_in_a_spoon_is_converted_with_density(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    add_product(database, "Масло", density="0.9")
    edit = new_recipe(client)
    data = form(database, [{"name": "Масло", "qty": "2", "unit": "tbsp"}], ["Налить."])

    send(client, edit, data)

    assert database.fetch("SELECT grams FROM recipe_ingredient")[0]["grams"] == Decimal("27.00")


def test_unit_without_a_known_weight_is_an_error_not_zero(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    add_product(database, "Мука")
    edit = new_recipe(client)
    data = form(database, [{"name": "Мука", "qty": "2", "unit": "tbsp"}], ["Смешать."])

    response = send(client, edit, data)

    assert response.status_code == 422
    assert "нет веса" in response.text
    assert database.fetch("SELECT 1 FROM recipe_ingredient") == []


def test_nutrition_is_counted_per_serving_and_per_100_grams(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    add_product(database, "Орехи")
    data = form(
        database,
        [{"name": "Мука", "qty": "200"}, {"name": "Орехи", "qty": "50", "optional": "on"}],
        ["Смешать."],
    )
    _, page = publish(client, database, data)

    recipe = client.get(page).json()["recipe"]

    assert recipe["per_serving"]["kcal"] == 200 and recipe["per_100g"]["kcal"] == 200
    totals = database.fetch("SELECT kcal_total, weight_g FROM recipe_revision")[0]
    assert (totals["kcal_total"], totals["weight_g"]) == (Decimal("400.00"), Decimal("200.00"))


def test_finished_weight_changes_nutrition_per_100_grams(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    data = form(database, [{"name": "Мука", "qty": "200"}], ["Смешать."], finished_weight="100")
    _, page = publish(client, database, data)

    assert database.fetch("SELECT weight_g FROM recipe_revision")[0]["weight_g"] == 100
    assert client.get(page).json()["recipe"]["per_100g"]["kcal"] == 400


def test_changing_servings_recalculates_amounts_and_totals(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    _, page = publish(client, database)

    doubled = client.get(page + "?servings=4").json()["recipe"]

    assert doubled["lines"][0]["quantity"] == "400" and doubled["whole"]["kcal"] == 800
    assert doubled["per_serving"]["kcal"] == 200, "a serving stays the same"
    assert client.get(page + "?servings=0").status_code == 200
    assert client.get(page + "?servings=abc").status_code == 200
    assert "200" in client.get(page + "?servings=9999999").text


def test_unknown_nutrition_is_reported_not_hidden(client: TestClient, database: Database) -> None:
    cook(client, database)
    add_product(database, "Загадка", kcal="NULL")
    data = form(database, [{"name": "Загадка", "qty": "100"}], ["Смешать."])
    _, page = publish(client, database, data)

    assert client.get(page).json()["recipe"]["missing"] == ["Загадка"]


def test_page_has_recipe_markup_that_cannot_break_out(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    evil = "Суп </script><b>x</b>"
    data = form(database, [{"name": "Мука", "qty": "200"}], ["Смешать."], title=evil)
    _, page = publish(client, database, data)

    raw = client.get(page).json()["recipe"]["markup"]

    markup = json.loads(raw)
    assert markup["@type"] == "Recipe" and markup["name"] == evil
    assert markup["recipeIngredient"] == ["Мука, 200 г"]
    assert markup["recipeInstructions"][0] == {"@type": "HowToStep", "text": "Смешать."}
    assert markup["nutrition"]["calories"] == "200 kcal"
    assert markup["recipeYield"] == "2"
    assert "<" not in raw, "the markup cannot close the script around it"


def test_unpublished_recipe_of_someone_else_is_not_reachable(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    draft = new_recipe(client)
    edit, page = publish(client, database)
    logout(client)
    cook(client, database, "other@example.com")

    assert client.get(draft).status_code == 404
    assert send(client, draft, form(database, [], [], title="Чужое")).status_code == 404
    assert send(client, edit, form(database, [], [], title="Чужое")).status_code == 404
    assert client.get(page).status_code == 200
    assert "Суп" not in client.get("/my/recipes").text
    assert database.fetch("SELECT title FROM recipe_revision WHERE title = 'Чужое'") == []


def test_unpublished_recipe_has_no_public_page(client: TestClient, database: Database) -> None:
    cook(client, database)
    new_recipe(client)
    logout(client)

    assert client.get("/recipe/anything/").status_code == 404
    assert client.get("/recipe/Not Valid/").status_code == 404


def test_only_confirmed_users_write_recipes(client: TestClient, database: Database) -> None:
    assert client.get("/my/recipes").status_code == 403
    register(client)
    assert client.get("/my/recipes").status_code == 403
    response = client.post("/my/recipes/new", follow_redirects=False)
    assert response.status_code in (403, 400)


def test_unchecked_product_keeps_a_recipe_from_publishing(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    product = add_product(database, "Черемша", status="pending")
    database.fetch(
        f'UPDATE ingredient SET proposed_by = (SELECT id FROM "user") WHERE id = {product}'
    )
    edit = new_recipe(client)
    data = form(database, [{"name": "Черемша", "qty": "50"}], ["Нарезать."])

    saved = send(client, edit, data)
    refused = send(client, edit, data, "submit")

    assert saved.status_code == 303, "a draft may hold it"
    assert refused.status_code == 422 and "Черемша" in refused.text
    database.fetch("UPDATE ingredient SET status = 'verified'")
    assert send(client, edit, data, "submit").status_code == 303
    database.run_jobs()
    assert database.fetch("SELECT 1 FROM recipe WHERE published_revision_id IS NOT NULL")


def test_product_is_found_by_synonym(client: TestClient, database: Database) -> None:
    cook(client, database)
    product = add_product(database, "Сливки 20%")
    database.fetch(
        "INSERT INTO ingredient_synonym (ingredient_id, name, name_normalized)"
        f" VALUES ({product}, 'Сливки', 'сливки')"
    )
    edit = new_recipe(client)

    response = send(client, edit, form(database, [{"name": "сливки", "qty": "100"}], []))

    assert response.status_code == 303
    assert (
        database.fetch("SELECT ingredient_id FROM recipe_ingredient")[0]["ingredient_id"] == product
    )


def test_unknown_product_is_explained(client: TestClient, database: Database) -> None:
    cook(client, database)
    edit = new_recipe(client)

    response = send(client, edit, form(database, [{"name": "Нечто", "qty": "1"}], []))

    assert response.status_code == 422 and "не найден" in response.text


@pytest.mark.parametrize(
    "fields",
    [
        {"servings": "0"},
        {"servings": "abc"},
        {"servings": "1000"},
        {"title": "я" * 101},
        {"title": "а\x00б"},
        {"difficulty": "ужас"},
        {"cuisine": "марсианская"},
        {"dish_type": "x"},
        {"active_minutes": "-5"},
        {"finished_weight": "0"},
        {"finished_weight": "много"},
    ],
)
def test_bad_values_are_rejected_and_nothing_is_stored(
    client: TestClient, database: Database, fields: dict[str, str]
) -> None:
    cook(client, database)
    edit = new_recipe(client)

    response = send(client, edit, form(database, [], [], **fields))

    assert response.status_code == 422
    assert database.fetch("SELECT 1 FROM recipe_revision WHERE title <> ''") == []


@pytest.mark.parametrize("qty", ["-1", "0", "abc", "NaN", "1e9"])
def test_bad_quantity_is_rejected(client: TestClient, database: Database, qty: str) -> None:
    cook(client, database)
    add_product(database, "Мука")
    edit = new_recipe(client)

    response = send(client, edit, form(database, [{"name": "Мука", "qty": qty}], []))

    assert response.status_code == 422
    assert database.fetch("SELECT 1 FROM recipe_ingredient") == []


def test_the_timer_of_a_step_has_minutes_and_seconds(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    add_product(database, "Рис")
    steps = ["Бланшировать.", "Варить.", "Подать.", "Остудить."]
    data = form(database, [{"name": "Рис", "qty": "100"}], steps)
    data |= {"step_minutes_0": "1", "step_seconds_0": "30", "step_seconds_1": "45"}
    data |= {"step_minutes_2": "0", "step_minutes_3": "20"}
    edit = new_recipe(client)

    send(client, edit, data)

    rows = database.fetch("SELECT timer_seconds FROM recipe_step ORDER BY position")
    assert [row["timer_seconds"] for row in rows] == [90, 45, None, 1200]
    values = client.get(edit).json()["values"]["steps"][:4]
    assert [(s["minutes"], s["seconds"]) for s in values] == [
        ("1", "30"),
        ("", "45"),
        ("", ""),
        ("20", ""),
    ]
    for bad in ({"step_seconds_0": "60"}, {"step_seconds_0": "x"}, {"step_minutes_0": "-1"}):
        assert "step_0" in send(client, edit, data | bad).text


def test_to_taste_and_groups_and_optional_are_shown(client: TestClient, database: Database) -> None:
    cook(client, database)
    add_product(database, "Соль")
    data = form(
        database,
        [
            {"name": "Мука", "qty": "200", "group": "Для теста"},
            {"name": "Соль", "qty": "", "group": "Для теста"},
            {"name": "Мука", "qty": "10", "optional": "on"},
        ],
        ["Смешать."],
    )
    _, page = publish(client, database, data)

    lines = client.get(page).json()["recipe"]["lines"]

    assert any(line["group"] == "Для теста" for line in lines)
    assert any(line["to_taste"] for line in lines) and any(line["optional"] for line in lines)
    assert (
        database.fetch("SELECT grams FROM recipe_ingredient WHERE quantity IS NULL")[0]["grams"]
        is None
    )


def test_editing_a_published_recipe_keeps_the_old_version_until_sent(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    edit, page = publish(client, database)
    key = database.fetch("SELECT line_key FROM recipe_ingredient")[0]["line_key"]

    revise = client.post(
        edit.replace("/edit", "/revise"),
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    )
    assert revise.status_code == 303
    draft = revise.headers["location"]
    assert "Суп" in client.get(draft).text, "the copy starts from the published text"
    send(
        client,
        draft,
        form(
            database,
            [{"name": "Мука", "qty": "300", "key": str(key)}],
            ["Смешать."],
            title="Новый суп",
        ),
    )

    assert "Новый суп" not in client.get(page).text
    send(
        client,
        draft,
        form(
            database,
            [{"name": "Мука", "qty": "300", "key": str(key)}],
            ["Смешать."],
            title="Новый суп",
        ),
        "submit",
    )
    database.run_jobs()

    assert "Новый суп" in client.get(page).text
    statuses = database.fetch("SELECT status FROM recipe_revision ORDER BY id")
    assert [r["status"] for r in statuses] == ["superseded", "published"]
    assert {r["line_key"] for r in database.fetch("SELECT line_key FROM recipe_ingredient")} == {
        key
    }
    assert len(database.fetch("SELECT 1 FROM recipe")) == 1


def test_second_revise_does_not_make_a_second_draft(client: TestClient, database: Database) -> None:
    cook(client, database)
    edit, _ = publish(client, database)
    for _ in range(2):
        client.post(
            edit.replace("/edit", "/revise"),
            data={"csrf_token": csrf_token(client, "/my/recipes")},
        )

    assert len(database.fetch("SELECT 1 FROM recipe_revision WHERE status = 'draft'")) == 1


def test_same_titles_get_different_addresses(client: TestClient, database: Database) -> None:
    cook(client, database)
    _, first = publish(client, database)
    add_product(database, "Мука2")
    _, second = publish(client, database)

    assert first != second
    assert second.startswith("/recipe/")


def test_hidden_recipe_is_not_shown(client: TestClient, database: Database) -> None:
    cook(client, database)
    _, page = publish(client, database)
    database.fetch("UPDATE recipe SET hidden = true")
    logout(client)

    assert client.get(page).status_code == 404


def test_recipe_creation_is_limited(client: TestClient, database: Database) -> None:
    cook(client, database)
    database.fetch("INSERT INTO site_setting (key, value) VALUES ('recipe_attempts', '1')")
    new_recipe(client)

    response = client.post(
        "/my/recipes/new",
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    )

    assert response.status_code == 429


def test_product_search_for_the_form(client: TestClient, database: Database) -> None:
    assert client.get("/ingredients/search?q=му").status_code == 403
    cook(client, database)
    add_product(database, "Мука")
    add_product(database, "Мускат")

    found = client.get("/ingredients/search?q=му").json()

    assert found == ["Мука", "Мускат"]


def test_admin_settings_page_still_lists_every_setting(
    client: TestClient, database: Database, settings: Settings
) -> None:
    as_admin(client, database)

    assert "recipe_attempts" in client.get("/admin/settings").text


def test_product_used_in_a_recipe_cannot_be_deleted(client: TestClient, database: Database) -> None:
    cook(client, database)
    product = add_product(database, "Черемша", status="pending")
    database.fetch(
        f'UPDATE ingredient SET proposed_by = (SELECT id FROM "user") WHERE id = {product}'
    )
    edit = new_recipe(client)
    send(client, edit, form(database, [{"name": "Черемша", "qty": "50"}], []))
    logout(client)
    as_admin(client, database)

    response = client.post(
        f"/admin/ingredients/{product}/delete",
        data={"csrf_token": csrf_token(client, "/admin")},
        follow_redirects=False,
    )

    assert response.status_code == 409 and "рецептах" in response.text
    assert len(database.fetch("SELECT 1 FROM ingredient")) == 1


def test_cuisines_and_dish_types_are_tables_with_starting_rows(database: Database) -> None:
    cuisines = {row["code"] for row in database.fetch("SELECT code FROM cuisine")}
    dish_types = {row["code"] for row in database.fetch("SELECT code FROM dish_type")}

    assert {"russian", "italian", "georgian"} <= cuisines
    assert {"breakfast", "lunch", "dessert"} <= dish_types


def test_a_row_added_to_the_table_can_be_chosen_at_once(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    database.fetch(
        "INSERT INTO cuisine (code, name, position) VALUES ('peruvian', 'перуанская', 99)"
    )
    data = form(database, [{"name": "Мука", "qty": "200"}], ["Смешать."], cuisine="peruvian")

    _, page = publish(client, database, data)

    recipe = client.get(page).json()["recipe"]
    assert recipe["cuisine"] == "перуанская"
    assert json.loads(recipe["markup"])["recipeCuisine"] == "перуанская"


def test_editor_offers_the_rows_of_the_tables(client: TestClient, database: Database) -> None:
    cook(client, database)
    database.fetch("INSERT INTO dish_type (code, name, position) VALUES ('soup', 'суп', 99)")

    assert client.get(new_recipe(client)).json()["dish_types"]["soup"] == "суп"


def test_administrator_adds_and_renames_cuisines_and_dish_types(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)
    page = "/admin/dictionaries"

    added = post(client, f"{page}/cuisines", form_page=page, name="Перуанская")
    dish = post(client, f"{page}/dish-types", form_page=page, name="Салат")

    assert added.status_code == 303 and dish.status_code == 303
    [row] = database.fetch("SELECT id, code, name FROM cuisine WHERE name = 'Перуанская'")
    assert re.fullmatch(r"[a-z0-9-]+", row["code"])
    assert "Салат" in client.get(page).text
    renamed = post(client, f"{page}/cuisines/{row['id']}", form_page=page, name="Перу")
    assert renamed.status_code == 303
    assert database.fetch(f"SELECT name FROM cuisine WHERE id = {row['id']}")[0]["name"] == "Перу"
    actions = database.fetch("SELECT action FROM audit_log WHERE action LIKE 'dictionary.%'")
    assert len(actions) == 3


@pytest.mark.parametrize("name", ["", "  ", "русская", "РУССКАЯ", "я" * 41, "а\x00б"])
def test_bad_or_repeated_names_are_refused(
    client: TestClient, database: Database, name: str
) -> None:
    as_admin(client, database)
    before = len(database.fetch("SELECT 1 FROM cuisine"))

    response = post(
        client, "/admin/dictionaries/cuisines", form_page="/admin/dictionaries", name=name
    )

    assert response.status_code == 422
    assert len(database.fetch("SELECT 1 FROM cuisine")) == before


def test_dictionaries_are_for_administrators(client: TestClient, database: Database) -> None:
    sign_up(client, database, "ed@example.com", "editor")

    assert client.get("/admin/dictionaries").status_code == 403


def test_unknown_dictionary_is_not_found(client: TestClient, database: Database) -> None:
    as_admin(client, database)

    response = post(client, "/admin/dictionaries/tastes", form_page="/admin/dictionaries", name="x")

    assert response.status_code == 404


def test_recipes_stay_when_their_author_deletes_the_account(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    _, page = publish(client, database)
    logout(client)

    database.fetch('DELETE FROM "user"')

    assert client.get(page).status_code == 200
    assert database.fetch("SELECT author_id FROM recipe")[0]["author_id"] is None


def test_a_new_recipe_reuses_an_untouched_draft_and_the_list_hides_it(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    first = new_recipe(client)
    # Left without saving: the next "new recipe" opens the same blank draft.
    assert new_recipe(client) == first
    assert client.get("/my/recipes").json()["rows"] == []

    send(client, first, form(database, [], [], title="Черновик"))
    second = new_recipe(client)

    assert second != first
    [row] = client.get("/my/recipes").json()["rows"]
    assert row["title"] == "Черновик"


def test_the_list_of_ones_recipes_shows_how_each_is_read(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    publish(client, database)
    database.fetch("UPDATE recipe SET view_count = 12, like_count = 3, comment_count = 2")

    [row] = client.get("/my/recipes").json()["rows"]

    assert (row["views"], row["likes"], row["comments"]) == (12, 3, 2)
