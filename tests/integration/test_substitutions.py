import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, login, logout
from .test_admin import save_settings
from .test_ingredients import as_admin
from .test_moderation import revision
from .test_recipes import cook, form, new_recipe, send

pytestmark = pytest.mark.integration


def product(
    database: Database,
    name: str,
    kcal: int = 100,
    protein: int = 5,
    carbs: int = 10,
    tags: tuple[str, ...] = (),
    status: str = "verified",
) -> int:
    [row] = database.fetch(
        "INSERT INTO ingredient (name, name_normalized, kcal, protein, fat, carbs, source, status)"
        f" VALUES ('{name}', lower('{name}'), {kcal}, {protein}, 1, {carbs}, 'label', '{status}')"
        " ON CONFLICT (name_normalized) DO UPDATE SET status = excluded.status RETURNING id"
    )
    for code in tags:
        database.fetch(
            f"INSERT INTO ingredient_tag SELECT {row['id']}, id FROM tag WHERE code = '{code}'"
            " ON CONFLICT DO NOTHING"
        )
    return row["id"]


def swap(row: int = 0, kind: str = "nut_free", **fields: str) -> dict[str, str]:
    return {f"sub_{row}_{kind}_{key}": value for key, value in fields.items()}


def lines(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"name": name, "qty": qty} for name, qty in pairs]


def save(
    client: TestClient,
    database: Database,
    edit: str,
    rows: list[dict[str, str]],
    action: str = "save",
    **fields: str,
):  # type: ignore[no-untyped-def]
    return send(client, edit, form(database, rows, ["Смешать."], **fields), action)


def stored(database: Database) -> list[dict]:  # type: ignore[type-arg]
    return [dict(r) for r in database.fetch("SELECT * FROM substitution ORDER BY id")]


def nut_recipe(client: TestClient, database: Database) -> str:
    cook(client, database)
    product(database, "Грецкий орех", 650, 15, 14, ("nuts",))
    product(database, "Семечки", 550, 20, 20)
    product(database, "Мука", 360, 10, 76)
    return new_recipe(client)


NUTS = lines(("Мука", "200"), ("Грецкий орех", "100"))


def test_author_gives_a_replacement_and_the_variant_is_counted_from_the_directory(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)

    response = save(client, database, edit, NUTS, **swap(1, name="Семечки", qty="100", unit="1"))

    assert response.status_code == 303, response.text
    [row] = stored(database)
    assert (row["kind"], row["origin"], row["status"]) == ("nut_free", "author", "active")
    [rev] = database.fetch("SELECT variants FROM recipe_revision")
    # 200 g of flour at 360 and 100 g of seeds at 550.
    assert Decimal(str(json.loads(rev["variants"])["nut_free"]["kcal"])) == Decimal("1270")
    assert "vegan" not in json.loads(rev["variants"])


def test_replacement_without_an_amount_takes_the_amount_of_the_line(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)

    save(client, database, edit, NUTS, **swap(1, name="Семечки"))

    [row] = stored(database)
    assert row["grams"] == Decimal("100.00")


def test_a_line_can_be_left_out_in_a_variant(client: TestClient, database: Database) -> None:
    edit = nut_recipe(client, database)

    save(client, database, edit, NUTS, **swap(1, remove="on"))

    [row] = stored(database)
    assert row["ingredient_id"] is None
    [rev] = database.fetch("SELECT variants FROM recipe_revision")
    assert Decimal(str(json.loads(rev["variants"])["nut_free"]["kcal"])) == Decimal("720")


def test_a_replacement_that_breaks_the_kind_is_refused(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)
    product(database, "Арахис жареный", 600, 25, 15, ("peanut",))

    response = save(client, database, edit, NUTS, **swap(1, name="Арахис жареный"))

    assert response.status_code == 422 and "не подходит" in response.text
    assert stored(database) == []


def test_replacement_for_a_line_that_does_not_conflict_is_refused(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)

    response = save(client, database, edit, NUTS, **swap(0, name="Семечки"))

    assert response.status_code == 422 and stored(database) == []


def test_unknown_replacement_product_is_refused(client: TestClient, database: Database) -> None:
    edit = nut_recipe(client, database)

    response = save(client, database, edit, NUTS, **swap(1, name="Нет такого"))

    assert response.status_code == 422 and "не найден" in response.text


def test_unchecked_replacement_waits_for_a_check_and_the_variant_is_not_offered(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)
    product(database, "Кедровый орех", 670, 14, 13, status="pending")
    own = database.fetch("SELECT id FROM \"user\" WHERE email = 'cook@example.com'")[0]["id"]
    database.fetch(f"UPDATE ingredient SET proposed_by = {own} WHERE name = 'Кедровый орех'")

    save(client, database, edit, NUTS, **swap(1, name="Кедровый орех"))

    [row] = stored(database)
    assert row["status"] == "pending"
    [rev] = database.fetch("SELECT variants FROM recipe_revision")
    assert json.loads(rev["variants"]) == {}


def test_the_editor_offers_a_replacement_for_an_allergen_and_it_can_be_skipped(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)
    save(client, database, edit, NUTS)

    lines = client.get(edit).json()["values"]["lines"]
    assert "nut_free" in lines[1]["conflicts"], "the editor offers a replacement for the nuts"

    sent = save(client, database, edit, NUTS, "submit")
    assert sent.status_code == 303 and stored(database) == []
    database.run_jobs()
    assert revision(database)["status"] == "published"


