import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import logout
from .test_admin import save_settings
from .test_ingredients import as_admin, post, sign_up
from .test_recipes import form, send
from .test_substitutions import NUTS, nut_recipe

pytestmark = pytest.mark.integration


def calls(database: Database, kind: str = "draft") -> list[dict]:  # type: ignore[type-arg]
    return [dict(r) for r in database.fetch(f"SELECT * FROM ai_call WHERE kind = '{kind}'")]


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


def test_call_is_recorded_with_model_prompt_tokens_cost_and_result(
    client: TestClient, database: Database
) -> None:
    nut_recipe(client, database)
    editor(client, database)

    ask(client, "Ореховый пирог", "Мука")
    database.run_jobs()

    [call] = calls(database)
    assert call["model"] == "fake" and call["prompt_version"] and call["result"] == "ok"
    assert call["tokens_in"] > 0 and call["tokens_out"] > 0 and call["cost_rub"] is not None


def test_over_the_daily_limit_the_call_is_postponed(client: TestClient, database: Database) -> None:
    nut_recipe(client, database)
    editor(client, database)
    database.fetch(
        "INSERT INTO ai_call (kind, model, prompt_version, tokens_in, tokens_out, cost_rub, result)"
        " VALUES ('x', 'fake', '1', 0, 0, 100, 'ok')"
    )

    ask(client, "Ореховый пирог", "Мука")
    database.run_jobs()

    assert calls(database) == []
    [job] = database.fetch("SELECT * FROM job WHERE kind = 'draft'")
    assert (job["status"], job["attempts"]) == ("pending", 0)
    database.fetch("UPDATE ai_call SET created_at = now() - interval '2 days'")
    database.fetch("UPDATE job SET run_at = now()")
    database.run_jobs()
    assert len(calls(database)) == 1
