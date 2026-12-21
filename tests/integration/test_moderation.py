import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.main import create_app
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import csrf_token, logout
from .test_admin import save_settings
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


def test_clean_recipe_is_published_after_the_ai_check(
    client: TestClient, database: Database
) -> None:
    cook(client, database)

    _, response = submit(client, database)

    assert response.status_code == 303 and response.headers["location"].startswith("/my/recipes")  # type: ignore[attr-defined]
    assert revision(database)["status"] == "submitted"
    assert database.fetch("SELECT 1 FROM recipe WHERE slug IS NOT NULL") == []
    database.run_jobs()
    assert revision(database)["status"] == "published"
    [recipe] = database.fetch("SELECT slug FROM recipe")
    logout(client)
    assert client.get(f"/recipe/{recipe['slug']}/").status_code == 200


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
    assert database.fetch("SELECT 1 FROM job WHERE kind = 'moderate_recipe'") == [], "no AI call"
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


@pytest.mark.parametrize("marker", ["ИИ:сомнительно", "ИИ:отклонено"])
def test_doubtful_or_rejected_by_the_ai_goes_to_the_manual_queue(
    client: TestClient, database: Database, marker: str
) -> None:
    cook(client, database)
    submit(client, database, title="Борщ", description=f"Густой {marker}")

    database.run_jobs()

    row = revision(database)
    assert row["status"] == "submitted" and row["to_human"] is True
    assert row["ai_verdict"] == ("doubtful" if "сомн" in marker else "rejected")
    moderator(client, database)
    queue = client.get("/admin/moderation")
    assert queue.status_code == 200 and "Борщ" in queue.text


def test_moderator_publishes_from_the_queue(client: TestClient, database: Database) -> None:
    cook(client, database)
    submit(client, database, title="Борщ", description="Густой ИИ:сомнительно")
    database.run_jobs()
    rev = revision(database)["id"]
    moderator(client, database)

    review = client.get(f"/admin/moderation/{rev}")
    assert review.status_code == 200 and "Борщ" in review.text and "Мука" in review.text
    response = decide(client, rev, "publish")

    assert response.status_code == 303
    assert revision(database)["status"] == "published"
    assert database.fetch("SELECT 1 FROM recipe WHERE published_revision_id IS NOT NULL")
    assert database.fetch("SELECT 1 FROM audit_log WHERE action = 'moderation.published'")
    assert any("опубликован" in text for text in notes(database))
    assert decide(client, rev, "publish").status_code == 409, "a second decision changes nothing"


def test_moderator_returns_a_recipe_with_a_reason(client: TestClient, database: Database) -> None:
    cook(client, database)
    submit(client, database, description="Густой ИИ:сомнительно")
    database.run_jobs()
    rev = revision(database)["id"]
    moderator(client, database)

    empty = decide(client, rev, "return", reason="  ")
    assert empty.status_code == 422 and revision(database)["status"] == "submitted"
    response = decide(client, rev, "return", reason="Нет фото блюда в описании")

    assert response.status_code == 303
    row = revision(database)
    assert row["status"] == "returned" and row["note"] == "Нет фото блюда в описании"
    assert row["to_human"] is False
    assert database.fetch("SELECT 1 FROM audit_log WHERE action = 'moderation.returned'")
    assert any("Нет фото блюда" in text for text in notes(database))


