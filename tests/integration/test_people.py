from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis

from davai_pokuffaem.core.storage import MemoryStorage
from davai_pokuffaem.people import service

from .conftest import Database
from .forms import csrf_token, logout, register
from .test_catalog import make, shelf
from .test_external import start, state_of
from .test_ingredients import sign_up
from .test_photos import jpeg
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def handle_of(database: Database, email: str) -> str:
    return str(database.fetch(f"SELECT handle FROM \"user\" WHERE email = '{email}'")[0]["handle"])


def settings(client: TestClient, **fields: Any):  # type: ignore[no-untyped-def]
    data = {
        "csrf_token": csrf_token(client),
        "handle": "",
        "display_name": "",
        "bio": "",
        "default_avatar": "1",
        **fields,
    }
    return client.post("/settings", data=data, follow_redirects=False)


def avatars(client: TestClient) -> MemoryStorage:
    found = client.app.state.avatars  # type: ignore[attr-defined]
    assert isinstance(found, MemoryStorage)
    return found


def upload(client: TestClient, data: bytes):  # type: ignore[no-untyped-def]
    return client.post(
        "/settings/avatar",
        data={"csrf_token": csrf_token(client)},
        files={"avatar": ("me.jpg", data, "image/jpeg")},
        follow_redirects=False,
    )


def test_a_new_account_gets_a_free_nickname_from_its_address(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "Masha.Cook@example.com")
    logout(client)
    sign_up(client, database, "masha-cook@example.org")

    first = handle_of(database, "masha.cook@example.com")
    second = handle_of(database, "masha-cook@example.org")
    assert first == "mashacook"
    assert second.startswith("mashacook") and second != first


def test_a_nickname_is_suggested_from_the_name_of_another_service(
    client: TestClient, database: Database
) -> None:
    response = start(client)
    query = {"state": state_of(response), "subject": "t1", "name": "Повар_Петя"}
    client.get("/auth/external/fake/callback", params=query, follow_redirects=False)

    [row] = database.fetch('SELECT handle FROM "user"')
    assert row["handle"] == "povar_petya"


def test_the_owner_changes_the_nickname_name_and_bio(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "cook@example.com")

    response = settings(
        client, handle="@Chef_Anna", display_name="  Анна   Повар ", bio="Пеку хлеб.", closed="on"
    )

    assert response.status_code == 303
    [row] = database.fetch('SELECT handle, display_name, bio, closed FROM "user"')
    assert dict(row) == {
        "handle": "chef_anna",
        "display_name": "Анна Повар",
        "bio": "Пеку хлеб.",
        "closed": True,
    }


@pytest.mark.parametrize(
    ("handle", "message"),
    [("ab", "от 3 до 30"), ("1chef", "от 3 до 30"), ("шеф", "от 3 до 30"), ("admin", "занят")],
)
def test_a_wrong_nickname_is_refused(
    client: TestClient, database: Database, handle: str, message: str
) -> None:
    sign_up(client, database, "cook@example.com")

    response = settings(client, handle=handle)

    assert response.status_code == 422
    assert message in response.json()["errors"]["handle"]


def test_a_nickname_of_another_person_is_refused(client: TestClient, database: Database) -> None:
    sign_up(client, database, "first@example.com")
    settings(client, handle="borsch")
    logout(client)
    sign_up(client, database, "second@example.com")

    response = settings(client, handle="Borsch")

    assert response.status_code == 422
    assert response.json()["errors"]["handle"] == "Этот ник занят, выберите другой."


