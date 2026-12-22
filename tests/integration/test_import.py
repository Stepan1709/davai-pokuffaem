import os
import subprocess
import sys
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.ingredients import import_csv
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import csrf_token
from .test_ingredients import as_admin, created_id, post, product, sign_up

pytestmark = pytest.mark.integration

HEADER = "name;source;source_ref;kcal;protein;fat;carbs;density;parent;synonyms;tags;units\n"
MILK = "Молоко;usda;1;60;3,2;3,3;4,8;1.03;;Молочко;milk|лактоза;cup=258\n"


def upload(client: TestClient, content: str | bytes, **data: str):  # type: ignore[no-untyped-def]
    raw = content.encode() if isinstance(content, str) else content
    data["csrf_token"] = csrf_token(client, "/admin/ingredients/import")
    return client.post("/admin/ingredients/import", data=data, files={"file": ("p.csv", raw)})


def test_file_creates_products_that_wait_for_checking(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)

    response = upload(client, HEADER + MILK + "Кефир;label;;;;;;;молоко;;;\n")

    assert "Добавлено: 2" in response.text
    kefir, milk = database.fetch("SELECT * FROM ingredient ORDER BY name")
    assert (milk["source"], milk["source_ref"], milk["status"]) == ("usda", "1", "pending")
    assert milk["protein"] == Decimal("3.20")
    assert kefir["parent_id"] == milk["id"]
    assert kefir["kcal"] is None
    tags = database.fetch("SELECT t.code FROM ingredient_tag i JOIN tag t ON t.id = i.tag_id")
    assert {row["code"] for row in tags} == {"milk", "lactose"}
    assert database.fetch("SELECT grams FROM ingredient_unit")[0]["grams"] == 258


def test_checked_file_can_be_accepted_as_verified(client: TestClient, database: Database) -> None:
    as_admin(client, database)

    upload(client, HEADER + MILK, verified="on")

    assert database.fetch("SELECT status FROM ingredient")[0]["status"] == "verified"


def test_repeating_an_import_adds_nothing_and_keeps_edits(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)
    upload(client, HEADER + MILK)
    database.fetch("UPDATE ingredient SET name = 'Молоко коровье', name_normalized = 'x', kcal = 1")

    response = upload(client, HEADER + MILK)

    assert "Добавлено: 0" in response.text and "Уже были: 1" in response.text
    [row] = database.fetch("SELECT * FROM ingredient")
    assert (row["name"], row["kcal"]) == ("Молоко коровье", 1)


def test_tags_from_a_file_are_added_to_known_products_and_never_removed(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)
    milk_tag = database.fetch("SELECT id FROM tag WHERE code = 'milk'")[0]["id"]
    created_id(product(client, name="Сыр", tags=str(milk_tag)))

    response = upload(client, "name;tags\nСыр;лактоза\n")

    assert "Дополнены тегами: 1" in response.text
    tags = database.fetch("SELECT t.code FROM ingredient_tag i JOIN tag t ON t.id = i.tag_id")
    assert {row["code"] for row in tags} == {"milk", "lactose"}
    entry = database.fetch("SELECT * FROM audit_log ORDER BY id DESC LIMIT 1")[0]
    assert entry["action"] == "ingredient.tagged"


def test_bad_rows_are_reported_by_line_and_good_ones_are_kept(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)
    rows = "Мука;manual;;9999;;;;;;;;\nРис;manual;;;;;;;;;глютн;\nСоль;manual;;;;;;;;;ведро=1\n"

    response = upload(client, HEADER + rows + "Сахар;manual;;;;;;;;;;\n")

    assert "Добавлено: 1" in response.text
    for message in ("Строка 2: ", "от 0 до 900", "Строка 3: ", "глютн", "Строка 4: ", "ведро"):
        assert message in response.text
    assert [r["name"] for r in database.fetch("SELECT name FROM ingredient")] == ["Сахар"]


