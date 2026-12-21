import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, logout
from .test_ingredients import sign_up
from .test_profiles import publish_nut_recipe, setup

pytestmark = pytest.mark.integration


def report(client: TestClient, page: str, reason: str = "спам"):  # type: ignore[no-untyped-def]
    return client.post(
        f"{page}report",
        data={"csrf_token": csrf_token(client, page), "reason": reason},
        follow_redirects=False,
    )


def threshold(database: Database, value: int) -> None:
    database.fetch(
        f"INSERT INTO site_setting (key, value) VALUES ('report_threshold', '{value}')"
        " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value"
    )


def published(client: TestClient, database: Database) -> str:
    setup(client, database)
    return publish_nut_recipe(client, database)


def hidden(database: Database) -> bool:
    return bool(database.fetch("SELECT hidden FROM recipe")[0]["hidden"])


def test_confirmed_user_can_report_a_recipe_once(client: TestClient, database: Database) -> None:
    page = published(client, database)
    logout(client)
    sign_up(client, database, "a@example.com")

    assert report(client, page).status_code == 303
    assert report(client, page, "ещё раз").status_code == 409

    [row] = database.fetch("SELECT reason FROM report")
    assert row["reason"] == "спам"


def test_guest_and_unconfirmed_user_cannot_report(client: TestClient, database: Database) -> None:
    page = published(client, database)
    logout(client)
    assert client.post(f"{page}report", data={"reason": "x"}).status_code in (401, 403)

    from .forms import register

    register(client, email="new@example.com")
    assert report(client, page).status_code == 403
    assert database.fetch("SELECT 1 FROM report") == []


def test_author_cannot_report_own_recipe(client: TestClient, database: Database) -> None:
    page = published(client, database)

    assert report(client, page).status_code == 403
    assert database.fetch("SELECT 1 FROM report") == []


def test_reason_is_required_and_limited(client: TestClient, database: Database) -> None:
    page = published(client, database)
    logout(client)
    sign_up(client, database, "a@example.com")

    assert report(client, page, "   ").status_code == 422
    assert report(client, page, "я" * 501).status_code == 422
    assert database.fetch("SELECT 1 FROM report") == []


def test_recipe_is_hidden_when_reports_reach_the_threshold(
    client: TestClient, database: Database
) -> None:
    page = published(client, database)
    threshold(database, 2)
    for email in ("a@example.com", "b@example.com"):
        logout(client)
        sign_up(client, database, email)
        assert not hidden(database)
        report(client, page)

    assert hidden(database)
    assert client.get(page).status_code == 404
    [note] = database.fetch("SELECT text FROM notification ORDER BY id DESC LIMIT 1")
    assert "скрыт" in note["text"]


def test_threshold_comes_from_the_settings(client: TestClient, database: Database) -> None:
    page = published(client, database)
    threshold(database, 3)
    for email in ("a@example.com", "b@example.com"):
        logout(client)
        sign_up(client, database, email)
        report(client, page)

    assert not hidden(database)
    assert client.get(page).status_code == 200


def test_hidden_recipe_waits_in_the_moderation_queue_and_can_be_restored(
    client: TestClient, database: Database
) -> None:
    page = published(client, database)
    threshold(database, 1)
    logout(client)
    sign_up(client, database, "a@example.com")
    report(client, page, "обман")
    logout(client)
    sign_up(client, database, "mod@example.com", "moderator")

    [reported] = client.get("/admin/moderation").json()["reported"]
    assert reported["reasons"] == ["обман"]
    [row] = database.fetch("SELECT id FROM recipe")
    restore = client.post(
        f"/admin/moderation/reports/{row['id']}/restore",
        data={"csrf_token": csrf_token(client, "/admin/moderation")},
        follow_redirects=False,
    )

    assert restore.status_code == 303
    assert not hidden(database)
    assert client.get(page).status_code == 200
    assert "обман" not in client.get("/admin/moderation").text
    assert database.fetch("SELECT 1 FROM audit_log WHERE action = 'moderation.restored'")


def test_restored_recipe_needs_new_reports_to_hide_again(
    client: TestClient, database: Database
) -> None:
    page = published(client, database)
    threshold(database, 1)
    logout(client)
    sign_up(client, database, "a@example.com")
    report(client, page)
    logout(client)
    sign_up(client, database, "mod@example.com", "moderator")
    [row] = database.fetch("SELECT id FROM recipe")
    client.post(
        f"/admin/moderation/reports/{row['id']}/restore",
        data={"csrf_token": csrf_token(client, "/admin/moderation")},
    )
    logout(client)
    sign_up(client, database, "a2@example.com")
    report(client, page)

    assert hidden(database)


def test_moderator_can_keep_the_recipe_hidden(client: TestClient, database: Database) -> None:
    page = published(client, database)
    threshold(database, 1)
    logout(client)
    sign_up(client, database, "a@example.com")
    report(client, page)
    logout(client)
    sign_up(client, database, "mod@example.com", "moderator")
    [row] = database.fetch("SELECT id FROM recipe")

    client.post(
        f"/admin/moderation/reports/{row['id']}/keep",
        data={"csrf_token": csrf_token(client, "/admin/moderation")},
    )

    assert hidden(database)
    assert "обман" not in client.get("/admin/moderation").text
    assert client.get(page).status_code == 404


def test_ordinary_user_cannot_use_the_report_queue(client: TestClient, database: Database) -> None:
    published(client, database)
    logout(client)
    sign_up(client, database, "a@example.com")

    response = client.post("/admin/moderation/reports/1/restore", follow_redirects=False)

    assert response.status_code in (401, 403)


def test_report_button_is_shown_to_confirmed_readers_only(
    client: TestClient, database: Database
) -> None:
    page = published(client, database)
    assert client.get(page).json().get("can_report", False) is False
    logout(client)
    assert client.get(page).json().get("can_report", False) is False
    sign_up(client, database, "a@example.com")
    assert client.get(page).json()["can_report"] is True
    report(client, page)
    assert client.get(page).json().get("can_report", False) is False
