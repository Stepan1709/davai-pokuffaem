import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import logout
from .test_admin import save_settings
from .test_ingredients import as_admin, post, sign_up
from .test_recipes import form, send
from .test_substitutions import NUTS, lines, nut_recipe, stored, swap

pytestmark = pytest.mark.integration


def publish(
    client: TestClient, database: Database, edit: str, title: str, rows=NUTS, **fields: str
):  # type: ignore[no-untyped-def]
    response = send(
        client, edit, form(database, rows, ["Смешать."], title=title, **fields), "submit"
    )
    assert response.status_code == 303, response.text
    database.run_jobs()
    [row] = database.fetch("SELECT slug FROM recipe ORDER BY id DESC LIMIT 1")
    assert row["slug"], "not published"
    return f"/recipe/{row['slug']}/"


def calls(database: Database, kind: str = "substitute") -> list[dict]:  # type: ignore[type-arg]
    return [dict(r) for r in database.fetch(f"SELECT * FROM ai_call WHERE kind = '{kind}'")]


def variants_of(database: Database) -> dict:  # type: ignore[type-arg]
    [row] = database.fetch("SELECT variants FROM recipe_revision WHERE status = 'published'")
    return json.loads(row["variants"])


def again(database: Database) -> None:
    database.fetch(
        "INSERT INTO job (kind, payload) SELECT 'substitute',"
        " jsonb_build_object('revision_id', published_revision_id) FROM recipe"
    )
    database.run_jobs()


def test_model_adds_the_missing_replacement_counted_from_the_directory_and_marked(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)

    address = publish(client, database, edit, "Пирог ИИ:замены")

    [row] = stored(database)
    assert (row["kind"], row["origin"], row["status"]) == ("nut_free", "ai", "active")
    # 200 g of flour at 360 and 100 g of seeds at 550.
    assert Decimal(variants_of(database)["nut_free"]["kcal"]) == Decimal("1270")
    assert "сделано ИИ, проверьте состав" in client.get(address).text
    again(database)
    assert len(stored(database)) == 1 and len(calls(database)) == 1


def test_call_is_recorded_with_model_prompt_tokens_cost_and_result(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)

    publish(client, database, edit, "Пирог ИИ:замены")

    [call] = calls(database)
    assert call["model"] == "fake" and call["prompt_version"] and call["result"] == "ok"
    assert call["tokens_in"] > 0 and call["tokens_out"] > 0 and call["cost_rub"] is not None
    assert calls(database, "moderate")


def test_replacement_with_a_banned_product_is_never_published(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)

    publish(client, database, edit, "Пирог ИИ:запрещённая")

    assert stored(database) == [] and "nut_free" not in variants_of(database)


def test_nothing_to_replace_means_no_call(client: TestClient, database: Database) -> None:
    edit = nut_recipe(client, database)

    publish(client, database, edit, "Лепёшка ИИ:замены", lines(("Семечки", "200")))

    assert calls(database) == [] and stored(database) == []


def test_single_version_flag_cancels_the_calls(client: TestClient, database: Database) -> None:
    edit = nut_recipe(client, database)

    publish(client, database, edit, "Пирог ИИ:замены", single_version="on")

    assert calls(database) == [] and stored(database) == []
    revise = edit.removesuffix("edit") + "revise"
    post(client, revise, "/my/recipes")
    assert client.get(edit).json()["values"]["single_version"] is True


def test_unknown_product_waits_for_a_person_and_works_after_the_check(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)
    address = publish(client, database, edit, "Пирог ИИ:новый")

    [row] = stored(database)
    [product] = database.fetch("SELECT * FROM ingredient WHERE status = 'pending'")
    assert row["status"] == "pending" and row["ingredient_id"] == product["id"]
    assert "nut_free" not in variants_of(database)
    assert "Без орехов" not in client.get(address).text

    logout(client)
    as_admin(client, database)
    post(
        client, "/admin/ingredients/verify", "/admin/ingredients?pending=1", ids=str(product["id"])
    )
    database.run_jobs()

    assert stored(database)[0]["status"] == "active"
    assert "nut_free" in variants_of(database)
    assert "Без орехов" in client.get(address).text


def test_rejecting_the_suggested_product_removes_the_suggestion(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)
    publish(client, database, edit, "Пирог ИИ:новый")
    [product] = database.fetch("SELECT id FROM ingredient WHERE status = 'pending'")
    logout(client)
    as_admin(client, database)

    response = post(
        client, f"/admin/ingredients/{product['id']}/delete", "/admin/ingredients?pending=1"
    )

    assert response.status_code == 303, response.text
    assert stored(database) == []


