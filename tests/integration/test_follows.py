import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.collections import build

from .conftest import Database
from .forms import csrf_token, login, logout, register
from .test_catalog import make, shelf
from .test_collections import assemble, daily, seed, shown
from .test_ingredients import sign_up
from .test_people import settings
from .test_profiles import fill
from .test_substitutions import lines

pytestmark = pytest.mark.integration


def post(client: TestClient, path: str, **data: str):  # type: ignore[no-untyped-def]
    return client.post(
        path, data={"csrf_token": csrf_token(client), **data}, follow_redirects=False
    )


def person(client: TestClient, database: Database, handle: str, closed: bool = False) -> None:
    sign_up(client, database, f"{handle}@example.com")
    if closed:
        settings(client, handle=handle, closed="on")
    logout(client)


def follows(database: Database) -> list[tuple[str, str, str]]:
    rows = database.fetch(
        "SELECT a.handle AS a, b.handle AS b, f.status FROM follow f"
        ' JOIN "user" a ON a.id = f.follower_id JOIN "user" b ON b.id = f.followee_id'
        " ORDER BY a.handle, b.handle"
    )
    return [(r["a"], r["b"], r["status"]) for r in rows]


def notices(database: Database, handle: str) -> list[str]:
    rows = database.fetch(
        'SELECT n.kind FROM notification n JOIN "user" u ON u.id = n.user_id'
        f" WHERE u.handle = '{handle}' ORDER BY n.id"
    )
    return [r["kind"] for r in rows]


def test_following_an_open_profile_is_immediate_and_told_once(
    client: TestClient, database: Database
) -> None:
    person(client, database, "anna")
    sign_up(client, database, "boris@example.com")

    assert post(client, "/u/anna/follow").status_code == 303
    post(client, "/u/anna/follow")

    assert follows(database) == [("boris", "anna", "active")]
    assert notices(database, "anna") == ["follower"]
    profile = client.get("/u/anna").json()
    assert profile["follow"] == "active" and profile["counts"] == {"followers": 1, "following": 0}
    post(client, "/u/anna/unfollow")
    assert follows(database) == []


def test_a_closed_profile_takes_requests_and_its_owner_answers_them(
    client: TestClient, database: Database
) -> None:
    person(client, database, "anna", closed=True)
    person(client, database, "vera")
    sign_up(client, database, "boris@example.com")
    post(client, "/u/anna/follow")
    logout(client)
    sign_up(client, database, "gleb@example.com")
    post(client, "/u/anna/follow")
    logout(client)
    assert follows(database) == [("boris", "anna", "pending"), ("gleb", "anna", "pending")]
    assert notices(database, "anna") == ["follow_request", "follow_request"]

    login(client, "anna@example.com")
    requests = client.get("/my/requests").json()["people"]
    assert sorted(p["handle"] for p in requests) == ["boris", "gleb"]
    post(client, "/my/requests/boris/accept")
    post(client, "/my/requests/gleb/decline")

    assert follows(database) == [("boris", "anna", "active")]
    assert notices(database, "boris") == ["follow_accepted"]


def test_a_closed_profile_shows_its_lists_to_approved_followers_only(
    client: TestClient, database: Database
) -> None:
    person(client, database, "anna", closed=True)
    sign_up(client, database, "boris@example.com")
    post(client, "/u/anna/follow")

    pending = client.get("/u/anna/followers").json()
    profile = client.get("/u/anna").json()

    assert pending["open"] is False and pending["people"] == []
    assert profile["open"] is False and profile["follow"] == "pending"
    assert profile["counts"] == {"followers": 0, "following": 0}
    database.fetch("UPDATE follow SET status = 'active'")
    shown_now = client.get("/u/anna/followers").json()
    assert shown_now["open"] is True and [p["handle"] for p in shown_now["people"]] == ["boris"]


def test_opening_a_closed_profile_lets_everyone_who_asked_in(
    client: TestClient, database: Database
) -> None:
    person(client, database, "boris")
    sign_up(client, database, "anna@example.com")
    settings(client, handle="anna", closed="on")
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status) SELECT b.id, a.id, 'pending'"
        " FROM \"user\" a, \"user\" b WHERE a.handle = 'anna' AND b.handle = 'boris'"
    )

    settings(client, handle="anna")

    assert follows(database) == [("boris", "anna", "active")]


def test_the_owner_removes_a_follower(client: TestClient, database: Database) -> None:
    person(client, database, "boris")
    sign_up(client, database, "anna@example.com")
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status) SELECT b.id, a.id, 'active'"
        " FROM \"user\" a, \"user\" b WHERE a.email = 'anna@example.com' AND b.handle = 'boris'"
    )

    post(client, "/my/followers/boris/remove")

    assert follows(database) == []


