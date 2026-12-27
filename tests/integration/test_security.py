import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from redis import Redis

from davai_pokuffaem.main import create_app
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import PASSWORD, csrf_token, is_logged_in, login, logout, register

pytestmark = pytest.mark.integration


def test_session_cookie_has_safe_flags(client: TestClient) -> None:
    cookie = client.get("/api/session").headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=lax" in cookie


def test_reading_the_home_page_does_not_create_a_session(client: TestClient) -> None:
    assert "set-cookie" not in client.get("/api/home").headers


def test_login_replaces_the_session_id(client: TestClient) -> None:
    register(client)
    logout(client)
    csrf_token(client, "/auth/login")
    before = client.cookies["session"]

    login(client)

    assert client.cookies["session"] != before


def test_old_session_cookie_is_useless_after_logout(client: TestClient) -> None:
    register(client)
    stolen = client.cookies["session"]
    logout(client)

    client.cookies.set("session", stolen)

    assert not is_logged_in(client)


@pytest.mark.parametrize("path", ["/auth/register", "/auth/login", "/auth/logout"])
@pytest.mark.parametrize("token", [None, "", "wrong", "чужой"])
def test_post_without_the_right_csrf_token_is_rejected(
    client: TestClient, database: Database, path: str, token: str | None
) -> None:
    client.get("/api/session")
    data = {"email": "cook@example.com", "password": PASSWORD, "consent": "on"}
    if token is not None:
        data["csrf_token"] = token

    response = client.post(path, data=data)

    assert response.status_code == 403
    assert database.fetch('SELECT 1 FROM "user"') == []


def test_csrf_token_is_accepted_from_the_header(client: TestClient) -> None:
    register(client)
    token = csrf_token(client, "/")

    response = client.post("/auth/logout", headers={"X-CSRF-Token": token}, follow_redirects=False)

    assert response.status_code == 303
    assert not is_logged_in(client)


@pytest.mark.parametrize("origin", ["https://evil.example", "null"])
def test_post_from_a_foreign_origin_is_rejected(client: TestClient, origin: str) -> None:
    token = csrf_token(client, "/auth/login")

    response = client.post(
        "/auth/login",
        data={"csrf_token": token, "email": "a@b.ru", "password": PASSWORD},
        headers={"Origin": origin},
    )

    assert response.status_code == 403


def assert_limited(status: int, headers: dict[str, str]) -> None:
    assert status == 429
    assert 0 < int(headers["retry-after"]) <= 3600


def test_login_attempts_on_one_email_are_limited(client: TestClient) -> None:
    for _ in range(5):
        assert login(client).status_code == 422

    response = login(client)

    assert_limited(response.status_code, dict(response.headers))


def test_login_attempts_from_one_address_are_limited(client: TestClient) -> None:
    for number in range(20):
        assert login(client, email=f"user{number}@example.com").status_code == 422

    response = login(client, email="other@example.com")

    assert_limited(response.status_code, dict(response.headers))


def test_registrations_from_one_address_are_limited(client: TestClient) -> None:
    for _ in range(5):
        assert register(client, email="bad").status_code == 422

    response = register(client)

    assert_limited(response.status_code, dict(response.headers))


def test_limit_window_expires(client: TestClient, redis: Redis) -> None:
    for _ in range(6):
        login(client)

    keys = redis.keys("limit:*")

    assert keys
    assert all(redis.ttl(key) > 0 for key in keys)
    assert not any(b"cook@example.com" in key for key in keys)


def test_without_redis_pages_still_read_and_login_is_refused(
    settings: Settings, database: Database, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = settings.model_copy(update={"redis_url": SecretStr("redis://127.0.0.1:1/0")})
    with TestClient(create_app(broken), base_url="https://testserver") as client:
        client.cookies.set("session", "anything")

        assert client.get("/api/home").status_code == 200
        assert client.get("/collections/week").status_code == 200
        assert client.get("/catalog").status_code == 200
        assert client.get("/recipe/net-takogo/").status_code == 404
        # Whoever looks after the site must see why.
        capsys.readouterr()
        assert client.get("/api/session").status_code == 503
        assert "redis unavailable: ConnectionError" in capsys.readouterr().out
        assert client.post("/auth/login", data={"email": "a@b.ru"}).status_code == 503
        assert client.post("/auth/register", data={"email": "a@b.ru"}).status_code == 503


def test_unknown_page_is_a_json_error(client: TestClient) -> None:
    response = client.get("/no-such-page")

    assert response.status_code == 404
    assert response.json() == {"detail": "Такой страницы нет."}


def test_database_errors_do_not_show_query_values(client: TestClient) -> None:
    assert client.app.state.engine.sync_engine.hide_parameters  # type: ignore[attr-defined]
