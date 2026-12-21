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


def send(client: TestClient, text: str, contact: str = ""):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client, "/feedback"), "text": text, "contact": contact}
    return client.post("/feedback", data=data, follow_redirects=False)


def stored(database: Database) -> list[dict]:  # type: ignore[type-arg]
    return [dict(r) for r in database.fetch("SELECT * FROM feedback ORDER BY id")]


def test_guest_sends_a_message_with_an_optional_contact(
    client: TestClient, database: Database
) -> None:
    response = send(client, "Добавьте больше десертов.", "me@example.com")

    assert response.status_code == 303
    [row] = stored(database)
    assert row["text"] == "Добавьте больше десертов." and row["user_id"] is None
    assert row["contact"] == "me@example.com"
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


def test_bad_contact_is_refused(client: TestClient, database: Database) -> None:
    assert send(client, "Привет", "x" * 201).status_code == 422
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
    send(client, '=HYPERLINK("http://x")', "me@example.com")
    send(client, "Обычное сообщение")
    as_admin(client, database)

    page = client.get("/admin/feedback")
    exported = client.get("/admin/feedback/export.csv")

    assert page.status_code == 200 and "Обычное сообщение" in page.text
    assert "me@example.com" in page.text
    rows = list(csv.DictReader(io.StringIO(exported.text.lstrip("\ufeff")), delimiter=";"))
    assert len(rows) == 2 and any(row["text"].startswith("'=") for row in rows)
    assert "attachment" in exported.headers["content-disposition"]


def test_only_administrators_see_messages(client: TestClient, database: Database) -> None:
    send(client, "Секрет")
    sign_up(client, database, "user@example.com")

    assert client.get("/admin/feedback").status_code == 403
    assert client.get("/admin/feedback/export.csv").status_code == 403


def test_messages_leave_with_the_account_and_come_with_the_export(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "reader@example.com")
    send(client, "Моё сообщение")

    exported = json.loads(client.get("/profile/export").text)

    assert exported["feedback"][0]["text"] == "Моё сообщение"
    database.fetch('DELETE FROM "user"')
    assert stored(database) == []
