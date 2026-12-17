"""Helpers that act like a browser filling in the account forms."""

import re

from fastapi.testclient import TestClient
from httpx2 import Response

PASSWORD = "борщ-со-сметаной-7"  # noqa: S105 - test data


def csrf_token(client: TestClient, path: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', client.get(path).text)
    assert match, f"no CSRF field on {path}"
    return match.group(1)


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
    return 'action="/auth/logout"' in client.get("/").text
