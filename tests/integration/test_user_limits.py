"""How often one person may like, follow and mark dishes as cooked."""

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import logout
from .test_boards import person
from .test_follows import post
from .test_photos import dish, post_photos, start
from .test_photos import jpeg as photo
from .test_talk import a_recipe

pytestmark = pytest.mark.integration


def allow(database: Database, key: str, times: int) -> None:
    database.fetch(f"INSERT INTO site_setting (key, value) VALUES ('{key}', '{times}')")


def test_likes_have_a_limit_and_can_always_be_taken_back(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    person(client, database, "anna")
    allow(database, "like_attempts", 2)

    likes = [post(client, f"/recipe/{slug}/like").status_code for _ in range(3)]

    assert likes == [303, 303, 429]
    assert post(client, f"/recipe/{slug}/unlike").status_code == 303
    # The limit is one's own: others go on.
    logout(client)
    person(client, database, "boris")
    assert post(client, f"/recipe/{slug}/like").status_code == 303


def test_follows_have_a_limit(client: TestClient, database: Database) -> None:
    for handle in ("anna", "boris", "vera"):
        person(client, database, handle)
        logout(client)
    person(client, database, "reader")
    allow(database, "follow_attempts", 2)

    answers = [
        post(client, f"/u/{handle}/follow").status_code for handle in ("anna", "boris", "vera")
    ]

    assert answers == [303, 303, 429]
    assert len(database.fetch("SELECT 1 FROM follow")) == 2
    assert post(client, "/u/anna/unfollow").status_code == 303


def test_marks_of_cooked_dishes_have_a_limit(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)
    person(client, database, "anna")
    allow(database, "cooked_attempts", 1)

    assert post(client, f"/cooked/{slug}/add").status_code == 200
    assert post(client, f"/cooked/{slug}/remove").status_code == 200
    assert post(client, f"/cooked/{slug}/add").status_code == 429


def test_a_form_that_is_not_ours_does_not_use_up_the_limit(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    person(client, database, "anna")
    allow(database, "like_attempts", 1)

    assert client.post(f"/recipe/{slug}/like", data={"csrf_token": "x"}).status_code == 403
    assert post(client, f"/recipe/{slug}/like").status_code == 303


def test_too_many_photos_do_not_cost_the_author_the_text(
    client: TestClient, database: Database
) -> None:
    edit = start(client, database)
    allow(database, "photo_attempts", 1)
    assert post_photos(client, edit, database, [dish(photo())]).status_code == 303

    refused = post_photos(client, edit, database, [dish(photo())])

    assert refused.status_code == 422
    assert "Слишком много фото" in refused.json()["errors"]["photos"]
    assert refused.json()["values"]["title"] == "Суп"
    # Without new photos the recipe is saved as ever.
    assert post_photos(client, edit, database, []).status_code == 303
