import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import login, logout
from .test_catalog import make, shelf
from .test_follows import post
from .test_ingredients import sign_up
from .test_people import settings
from .test_popularity import worker
from .test_posts import post_id, write
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def feed(client: TestClient, **params: str) -> dict:  # type: ignore[type-arg]
    reply = client.get("/feed", params=params)
    assert reply.status_code == 200, reply.text
    return reply.json()["feed"]  # type: ignore[no-any-return]


def keys(found: dict) -> list[str]:  # type: ignore[type-arg]
    return [f"{item['kind']}:{item['id']}" for item in found["items"]]


def author(client: TestClient, database: Database, handle: str, texts: list[str]) -> list[int]:
    sign_up(client, database, f"{handle}@example.com")
    settings(client, handle=handle)
    made = [post_id(write(client, text_)) for text_ in texts]
    logout(client)
    return made


def follow(client: TestClient, handle: str) -> None:
    assert post(client, f"/u/{handle}/follow").status_code == 303


def test_the_feed_holds_posts_and_recipes_of_followed_people_newest_first(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    logout(client)
    first, second = author(client, database, "anna", ["Первый", "Второй"])
    author(client, database, "boris", ["Чужой"])
    sign_up(client, database, "reader@example.com")
    follow(client, "anna")
    follow(client, "cook")

    found = feed(client)

    assert found["mode"] == "follows"
    assert keys(found)[:2] == [f"post:{second}", f"post:{first}"]
    recipe = found["items"][2]
    assert recipe["kind"] == "recipe" and recipe["recipe"]["slug"] == address.split("/")[2]
    assert recipe["author"]["handle"] == "cook"
    assert len(found["items"]) == 3


def test_what_was_seen_goes_below_what_is_new(client: TestClient, database: Database) -> None:
    first, second = author(client, database, "anna", ["Первый", "Второй"])
    sign_up(client, database, "reader@example.com")
    follow(client, "anna")
    assert post(client, "/feed/seen", items=f"post:{second}").status_code == 204
    database.fetch("UPDATE feed_seen SET seen_at = now() - interval '1 hour'")

    assert keys(feed(client)) == [f"post:{first}", f"post:{second}"]


def test_seen_on_screen_counts_a_view_of_a_post(client: TestClient, database: Database) -> None:
    [first] = author(client, database, "anna", ["Пост"])
    sign_up(client, database, "reader@example.com")
    follow(client, "anna")

    post(client, "/feed/seen", items=f"post:{first},recipe:999,junk")
    worker(database)

    assert database.fetch("SELECT view_count FROM post")[0]["view_count"] == 1
    assert len(database.fetch("SELECT * FROM feed_seen")) == 2


def test_pages_follow_a_cursor_without_repeats(client: TestClient, database: Database) -> None:
    # More posts at once than a person may write in an hour.
    database.fetch("INSERT INTO site_setting (key, value) VALUES ('post_attempts', '100')")
    made = author(client, database, "anna", [f"Пост {n}" for n in range(23)])
    sign_up(client, database, "reader@example.com")
    follow(client, "anna")

    page_one = feed(client)
    post(client, "/feed/seen", items=",".join(keys(page_one)))
    page_two = feed(client, cursor=page_one["next_cursor"])

    shown = keys(page_one) + keys(page_two)
    assert len(page_one["items"]) == 20 and page_two["next_cursor"] == ""
    assert shown == [f"post:{id_}" for id_ in reversed(made)]


def test_the_feed_sorts_by_likes(client: TestClient, database: Database) -> None:
    first, second = author(client, database, "anna", ["Первый", "Второй"])
    database.fetch(f"UPDATE post SET like_count = 5 WHERE id = {first}")
    sign_up(client, database, "reader@example.com")
    follow(client, "anna")

    assert keys(feed(client, sort="liked")) == [f"post:{first}", f"post:{second}"]


def test_without_follows_the_feed_shows_what_gains_attention_and_authors(
    client: TestClient, database: Database
) -> None:
    _quiet, loud = author(client, database, "anna", ["Тихий", "Громкий"])
    database.fetch(f"UPDATE post SET trend_score = 5 WHERE id = {loud}")
    sign_up(client, database, "reader@example.com")

    found = feed(client)

    assert found["mode"] == "popular"
    assert keys(found) == [f"post:{loud}"]
    assert [face["handle"] for face in found["suggestions"]] == ["anna"]


def test_a_closed_profile_stays_out_of_the_popular_feed(
    client: TestClient, database: Database
) -> None:
    [only] = author(client, database, "anna", ["Пост"])
    login(client, "anna@example.com")
    settings(client, handle="anna", closed="on")
    logout(client)
    database.fetch("UPDATE post SET trend_score = 5")
    sign_up(client, database, "reader@example.com")

    assert keys(feed(client)) == []
    assert only


def test_a_closed_profile_shows_in_the_feed_of_approved_followers_only(
    client: TestClient, database: Database
) -> None:
    [only] = author(client, database, "anna", ["Для своих"])
    login(client, "anna@example.com")
    settings(client, handle="anna", closed="on")
    logout(client)
    sign_up(client, database, "reader@example.com")
    follow(client, "anna")

    # A request is not a follow yet, and a closed profile never shows in the popular feed.
    assert keys(feed(client)) == []
    database.fetch("UPDATE follow SET status = 'active'")
    found = feed(client)
    assert found["mode"] == "follows" and keys(found) == [f"post:{only}"]


def test_old_seen_marks_are_forgotten(client: TestClient, database: Database) -> None:
    [only] = author(client, database, "anna", ["Пост"])
    sign_up(client, database, "reader@example.com")
    post(client, "/feed/seen", items=f"post:{only}")
    database.fetch("UPDATE feed_seen SET seen_at = now() - interval '15 days'")

    worker(database, recount=True)

    assert database.fetch("SELECT * FROM feed_seen") == []


def test_a_card_in_the_feed_knows_the_readers_like(client: TestClient, database: Database) -> None:
    shelf(client, database)
    slug = make(client, database, "Рисовая каша", lines(("Рис", "100"))).split("/")[2]
    logout(client)
    [first] = author(client, database, "anna", ["Пост"])
    sign_up(client, database, "reader@example.com")
    follow(client, "anna")
    follow(client, "cook")
    post(client, f"/p/{first}/like")
    post(client, f"/recipe/{slug}/like")

    found = feed(client)

    liked = {f"{i['kind']}": (i["post"] or i)["liked"] for i in found["items"]}
    assert liked == {"post": True, "recipe": True}
    # A recipe carries the time it was published, as a post does.
    [recipe] = [i for i in found["items"] if i["kind"] == "recipe"]
    assert recipe["at"]
    assert "spam" in client.get("/feed").json()["post_reasons"]
