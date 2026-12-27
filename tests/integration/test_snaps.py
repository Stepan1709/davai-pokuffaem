import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from davai_pokuffaem.popularity import trend
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import logout
from .test_awards import user_id
from .test_boards import become, person
from .test_follows import post
from .test_ingredients import run
from .test_people import settings as edit_profile
from .test_photos import jpeg, storage
from .test_year import dish

pytestmark = pytest.mark.integration

SLUG = "pizza"


@pytest.fixture
def cooks(client: TestClient, database: Database) -> None:
    """Anna's pizza; Boris and Vera are readers. Boris is signed in and has cooked it."""
    for handle in ("anna", "vera", "boris"):
        person(client, database, handle)
        if handle != "boris":
            logout(client)
    dish(database, "Pizza", user_id(database, "anna"))
    database.reindex()
    assert post(client, f"/cooked/{SLUG}/add").status_code == 200


def snap(client: TestClient, text: str = "", photo: bytes | None = None, **fields: str) -> Response:
    token = client.get("/api/session").json()["csrf_token"]
    data = jpeg((400, 300)) if photo is None else photo
    files = [("photo", ("dish.jpg", data, "image/jpeg"))] if data else []
    return client.post(
        f"/recipe/{SLUG}/snaps",
        data={"csrf_token": token, "text": text, **fields},
        files=files,
        follow_redirects=False,
    )


def gallery(client: TestClient, **params: str) -> dict[str, Any]:
    reply = client.get(f"/recipe/{SLUG}/snaps", params=params)
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def again(client: TestClient, database: Database) -> None:
    """A day later the dish is cooked once more."""
    database.fetch("UPDATE cooked SET cooked_at = cooked_at - interval '1 day'")
    assert post(client, f"/cooked/{SLUG}/add").status_code == 200


def test_a_photo_with_a_few_words_stands_under_the_recipe(
    client: TestClient, database: Database, cooks: None
) -> None:
    assert gallery(client)["can_add"] is True
    assert snap(client, "Взял рикотту вместо моцареллы.").status_code == 200

    logout(client)
    page = gallery(client)
    [item] = page["items"]
    assert page["count"] == 1 and page["can_add"] is False
    assert item["kind"] == "snap" and item["author"]["handle"] == "boris"
    assert item["text"] == "Взял рикотту вместо моцареллы."
    assert item["photo"] and item["large"] and item["likes"] == 0
    assert database.fetch("SELECT 1 FROM post") == []

    become(client, "anna")
    [notice] = client.get("/api/notifications").json()["rows"]
    assert "@boris" in notice["text"] and "Pizza" in notice["text"]
    assert notice["link"].startswith(f"/recipe/{SLUG}/?tab=cooked#snap-")


def test_only_one_who_cooked_adds_and_one_photo_for_each_time(
    client: TestClient, database: Database, cooks: None
) -> None:
    # Words are optional, the photo is not.
    assert snap(client).status_code == 200
    assert gallery(client)["can_add"] is False
    assert snap(client).status_code == 422
    again(client, database)
    assert snap(client).status_code == 200

    become(client, "vera")
    assert gallery(client)["can_add"] is False
    assert snap(client).status_code == 422
    logout(client)
    assert snap(client).status_code == 403


def test_a_photo_may_come_much_later(client: TestClient, database: Database, cooks: None) -> None:
    database.fetch("UPDATE cooked SET cooked_at = cooked_at - interval '40 days'")
    assert gallery(client)["can_add"] is True
    assert snap(client).status_code == 200


def test_bad_photos_and_words_are_refused(
    client: TestClient, database: Database, cooks: None
) -> None:
    for reply in (
        snap(client, photo=b""),
        snap(client, photo=b"not a photo"),
        snap(client, "x" * 301),
        snap(client, "пишите на http://spam.example и https://spam2.example"),
    ):
        assert reply.status_code == 422 and reply.json()["error"], reply.text
    assert gallery(client)["count"] == 0 and storage(client).files == {}


def test_shown_in_the_feed_it_is_a_post_and_not_told_twice(
    client: TestClient, database: Database, cooks: None
) -> None:
    assert snap(client, "Получилось!", feed="on").status_code == 200

    assert database.fetch("SELECT 1 FROM snap") == []
    [row] = database.fetch("SELECT id FROM post")
    [item] = gallery(client)["items"]
    assert (item["kind"], item["id"], item["text"]) == ("post", row["id"], "Получилось!")
    become(client, "anna")
    assert len(client.get("/api/notifications").json()["rows"]) == 1


