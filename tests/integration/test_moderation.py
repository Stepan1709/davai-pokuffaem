import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, logout
from .test_ingredients import as_admin, post, sign_up
from .test_recipes import add_product, cook, form, new_recipe, publish, send

pytestmark = pytest.mark.integration

SOUP = ([{"name": "Мука", "qty": "200"}], ["Смешать."])


def submit(client: TestClient, database: Database, **fields: str) -> tuple[str, object]:
    """Send a new recipe for moderation; returns its edit address and the response."""
    add_product(database, "Мука")
    edit = new_recipe(client)
    response = send(client, edit, form(database, *SOUP, **fields), "submit")
    return edit, response


def revision(database: Database) -> dict:  # type: ignore[type-arg]
    return dict(database.fetch("SELECT * FROM recipe_revision ORDER BY id DESC")[0])


def moderator(client: TestClient, database: Database, email: str = "mod@example.com") -> None:
    logout(client)
    sign_up(client, database, email, "moderator")


def decide(client: TestClient, rev_id: int, action: str, **data: str):  # type: ignore[no-untyped-def]
    return post(
        client,
        f"/admin/moderation/{rev_id}/{action}",
        form_page=f"/admin/moderation/{rev_id}",
        **data,
    )


def notes(database: Database) -> list[str]:
    return [row["text"] for row in database.fetch("SELECT text FROM notification ORDER BY id")]


def test_clean_recipe_is_published_at_once(client: TestClient, database: Database) -> None:
    cook(client, database)

    _, response = submit(client, database)

    assert response.status_code == 303 and response.headers["location"].startswith("/my/recipes")  # type: ignore[attr-defined]
    assert revision(database)["status"] == "published", "no queue, no jobs needed"
    assert database.fetch("SELECT 1 FROM job WHERE kind = 'moderate_recipe'") == []
    [recipe] = database.fetch("SELECT slug FROM recipe")
    logout(client)
    assert client.get(f"/recipe/{recipe['slug']}/").status_code == 200
    assert any("опубликован" in text for text in notes(database))


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Смотрите http://spam.example.com", "ссылк"),
        ("Это говно", "нецензур"),
        ("Покупайте!!!!!!!!!!!!!!", "спам"),
    ],
)
def test_recipe_that_fails_the_filters_goes_back_with_the_reason(
    client: TestClient, database: Database, text: str, reason: str
) -> None:
    cook(client, database)

    edit, response = submit(client, database, description=text)

    assert response.status_code == 303 and response.headers["location"].startswith(edit)  # type: ignore[attr-defined]
    row = revision(database)
    assert row["status"] == "returned" and reason in row["note"] and "Описание" in row["note"]
    page = client.get(edit).text
    assert reason in page and "Описание" in page
    assert any("возвращён" in text for text in notes(database))


def test_returned_recipe_is_fixed_and_sent_again(client: TestClient, database: Database) -> None:
    cook(client, database)
    edit, _ = submit(client, database, description="Смотрите http://spam.example.com")

    fixed = send(client, edit, form(database, *SOUP), "submit")

    assert fixed.status_code == 303
    database.run_jobs()
    assert revision(database)["status"] == "published"
    assert revision(database)["note"] is None


def test_a_change_of_a_published_recipe_is_published_at_once(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    edit, page = publish(client, database)
    draft = client.post(
        edit.replace("/edit", "/revise"),
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    ).headers["location"]

    send(client, draft, form(database, *SOUP, title="Новый суп"), "submit")

    assert "Новый суп" in client.get(page).text
    assert [
        r["status"] for r in database.fetch("SELECT status FROM recipe_revision ORDER BY id")
    ] == ["superseded", "published"]


def test_returned_change_keeps_the_old_version_public(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    edit, page = publish(client, database)
    draft = client.post(
        edit.replace("/edit", "/revise"),
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    ).headers["location"]

    send(
        client,
        draft,
        form(database, *SOUP, title="Реклама", description="http://a.example.org"),
        "submit",
    )

    assert "Реклама" not in client.get(page).text and "Суп" in client.get(page).text
    assert revision(database)["status"] == "returned"


def test_my_recipes_shows_the_reason_of_a_return(client: TestClient, database: Database) -> None:
    cook(client, database)
    submit(client, database, description="Это говно")

    [row] = client.get("/my/recipes").json()["rows"]

    assert row["open_state"] == "returned" and "нецензур" in row["note"]


def test_queue_is_for_moderators_and_administrators(client: TestClient, database: Database) -> None:
    assert client.get("/admin/moderation").status_code == 403
    cook(client, database)
    assert client.get("/admin/moderation").status_code == 403
    logout(client)
    as_admin(client, database)
    assert client.get("/admin/moderation").status_code == 200


def test_notifications_are_listed_and_read_by_their_owner_only(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    submit(client, database)

    assert client.get("/my/recipes").json()["unread"] == 1
    page = client.get("/my/notifications")
    assert page.status_code == 200 and "опубликован" in page.text
    assert client.get("/my/recipes").json()["unread"] == 0
    logout(client)
    cook(client, database, "other@example.com")
    assert "опубликован" not in client.get("/my/notifications").text
    logout(client)
    assert client.get("/my/notifications").status_code == 403
