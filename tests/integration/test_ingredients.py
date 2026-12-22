import asyncio
import json
from collections.abc import Awaitable, Callable
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from davai_pokuffaem.ingredients import service
from davai_pokuffaem.ingredients.grams import UnknownConversionError
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import csrf_token, logout, register

pytestmark = pytest.mark.integration


def run[T](settings: Settings, scenario: Callable[[AsyncSession], Awaitable[T]]) -> T:
    async def main() -> T:
        engine = create_async_engine(settings.database_url.get_secret_value())
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                return await scenario(db)
        finally:
            await engine.dispose()

    return asyncio.run(main())


def sign_up(client: TestClient, database: Database, email: str, role: str = "user") -> None:
    register(client, email=email)
    database.fetch(
        f"UPDATE \"user\" SET role = '{role}', email_confirmed_at = now() WHERE email = '{email}'"
    )


def as_admin(client: TestClient, database: Database) -> None:
    sign_up(client, database, "boss@example.com", "admin")


def unit_id(database: Database, code: str) -> int:
    return database.fetch(f"SELECT id FROM unit WHERE code = '{code}'")[0]["id"]


def tag_id(database: Database, code: str) -> int:
    return database.fetch(f"SELECT id FROM tag WHERE code = '{code}'")[0]["id"]


def post(client: TestClient, path: str, form_page: str | None = None, **data: object):  # type: ignore[no-untyped-def]
    data["csrf_token"] = csrf_token(client, form_page or path)
    return client.post(path, data=data, follow_redirects=False)


def product(client: TestClient, **fields: object):  # type: ignore[no-untyped-def]
    data = {"name": "Сливки 20%", "source": "label", "verified": "on"} | fields
    return post(client, "/admin/ingredients/new", **data)


def created_id(response) -> int:  # type: ignore[no-untyped-def]
    assert response.status_code == 303, response.text
    return int(response.headers["location"].split("?")[0].rsplit("/", 1)[1])


def names(settings: Settings, query: str, user_id: int | None = None) -> list[str]:
    async def scenario(db: AsyncSession) -> list[str]:
        return [item.name for item in await service.search(db, query, user_id)]

    return run(settings, scenario)


def test_units_and_allergen_tags_exist_from_the_start(database: Database) -> None:
    units = {row["code"] for row in database.fetch("SELECT code FROM unit")}
    tags = {row["code"] for row in database.fetch("SELECT code FROM tag")}

    assert {"g", "kg", "ml", "l", "tsp", "tbsp", "cup", "piece"} <= units
    assert {"gluten", "milk", "lactose", "eggs", "nuts", "peanut", "fish", "meat"} <= tags


def test_admin_creates_a_product_with_everything(client: TestClient, database: Database) -> None:
    as_admin(client, database)

    ingredient_id = created_id(
        product(
            client,
            kcal="206",
            protein="2,5",
            fat="20",
            carbs="3.4",
            density="1.01",
            synonyms="Жирные сливки\n  сливки   кулинарные \nЖирные сливки",
            tags=[str(tag_id(database, "milk")), str(tag_id(database, "lactose"))],
            **{f"unit_{unit_id(database, 'cup')}": "250"},
        )
    )

    [row] = database.fetch("SELECT * FROM ingredient")
    assert (row["source"], row["status"]) == ("label", "verified")
    assert (row["kcal"], row["protein"]) == (Decimal("206.00"), Decimal("2.50"))
    synonyms = database.fetch("SELECT name FROM ingredient_synonym ORDER BY name")
    assert [s["name"] for s in synonyms] == ["Жирные сливки", "сливки кулинарные"]
    assert len(database.fetch("SELECT 1 FROM ingredient_tag")) == 2
    assert database.fetch("SELECT grams FROM ingredient_unit")[0]["grams"] == Decimal("250.00")
    values = client.get(f"/admin/ingredients/{ingredient_id}").json()["values"]
    assert "Жирные сливки" in values["synonyms"] and values["kcal"] == "206"


