import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import login, logout, register
from .test_ingredients import sign_up

pytestmark = pytest.mark.integration


def test_a_new_visitor_gets_a_session_with_a_token_and_no_user(client: TestClient) -> None:
    first = client.get("/api/session")
    again = client.get("/api/session")

    body = first.json()
    assert body["user"] is None and body["csrf_token"] and "set-cookie" in first.headers
    assert again.json()["csrf_token"] == body["csrf_token"] and "set-cookie" not in again.headers
    assert "no-store" in first.headers["cache-control"]
    assert [p["name"] for p in body["providers"] if p["ready"]] == ["fake"]


def test_the_session_says_who_is_signed_in(client: TestClient, database: Database) -> None:
    sign_up(client, database, "mod@example.com", "moderator")

    user = client.get("/api/session").json()["user"]

    assert user["email"] == "mod@example.com" and user["role"] == "moderator"
    assert user["confirmed"] is True and user["unread"] == 0
    assert user["face"]["handle"] == "mod" and user["face"]["avatar"] is None
    logout(client)
    assert client.get("/api/session").json()["user"] is None


def test_an_unconfirmed_user_is_marked_so(client: TestClient) -> None:
    register(client)

    assert client.get("/api/session").json()["user"]["confirmed"] is False


def test_wrong_password_is_a_json_error_that_keeps_the_address(
    client: TestClient, database: Database
) -> None:
    register(client)
    logout(client)

    response = login(client, password="не тот пароль 1")

    assert response.status_code == 422
    assert response.json() == {"error": "Неверная почта или пароль.", "email": "cook@example.com"}


def test_errors_of_the_api_are_json(client: TestClient) -> None:
    missing = client.get("/api/no-such-thing")
    forbidden = client.post("/auth/logout")

    assert missing.status_code == 404 and "detail" in missing.json()
    assert forbidden.status_code == 403 and "detail" in forbidden.json()
    assert client.get("/no-such-page").json()["detail"]


def test_a_page_answers_with_its_data_when_the_site_asks_for_json(client: TestClient) -> None:
    data = client.get("/collections")

    assert data.headers["content-type"].startswith("application/json")
    body = data.json()
    assert body["page"] == "collections/list.html" and body["collections"] == []
    assert "request" not in body and "session" not in body


def test_a_refused_form_gives_its_errors_as_json(client: TestClient) -> None:
    token = client.get("/api/session").json()["csrf_token"]

    response = client.post(
        "/auth/register",
        data={"csrf_token": token, "email": "bad", "password": "x"},
        headers={"Accept": "application/json"},
    )

    body = response.json()
    assert response.status_code == 422 and set(body["errors"]) >= {"email", "password", "consent"}


def test_the_token_alone_is_that_of_the_session(client: TestClient, database: Database) -> None:
    # A new visitor gets a session with it, as with the whole answer.
    given = client.get("/api/token")
    assert "set-cookie" in given.headers and set(given.json()) == {"csrf_token"}
    assert client.get("/api/session").json()["csrf_token"] == given.json()["csrf_token"]

    register(client)
    token = client.get("/api/token").json()["csrf_token"]
    assert token == client.get("/api/session").json()["csrf_token"]
    assert token != given.json()["csrf_token"]