def test_failure_of_the_ai_sends_the_recipe_to_people(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    submit(client, database, description="Густой ИИ:сбой")

    database.run_jobs()

    row = revision(database)
    assert row["status"] == "submitted" and row["to_human"] is True
    assert row["ai_verdict"] == "unavailable"
    assert database.fetch("SELECT 1 FROM job") == [], "the job is done, not left to retry"


def test_switched_off_ai_sends_the_recipe_to_people_at_once(
    settings: Settings, database: Database, redis: object
) -> None:
    off = settings.model_copy(update={"ai_provider": "disabled"})
    with TestClient(create_app(off), base_url="https://testserver") as client:
        cook(client, database)
        submit(client, database)

        row = revision(database)
        assert row["status"] == "submitted" and row["to_human"] is True
        assert database.fetch("SELECT 1 FROM job WHERE kind = 'moderate_recipe'") == []


def test_manual_mode_sends_everything_to_people(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    save_settings(client, moderation_mode="manual")
    logout(client)
    cook(client, database)

    submit(client, database)

    row = revision(database)
    assert row["status"] == "submitted" and row["to_human"] is True
    assert database.fetch("SELECT 1 FROM job WHERE kind = 'moderate_recipe'") == []


def test_changing_a_published_recipe_is_moderated_again(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    edit, page = publish(client, database)
    draft = client.post(
        edit.replace("/edit", "/revise"),
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    ).headers["location"]

    changed = form(database, *SOUP, title="Новый суп", description="Теперь ИИ:сомнительно")
    send(client, draft, changed, "submit")
    database.run_jobs()

    assert "Новый суп" not in client.get(page).text, "the old version stays until the decision"
    assert "Суп" in client.get(page).text
    rev = revision(database)["id"]
    moderator(client, database)
    decide(client, rev, "publish")
    assert "Новый суп" in client.get(page).text
    assert [
        r["status"] for r in database.fetch("SELECT status FROM recipe_revision ORDER BY id")
    ] == [
        "superseded",
        "published",
    ]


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


def test_typos_do_not_block_publication_and_are_shown_while_editing(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    edit, _ = submit(client, database, description="Налейте малако", title="Каша")

    database.run_jobs()

    assert revision(database)["status"] == "published"
    assert any("опечат" in text for text in notes(database))
    revise = client.post(
        edit.replace("/edit", "/revise"),
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    )
    [typo] = client.get(revise.headers["location"]).json()["typos"]["description"]
    assert typo["word"] == "малако" and typo["suggestion"] == "молоко"
    # once the word is fixed the hint is gone
    fixed = form(database, *SOUP, title="Каша", description="Налейте молоко")
    send(client, revise.headers["location"], fixed)
    assert client.get(revise.headers["location"]).json()["typos"] == {}


def test_typos_found_by_the_ai_are_checked_against_the_text(
    client: TestClient, database: Database
) -> None:
    from davai_pokuffaem.recipes import words

    texts = {"title": "Каша", "step_1": "Добавить малако"}
    found = [
        {"field": "step_1", "word": "малако", "suggestion": "молоко"},
        {"field": "step_1", "word": "нету", "suggestion": "нет"},
        {"field": "step_9", "word": "малако", "suggestion": "молоко"},
        {"field": "title", "word": "<script>", "suggestion": "x"},
    ]

    assert words.trusted(texts, found) == [found[0]]


def test_author_cannot_edit_a_recipe_on_review(client: TestClient, database: Database) -> None:
    cook(client, database)
    edit, _ = submit(client, database, description="Густой ИИ:сомнительно")

    assert client.get(edit).status_code == 404
    refused = send(client, edit, form(database, *SOUP, title="Другое"))
    assert refused.status_code == 404
    assert revision(database)["title"] == "Суп"
    assert client.get("/my/recipes").json()["rows"][0]["open_state"] == "submitted"


def test_my_recipes_shows_the_reason_of_a_return(client: TestClient, database: Database) -> None:
    cook(client, database)
    submit(client, database, description="Это говно")

    [row] = client.get("/my/recipes").json()["rows"]

    assert row["open_state"] == "returned" and "нецензур" in row["note"]


def test_queue_is_for_moderators_and_administrators(client: TestClient, database: Database) -> None:
    assert client.get("/admin/moderation").status_code == 403
    cook(client, database)
    assert client.get("/admin/moderation").status_code == 403
    submit(client, database, description="Густой ИИ:сомнительно")
    rev = revision(database)["id"]
    database.run_jobs()
    assert client.get(f"/admin/moderation/{rev}").status_code == 403
    assert decide(client, rev, "publish").status_code == 403
    logout(client)
    as_admin(client, database)
    assert client.get("/admin/moderation").status_code == 200


def test_only_waiting_recipes_can_be_reviewed(client: TestClient, database: Database) -> None:
    cook(client, database)
    submit(client, database)
    rev = revision(database)["id"]
    moderator(client, database)

    assert client.get(f"/admin/moderation/{rev}").status_code == 404, "the AI has not looked yet"
    database.run_jobs()
    assert client.get(f"/admin/moderation/{rev}").status_code == 404, "already published"
    assert client.get("/admin/moderation/99999").status_code == 404


def test_repeated_job_does_not_decide_twice(client: TestClient, database: Database) -> None:
    cook(client, database)
    submit(client, database)
    database.run_jobs()
    before = len(notes(database))

    database.fetch(
        "INSERT INTO job (kind, payload) VALUES"
        f" ('moderate_recipe', '{{\"revision_id\": {revision(database)['id']}}}')"
    )
    database.run_jobs()

    assert len(notes(database)) == before


def test_notifications_are_listed_and_read_by_their_owner_only(
    client: TestClient, database: Database
) -> None:
    cook(client, database)
    submit(client, database)
    database.run_jobs()

    assert client.get("/my/recipes").json()["unread"] == 1
    page = client.get("/my/notifications")
    assert page.status_code == 200 and "опубликован" in page.text
    assert client.get("/my/recipes").json()["unread"] == 0
    logout(client)
    cook(client, database, "other@example.com")
    assert "опубликован" not in client.get("/my/notifications").text
    logout(client)
    assert client.get("/my/notifications").status_code == 403