def test_admin_edits_and_the_change_is_logged(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    ingredient_id = created_id(product(client, kcal="200", synonyms="а"))

    response = post(
        client,
        f"/admin/ingredients/{ingredient_id}",
        name="Сливки 20%",
        source="label",
        kcal="206",
        synonyms="б",
        verified="on",
    )

    assert response.status_code == 303
    assert database.fetch("SELECT name FROM ingredient_synonym")[0]["name"] == "б"
    entry = database.fetch("SELECT * FROM audit_log ORDER BY id DESC LIMIT 1")[0]
    assert entry["action"] == "ingredient.updated"
    details = json.loads(entry["details"])
    assert details["old"] == {"kcal": "200", "synonyms": ["а"]}
    assert details["new"] == {"kcal": "206", "synonyms": ["б"]}


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"name": "  "}, "Укажите название"),
        ({"name": "а\x00б"}, "Укажите название"),
        ({"name": "я" * 101}, "Укажите название"),
        ({"source": ""}, "Укажите источник"),
        ({"source": "wiki"}, "Укажите источник"),
        ({"kcal": "-1"}, "от 0 до 900"),
        ({"kcal": "много"}, "от 0 до 900"),
        ({"kcal": "NaN"}, "от 0 до 900"),
        ({"protein": "101"}, "от 0 до 100"),
        ({"protein": "50", "fat": "40", "carbs": "20"}, "больше 100"),
        ({"density": "0"}, "Плотность"),
        ({"parent": "нет такого"}, "Обобщающий продукт не найден"),
        ({"synonyms": "а\x00"}, "Синоним"),
    ],
)
def test_bad_product_is_explained_and_not_saved(
    client: TestClient, database: Database, fields: dict[str, str], message: str
) -> None:
    as_admin(client, database)

    response = product(client, **fields)

    assert response.status_code == 422
    assert message in response.text
    assert database.fetch("SELECT 1 FROM ingredient") == []


