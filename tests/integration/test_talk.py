import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import login, logout
from .test_catalog import make, shelf
from .test_follows import notices, post
from .test_ingredients import sign_up
from .test_people import settings
from .test_posts import post_id, write
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def a_recipe(client: TestClient, database: Database) -> str:
    """A recipe of "cook"; nobody is signed in afterwards. Returns its slug."""
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    logout(client)
    return address.split("/")[2]


def talk(client: TestClient, slug: str) -> dict:  # type: ignore[type-arg]
    reply = client.get(f"/recipe/{slug}/talk")
    assert reply.status_code == 200, reply.text
    return reply.json()["talk"]  # type: ignore[no-any-return]


def counts(database: Database, table: str = "recipe") -> tuple[int, int]:
    row = database.fetch(f"SELECT like_count, comment_count FROM {table} ORDER BY id LIMIT 1")[0]
    return row["like_count"], row["comment_count"]


def comment(client: TestClient, path: str, text: str, reply_to: int | None = None) -> int:
    fields = {"text": text} | ({"reply_to": str(reply_to)} if reply_to else {})
    reply = post(client, path, **fields)
    assert reply.status_code == 303, reply.text
    return int(reply.headers["location"].rsplit("#comment-", 1)[1])


def test_a_like_is_counted_once_and_taken_back(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")

    post(client, f"/recipe/{slug}/like")
    post(client, f"/recipe/{slug}/like")
    shown = talk(client, slug)
    assert (shown["likes"], shown["liked"]) == (1, True)
    assert counts(database) == (1, 0)
    assert notices(database, "cook")[-1:] == ["recipe_like"]

    post(client, f"/recipe/{slug}/unlike")
    assert talk(client, slug)["liked"] is False and counts(database) == (0, 0)
    # A like taken back takes its unread notice with it.
    assert "recipe_like" not in notices(database, "cook")


def test_a_guest_sees_likes_and_comments_but_cannot_like(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)

    shown = talk(client, slug)

    assert shown["can_write"] is False and shown["comments"] == []
    assert post(client, f"/recipe/{slug}/like").status_code in (401, 403)


def test_comments_and_replies_go_one_level_deep_and_tell_people(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    first = comment(client, f"/recipe/{slug}/comments", "Отличный рецепт!")
    logout(client)
    sign_up(client, database, "boris@example.com")
    settings(client, handle="boris")
    answer = comment(client, f"/recipe/{slug}/comments", "Согласен", reply_to=first)
    logout(client)
    login(client, "anna@example.com")
    comment(client, f"/recipe/{slug}/comments", "И я", reply_to=answer)

    shown = talk(client, slug)
    [thread] = shown["comments"]
    assert thread["text"] == "Отличный рецепт!"
    assert [r["text"] for r in thread["replies"]] == ["Согласен", "И я"]
    assert shown["count"] == 3 and counts(database) == (0, 3)
    assert notices(database, "anna") == ["reply"]
    assert notices(database, "boris") == ["reply"]
    assert notices(database, "cook").count("comment") == 3


def test_an_empty_or_too_long_or_rude_comment_is_refused(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")

    for text in ("   ", "а" * 1001, "пишите на spam@example.com"):
        assert post(client, f"/recipe/{slug}/comments", text=text).status_code == 422
    assert database.fetch("SELECT * FROM comment") == []


def test_the_author_closes_comments_and_nobody_can_write(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    assert post(client, f"/recipe/{slug}/comments/off").status_code == 404
    logout(client)
    login(client, "cook@example.com")
    post(client, f"/recipe/{slug}/comments/off")
    logout(client)
    login(client, "anna@example.com")

    assert post(client, f"/recipe/{slug}/comments", text="Привет").status_code == 422
    assert talk(client, slug)["comments_enabled"] is False


def test_a_comment_is_removed_by_its_author_or_the_owner_with_its_replies(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    first = comment(client, f"/recipe/{slug}/comments", "Первый")
    comment(client, f"/recipe/{slug}/comments", "Ответ себе", reply_to=first)
    second = comment(client, f"/recipe/{slug}/comments", "Второй")
    logout(client)
    sign_up(client, database, "boris@example.com")

    assert post(client, f"/comments/{first}/delete").status_code == 403
    logout(client)
    login(client, "cook@example.com")
    assert post(client, f"/comments/{first}/delete").status_code == 303
    login(client, "anna@example.com")
    assert post(client, f"/comments/{second}/delete").status_code == 303

    assert database.fetch("SELECT * FROM comment") == []
    assert counts(database) == (0, 0)


def test_a_comment_is_liked_once(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    first = comment(client, f"/recipe/{slug}/comments", "Первый")
    logout(client)
    sign_up(client, database, "boris@example.com")

    post(client, f"/comments/{first}/like")
    post(client, f"/comments/{first}/like")

    [shown] = talk(client, slug)["comments"]
    assert (shown["likes"], shown["liked"]) == (1, True)
    assert notices(database, "anna") == ["comment_like"]
    post(client, f"/comments/{first}/unlike")
    assert talk(client, slug)["comments"][0]["likes"] == 0
    assert notices(database, "anna") == []


def test_posts_are_liked_and_commented_too(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    created = post_id(write(client, "Мой пост"))
    logout(client)
    sign_up(client, database, "boris@example.com")

    post(client, f"/p/{created}/like")
    comment(client, f"/p/{created}/comments", "Классно")

    shown = client.get(f"/p/{created}").json()["talk"]
    assert (shown["likes"], shown["count"]) == (1, 1)
    assert counts(database, "post") == (1, 1)
    assert notices(database, "anna") == ["post_like", "comment"]


def test_comments_of_a_closed_post_are_shut_too(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")
    created = post_id(write(client, "Без комментариев", comments_enabled=""))
    database.fetch("UPDATE post SET comments_enabled = false")
    logout(client)
    sign_up(client, database, "boris@example.com")

    assert post(client, f"/p/{created}/comments", text="Привет").status_code == 422


def test_a_recipe_one_may_not_see_cannot_be_liked(client: TestClient, database: Database) -> None:
    slug = a_recipe(client, database)
    database.fetch("UPDATE recipe SET visibility = 'followers'")
    sign_up(client, database, "anna@example.com")

    assert post(client, f"/recipe/{slug}/like").status_code == 404
    assert client.get(f"/recipe/{slug}/talk").status_code == 404


def test_enough_reports_hide_a_comment_and_it_stops_counting(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    first = comment(client, f"/recipe/{slug}/comments", "Реклама")
    logout(client)
    database.fetch(
        "INSERT INTO site_setting (key, value) VALUES ('report_threshold_comment', '2')"
        " ON CONFLICT (key) DO UPDATE SET value = '2'"
    )
    for name in ("r1", "r2"):
        sign_up(client, database, f"{name}@example.com")
        reply = post(client, f"/comments/{first}/report", reason="spam", comment="")
        assert reply.status_code == 303, reply.text
        logout(client)

    assert talk(client, slug)["comments"] == [] and counts(database) == (0, 0)
    sign_up(client, database, "mod@example.com", "moderator")
    page = client.get("/admin/moderation")
    assert page.status_code == 200, page.text
    queue = page.json()["reported"]
    assert [(q["target_type"], q["title"]) for q in queue] == [("comment", "Реклама")]
    assert queue[0]["link"].endswith(f"#comment-{first}")
    post(client, f"/admin/moderation/reports/comment/{first}/restore")
    assert counts(database) == (0, 1)


def texts(database: Database, handle: str) -> list[str]:
    rows = database.fetch(
        'SELECT n.text FROM notification n JOIN "user" u ON u.id = n.user_id'
        f" WHERE u.handle = '{handle}' AND n.actor_id IS NOT NULL ORDER BY n.id"
    )
    return [r["text"] for r in rows]


def test_notices_say_what_they_are_about_in_words_for_anyone(
    client: TestClient, database: Database
) -> None:
    slug = a_recipe(client, database)
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")
    post(client, f"/recipe/{slug}/like")
    first = comment(
        client, f"/recipe/{slug}/comments", "Очень вкусно, готовила на ужин всей семьёй"
    )
    login(client, "cook@example.com")
    comment(client, f"/recipe/{slug}/comments", "Спасибо!", reply_to=first)
    post(client, f"/comments/{first}/like")

    assert texts(database, "cook") == [
        "@anna ставит лайк вашему рецепту «Рисовая каша».",
        "@anna комментирует ваш рецепт «Рисовая каша»: «Очень вкусно, готовила на ужин всей…».",
    ]
    assert texts(database, "anna") == [
        "@cook отвечает на ваш комментарий «Очень вкусно, готовила на ужин всей…»: «Спасибо!».",
        "@cook ставит лайк вашему комментарию «Очень вкусно, готовила на ужин всей…».",
    ]