def test_one_cannot_follow_oneself_or_follow_before_confirming_the_address(
    client: TestClient, database: Database
) -> None:
    person(client, database, "anna")
    sign_up(client, database, "boris@example.com")
    post(client, "/u/boris/follow")
    logout(client)
    register(client, email="unconfirmed@example.com")

    assert post(client, "/u/anna/follow").status_code == 403
    assert follows(database) == []


def recipe_for(client: TestClient, database: Database, visibility: str) -> str:
    """A recipe of the cook "cook", shown as asked; returns its address."""
    shelf(client, database)
    address = make(client, database, "Рисовая каша", lines(("Рис", "100")))
    [row] = database.fetch("SELECT id FROM recipe")
    response = post(client, f"/my/recipes/{row['id']}/visibility", visibility=visibility)
    assert response.status_code == 303
    logout(client)
    return address


def catalog(client: TestClient) -> list[str]:
    return [card["title"] for card in client.get("/catalog").json()["found"]["cards"]]


def follow_cook(client: TestClient, database: Database) -> None:
    sign_up(client, database, "fan@example.com")
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status) SELECT f.id, c.id, 'active'"
        ' FROM "user" f, "user" c'
        " WHERE f.email = 'fan@example.com' AND c.email = 'cook@example.com'"
    )


def test_a_recipe_for_followers_is_seen_by_its_followers_only(
    client: TestClient, database: Database
) -> None:
    address = recipe_for(client, database, "followers")

    assert client.get(address).status_code == 404 and catalog(client) == []
    sign_up(client, database, "stranger@example.com")
    assert client.get(address).status_code == 404 and catalog(client) == []
    assert client.get("/u/cook").json()["cards"] == []
    logout(client)
    follow_cook(client, database)
    assert client.get(address).status_code == 200
    assert catalog(client) == ["Рисовая каша"]
    assert [c["title"] for c in client.get("/u/cook").json()["cards"]] == ["Рисовая каша"]


def test_a_hidden_recipe_is_seen_by_its_author_alone(
    client: TestClient, database: Database
) -> None:
    address = recipe_for(client, database, "hidden")

    follow_cook(client, database)
    assert client.get(address).status_code == 404 and catalog(client) == []
    logout(client)
    login(client, "cook@example.com")
    assert client.get(address).status_code == 200
    mine = client.get("/my/recipes").json()["rows"]
    assert [row["visibility"] for row in mine] == ["hidden"]


def test_only_the_author_changes_who_sees_a_recipe(client: TestClient, database: Database) -> None:
    recipe_for(client, database, "public")
    [row] = database.fetch("SELECT id FROM recipe")
    sign_up(client, database, "other@example.com")

    response = post(client, f"/my/recipes/{row['id']}/visibility", visibility="hidden")

    assert response.status_code in (403, 404)
    assert database.fetch("SELECT visibility FROM recipe")[0]["visibility"] == "public"


def test_a_recipe_for_followers_stays_out_of_shared_collections_and_favorites_of_others(
    client: TestClient, database: Database
) -> None:
    seed(database, "lunch", 2)
    database.fetch("UPDATE recipe SET visibility = 'followers' WHERE slug = 'lunch-1'")

    assemble(database)

    assert set(daily(database).values()) == {"lunch-2"}
    sign_up(client, database, "reader@example.com")
    added = post(client, "/favorites/lunch-1/add")
    assert added.status_code == 404


def test_a_recipe_for_followers_may_replace_a_dish_in_the_collection_of_a_follower(
    client: TestClient, database: Database
) -> None:
    shelf(client, database)
    nutty = make(
        client, database, "Ореховая каша", lines(("Грецкий орех", "50")), dish_type="breakfast"
    )
    plain = make(client, database, "Рисовая каша", lines(("Рис", "100")), dish_type="breakfast")
    database.complete()
    database.fetch(
        f"UPDATE recipe SET visibility = 'followers' WHERE slug = '{plain.split('/')[2]}'"
    )
    today = build.today()
    database.fetch(f"INSERT INTO collection (kind, day, manual) VALUES ('daily', '{today}', true)")
    database.fetch(
        "INSERT INTO collection_item (collection_id, slot, position, recipe_id)"
        " SELECT c.id, 'breakfast', 0, r.id FROM collection c, recipe r"
        f" WHERE r.slug = '{nutty.split('/')[2]}'"
    )
    logout(client)
    sign_up(client, database, "stranger@example.com")
    fill(client, allergy=["nuts"])
    stranger = shown(client.get("/api/home"))
    logout(client)
    follow_cook(client, database)
    fill(client, allergy=["nuts"])

    assert stranger == []
    assert shown(client.get("/api/home")) == [plain.split("/")[2]]