def test_conflicts_of_a_chosen_product_are_available_while_the_author_types(
    client: TestClient, database: Database
) -> None:
    nut_recipe(client, database)

    found = client.get("/my/recipes/conflicts", params={"name": "Грецкий орех"})
    plain = client.get("/my/recipes/conflicts", params={"name": "Мука"})

    assert found.json() == ["nut_free"] and plain.json() == []


def published_with_swap(client: TestClient, database: Database) -> str:
    edit = nut_recipe(client, database)
    save(client, database, edit, NUTS, "submit", **swap(1, name="Семечки"))
    database.run_jobs()
    return edit


def test_published_page_shows_the_variant_with_the_replacement(
    client: TestClient, database: Database
) -> None:
    published_with_swap(client, database)

    [recipe] = database.fetch("SELECT slug FROM recipe")
    logout(client)
    page = client.get(f"/recipe/{recipe['slug']}/").json()["recipe"]
    [variant] = page["variants"]
    assert variant["name"] == "Без орехов"
    assert any("Грецкий орех" in c and "Семечки" in c for c in variant["changes"])


def revised(client: TestClient, database: Database, edit: str) -> list[dict[str, str]]:
    client.post(
        edit.replace("/edit", "/revise"),
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    )
    keys = {
        r["name"]: str(r["line_key"])
        for r in database.fetch(
            "SELECT i.name, l.line_key FROM recipe_ingredient l JOIN ingredient i"
            " ON i.id = l.ingredient_id WHERE l.revision_id = (SELECT max(id)"
            " FROM recipe_revision)"
        )
    }
    return [
        {"name": n, "qty": q, "key": keys[n]} for n, q in (("Мука", "200"), ("Грецкий орех", "100"))
    ]


def test_replacements_of_unchanged_lines_survive_a_new_draft(
    client: TestClient, database: Database
) -> None:
    edit = published_with_swap(client, database)
    rows = revised(client, database, edit)
    assert len(stored(database)) == 2, "copied to the new draft"

    save(client, database, edit, rows, **swap(1, name="Семечки"), description="Новый текст")

    new = [s for s in stored(database) if s["status"] == "active"]
    assert len(new) == 2


def test_replacement_of_a_changed_line_is_hidden_until_the_author_confirms_it(
    client: TestClient, database: Database
) -> None:
    edit = published_with_swap(client, database)
    rows = revised(client, database, edit)
    rows[1]["qty"] = "50"

    save(client, database, edit, rows, **swap(1, name="Семечки"))

    draft = [s for s in stored(database) if s["revision_id"] == revision(database)["id"]]
    assert [s["status"] for s in draft] == ["awaiting_author"]
    rev = database.fetch("SELECT variants FROM recipe_revision ORDER BY id DESC")[0]
    assert json.loads(rev["variants"]) == {}, "an unconfirmed replacement does not make a variant"
    awaiting = client.get(edit).json()["values"]["lines"][1]["subs"]["nut_free"]
    assert awaiting["awaiting"] is True

    save(client, database, edit, rows, **swap(1, name="Семечки", ok="on"))

    draft = [s for s in stored(database) if s["revision_id"] == revision(database)["id"]]
    assert [s["status"] for s in draft] == ["active"]


def test_ai_replacement_of_a_changed_line_is_dropped_and_of_an_unchanged_one_kept(
    client: TestClient, database: Database
) -> None:
    edit = published_with_swap(client, database)
    rows = revised(client, database, edit)
    for kind, line in (("lactose_free", 1), ("vegan", 0)):
        database.fetch(
            "INSERT INTO substitution (revision_id, line_key, kind, ingredient_id, origin,"
            f" status, line_sig) SELECT r.id, l.line_key, '{kind}', NULL, 'ai', 'active', "
            "l.ingredient_id || ':' || l.grams FROM recipe_revision r JOIN recipe_ingredient l"
            f" ON l.revision_id = r.id WHERE r.id = (SELECT max(id) FROM recipe_revision)"
            f" AND l.position = {line}"
        )
    rows[1]["qty"] = "50"

    save(client, database, edit, rows)

    draft_id = revision(database)["id"]
    left = [(s["kind"], s["origin"]) for s in stored(database) if s["revision_id"] == draft_id]
    assert left == [("vegan", "ai")], "the AI one of the changed line is gone, the other stays"


def test_low_calorie_high_protein_recipe_is_marked_sporty_and_limits_are_settings(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    product(database, "Куриная грудка", 120, 25, 0)
    product(database, "Хлеб", 260, 8, 50)
    edit = new_recipe(client)

    save(client, database, edit, lines(("Куриная грудка", "300")))
    assert database.fetch("SELECT sporty FROM recipe_revision")[0]["sporty"] is True

    save(client, database, edit, lines(("Куриная грудка", "100"), ("Хлеб", "300")))
    assert database.fetch("SELECT sporty FROM recipe_revision")[0]["sporty"] is False

    logout(client)
    as_admin(client, database)
    save_settings(client, sporty_max_kcal="300", sporty_max_carbs="60", sporty_min_protein="5")
    logout(client)
    login(client)
    save(client, database, edit, lines(("Куриная грудка", "100"), ("Хлеб", "300")))
    assert database.fetch("SELECT sporty FROM recipe_revision")[0]["sporty"] is True
