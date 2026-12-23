import asyncio
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem import worker
from davai_pokuffaem.collections import build

from .conftest import Database
from .forms import csrf_token, logout
from .test_catalog import counted, make, shelf
from .test_ingredients import sign_up
from .test_profiles import fill
from .test_substitutions import lines

pytestmark = pytest.mark.integration

SLOTS = ("breakfast", "lunch", "dinner", "snack")


def seed(database: Database, slot: str, count: int, prefix: str = "") -> None:
    """Published recipes of one dish type, made directly in the database."""
    name = prefix or slot
    database.fetch(
        f"INSERT INTO recipe (slug) SELECT '{name}-' || n FROM generate_series(1, {count}) n"
    )
    database.fetch(
        "INSERT INTO recipe_revision (recipe_id, number, status, title, servings, dish_type_id)"
        " SELECT r.id, 1, 'published', r.slug, 2, d.id FROM recipe r, dish_type d"
        f" WHERE d.code = '{slot}' AND r.slug LIKE '{name}-%' AND r.published_revision_id IS NULL"
    )
    database.fetch(
        "UPDATE recipe SET published_revision_id = (SELECT id FROM recipe_revision rr"
        f" WHERE rr.recipe_id = recipe.id) WHERE slug LIKE '{name}-%'"
    )
    database.complete()
    database.reindex()


def assemble(database: Database, today: date | None = None) -> None:
    async def run() -> None:
        engine = create_async_engine(database.settings.database_url.get_secret_value())
        try:
            async with async_sessionmaker(engine)() as db:
                await build.week(db, today or build.today())
        finally:
            await engine.dispose()

    asyncio.run(run())


def daily(database: Database) -> dict[tuple[date, str], str]:
    rows = database.fetch(
        "SELECT c.day, i.slot, r.slug FROM collection c"
        " JOIN collection_item i ON i.collection_id = c.id JOIN recipe r ON r.id = i.recipe_id"
        " WHERE c.kind = 'daily' ORDER BY c.day, i.slot"
    )
    return {(row["day"], row["slot"]): row["slug"] for row in rows}


def shown(response) -> list[str]:  # type: ignore[no-untyped-def]
    """The recipes of the home page, in order."""
    return [d["slug"] for view in response.json()["views"] for d in view["dishes"]]


def editor(client: TestClient, database: Database) -> None:
    sign_up(client, database, "editor@example.com", "editor")


def plan(client: TestClient, **data: str):  # type: ignore[no-untyped-def]
    data["csrf_token"] = csrf_token(client, "/admin/collections")
    return client.post("/admin/collections", data=data, follow_redirects=False)


def every_slot(database: Database, count: int = 3) -> None:
    for slot in SLOTS:
        seed(database, slot, count)


def test_a_week_is_assembled_by_slots_and_a_second_run_adds_nothing(
    client: TestClient, database: Database
) -> None:
    every_slot(database)

    assemble(database)
    first = daily(database)
    assemble(database)

    today = build.today()
    assert {day for day, _ in first} == {today + timedelta(days=n) for n in range(7)}
    assert len(first) == 28
    assert all(slug.startswith(slot) for (_, slot), slug in first.items())
    assert daily(database) == first
    assert len(database.fetch("SELECT 1 FROM collection")) == 7


def test_the_worker_assembles_the_collections(client: TestClient, database: Database) -> None:
    every_slot(database)

    async def schedule() -> None:
        engine = create_async_engine(database.settings.database_url.get_secret_value())
        try:
            sessions = async_sessionmaker(engine)
            await worker.schedule(sessions)
            await worker.schedule(sessions)
        finally:
            await engine.dispose()

    asyncio.run(schedule())
    assert len(database.fetch("SELECT 1 FROM job WHERE kind = 'collections'")) == 1
    database.run_jobs()

    assert len(daily(database)) == 28


def test_a_dish_does_not_repeat_within_thirty_days_while_there_are_enough(
    client: TestClient, database: Database
) -> None:
    seed(database, "breakfast", 40)
    start = date(2027, 1, 1)
    for n in range(0, 60, 7):
        assemble(database, start + timedelta(days=n))

    served = sorted(daily(database).items())
    for i, ((day, _), slug) in enumerate(served):
        again = [d for (d, _), s in served[i + 1 :] if s == slug]
        assert not again or (again[0] - day).days >= 30, slug