@pytest.mark.parametrize(
    "content",
    [
        "name;source;tag\nМука;manual;gluten\n",
        "source\nmanual\n",
        "",
        b"name\n\x98\n",
        "name\n" + "x" * 3_000_000,
    ],
)
def test_unreadable_file_changes_nothing(
    client: TestClient, database: Database, content: str | bytes
) -> None:
    as_admin(client, database)

    response = upload(client, content)

    assert response.status_code == 422
    assert database.fetch("SELECT 1 FROM ingredient") == []


@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
def test_excel_files_in_the_russian_encoding_are_read(
    client: TestClient, database: Database, delimiter: str
) -> None:
    as_admin(client, database)
    text = delimiter.join(["name", "source"]) + "\r\n" + delimiter.join(["Творог", "label"])

    upload(client, text.encode("cp1251"))

    assert database.fetch("SELECT name FROM ingredient")[0]["name"] == "Творог"


def test_command_loads_the_starting_set_once(
    client: TestClient, database: Database, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert import_csv.main(["--starter"], settings) == 0
    count = len(database.fetch("SELECT 1 FROM ingredient"))
    assert import_csv.main(["--starter"], settings) == 0

    assert count > 100
    assert len(database.fetch("SELECT 1 FROM ingredient")) == count
    assert "Добавлено: 0" in capsys.readouterr().out
    rows = database.fetch("SELECT source, source_ref, status, kcal FROM ingredient")
    assert {(r["source"], r["status"]) for r in rows} == {("usda", "pending")}
    assert all(r["source_ref"] and r["kcal"] is not None for r in rows)


def test_administrator_verifies_several_products_at_once(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)
    upload(client, HEADER + MILK + "Мука;manual;;;;;;;;;gluten;\nСоль;manual;;;;;;;;;;\n")
    ids = [r["id"] for r in database.fetch("SELECT id FROM ingredient ORDER BY name")]

    page = client.get("/admin/ingredients?pending=1").text
    assert "глютен" in page, "tags are visible before confirming"
    response = post(
        client,
        "/admin/ingredients/verify",
        form_page="/admin/ingredients?pending=1",
        ids=[str(ids[0]), str(ids[1])],
    )

    assert response.status_code == 303
    statuses = database.fetch("SELECT status FROM ingredient ORDER BY name")
    assert [r["status"] for r in statuses] == ["verified", "verified", "pending"]
    logged = database.fetch("SELECT 1 FROM audit_log WHERE action = 'ingredient.verified'")
    assert len(logged) == 2


def test_template_file_is_offered(client: TestClient, database: Database) -> None:
    as_admin(client, database)

    response = client.get("/admin/ingredients/import/template.csv")

    assert response.content.startswith(b"\xef\xbb\xbfname;source;")
    assert upload(client, response.content).status_code == 200


def test_import_is_for_administrators(client: TestClient, database: Database) -> None:
    sign_up(client, database, "cook@example.com", "editor")

    assert client.get("/admin/ingredients/import").status_code == 403


def test_command_works_as_a_separate_process(database: Database, settings: Settings) -> None:
    """Inside the test run every table is already known; a fresh process has only its imports."""
    environment = os.environ | {"DATABASE_URL": settings.database_url.get_secret_value()}

    result = subprocess.run(
        [sys.executable, "-m", "davai_pokuffaem.ingredients.import_csv", "--starter"],
        env=environment,
        capture_output=True,
        timeout=120,
    )

    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert len(database.fetch("SELECT 1 FROM ingredient")) > 100


def test_file_names_alternatives_even_those_below_in_the_file(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)

    response = upload(
        client,
        HEADER.replace("\n", ";alternatives\n")
        + MILK.replace("\n", ";Соевое молоко|Неведомое молоко\n")
        + "Соевое молоко;label;;;;;;;;;;;\n",
    )

    rows = database.fetch(
        "SELECT i.name, a.name AS alt FROM ingredient_alternative x"
        " JOIN ingredient i ON i.id = x.ingredient_id JOIN ingredient a ON a.id = x.alternative_id"
    )
    assert [(r["name"], r["alt"]) for r in rows] == [("Молоко", "Соевое молоко")]
    assert "Неведомое молоко" in response.text
