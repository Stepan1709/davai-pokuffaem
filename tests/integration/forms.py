"""Helpers that act like a browser filling in the account forms."""

from fastapi.testclient import TestClient
from httpx2 import Response

PASSWORD = "борщ-со-сметаной-7"


def csrf_token(client: TestClient, path: str = "") -> str:
    """The token of the session of this browser; the page is not needed any more."""
    token = client.get("/api/session").json()["csrf_token"]
    assert isinstance(token, str)
    return token


def register(
    client: TestClient,
    email: str = "cook@example.com",
    password: str = PASSWORD,
    consent: bool = True,
) -> Response:
    data = {
        "csrf_token": csrf_token(client, "/auth/register"),
        "email": email,
        "password": password,
    }
    if consent:
        data["consent"] = "on"
    return client.post("/auth/register", data=data, follow_redirects=False)


def login(
    client: TestClient, email: str = "cook@example.com", password: str = PASSWORD
) -> Response:
    data = {
        "csrf_token": csrf_token(client, "/auth/login"),
        "email": email,
        "password": password,
    }
    return client.post("/auth/login", data=data, follow_redirects=False)


def logout(client: TestClient) -> Response:
    token = csrf_token(client, "/")
    return client.post("/auth/logout", data={"csrf_token": token}, follow_redirects=False)


def is_logged_in(client: TestClient) -> bool:
    return client.get("/api/session").json()["user"] is not None
