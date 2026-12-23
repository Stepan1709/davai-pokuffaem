"""What a visitor with bad intentions may try."""

import asyncio
import threading
import time

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.recipes import photos

from .conftest import Database
from .forms import csrf_token, logout
from .test_follows import post
from .test_ingredients import sign_up
from .test_people import settings
from .test_photos import jpeg
from .test_posts import post_id, write
from .test_talk import a_recipe

pytestmark = pytest.mark.integration


def limit(database: Database, key: str, value: int) -> None:
    database.fetch(f"INSERT INTO site_setting (key, value) VALUES ('{key}', '{value}')")


def test_posts_are_limited_by_the_hour(client: TestClient, database: Database) -> None:
    limit(database, "post_attempts", 2)
    sign_up(client, database, "anna@example.com")

    codes = [write(client, f"Пост {i}").status_code for i in range(3)]

    assert codes == [303, 303, 429]
    assert len(database.fetch("SELECT 1 FROM post")) == 2


def test_comments_are_limited_by_the_hour(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)
    limit(database, "comment_attempts", 2)
    sign_up(client, database, "anna@example.com")

    codes = [
        post(client, f"/recipe/{slug}/comments", text=f"Вкусно {i}").status_code for i in range(3)
    ]

    assert codes == [303, 303, 429]


def test_avatars_are_limited_by_the_hour(client: TestClient, database: Database) -> None:
    limit(database, "avatar_attempts", 1)
    sign_up(client, database, "anna@example.com")

    def upload() -> int:
        return client.post(
            "/settings/avatar",
            data={"csrf_token": csrf_token(client)},
            files={"avatar": ("a.jpg", jpeg((300, 300)), "image/jpeg")},
            follow_redirects=False,
        ).status_code

    assert [upload(), upload()] == [303, 429]


@pytest.mark.parametrize(
    "path", ["/p/99999999999", "/collections/99999999999", "/people?q=%00", "/recipe/%00/"]
)
def test_an_address_the_database_cannot_take_is_not_found(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_one_cannot_complain_about_what_one_does_not_see(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "closed@example.com")
    settings(client, handle="closed", closed="on")
    hidden_post = post_id(write(client, "Только для своих"))
    logout(client)
    database.fetch("UPDATE recipe SET visibility = 'followers'")
    sign_up(client, database, "stranger@example.com")

    assert post(client, f"/p/{hidden_post}/report", reason="spam").status_code == 404
    assert post(client, f"/recipe/{slug}/report", reason="spam").status_code == 404
    assert database.fetch("SELECT 1 FROM report") == []


def test_only_a_few_pictures_are_worked_on_at_once() -> None:
    busy, most, lock = 0, 0, threading.Lock()

    def slow(_: bytes) -> int:
        nonlocal busy, most
        with lock:
            busy += 1
            most = max(most, busy)
        time.sleep(0.05)
        with lock:
            busy -= 1
        return 1

    async def all_at_once() -> None:
        await asyncio.gather(*(photos.apart(slow, b"") for _ in range(8)))

    asyncio.run(all_at_once())

    assert most == photos.AT_ONCE