def test_with_too_few_recipes_they_repeat_instead_of_leaving_the_slot_empty(
    client: TestClient, database: Database
) -> None:
    seed(database, "breakfast", 2)

    assemble(database)

    assert len(daily(database)) == 7


def test_editor_plans_a_date_and_assembly_keeps_it(client: TestClient, database: Database) -> None:
    every_slot(database)
    editor(client, database)
    tomorrow = build.today() + timedelta(days=1)
    assemble(database)

    response = plan(
        client,
        kind="daily",
        day=tomorrow.isoformat(),
        breakfast="breakfast-2",
        lunch="lunch-3",
        snack="snack-1",
    )
    assert response.status_code == 303, response.text
    assemble(database)

    chosen = daily(database)
    assert chosen[tomorrow, "breakfast"] == "breakfast-2"
    assert chosen[tomorrow, "lunch"] == "lunch-3"
    assert chosen[tomorrow, "snack"] == "snack-1"
    assert (tomorrow, "dinner") not in chosen
    [row] = database.fetch(f"SELECT id FROM collection WHERE day = '{tomorrow}'")
    preview = client.get(f"/admin/collections/{row['id']}/preview")
    assert preview.status_code == 200 and "breakfast-2" in shown(preview)
    assert database.fetch("SELECT 1 FROM audit_log WHERE action = 'collection.saved'")


def test_unknown_recipe_or_date_is_refused(client: TestClient, database: Database) -> None:
    every_slot(database)
    editor(client, database)

    assert plan(client, kind="daily", day="soon", lunch="lunch-1").status_code == 422
    assert plan(client, kind="daily", day="2027-01-01", lunch="nothing").status_code == 422
    assert plan(client, kind="special", title="", recipes="lunch-1").status_code == 422
    assert database.fetch("SELECT 1 FROM collection") == []


def test_only_editors_and_administrators_manage_collections(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "user@example.com")

    assert client.get("/admin/collections").status_code == 403


def test_home_shows_today_and_the_week_shows_what_comes(
    client: TestClient, database: Database
) -> None:
    every_slot(database, 10)
    assemble(database)
    chosen = daily(database)
    today = build.today()

    home = client.get("/api/home")
    week = client.get("/collections/week")

    assert shown(home) == [chosen[today, slot] for slot in SLOTS]
    assert len(shown(week)) == 28
    assert chosen[today + timedelta(days=1), "lunch"] in shown(week)


def test_unsuitable_dish_is_replaced_from_the_same_slot_for_that_user_only(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    nutty = make(
        client, database, "Ореховая каша", lines(("Грецкий орех", "50")), dish_type="breakfast"
    )
    plain = make(client, database, "Рисовая каша", lines(("Рис", "100")), dish_type="breakfast")
    database.complete()
    today = build.today()
    database.fetch(f"INSERT INTO collection (kind, day, manual) VALUES ('daily', '{today}', true)")
    database.fetch(
        "INSERT INTO collection_item (collection_id, slot, position, recipe_id)"
        " SELECT c.id, 'breakfast', 0, r.id FROM collection c, recipe r"
        f" WHERE r.slug = '{nutty.split('/')[2]}'"
    )
    logout(client)
    guest = shown(client.get("/api/home"))
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["nuts"])

    mine = client.get("/api/home")

    assert guest == [nutty.split("/")[2]]
    assert shown(mine) == [plain.split("/")[2]]
    assert mine.json()["views"][0]["dishes"][0]["replaced"]
    assert "private" in mine.headers["cache-control"]
    logout(client)
    assert shown(client.get("/api/home")) == guest


