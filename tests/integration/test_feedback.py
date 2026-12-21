import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, logout
from .test_admin import save_settings
from .test_ingredients import as_admin, sign_up

pytestmark = pytest.mark.integration


def send(client: TestClient, text: str):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client, "/feedback"), "text": text}
    return client.post("/feedback", data=data, follow_redirects=False)


def stored(database: Database) -> list[dict]:  # type: ignore[type-arg]
    return [dict(r) for r in database.fetch("SELECT * FROM feedback ORDER BY id")]


def test_guest_sends_a_message(client: TestClient, database: Database) -> None:
    response = send(client, "Добавьте больше десертов.")

    assert response.status_code == 303
    [row] = stored(database)
    assert row["text"] == "Добавьте больше десертов." and row["user_id"] is None
    assert "Спасибо" in client.get(response.headers["location"]).text


def test_signed_in_user_message_is_linked_to_them(client: TestClient, database: Database) -> None:
    sign_up(client, database, "reader@example.com")

    send(client, "Нашёл опечатку.")

    [row] = stored(database)
    assert row["user_id"] is not None


@pytest.mark.parametrize("text", ["", "   \n ", "я" * 2001, "a\x00b"])
def test_empty_or_too_long_messages_are_refused(
    client: TestClient, database: Database, text: str
) -> None:
    assert send(client, text).status_code == 422
    assert stored(database) == []


def test_frequent_sending_is_limited_with_retry_after(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)
    save_settings(client, feedback_attempts="2")
    logout(client)

    codes = [send(client, f"Сообщение {i}").status_code for i in range(3)]

    assert codes == [303, 303, 429]
    assert int(send(client, "Ещё").headers["retry-after"]) > 0
    assert len(stored(database)) == 2


def test_admin_reads_messages_and_downloads_them_safely(
    client: TestClient, database: Database
) -> None:
    send(client, '=HYPERLINK("http://x")')
    send(client, "Обычное сообщение")
    as_admin(client, database)

    page = client.get("/admin/feedback")
    exported = client.get("/admin/feedback/export.csv")

    assert page.status_code == 200 and "Обычное сообщение" in page.text
    rows = list(csv.DictReader(io.StringIO(exported.text.lstrip("\ufeff")), delimiter=";"))
    assert len(rows) == 2 and any(row["text"].startswith("'=") for row in rows)
    assert "attachment" in exported.headers["content-disposition"]


def test_only_administrators_see_messages(client: TestClient, database: Database) -> None:
    send(client, "Секрет")
    sign_up(client, database, "user@example.com")

    assert client.get("/admin/feedback").status_code == 403
    assert client.get("/admin/feedback/export.csv").status_code == 403


def test_messages_stay_when_the_account_is_deleted_and_come_with_the_export(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "reader@example.com")
    send(client, "Моё сообщение")

    exported = json.loads(client.get("/profile/export").text)
    database.fetch('DELETE FROM "user"')

    assert [m["text"] for m in exported["feedback"]] == ["Моё сообщение"]
    [row] = stored(database)
    assert row["text"] == "Моё сообщение" and row["user_id"] is None


def prompt(client: TestClient, database: Database | None = None):  # type: ignore[no-untyped-def]
    if database is not None:
        # A new account is not asked on its first day.
        database.fetch("UPDATE \"user\" SET created_at = now() - interval '2 days'")
    return client.get("/feedback/prompt")


def test_a_user_who_has_not_answered_is_asked_once_in_a_while(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "reader@example.com")

    assert prompt(client).status_code == 204
    first = prompt(client, database)
    second = prompt(client)

    assert first.status_code == 200 and "что убрать" in first.text.lower()
    assert 'name="text"' in first.text and 'action="/feedback"' in first.text
    assert "private" in first.headers["cache-control"]
    assert second.status_code == 204
    database.fetch("UPDATE \"user\" SET feedback_asked_at = now() - interval '31 days'")
    assert prompt(client).status_code == 200


def test_a_user_who_answered_or_a_guest_is_not_asked(
    client: TestClient, database: Database
) -> None:
    assert prompt(client).status_code == 204
    sign_up(client, database, "reader@example.com")
    send(client, "Всё хорошо")

    assert prompt(client, database).status_code == 204
    database.fetch("UPDATE \"user\" SET feedback_asked_at = now() - interval '400 days'")
    assert prompt(client).status_code == 204


def test_the_question_can_be_switched_off_in_the_settings(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)
    save_settings(client, feedback_ask_days="0")

    assert prompt(client, database).status_code == 204


def test_answer_from_the_window_is_stored_without_leaving_the_page(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "reader@example.com")
    shown = prompt(client, database).text
    token = shown.split('name="csrf_token" value="')[1].split('"')[0]

    response = client.post(
        "/feedback",
        data={"csrf_token": token, "text": "Добавьте суши", "inline": "1"},
        follow_redirects=False,
    )

    assert response.status_code == 204
    [row] = stored(database)
    assert row["user_id"] is not None and row["text"] == "Добавьте суши"
