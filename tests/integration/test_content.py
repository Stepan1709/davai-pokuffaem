import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token
from .test_collections import assemble, daily, seed, shown
from .test_ingredients import as_admin, sign_up
from .test_substitutions import product

pytestmark = pytest.mark.integration

HEADER = (
    "code;title;description;cuisine;dish_type;difficulty;servings;active_minutes;"
    "total_minutes;finished_weight;ingredients;steps"
)
PORRIDGE = (
    "kasha-1;Рисовая каша;Простая.;russian;breakfast;easy;2;10;30;;"
    "Рис=100 г|Соль|Семечки=1 ст. л.?;Промойте рис.|Варите. {20}"
)


def upload(client: TestClient, *rows: str, publish: bool = True, header: str = HEADER):  # type: ignore[no-untyped-def]
    content = "\ufeff" + "\r\n".join([header, *rows])
    data = {"csrf_token": csrf_token(client, "/admin/content")}
    if publish:
        data["publish"] = "on"
    return client.post(
        "/admin/content/import",
        data=data,
        files={"file": ("recipes.csv", content.encode("utf-8"), "text/csv")},
    )


def summary(response) -> str:  # type: ignore[no-untyped-def]
    """What the page says about a load, as one text."""
    result = response.json()["result"]
    return f"Добавлено: {result['created']}. Уже были: {result['skipped']}. " + " ".join(
        [*result["errors"], *result["drafts"]]
    )


def pantry(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    product(database, "Рис", 350, 7, 78)
    product(database, "Соль", 0, 0, 0)
    seeds = product(database, "Семечки", 550, 20, 20)
    database.fetch(
        f"INSERT INTO ingredient_unit (ingredient_id, unit_id, grams)"
        f" SELECT {seeds}, id, 10 FROM unit WHERE code = 'tbsp'"
    )


def test_recipes_are_loaded_from_a_file_once(client: TestClient, database: Database) -> None:
    pantry(client, database)

    first = upload(client, PORRIDGE)
    second = upload(client, PORRIDGE)

    assert first.status_code == 200 and "Добавлено: 1" in summary(first), first.text
    assert "Добавлено: 0" in summary(second) and "Уже были: 1" in summary(second)
    [recipe] = database.fetch("SELECT slug, published_revision_id, import_key FROM recipe")
    assert recipe["published_revision_id"] and recipe["import_key"] == "kasha-1"
    rows = database.fetch(
        "SELECT quantity, grams, optional FROM recipe_ingredient ORDER BY position"
    )
    assert [(r["grams"] and int(r["grams"]), r["optional"]) for r in rows] == [
        (100, False),
        (None, False),
        (10, True),
    ]
    steps = database.fetch("SELECT text, timer_seconds FROM recipe_step ORDER BY position")
    assert [(s["text"], s["timer_seconds"]) for s in steps] == [
        ("Промойте рис.", None),
        ("Варите.", 1200),
    ]


def test_errors_are_shown_by_line_and_good_rows_still_load(
    client: TestClient, database: Database
) -> None:
    pantry(client, database)

    page = upload(
        client,
        "a;Плохая кухня;;mars;;;2;;;;Рис=1 г;Шаг.",
        "b;Нет продукта;;;;;2;;;;Трюфель=1 г;Шаг.",
        PORRIDGE,
        "bad code!;Плохой код;;;;;2;;;;Рис=1 г;Шаг.",
        PORRIDGE,
    )
    page = summary(page)

    assert "Добавлено: 1" in page
    for line, word in ((2, "mars"), (3, "Трюфель"), (5, "code"), (6, "уже есть выше")):
        assert f"Строка {line}:" in page and word in page
    assert len(database.fetch("SELECT 1 FROM recipe")) == 1


def test_unfinished_or_unpublished_rows_stay_drafts(client: TestClient, database: Database) -> None:
    pantry(client, database)

    no_steps = upload(client, "a;Без шагов;;;;;2;;;;Рис=1 г;")
    kept = upload(client, PORRIDGE, publish=False)

    assert "черновик" in summary(no_steps) and "Добавлено: 1" in summary(kept)
    assert database.fetch("SELECT 1 FROM recipe WHERE published_revision_id IS NOT NULL") == []
    assert len(database.fetch("SELECT 1 FROM recipe")) == 2


def test_unreadable_file_changes_nothing(client: TestClient, database: Database) -> None:
    pantry(client, database)

    page = upload(client, "x;y", header="name;stepz")

    assert page.status_code == 422 and database.fetch("SELECT 1 FROM recipe") == []


def test_only_administrators_see_content(client: TestClient, database: Database) -> None:
    sign_up(client, database, "user@example.com")

    assert client.get("/admin/content").status_code == 403


def test_each_card_shows_what_it_lacks(client: TestClient, database: Database) -> None:
    pantry(client, database)
    upload(client, PORRIDGE, "a;Голая карточка;;;;;2;;;;Рис=1 г;")

    cards = {
        card["title"]: card["lacks"]
        for card in client.get("/admin/content").json()["coverage"]["incomplete"]
    }

    assert cards["Рисовая каша"] == ["фото"]
    assert set(cards["Голая карточка"]) >= {"фото", "кухня", "тип блюда", "шаги"}


def test_report_counts_by_cuisine_dish_type_and_restriction(
    client: TestClient, database: Database
) -> None:
    pantry(client, database)
    product(database, "Грецкий орех", 650, 15, 14, ("nuts",))
    upload(client, PORRIDGE, "n;Орехи;;russian;snack;;1;;;;Грецкий орех=10 г;Ешьте.")

    coverage = client.get("/admin/content").json()["coverage"]

    assert ["русская", 2] in coverage["cuisines"]
    assert ["завтрак", 1] in coverage["dish_types"]
    assert ["Без орехов", 1] in coverage["restrictions"]
    assert ["Веганский", 2] in coverage["restrictions"]


def test_without_a_code_a_row_is_known_by_its_title(client: TestClient, database: Database) -> None:
    pantry(client, database)
    row = PORRIDGE.replace("kasha-1;", ";", 1)

    first = upload(client, row)
    second = upload(client, row)
    twin = upload(client, row.replace("Простая.", "Другая."), row)

    assert "Добавлено: 1" in summary(first) and "Уже были: 1" in summary(second)
    assert "Добавлено: 0" in summary(twin) and "повторяется" in summary(twin)
    assert len(database.fetch("SELECT 1 FROM recipe")) == 1


def test_card_without_a_photo_is_in_collections_but_not_indexed(
    client: TestClient, database: Database
) -> None:
    seed(database, "lunch", 1)
    database.fetch("DELETE FROM recipe_photo")

    assemble(database)

    assert set(daily(database).values()) == {"lunch-1"}
    assert client.get("/recipe/lunch-1/").json()["recipe"]["complete"] is False


def test_card_without_steps_is_not_in_collections_or_indexed(
    client: TestClient, database: Database
) -> None:
    seed(database, "lunch", 2)
    database.fetch(
        "DELETE FROM recipe_step WHERE revision_id ="
        " (SELECT published_revision_id FROM recipe WHERE slug = 'lunch-1')"
    )

    assemble(database)

    assert set(daily(database).values()) == {"lunch-2"}
    assert client.get("/recipe/lunch-1/").json()["recipe"]["complete"] is False
    assert client.get("/recipe/lunch-2/").json()["recipe"]["complete"] is True
    database.fetch("DELETE FROM recipe_step")
    assert shown(client.get("/api/home")) == []