def test_a_dish_with_an_optional_allergen_stays_in_the_collection_of_that_user(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    rows = [*lines(("Рис", "100")), {"name": "Грецкий орех", "qty": "20", "optional": "1"}]
    porridge = make(client, database, "Каша с орехами", rows, dish_type="breakfast")
    make(client, database, "Рисовая каша", lines(("Рис", "100")), dish_type="breakfast")
    database.complete()
    today = build.today()
    database.fetch(f"INSERT INTO collection (kind, day, manual) VALUES ('daily', '{today}', true)")
    database.fetch(
        "INSERT INTO collection_item (collection_id, slot, position, recipe_id)"
        " SELECT c.id, 'breakfast', 0, r.id FROM collection c, recipe r"
        f" WHERE r.slug = '{porridge.split('/')[2]}'"
    )
    logout(client)
    sign_up(client, database, "reader@example.com")
    fill(client, allergy=["nuts"])

    assert shown(client.get("/api/home")) == [porridge.split("/")[2]]


def test_hidden_recipe_leaves_the_collections(client: TestClient, database: Database) -> None:
    seed(database, "lunch", 3)
    assemble(database)
    today_lunch = daily(database)[build.today(), "lunch"]

    database.fetch(f"UPDATE recipe SET hidden = true WHERE slug = '{today_lunch}'")

    assert today_lunch not in shown(client.get("/api/home"))
    assemble(database)
    assert today_lunch not in daily(database).values() and len(daily(database)) == 7


def test_holiday_collection_appears_on_its_date(client: TestClient, database: Database) -> None:
    seed(database, "dessert", 2)
    editor(client, database)
    today = build.today()

    plan(client, kind="special", title="Праздник", day=today.isoformat(), recipes="dessert-1")
    later = today + timedelta(days=60)
    plan(client, kind="special", title="Потом", day=later.isoformat(), recipes="dessert-2")
    logout(client)

    home = client.get("/api/home")
    titles = [view["title"] for view in home.json()["views"]]
    assert "Праздник" in titles and "Потом" not in titles
    assert "dessert-1" in shown(home)
    [row] = database.fetch("SELECT id FROM collection WHERE title = 'Потом'")
    assert client.get(f"/collections/{row['id']}").status_code == 404


def birthday(client: TestClient, day: str, month: str):  # type: ignore[no-untyped-def]
    return client.post(
        "/profile/birthday",
        data={"csrf_token": csrf_token(client, "/profile"), "day": day, "month": month},
        follow_redirects=False,
    )


def test_birthday_collection_is_shown_on_the_day_and_the_date_can_be_removed(
    client: TestClient, database: Database
) -> None:
    seed(database, "dessert", 3)
    sign_up(client, database, "party@example.com")
    today = build.today()

    assert birthday(client, str(today.day), str(today.month)).status_code == 303
    home = client.get("/api/home")
    assert any(view["kind"] == "birthday" for view in home.json()["views"]) and shown(home)
    exported = json.loads(client.get("/profile/export").text)
    assert exported["account"]["birthday"] == {"day": today.day, "month": today.month}

    birthday(client, "", "")
    kinds = [view["kind"] for view in client.get("/api/home").json()["views"]]
    assert "birthday" not in kinds
    [row] = database.fetch('SELECT birth_day, birth_month FROM "user"')
    assert (row["birth_day"], row["birth_month"]) == (None, None)


def test_impossible_birthday_is_refused(client: TestClient, database: Database) -> None:
    sign_up(client, database, "party@example.com")

    assert birthday(client, "31", "2").status_code == 422
    assert birthday(client, "1", "").status_code == 422
    assert birthday(client, "29", "2").status_code == 303


def test_the_leap_day_is_kept_on_the_last_day_of_february() -> None:
    assert build.is_birthday(29, 2, date(2027, 2, 28))
    assert build.is_birthday(29, 2, date(2028, 2, 29))
    assert not build.is_birthday(29, 2, date(2028, 2, 28))


def test_guest_home_is_cached_and_an_edit_resets_it(client: TestClient, database: Database) -> None:
    every_slot(database)
    assemble(database)
    client.get("/api/home")

    assert counted(client, lambda: client.get("/api/home")) == 1
    today = build.today()
    database.fetch(f"DELETE FROM collection WHERE day = '{today}'")
    assert shown(client.get("/api/home")) == []


def test_home_says_whether_there_are_holiday_collections_to_link_to(
    client: TestClient, database: Database
) -> None:
    seed(database, "dessert", 2)
    editor(client, database)
    today = build.today()
    plan(
        client,
        kind="special",
        title="Потом",
        day=(today + timedelta(days=60)).isoformat(),
        recipes="dessert-2",
    )

    assert client.get("/api/home").json()["specials"] is False

    plan(client, kind="special", title="Праздник", day=today.isoformat(), recipes="dessert-1")

    assert client.get("/api/home").json()["specials"] is True
