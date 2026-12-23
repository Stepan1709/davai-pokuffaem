import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, login, logout
from .test_catalog import make, shelf
from .test_follows import notices, person, post
from .test_ingredients import sign_up
from .test_people import avatars, settings, upload
from .test_photos import jpeg, storage
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def write(client: TestClient, text: str = "", photos: int = 0, **fields: str):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client), "text": text, "comments_enabled": "on", **fields}
    files = [("photo", (f"{i}.jpg", jpeg((400, 300)), "image/jpeg")) for i in range(photos)]
    return client.post("/posts", data=data, files=files or None, follow_redirects=False)


def post_id(response) -> int:  # type: ignore[no-untyped-def]
    assert response.status_code == 303, response.text
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_a_post_with_photos_is_published_at_once(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")

    created = post_id(write(client, "Испекла хлеб на закваске.", photos=2))

    page = client.get(f"/p/{created}").json()["post"]
    assert page["text"] == "Испекла хлеб на закваске."
    assert len(page["photos"]) == 2 and page["author"]["handle"] == "anna"
    assert len(storage(client).files) == 6
    logout(client)
    assert client.get(f"/p/{created}").status_code == 200


def test_more_than_four_photos_or_an_empty_post_are_refused(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")

    too_many = write(client, "Фото", photos=5)
    empty = write(client, "   ")

    assert too_many.status_code == 422 and "4" in too_many.json()["errors"]["photos"]
    assert empty.status_code == 422 and "text" in empty.json()["errors"]
    assert database.fetch("SELECT * FROM post") == [] and storage(client).files == {}


def test_the_stop_filter_stands_before_a_post(client: TestClient, database: Database) -> None:
    sign_up(client, database, "anna@example.com")

    response = write(client, "Пишите мне: spam@example.com")

    assert response.status_code == 422
    assert "спам" in response.json()["errors"]["text"]


def test_a_link_to_a_recipe_becomes_its_block_and_tells_the_author(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    logout(client)
    sign_up(client, database, "anna@example.com")

    created = post_id(write(client, f"Готовлю по https://kuf.example{address} — вкусно!"))

    shown = client.get(f"/p/{created}").json()["post"]
    assert shown["text"] == "Готовлю по — вкусно!"
    [block] = shown["recipes"]
    assert block["title"] == "Рисовая каша"
    assert block["slug"] == address.split("/")[2]
    assert notices(database, "cook")[-1:] == ["recipe_in_post"]
    [told] = database.fetch("SELECT text FROM notification WHERE kind = 'recipe_in_post'")
    assert told["text"].endswith("пишет о вашем рецепте «Рисовая каша».")


def test_writing_about_a_recipe_by_its_button(client: TestClient, database: Database) -> None:
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    slug = address.split("/")[2]
    logout(client)
    sign_up(client, database, "anna@example.com")

    form = client.get("/posts/new", params={"recipe": slug}).json()
    created = post_id(write(client, "", recipe=slug))

    assert [r["title"] for r in form["recipes"]] == ["Рисовая каша"]
    assert [r["slug"] for r in client.get(f"/p/{created}").json()["post"]["recipes"]] == [slug]


def test_a_recipe_the_writer_may_not_see_cannot_be_attached(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    database.fetch("UPDATE recipe SET visibility = 'followers'")
    logout(client)
    sign_up(client, database, "anna@example.com")

    response = write(client, "Смотрите", recipe=address)

    assert response.status_code == 422 and "recipe" in response.json()["errors"]


def test_the_author_edits_and_deletes_a_post_and_its_photos_go(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    created = post_id(write(client, "Первый вариант", photos=1))

    post(client, f"/p/{created}/edit", text="Второй вариант")
    shown = client.get(f"/p/{created}").json()["post"]
    assert shown["text"] == "Второй вариант" and shown["edited"] is True
    assert shown["comments_enabled"] is False

    post(client, f"/p/{created}/delete")
    assert client.get(f"/p/{created}").status_code == 404
    assert storage(client).files == {}


def test_another_person_cannot_edit_or_delete_a_post(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    created = post_id(write(client, "Мой пост"))
    logout(client)
    sign_up(client, database, "boris@example.com")

    assert post(client, f"/p/{created}/edit", text="Чужое").status_code == 404
    assert post(client, f"/p/{created}/delete").status_code == 404
    assert database.fetch("SELECT text FROM post")[0]["text"] == "Мой пост"


def test_posts_of_a_closed_profile_are_for_approved_followers(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna", closed="on")
    created = post_id(write(client, "Только для своих"))
    logout(client)

    assert client.get(f"/p/{created}").status_code == 404
    assert client.get("/u/anna").json()["posts"] == []
    sign_up(client, database, "boris@example.com")
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status) SELECT b.id, a.id, 'active'"
        " FROM \"user\" a, \"user\" b WHERE a.handle = 'anna' AND b.handle = 'boris'"
    )
    assert client.get(f"/p/{created}").status_code == 200
    assert [p["text"] for p in client.get("/u/anna").json()["posts"]] == ["Только для своих"]


def report(client: TestClient, path: str, reason: str = "spam"):  # type: ignore[no-untyped-def]
    return post(client, path, reason=reason, comment="")


def test_enough_reports_hide_a_post_until_a_moderator_returns_it(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    created = post_id(write(client, "Пост"))
    logout(client)
    for name in ("r1", "r2", "r3"):
        sign_up(client, database, f"{name}@example.com")
        assert report(client, f"/p/{created}/report").status_code == 303
        logout(client)

    assert client.get(f"/p/{created}").status_code == 404
    assert database.fetch("SELECT hidden FROM post")[0]["hidden"] is True
    sign_up(client, database, "mod@example.com", "moderator")
    queue = client.get("/admin/moderation").json()["reported"]
    assert [(q["target_type"], q["title"]) for q in queue] == [("post", "Пост")]
    post(client, f"/admin/moderation/reports/post/{created}/restore")
    logout(client)
    assert client.get(f"/p/{created}").status_code == 200


def test_composition_is_not_a_reason_to_report_a_post(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    created = post_id(write(client, "Пост"))
    logout(client)
    sign_up(client, database, "boris@example.com")

    assert report(client, f"/p/{created}/report", "composition").status_code == 422
    assert report(client, f"/p/{created}/report").status_code == 303
    assert report(client, f"/p/{created}/report").status_code == 409


def test_a_hidden_profile_shows_only_its_nickname_and_loses_its_avatar(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna", display_name="Анна", bio="Реклама тут")
    upload(client, jpeg())
    logout(client)
    database.fetch("UPDATE site_setting SET value = '2' WHERE key = 'report_threshold_profile'")
    database.fetch(
        "INSERT INTO site_setting (key, value) VALUES ('report_threshold_profile', '2')"
        " ON CONFLICT (key) DO UPDATE SET value = '2'"
    )
    for name in ("r1", "r2"):
        sign_up(client, database, f"{name}@example.com")
        assert report(client, "/u/anna/report").status_code == 303
        logout(client)

    profile = client.get("/u/anna").json()
    assert profile["person"]["name"] == "anna" and profile["person"]["avatar"] is None
    assert profile["bio"] == "" and profile["hidden"] is True
    assert avatars(client).files == {}
    login(client, "anna@example.com")
    assert "скрыт" in client.get("/api/notifications").json()["rows"][0]["text"]


def test_one_cannot_report_oneself(client: TestClient, database: Database) -> None:
    person(client, database, "boris")
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna")

    assert report(client, "/u/anna/report").status_code == 403
    assert client.get("/u/anna").json()["can_report"] is False
    assert client.get("/u/boris").json()["can_report"] is True


def test_a_recipe_for_a_post_is_found_by_its_title_among_those_one_may_see(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    make(client, database, "Запечённая курица", lines(("Курица", "300")))
    make(client, database, "Курица с рисом", lines(("Курица", "200"), ("Рис", "100")))
    make(client, database, "Тайная курица", lines(("Курица", "300")))
    database.fetch("UPDATE recipe SET like_count = 5 WHERE slug LIKE 'kuritsa-s-risom%'")
    database.fetch(
        "UPDATE recipe SET visibility = 'followers' WHERE id = (SELECT recipe_id FROM"
        " recipe_revision WHERE title = 'Тайная курица' LIMIT 1)"
    )
    logout(client)
    sign_up(client, database, "anna@example.com")

    def found(q: str) -> list[str]:
        return [r["title"] for r in client.get("/posts/recipes", params={"q": q}).json()["recipes"]]

    # The most liked first; a recipe only for followers is not offered to anyone else.
    assert found("КУРИЦ") == ["Курица с рисом", "Запечённая курица"]
    assert found("запеченная") == ["Запечённая курица"]
    assert found("") == []
    [one] = client.get("/posts/recipes", params={"q": "рис"}).json()["recipes"]
    assert one["slug"].startswith("kuritsa-s-risom") and one["author"] == "cook"
    # A link or the address of a recipe finds it too, whatever its title.
    assert found(one["slug"]) == ["Курица с рисом"]
    assert found(f"https://kuf.example/recipe/{one['slug']}/") == ["Курица с рисом"]


def test_a_post_holds_up_to_three_recipes_in_the_order_chosen(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    slugs = [
        make(client, database, title, lines(("Рис", "100"))).split("/")[2]
        for title in ("Завтрак", "Обед", "Ужин", "Перекус")
    ]
    logout(client)
    sign_up(client, database, "anna@example.com")

    def recipes(created: int) -> list[str]:
        return [r["title"] for r in client.get(f"/p/{created}").json()["post"]["recipes"]]

    # A day of meals: the order is the author's, a recipe named twice counts once.
    created = post_id(
        write(client, "Мой день", recipe=[slugs[2], slugs[0], f"/recipe/{slugs[2]}/", slugs[1]])  # type: ignore[arg-type]
    )
    assert recipes(created) == ["Ужин", "Завтрак", "Обед"]
    # The author of all three hears of them once.
    [told] = database.fetch("SELECT text FROM notification WHERE kind = 'recipe_in_post'")
    assert told["text"].endswith("пишет о ваших рецептах «Ужин», «Завтрак» и «Обед».")

    four = write(client, "Много", recipe=slugs)  # type: ignore[arg-type]
    assert four.status_code == 422 and "recipe" in four.json()["errors"]

    # A link in the text joins the chosen ones, within the same three.
    linked = post_id(
        write(client, f"Сравниваю https://kuf.example/recipe/{slugs[3]}/", recipe=slugs[0])
    )
    assert recipes(linked) == ["Завтрак", "Перекус"]

    # Editing keeps the order given; only a newly attached recipe tells its author.
    database.fetch("UPDATE notification SET read_at = now()")
    before = notices(database, "cook").count("recipe_in_post")
    post(client, f"/p/{created}/edit", text="Мой день", recipe=[slugs[1], slugs[3]])  # type: ignore[arg-type]
    assert recipes(created) == ["Обед", "Перекус"]
    assert notices(database, "cook").count("recipe_in_post") == before + 1
    told = database.fetch("SELECT text FROM notification WHERE read_at IS NULL")
    assert [t["text"].rsplit("пишет", 1)[1] for t in told] == [" о вашем рецепте «Перекус»."]
    form = client.get(f"/p/{created}/edit").json()
    assert form["values"]["recipes"] == [slugs[1], slugs[3]]