def test_posts_about_several_recipes_are_not_proof_of_this_one(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client, feed="on")
    other = dish(database, "Pasta")
    database.fetch(f"INSERT INTO post_recipe SELECT id, 1, {other} FROM post")
    assert gallery(client)["count"] == 0


def test_likes_and_the_mark_of_the_author(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client)
    number = gallery(client)["items"][0]["id"]
    become(client, "vera")
    assert post(client, f"/snaps/{number}/like").status_code == 200
    assert post(client, f"/snaps/{number}/like").status_code == 200
    [item] = gallery(client)["items"]
    assert (item["likes"], item["liked"], item["liked_by_author"]) == (1, True, False)

    become(client, "anna")
    post(client, f"/snaps/{number}/like")
    [item] = gallery(client)["items"]
    assert (item["likes"], item["liked_by_author"]) == (2, True)
    become(client, "boris")
    texts = [n["text"] for n in client.get("/api/notifications").json()["rows"]]
    assert any("автору рецепта" in t.lower() for t in texts) and len(texts) == 2

    become(client, "anna")
    post(client, f"/snaps/{number}/unlike")
    assert gallery(client)["items"][0]["liked_by_author"] is False
    assert gallery(client)["items"][0]["likes"] == 1


def test_a_post_liked_by_the_author_is_marked_as_well(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client, "В ленту", feed="on")
    become(client, "anna")
    post(client, f"/p/{gallery(client)['items'][0]['id']}/like")
    assert gallery(client)["items"][0]["liked_by_author"] is True


def test_its_owner_deletes_it_and_the_author_of_the_recipe_may_only_report(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client)
    [item] = gallery(client)["items"]
    assert item["can_delete"] is True and item["can_report"] is False
    become(client, "anna")
    [item] = gallery(client)["items"]
    assert item["can_delete"] is False and item["can_report"] is True
    assert post(client, f"/snaps/{item['id']}/delete").status_code == 404
    assert post(client, f"/snaps/{item['id']}/report", reason="nsfw").status_code == 200
    assert gallery(client)["items"][0]["can_report"] is False

    become(client, "boris")
    assert len(storage(client).files) == 3
    assert post(client, f"/snaps/{item['id']}/delete").status_code == 200
    assert gallery(client)["count"] == 0 and storage(client).files == {}
    # The time it was for is free again.
    assert gallery(client)["can_add"] is True


def test_enough_complaints_hide_it_until_a_moderator_decides(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client, "Спорное")
    number = gallery(client)["items"][0]["id"]
    for handle in ("anna", "vera"):
        become(client, handle)
        post(client, f"/snaps/{number}/report", reason="nsfw")
    logout(client)
    person(client, database, "gleb")
    post(client, f"/snaps/{number}/report", reason="spam")
    assert gallery(client)["count"] == 0
    assert post(client, f"/snaps/{number}/like").status_code == 404

    database.fetch("UPDATE \"user\" SET role = 'moderator' WHERE handle = 'vera'")
    become(client, "vera")
    [queued] = client.get("/admin/moderation").json()["reported"]
    assert queued["target_type"] == "snap" and queued["title"] == "Спорное"
    post(client, f"/admin/moderation/reports/snap/{number}/restore")
    assert gallery(client)["count"] == 1


def test_photos_of_a_closed_profile_are_for_its_followers(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client)
    number = gallery(client)["items"][0]["id"]
    edit_profile(client, handle="boris", closed="on")
    assert gallery(client)["count"] == 1
    become(client, "vera")
    assert gallery(client)["count"] == 0
    assert post(client, f"/snaps/{number}/like").status_code == 404
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status)"
        f" VALUES ({user_id(database, 'vera')}, {user_id(database, 'boris')}, 'active')"
    )
    assert gallery(client)["count"] == 1
    # And only where the recipe itself may be seen.
    database.fetch("UPDATE recipe SET visibility = 'hidden'")
    assert client.get(f"/recipe/{SLUG}/snaps").status_code == 404
    assert post(client, f"/snaps/{number}/like").status_code == 404