def test_names_are_unique_regardless_of_case_and_yo(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    created_id(product(client, name="Мёд"))

    response = product(client, name="  мед ")

    assert response.status_code == 422
    assert "уже есть" in response.text


def test_quantities_of_a_stored_product_become_grams(
    client: TestClient, database: Database, settings: Settings
) -> None:
    as_admin(client, database)
    ingredient_id = created_id(
        product(client, name="Мука", **{f"unit_{unit_id(database, 'cup')}": "160"})
    )

    def convert(code: str) -> Decimal:
        unit = unit_id(database, code)

        async def scenario(db: AsyncSession) -> Decimal:
            return await service.grams_of(db, ingredient_id, Decimal(2), unit)

        return run(settings, scenario)

    assert convert("cup") == 320
    assert convert("kg") == 2000
    with pytest.raises(UnknownConversionError):
        convert("piece")


def test_search_finds_by_name_part_and_synonym(
    client: TestClient, database: Database, settings: Settings
) -> None:
    as_admin(client, database)
    created_id(product(client, name="Сливки 20%"))
    created_id(product(client, name="Ряженка", synonyms="Топлёное кислое молоко"))
    created_id(product(client, name="Соус сливочный"))

    assert names(settings, "сливки") == ["Сливки 20%"]
    assert names(settings, "СЛИВ") == ["Сливки 20%", "Соус сливочный"]
    assert names(settings, "топленое") == ["Ряженка"]
    assert names(settings, "%") == ["Сливки 20%"]
    assert names(settings, "  ") == []


def test_author_proposal_waits_for_the_administrator(
    client: TestClient, database: Database, settings: Settings
) -> None:
    sign_up(client, database, "cook@example.com")

    response = post(client, "/ingredients/propose", name="Черемша", kcal="35")

    assert response.status_code == 303
    [row] = database.fetch("SELECT * FROM ingredient")
    assert (row["status"], row["source"]) == ("pending", "author")
    author = row["proposed_by"]
    assert names(settings, "черемша", author) == ["Черемша"]
    assert names(settings, "черемша", None) == [], "others do not see unchecked products"

    async def unverified(db: AsyncSession) -> list[str]:
        return [item.name for item in await service.unverified(db, [row["id"]])]

    assert run(settings, unverified) == ["Черемша"]

    logout(client)
    as_admin(client, database)
    assert "Черемша" in client.get("/admin/ingredients?pending=1").text
    post(
        client,
        f"/admin/ingredients/{row['id']}",
        name="Черемша",
        source="author",
        kcal="35",
        verified="on",
    )
    assert run(settings, unverified) == []
    assert names(settings, "черемша", None) == ["Черемша"]


def test_admin_rejects_a_proposal_but_cannot_delete_checked_products(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "cook@example.com")
    post(client, "/ingredients/propose", name="Ерунда")
    logout(client)
    as_admin(client, database)
    checked = created_id(product(client))
    [pending] = database.fetch("SELECT id FROM ingredient WHERE status = 'pending'")

    for ingredient_id in (pending["id"], checked):
        path = f"/admin/ingredients/{ingredient_id}"
        post(client, path + "/delete", form_page=path)

    assert [r["id"] for r in database.fetch("SELECT id FROM ingredient")] == [checked]


@pytest.mark.parametrize("path", ["/admin/ingredients", "/admin/ingredients/new"])
def test_directory_administration_is_for_admins(
    client: TestClient, database: Database, path: str
) -> None:
    sign_up(client, database, "cook@example.com", "editor")

    assert client.get(path).status_code == 403


def test_only_confirmed_users_propose(client: TestClient, database: Database) -> None:
    assert client.get("/ingredients/propose").status_code == 403
    register(client)
    assert client.get("/ingredients/propose").status_code == 403


def test_proposals_are_limited(client: TestClient, database: Database) -> None:
    sign_up(client, database, "cook@example.com")
    database.fetch("INSERT INTO site_setting (key, value) VALUES ('proposal_attempts', '1')")
    assert post(client, "/ingredients/propose", name="Один").status_code == 303

    assert post(client, "/ingredients/propose", name="Два").status_code == 429


def test_generalisation_cannot_form_a_circle(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    milk = created_id(product(client, name="Молоко"))
    created_id(product(client, name="Сливки", parent="молоко"))
    created_id(product(client, name="Сливки 20%", parent="Сливки"))

    response = post(
        client,
        f"/admin/ingredients/{milk}",
        name="Молоко",
        source="label",
        parent="Сливки 20%",
        verified="on",
    )

    assert response.status_code == 422
    assert "по кругу" in response.text


def test_admin_names_safe_alternatives_of_a_product(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    created_id(product(client, name="Соевое молоко"))
    created_id(product(client, name="Овсяное молоко"))

    milk = created_id(product(client, name="Молоко", alternatives="соевое молоко\nОвсяное молоко"))

    rows = database.fetch(
        "SELECT i.name FROM ingredient_alternative a JOIN ingredient i ON i.id = a.alternative_id"
        " ORDER BY a.position"
    )
    assert [r["name"] for r in rows] == ["Соевое молоко", "Овсяное молоко"]
    values = client.get(f"/admin/ingredients/{milk}").json()["values"]
    assert values["alternatives"] == ["Соевое молоко", "Овсяное молоко"]


def test_unknown_or_own_alternative_is_explained(client: TestClient, database: Database) -> None:
    as_admin(client, database)

    unknown = product(client, name="Молоко", alternatives="Кокосовое молоко")
    milk = created_id(product(client, name="Молоко"))
    itself = post(
        client,
        f"/admin/ingredients/{milk}",
        name="Молоко",
        source="label",
        verified="on",
        alternatives="молоко",
    )

    assert "Кокосовое молоко" in unknown.json()["errors"]["alternatives"]
    assert "alternatives" in itself.json()["errors"]
    assert database.fetch("SELECT 1 FROM ingredient_alternative") == []
