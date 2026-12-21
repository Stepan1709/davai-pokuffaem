import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token
from .test_collections import assemble, daily, seed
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

    assert first.status_code == 200 and "Добавлено: 1" in first.text, first.text
    assert "Добавлено: 0" in second.text and "Уже были: 1" in second.text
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
    ).text

    assert "Добавлено: 1" in page
    for line, word in ((2, "mars"), (3, "Трюфель"), (5, "code"), (6, "уже есть выше")):
        assert f"Строка {line}:" in page and word in page
    assert len(database.fetch("SELECT 1 FROM recipe")) == 1


def test_unfinished_or_unpublished_rows_stay_drafts(client: TestClient, database: Database) -> None:
    pantry(client, database)

    no_steps = upload(client, "a;Без шагов;;;;;2;;;;Рис=1 г;")
    kept = upload(client, PORRIDGE, publish=False)

    assert "черновик" in no_steps.text and "Добавлено: 1" in kept.text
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

    page = client.get("/admin/content").text

    porridge = page.split("Рисовая каша</a>")[1].split("</li>")[0]
    assert "фото" in porridge and "кухня" not in porridge and "шаги" not in porridge
    bare = page.split("Голая карточка</a>")[1].split("</li>")[0]
    assert all(word in bare for word in ("фото", "кухня", "тип блюда", "шаги"))


def test_report_counts_by_cuisine_dish_type_and_restriction(
    client: TestClient, database: Database
) -> None:
    pantry(client, database)
    product(database, "Грецкий орех", 650, 15, 14, ("nuts",))
    upload(client, PORRIDGE, "n;Орехи;;russian;snack;;1;;;;Грецкий орех=10 г;Ешьте.")

    page = client.get("/admin/content").text

    assert "<td>русская</td><td>2</td>" in page
    assert "<td>завтрак</td><td>1</td>" in page
    assert "<td>Без орехов</td><td>1</td>" in page
    assert "<td>Веганский</td><td>2</td>" in page


def test_without_a_code_a_row_is_known_by_its_title(client: TestClient, database: Database) -> None:
    pantry(client, database)
    row = PORRIDGE.replace("kasha-1;", ";", 1)

    first = upload(client, row)
    second = upload(client, row)
    twin = upload(client, row.replace("Простая.", "Другая."), row)

    assert "Добавлено: 1" in first.text and "Уже были: 1" in second.text
    assert "Добавлено: 0" in twin.text and "повторяется" in twin.text
    assert len(database.fetch("SELECT 1 FROM recipe")) == 1


def test_card_without_a_photo_is_in_collections_but_not_indexed(
    client: TestClient, database: Database
) -> None:
    seed(database, "lunch", 1)
    database.fetch("DELETE FROM recipe_photo")

    assemble(database)

    assert set(daily(database).values()) == {"lunch-1"}
    assert 'content="noindex"' in client.get("/recipe/lunch-1/").text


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
    assert 'content="noindex"' in client.get("/recipe/lunch-1/").text
    assert 'content="noindex"' not in client.get("/recipe/lunch-2/").text
    database.fetch("DELETE FROM recipe_step")
    assert client.get("/").text.count('href="/recipe/') == 0
