import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from davai_pokuffaem.core.storage import MemoryStorage

from .conftest import Database
from .forms import csrf_token, login, logout
from .test_moderation import SOUP, decide, moderator, revision
from .test_recipes import add_product, cook, form, new_recipe, publish

pytestmark = pytest.mark.integration


def jpeg(size: tuple[int, int] = (1200, 800)) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "SecretPhone"
    exif.get_ifd(0x8825)[1] = "N"
    buffer = io.BytesIO()
    Image.new("RGB", size, "tomato").save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


def storage(client: TestClient) -> MemoryStorage:
    found = client.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(found, MemoryStorage)
    return found


def post_photos(
    client: TestClient,
    edit: str,
    database: Database,
    files: list[tuple[str, tuple[str, bytes, str]]],
    action: str = "save",
    data: dict | None = None,  # type: ignore[type-arg]
):  # type: ignore[no-untyped-def]
    fields = data or form(database, *SOUP)
    fields = fields | {"action": action, "csrf_token": csrf_token(client, "/my/recipes")}
    return client.post(edit, data=fields, files=files, follow_redirects=False)


def dish(content: bytes, name: str = "dish.jpg") -> tuple[str, tuple[str, bytes, str]]:
    return ("photo_new", (name, content, "image/jpeg"))


def start(client: TestClient, database: Database) -> str:
    cook(client, database)
    add_product(database, "Мука")
    return new_recipe(client)


def test_uploaded_photo_has_no_exif_and_is_shown_on_the_draft(
    client: TestClient, database: Database
) -> None:
    edit = start(client, database)

    response = post_photos(client, edit, database, [dish(jpeg())])

    assert response.status_code == 303
    [row] = database.fetch("SELECT key FROM recipe_photo")
    stored = storage(client).files
    assert set(stored) == {f"photos/{row['key']}-{size}.webp" for size in "sml"}
    for content, content_type in stored.values():
        assert content_type == "image/webp" and b"SecretPhone" not in content
        assert not Image.open(io.BytesIO(content)).getexif()
    assert f"{row['key']}-s.webp" in client.get(edit).text


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("virus.svg", b"<svg onload=alert(1)>"),
        ("notes.txt", b"hello"),
        ("big.jpg", b"0" * 9_000_000),
    ],
)
def test_a_file_that_is_not_an_acceptable_photo_is_refused_and_the_draft_is_kept(
    client: TestClient, database: Database, name: str, content: bytes
) -> None:
    edit = start(client, database)

    response = post_photos(client, edit, database, [dish(content, name)])

    assert response.status_code == 422 and name in response.text
    assert "Суп" in response.text, "what was typed stays in the form"
    assert database.fetch("SELECT 1 FROM recipe_photo") == []
    assert storage(client).files == {}


def test_recipe_without_a_photo_is_published_and_offers_to_add_one(
    client: TestClient, database: Database
) -> None:
    edit = start(client, database)

    assert client.get(edit).json()["max_photos"] > 0, "the editor offers a photo"
    _, page = publish(client, database)

    logout(client)
    assert client.get(page).status_code == 200


def test_recipe_with_a_new_photo_goes_to_people_without_an_ai_call(
    client: TestClient, database: Database
) -> None:
    edit = start(client, database)

    response = post_photos(client, edit, database, [dish(jpeg())], "submit")

    assert response.status_code == 303
    assert database.fetch("SELECT 1 FROM job WHERE kind = 'moderate_recipe'") == []
    database.run_jobs()
    row = revision(database)
    assert row["status"] == "submitted" and row["to_human"] is True
    moderator(client, database)
    assert "Суп" in client.get("/admin/moderation").text


def test_moderator_publishes_a_recipe_with_photos_and_the_page_shows_them(
    client: TestClient, database: Database
) -> None:
    edit = start(client, database)
    files = [
        dish(jpeg()),
        ("step_photo_new_0", ("step.jpg", jpeg((600, 600)), "image/jpeg")),
    ]
    post_photos(client, edit, database, files, "submit", form(database, *SOUP, step_count="1"))
    moderator(client, database)
    rev = revision(database)["id"]
    decide(client, rev, "publish")

    [recipe] = database.fetch("SELECT slug FROM recipe")
    [dish_row] = database.fetch("SELECT key FROM recipe_photo")
    [step_row] = database.fetch("SELECT photo_key FROM recipe_step")
    page = client.get(f"/recipe/{recipe['slug']}/").json()["recipe"]
    assert f"{dish_row['key']}-m.webp" in page["photos"][0]["medium"]
    assert f"{step_row['photo_key']}-m.webp" in page["steps"][0]["photo"]
    assert '"image"' in page["markup"], "schema.org markup carries the photo"


def test_new_draft_of_a_published_recipe_keeps_the_photos_and_unchanged_photos_skip_the_ai(
    client: TestClient, database: Database
) -> None:
    edit = start(client, database)
    post_photos(client, edit, database, [dish(jpeg())], "submit")
    moderator(client, database)
    decide(client, revision(database)["id"], "publish")
    logout(client)
    login(client)
    client.post(
        edit.replace("/edit", "/revise"),
        data={"csrf_token": csrf_token(client, "/my/recipes")},
        follow_redirects=False,
    )
    [kept] = database.fetch("SELECT key FROM recipe_photo ORDER BY id DESC LIMIT 1")
    assert kept["key"] in client.get(edit).text

    fields = form(database, *SOUP, photo_keep=kept["key"], description="Новый текст")
    post_photos(client, edit, database, [], "submit", fields)

    database.run_jobs()
    assert revision(database)["to_human"] is False, "no new photo: the AI check goes on as usual"


def test_removed_photo_leaves_the_storage(client: TestClient, database: Database) -> None:
    edit = start(client, database)
    post_photos(client, edit, database, [dish(jpeg())])
    assert len(storage(client).files) == 3

    post_photos(client, edit, database, [])  # photo_keep is not sent: the photo is dropped

    assert database.fetch("SELECT 1 FROM recipe_photo") == []
    assert storage(client).files == {}


def test_storage_failure_keeps_the_text_and_says_so(client: TestClient, database: Database) -> None:
    edit = start(client, database)
    storage(client).broken = True

    response = post_photos(
        client, edit, database, [dish(jpeg())], data=form(database, *SOUP, title="Мой суп")
    )

    assert response.status_code == 303 and "photo_failed" in response.headers["location"]
    [row] = database.fetch("SELECT title FROM recipe_revision")
    assert row["title"] == "Мой суп"
    assert database.fetch("SELECT 1 FROM recipe_photo") == []
    assert client.get(response.headers["location"]).json()["photo_failed"] is True


def test_storage_failure_on_sending_does_not_send_and_keeps_the_form(
    client: TestClient, database: Database
) -> None:
    edit = start(client, database)
    storage(client).broken = True

    response = post_photos(client, edit, database, [dish(jpeg())], "submit")

    assert response.status_code == 503 and "Суп" in response.text
    assert revision(database)["status"] == "draft"


def test_a_key_of_another_recipe_cannot_be_attached(client: TestClient, database: Database) -> None:
    edit = start(client, database)
    post_photos(client, edit, database, [dish(jpeg())])
    [mine] = database.fetch("SELECT key FROM recipe_photo")
    second = new_recipe(client)

    post_photos(client, second, database, [], data=form(database, *SOUP, photo_keep=mine["key"]))

    assert database.fetch("SELECT 1 FROM recipe_photo") != []
    assert len(database.fetch("SELECT 1 FROM recipe_photo")) == 1
