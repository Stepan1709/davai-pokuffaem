import re

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import PASSWORD, is_logged_in, login, logout, register

pytestmark = pytest.mark.integration


def test_registration_form_asks_only_for_email_password_and_consent(client: TestClient) -> None:
    page = client.get("/auth/register").text

    assert set(re.findall(r'<input[^>]*name="([^"]+)"', page)) == {
        "csrf_token",
        "email",
        "password",
        "consent",
    }


def test_consent_checkbox_is_not_prefilled_and_links_to_the_policy(client: TestClient) -> None:
    page = client.get("/auth/register").text

    checkbox = re.search(r'<input[^>]*name="consent"[^>]*>', page)
    assert checkbox
    assert "checked" not in checkbox.group(0)
    assert 'href="/policy"' in page
    assert client.get("/policy").status_code == 200


def test_registration_creates_the_account_and_logs_in(
    client: TestClient, database: Database
) -> None:
    response = register(client, email="  Cook@Example.COM ")

    assert response.status_code == 303
    assert is_logged_in(client)
    [user] = database.fetch('SELECT email, email_confirmed_at FROM "user"')
    assert user["email"] == "cook@example.com"
    assert user["email_confirmed_at"] is None
    [identity] = database.fetch("SELECT provider, subject, secret_hash FROM auth_identity")
    assert (identity["provider"], identity["subject"]) == ("email", "cook@example.com")
    assert identity["secret_hash"].startswith("$argon2")


def test_consent_is_recorded_with_document_version_and_time(
    client: TestClient, database: Database
) -> None:
    register(client)

    [consent] = database.fetch("SELECT kind, version, granted_at FROM consent")
    assert consent["kind"] == "privacy_policy"
    assert consent["version"]
    assert consent["granted_at"] is not None


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"consent": False}, "Нужно согласие"),
        ({"email": "not-an-email"}, "Проверьте адрес почты"),
        ({"password": "short"}, "не короче 8 символов"),
        ({"password": "1234567890"}, "слишком простой"),
        ({"password": "password"}, "слишком простой"),
        ({"password": "cook@example.com"}, "слишком простой"),
        ({"password": "а" * 129}, "не длиннее 128"),
    ],
)
def test_bad_registration_is_explained_and_creates_nothing(
    client: TestClient, database: Database, fields: dict[str, str | bool], message: str
) -> None:
    response = register(client, **fields)  # type: ignore[arg-type]

    assert response.status_code == 422
    assert message in response.text
    assert database.fetch('SELECT 1 FROM "user"') == []


def test_taken_email_is_reported(client: TestClient, database: Database) -> None:
    register(client)
    logout(client)

    response = register(client, email="COOK@example.com")

    assert response.status_code == 422
    assert "Эта почта уже зарегистрирована" in response.text
    assert len(database.fetch('SELECT 1 FROM "user"')) == 1


def test_login_and_logout(client: TestClient) -> None:
    register(client)
    logout(client)
    assert not is_logged_in(client)

    response = login(client, email="Cook@example.com")

    assert response.status_code == 303
    assert is_logged_in(client)


def test_wrong_password_and_unknown_email_look_the_same(client: TestClient) -> None:
    register(client)
    logout(client)

    wrong = login(client, password=PASSWORD + "!")
    unknown = login(client, email="nobody@example.com")

    def body(text: str, email: str) -> str:
        return re.sub(r'value="[^"]*"', "", text.replace(email, ""))

    assert wrong.status_code == unknown.status_code == 422
    assert "Неверная почта или пароль" in wrong.text
    assert body(wrong.text, "cook@example.com") == body(unknown.text, "nobody@example.com")
    assert not is_logged_in(client)


@pytest.mark.parametrize("email", ["a\x00@example.com", "a@exam\x00ple.com"])
def test_unprintable_email_is_an_ordinary_mistake(client: TestClient, email: str) -> None:
    assert register(client, email=email).status_code == 422
    assert login(client, email=email).status_code == 422