def test_the_author_of_a_recipe_is_not_told_of_what_they_may_not_see(
    client: TestClient, database: Database, cooks: None
) -> None:
    edit_profile(client, handle="boris", closed="on")
    snap(client)
    become(client, "anna")
    assert client.get("/api/notifications").json()["rows"] == []


def test_a_mark_with_a_photo_is_not_taken_back(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client)
    assert client.get(f"/recipe/{SLUG}/").json()["cooked"]["undo"] is False
    assert post(client, f"/cooked/{SLUG}/remove").json()["times"] == 1
    number = gallery(client)["items"][0]["id"]
    post(client, f"/snaps/{number}/delete")
    assert client.get(f"/recipe/{SLUG}/").json()["cooked"]["undo"] is True
    assert post(client, f"/cooked/{SLUG}/remove").json()["times"] == 0


def test_pages_of_the_gallery(client: TestClient, database: Database, cooks: None) -> None:
    boris, pizza = user_id(database, "boris"), "(SELECT id FROM recipe WHERE slug = 'pizza')"
    database.fetch(
        "INSERT INTO snap (author_id, recipe_id, photo_key, width, height, text, created_at)"
        f" SELECT {boris}, {pizza}, 'k' || n, 4, 3, 'n' || n, now() - n * interval '1 hour'"
        " FROM generate_series(1, 30) n"
    )
    seen: list[str] = []
    page = gallery(client)
    while True:
        seen += [item["text"] for item in page["items"]]
        if not page["next"]:
            break
        page = gallery(client, after=page["next"])
    assert page["count"] == 30 and seen == [f"n{n}" for n in range(1, 31)]


def test_a_photo_doubles_the_mark_in_popularity(
    client: TestClient, database: Database, settings: Settings, cooks: None
) -> None:
    def score() -> float:
        run(settings, trend.recount)
        return float(database.fetch("SELECT trend_score FROM recipe")[0]["trend_score"])

    alone = score()
    snap(client)
    once = score()
    assert once > alone * 1.5
    # One more by the same person in the same week adds only what the second mark itself does.
    database.fetch(
        "INSERT INTO snap (author_id, recipe_id, photo_key, width, height)"
        " SELECT author_id, recipe_id, 'other', 4, 3 FROM snap"
    )
    assert score() == pytest.approx(once, rel=0.01)

    database.fetch("DELETE FROM cooked")
    database.fetch("DELETE FROM snap")
    anna = user_id(database, "anna")
    database.fetch(
        "INSERT INTO snap (author_id, recipe_id, photo_key, width, height)"
        f" SELECT {anna}, id, 'own', 4, 3 FROM recipe"
    )
    assert score() == 0


def test_photos_are_in_the_year(
    client: TestClient, database: Database, cooks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import datetime

    from davai_pokuffaem.core.clock import ZONE
    from davai_pokuffaem.year import service as year

    monkeypatch.setattr(year, "now", lambda: datetime(2026, 12, 25, tzinfo=ZONE))
    database.fetch("UPDATE \"user\" SET created_at = '2026-01-01'")
    snap(client)
    again(client, database)
    snap(client, "Для ленты", feed="on")
    database.fetch("UPDATE snap SET created_at = '2026-05-01'")
    database.fetch("UPDATE post SET created_at = '2026-06-01'")

    photos = client.get("/my/year").json()["summary"]["photos"]
    assert [p["title"] for p in photos] == ["Pizza", "Pizza"] and all(p["photo"] for p in photos)

    edit_profile(client, handle="boris", closed="on")
    token = post(client, "/my/year/share", year="2026").json()["shared"]
    logout(client)
    assert client.get(f"/year/{token}").json()["summary"]["photos"] == []


def test_the_download_and_the_end_of_an_account(
    client: TestClient, database: Database, cooks: None
) -> None:
    snap(client, "Моё")
    data = json.loads(client.get("/profile/export").text)
    [kept] = data["cooked_photos"]
    assert kept["recipe"] == SLUG and kept["text"] == "Моё" and kept["photo"]

    assert post(client, "/profile/delete", confirm="on").status_code == 303
    assert database.fetch("SELECT 1 FROM snap") == [] and storage(client).files == {}
