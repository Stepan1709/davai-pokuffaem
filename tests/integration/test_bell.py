import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, logout
from .test_ingredients import sign_up

pytestmark = pytest.mark.integration


def ids(database: Database) -> dict[str, int]:
    rows = database.fetch('SELECT id, email FROM "user"')
    return {r["email"]: r["id"] for r in rows}


def notice(database: Database, user: int, text: str, link: str, actor: int | None = None) -> None:
    kind = "follower" if actor else "system"
    database.fetch(
        "INSERT INTO notification (user_id, text, link, kind, actor_id)"
        f" VALUES ({user}, '{text}', '{link}', '{kind}', {actor or 'NULL'})"
    )


def test_the_bell_shows_the_newest_notices_with_who_did_them(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "fan@example.com")
    logout(client)
    sign_up(client, database, "cook@example.com")
    people = ids(database)
    notice(database, people["cook@example.com"], "Рецепт опубликован.", "/my/recipes")
    notice(
        database,
        people["cook@example.com"],
        "fan подписался на вас.",
        "/u/fan",
        people["fan@example.com"],
    )

    bell = client.get("/api/notifications").json()

    assert bell["unread"] == 2
    assert [row["text"] for row in bell["rows"]] == [
        "fan подписался на вас.",
        "Рецепт опубликован.",
    ]
    assert bell["rows"][0]["actor"]["handle"] == "fan"
    assert bell["rows"][1]["actor"] is None


def test_opening_a_notice_marks_it_read_and_follows_its_link(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "cook@example.com")
    me = ids(database)["cook@example.com"]
    notice(database, me, "Первое.", "/u/cook")
    notice(database, me, "Второе.", "https://evil.example.com")
    first, second = (r["id"] for r in database.fetch("SELECT id FROM notification ORDER BY id"))

    opened = client.get(f"/my/notifications/{first}/open", follow_redirects=False)

    assert opened.headers["location"] == "/u/cook"
    assert client.get("/api/notifications").json()["unread"] == 1
    outside = client.get(f"/my/notifications/{second}/open", follow_redirects=False)
    assert outside.headers["location"] == "/my/notifications"


def test_all_notices_are_marked_read_at_once(client: TestClient, database: Database) -> None:
    sign_up(client, database, "cook@example.com")
    me = ids(database)["cook@example.com"]
    notice(database, me, "Первое.", "/")
    notice(database, me, "Второе.", "/")

    response = client.post("/api/notifications/read", data={"csrf_token": csrf_token(client)})

    assert response.status_code == 204
    assert client.get("/api/notifications").json()["unread"] == 0


def test_notices_of_another_person_are_not_shown_or_opened(
    client: TestClient, database: Database
) -> None:
    sign_up(client, database, "cook@example.com")
    logout(client)
    sign_up(client, database, "other@example.com")
    notice(database, ids(database)["cook@example.com"], "Чужое.", "/")
    [row] = database.fetch("SELECT id FROM notification")

    assert client.get("/api/notifications").json() == {"unread": 0, "rows": []}
    client.get(f"/my/notifications/{row['id']}/open", follow_redirects=False)
    assert database.fetch("SELECT read_at FROM notification")[0]["read_at"] is None