def test_a_profile_shows_the_person_and_the_published_recipes(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Рисовая каша", lines(("Рис", "100")))
    settings(client, handle="kasha_master", display_name="Мастер каш", bio="Варю кашу.")
    logout(client)

    page = client.get("/u/Kasha_Master").json()

    assert page["person"]["handle"] == "kasha_master"
    assert page["person"]["name"] == "Мастер каш"
    assert page["bio"] == "Варю кашу."
    assert page["recipe_count"] == 1
    assert [card["title"] for card in page["cards"]] == ["Рисовая каша"]
    assert page["own"] is False
    assert client.get("/u/nobody_here").status_code == 404


def test_the_recipe_page_shows_its_author(client: TestClient, database: Database) -> None:
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    settings(client, handle="kasha_master", display_name="Мастер каш")
    logout(client)

    author = client.get(address).json()["author"]

    assert author["handle"] == "kasha_master" and author["name"] == "Мастер каш"


def test_an_avatar_is_cut_square_in_two_sizes_and_replaces_the_old_one(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "cook@example.com")

    assert upload(client, jpeg((1200, 800))).status_code == 303
    first = set(avatars(client).files)
    assert upload(client, jpeg((300, 900))).status_code == 303

    files = avatars(client).files
    assert len(first) == 2 and not first & set(files)
    assert sorted(key.rsplit("-", 1)[1] for key in files) == ["256.webp", "64.webp"]
    face = client.get("/settings").json()["face"]
    assert face["avatar"].endswith("-256.webp")


def test_a_file_that_is_not_a_picture_is_refused(client: TestClient, database: Database) -> None:
    sign_up(client, database, "cook@example.com")

    response = upload(client, b"not a picture")

    assert response.status_code == 422
    assert avatars(client).files == {}


def test_removing_the_avatar_brings_back_the_drawn_picture(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "cook@example.com")
    upload(client, jpeg())

    response = client.post(
        "/settings/avatar/delete", data={"csrf_token": csrf_token(client)}, follow_redirects=False
    )

    assert response.status_code == 303
    assert avatars(client).files == {}
    face = client.get("/settings").json()["face"]
    assert face["avatar"] is None and 1 <= face["default_avatar"] <= 16


def test_people_are_found_by_the_start_of_the_nickname_or_a_part_of_the_name(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna_bakes", display_name="Анна Пекарь")
    logout(client)
    sign_up(client, database, "ivan@example.com")
    settings(client, handle="ivan", display_name="Иван Суп")
    logout(client)

    def found(q: str) -> list[str]:
        return [p["handle"] for p in client.get("/people", params={"q": q}).json()["people"]]

    assert found("ann") == ["anna_bakes"]
    assert found("@IVA") == ["ivan"]
    assert found("пекар") == ["anna_bakes"]
    assert found("na_b") == []
    assert found("%") == []


def test_deleting_the_account_removes_the_avatar_and_the_export_has_the_profile(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "cook@example.com")
    settings(client, handle="chef_anna", display_name="Анна", bio="Пеку.")
    upload(client, jpeg())

    account = client.get("/profile/export").json()["account"]
    assert (account["handle"], account["display_name"], account["bio"]) == (
        "chef_anna",
        "Анна",
        "Пеку.",
    )
    data = {"csrf_token": csrf_token(client), "confirm": "on"}
    assert client.post("/profile/delete", data=data, follow_redirects=False).status_code == 303
    assert avatars(client).files == {}


def test_before_a_search_people_suggests_authors_one_does_not_follow_yet(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Рисовая каша", lines(("Рис", "100")))
    cook = handle_of(database, "cook@example.com")
    logout(client)
    sign_up(client, database, "anna@example.com")
    logout(client)

    def suggested() -> list[str]:
        return [p["handle"] for p in client.get("/people").json()["suggested"]]

    # A guest sees the author; a person with nothing written is not suggested.
    assert suggested() == [cook]
    assert client.get("/people", params={"q": "an"}).json()["suggested"] == []

    sign_up(client, database, "fan@example.com")
    assert suggested() == [cook]
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status) SELECT f.id, c.id, 'active'"
        ' FROM "user" f, "user" c'
        " WHERE f.email = 'fan@example.com' AND c.email = 'cook@example.com'"
    )
    assert suggested() == []
    database.fetch("DELETE FROM follow")
    database.fetch("UPDATE \"user\" SET hidden = true WHERE email = 'cook@example.com'")
    assert suggested() == []


def test_a_new_account_gets_one_of_the_default_pictures_at_random(
    client: TestClient, database: Database, redis: Redis
) -> None:
    for number in range(12):
        redis.flushdb()  # the limit on sign-ups from one address
        register(client, f"new{number}@example.com")
        logout(client)

    pictures = [
        row["default_avatar"]
        for row in database.fetch("SELECT default_avatar FROM \"user\" WHERE email LIKE 'new%'")
    ]
    assert len(pictures) == 12
    assert all(1 <= picture <= 16 for picture in pictures)
    # Twelve accounts with the same picture out of sixteen would happen about once in 10^13.
    assert len(set(pictures)) > 1


def test_names_and_words_about_oneself_are_checked(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")
    for field in ("display_name", "bio"):
        reply = settings(client, handle="anna", **{field: "Пиши на casino.com"})
        assert reply.status_code == 422 and field in reply.json()["errors"]

    # What was written before the rule does not stand in the way of other changes.
    database.fetch("UPDATE \"user\" SET bio = 'Мой блог casino.com'")
    reply = settings(client, handle="annushka", bio="Мой блог casino.com")
    assert reply.status_code == 303


def test_whom_to_read_looks_past_those_one_follows(
    client: TestClient, database: Database, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "KEPT_PEOPLE", 2)
    sign_up(client, database, "reader@example.com")
    settings(client, handle="reader")
    database.fetch(
        'INSERT INTO "user" (handle, email_confirmed_at)'
        " SELECT 'author' || n, now() FROM generate_series(1, 4) n"
    )
    database.fetch(
        "INSERT INTO post (author_id, text) SELECT id, 'Пост' FROM \"user\""
        " WHERE handle LIKE 'author%'"
    )

    def suggested() -> list[str]:
        return [p["handle"] for p in client.get("/people").json()["suggested"]]

    assert suggested() == ["author1", "author2", "author3", "author4"]
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status) SELECT r.id, a.id, 'active'"
        ' FROM "user" r, "user" a WHERE r.handle = \'reader\''
        " AND a.handle IN ('author1', 'author2')"
    )
    # Followed a moment ago, hidden a moment ago: gone at once, though the ranking is kept.
    assert suggested() == ["author3", "author4"]
    database.fetch("UPDATE \"user\" SET hidden = true WHERE handle = 'author3'")
    assert suggested() == ["author4"]
    assert redis.exists("people:writing")