def test_a_tag_found_later_withdraws_the_replacement(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)
    publish(client, database, edit, "Пирог ИИ:замены")
    [seeds] = database.fetch("SELECT id FROM ingredient WHERE name = 'Семечки'")
    database.fetch(
        f"INSERT INTO ingredient_tag SELECT {seeds['id']}, id FROM tag WHERE code = 'nuts'"
    )
    database.fetch(
        "INSERT INTO job (kind, payload)"
        f" VALUES ('recheck', jsonb_build_object('ingredient_id', {seeds['id']}))"
    )

    database.run_jobs()

    assert stored(database) == [] and "nut_free" not in variants_of(database)


def test_after_an_edit_only_changed_lines_are_asked_again(
    client: TestClient, database: Database
) -> None:
    edit = nut_recipe(client, database)
    publish(client, database, edit, "Пирог ИИ:замены")
    [first] = stored(database)
    keys = [
        str(r["line_key"])
        for r in database.fetch("SELECT line_key FROM recipe_ingredient ORDER BY position")
    ]
    rows = lines(("Мука", "300"), ("Грецкий орех", "100"))
    for row, key in zip(rows, keys, strict=True):
        row["key"] = key
    post(client, edit.removesuffix("edit") + "revise", "/my/recipes")

    publish(client, database, edit, "Пирог ИИ:замены", rows)

    assert len(calls(database)) == 1
    assert str(first["line_key"]) == keys[1] and len(stored(database)) == 2


def test_author_replacement_is_left_alone(client: TestClient, database: Database) -> None:
    edit = nut_recipe(client, database)

    publish(client, database, edit, "Пирог ИИ:замены", **swap(1, remove="on"))

    [row] = stored(database)
    assert row["origin"] == "author" and calls(database) == []


def test_over_the_daily_limit_the_call_is_postponed(client: TestClient, database: Database) -> None:
    edit = nut_recipe(client, database)
    publish(client, database, edit, "Пирог ИИ:замены", single_version="on")
    database.fetch("UPDATE recipe SET single_version = false")
    database.fetch(
        "INSERT INTO ai_call (kind, model, prompt_version, tokens_in, tokens_out, cost_rub, result)"
        " VALUES ('x', 'fake', '1', 0, 0, 100, 'ok')"
    )

    again(database)

    assert calls(database) == [] and stored(database) == []
    [job] = database.fetch("SELECT * FROM job WHERE kind = 'substitute'")
    assert (job["status"], job["attempts"]) == ("pending", 0)
    database.fetch("UPDATE ai_call SET created_at = now() - interval '2 days'")
    database.fetch("UPDATE job SET run_at = now()")
    database.run_jobs()
    assert len(stored(database)) == 1


def editor(client: TestClient, database: Database) -> None:
    logout(client)
    sign_up(client, database, "editor@example.com", "editor")


def ask(client: TestClient, title: str, notes: str = ""):  # type: ignore[no-untyped-def]
    return post(client, "/admin/drafts", title=title, notes=notes)


def test_editor_gets_a_draft_card_that_is_not_published(
    client: TestClient, database: Database
) -> None:
    nut_recipe(client, database)
    editor(client, database)

    response = ask(client, "Ореховый пирог", "Мука, грецкий орех, трюфель")
    assert response.status_code == 303, response.text
    database.run_jobs()

    [revision] = database.fetch("SELECT * FROM recipe_revision WHERE title = 'Ореховый пирог'")
    assert revision["status"] == "draft" and revision["description"]
    assert database.fetch("SELECT 1 FROM recipe WHERE published_revision_id IS NOT NULL") == []
    used = database.fetch(f"SELECT * FROM recipe_ingredient WHERE revision_id = {revision['id']}")
    assert len(used) == 2
    assert database.fetch(f"SELECT 1 FROM recipe_step WHERE revision_id = {revision['id']}")
    [note] = database.fetch("SELECT text FROM notification WHERE text LIKE '%трюфель%'")
    assert "Ореховый пирог" in note["text"]
    assert len(calls(database, "draft")) == 1


def test_only_editors_ask_for_drafts(client: TestClient, database: Database) -> None:
    sign_up(client, database, "user@example.com")

    assert client.get("/admin/drafts").status_code == 403


def test_limit_is_a_setting(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    assert save_settings(client, ai_daily_limit_rub="0").status_code == 303
    logout(client)
    edit = nut_recipe(client, database)

    response = send(client, edit, form(database, NUTS, ["Смешать."], title="Пирог"), "submit")

    assert response.status_code == 303
    database.run_jobs()
    assert database.fetch("SELECT 1 FROM ai_call") == []
    assert database.fetch("SELECT status FROM recipe_revision")[0]["status"] == "submitted"
