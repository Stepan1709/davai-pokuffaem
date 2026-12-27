import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from davai_pokuffaem.boards import service

from .conftest import Database
from .forms import login, logout, register
from .test_awards import user_id
from .test_follows import post
from .test_ingredients import sign_up
from .test_people import settings as edit_profile
from .test_year import dish

pytestmark = pytest.mark.integration


def person(client: TestClient, database: Database, handle: str, **fields: str) -> None:
    """Signs up and stays signed in."""
    sign_up(client, database, f"{handle}@example.com")
    edit_profile(client, handle=handle, **fields)


def become(client: TestClient, handle: str) -> None:
    logout(client)
    assert login(client, f"{handle}@example.com").status_code == 303


def create(client: TestClient, title: str = "Новогодний стол") -> int:
    reply = post(client, "/my/boards", title=title)
    assert reply.status_code == 200, reply.text
    return int(reply.json()["id"])


def board(client: TestClient, board_id: int) -> dict[str, Any]:
    reply = client.get(f"/boards/{board_id}")
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def add(client: TestClient, board_id: int, slug: str) -> Response:
    return post(client, f"/boards/{board_id}/add", slug=slug)


def titles(client: TestClient, board_id: int) -> list[str]:
    return [item["card"]["title"] for item in board(client, board_id)["items"]]


def item_of(client: TestClient, board_id: int, title: str) -> dict[str, Any]:
    items = board(client, board_id)["items"]
    return next(i for i in items if i["card"]["title"] == title)  # type: ignore[no-any-return]


@pytest.fixture
def party(client: TestClient, database: Database) -> int:
    """A board of Anna with Boris on it; Vera is a stranger. Anna is signed in."""
    for name in ("Pizza", "Pasta", "Soup"):
        dish(database, name)
    database.reindex()
    for handle in ("vera", "boris", "anna"):
        person(client, database, handle)
        if handle != "anna":
            logout(client)
    board_id = create(client)
    post(client, f"/boards/{board_id}/invite", handle="boris")
    become(client, "boris")
    assert post(client, f"/boards/{board_id}/accept").status_code == 200
    become(client, "anna")
    return board_id


def test_an_invited_person_comes_only_after_agreeing(
    client: TestClient, database: Database
) -> None:
    person(client, database, "boris")
    logout(client)
    person(client, database, "anna")
    board_id = create(client)

    assert post(client, f"/boards/{board_id}/invite", handle="boris").status_code == 200
    assert post(client, f"/boards/{board_id}/invite", handle="boris").status_code == 422
    assert board(client, board_id)["count"] == 1
    [waiting] = board(client, board_id)["invited"]
    assert waiting["handle"] == "boris"

    become(client, "boris")
    [notice] = client.get("/api/notifications").json()["rows"]
    assert notice["link"] == f"/boards/{board_id}" and "Новогодний стол" in notice["text"]
    seen = board(client, board_id)
    assert seen["role"] == "invited" and seen["items"] == [] and seen["members"] == []
    [asked] = client.get("/my/boards").json()["invitations"]
    assert asked["title"] == "Новогодний стол" and asked["owner"]["handle"] == "anna"

    assert post(client, f"/boards/{board_id}/accept").status_code == 200
    seen = board(client, board_id)
    assert seen["role"] == "member"
    assert {m["handle"] for m in seen["members"]} == {"anna", "boris"}
    assert [b["title"] for b in client.get("/my/boards").json()["boards"]] == ["Новогодний стол"]


def test_who_said_no_is_not_asked_again(client: TestClient, database: Database) -> None:
    person(client, database, "boris")
    logout(client)
    person(client, database, "anna")
    board_id = create(client)
    post(client, f"/boards/{board_id}/invite", handle="boris")
    become(client, "boris")
    assert post(client, f"/boards/{board_id}/decline").status_code == 200
    assert client.get(f"/boards/{board_id}").status_code == 404

    become(client, "anna")
    assert post(client, f"/boards/{board_id}/invite", handle="boris").status_code == 422
    # The link is still open to them, if they change their mind.
    token = post(client, f"/boards/{board_id}/link").json()["link"]
    become(client, "boris")
    assert post(client, f"/boards/join/{token}").status_code == 200
    assert board(client, board_id)["role"] == "member"


def test_the_link_tells_of_the_board_and_adds_nobody_silently(
    client: TestClient, database: Database, party: int
) -> None:
    token = post(client, f"/boards/{party}/link").json()["link"]
    assert post(client, f"/boards/{party}/link").json()["link"] == token
    logout(client)

    page = client.get(f"/boards/join/{token}")
    assert page.status_code == 200
    body = page.json()
    assert (body["title"], body["owner"]["handle"], body["count"]) == ("Новогодний стол", "anna", 2)
    assert body["role"] == "guest" and "boris" not in page.text

    become(client, "vera")
    client.get(f"/boards/join/{token}")
    assert client.get(f"/boards/{party}").status_code == 404
    assert post(client, f"/boards/join/{token}").json() == {"id": party}
    # Again changes nothing.
    assert post(client, f"/boards/join/{token}").json() == {"id": party}
    assert board(client, party)["count"] == 3

    become(client, "anna")
    assert any("@vera" in n["text"] for n in client.get("/api/notifications").json()["rows"])


def test_a_new_person_joins_after_confirming_the_address(
    client: TestClient, database: Database, party: int
) -> None:
    token = post(client, f"/boards/{party}/link").json()["link"]
    logout(client)
    register(client, "gleb@example.com")

    assert client.get(f"/boards/join/{token}").json()["role"] == "guest"
    assert post(client, f"/boards/join/{token}").status_code == 403
    database.fetch('UPDATE "user" SET email_confirmed_at = now()')
    assert post(client, f"/boards/join/{token}").status_code == 200


def test_the_owner_takes_the_link_back(client: TestClient, database: Database, party: int) -> None:
    token = post(client, f"/boards/{party}/link").json()["link"]
    assert post(client, f"/boards/{party}/unlink").status_code == 200
    assert client.get(f"/boards/join/{token}").status_code == 404
    assert post(client, f"/boards/join/{token}").status_code == 404
    assert post(client, f"/boards/{party}/link").json()["link"] != token
    become(client, "boris")
    assert board(client, party)["link"] is None

    become(client, "anna")
    token = post(client, f"/boards/{party}/link").json()["link"]
    database.fetch("UPDATE \"user\" SET hidden = true WHERE handle = 'anna'")
    assert client.get(f"/boards/join/{token}").status_code == 404


def test_only_members_see_a_board_until_it_is_open(
    client: TestClient, database: Database, party: int
) -> None:
    add(client, party, "pizza")
    logout(client)
    assert client.get(f"/boards/{party}").status_code == 404
    become(client, "vera")
    assert client.get(f"/boards/{party}").status_code == 404
    assert client.get("/u/anna").json()["boards"] == []

    become(client, "anna")
    assert post(client, f"/boards/{party}/open", on="1").status_code == 200
    logout(client)
    [shown] = client.get("/u/anna").json()["boards"]
    assert (shown["id"], shown["title"], shown["count"]) == (party, "Новогодний стол", 2)
    reply = client.get(f"/boards/{party}")
    seen = reply.json()
    assert seen["role"] == "guest" and [i["card"]["title"] for i in seen["items"]] == ["Pizza"]
    # How many take part is told, who they are is not.
    assert seen["count"] == 2 and seen["members"] == [] and "boris" not in reply.text
    # It is shown at its creator, not at the others.
    assert client.get("/u/boris").json()["boards"] == []

    become(client, "anna")
    post(client, f"/boards/{party}/open", on="")
    logout(client)
    assert client.get(f"/boards/{party}").status_code == 404


def test_an_open_board_of_a_closed_profile_is_for_followers(
    client: TestClient, database: Database, party: int
) -> None:
    post(client, f"/boards/{party}/open", on="1")
    edit_profile(client, handle="anna", closed="on")
    become(client, "vera")
    assert client.get(f"/boards/{party}").status_code == 404
    assert client.get("/u/anna").json()["boards"] == []

    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status)"
        f" VALUES ({user_id(database, 'vera')}, {user_id(database, 'anna')}, 'active')"
    )
    assert board(client, party)["role"] == "guest"
    assert len(client.get("/u/anna").json()["boards"]) == 1


def test_everyone_adds_and_takes_away_their_own(
    client: TestClient, database: Database, party: int
) -> None:
    assert add(client, party, "pizza").status_code == 200
    become(client, "boris")
    assert add(client, party, "pasta").status_code == 200
    # The same dish twice is one dish.
    assert add(client, party, "pizza").status_code == 422
    assert add(client, party, "nothing").status_code == 404

    pizza, pasta = item_of(client, party, "Pizza"), item_of(client, party, "Pasta")
    assert (pizza["can_remove"], pasta["can_remove"]) == (False, True)
    assert pizza["added_by"]["handle"] == "anna"
    assert post(client, f"/boards/{party}/items/{pizza['id']}/remove").status_code == 404
    assert post(client, f"/boards/{party}/items/{pasta['id']}/remove").status_code == 200

    add(client, party, "soup")
    become(client, "anna")
    soup = item_of(client, party, "Soup")
    assert soup["can_remove"] is True
    assert post(client, f"/boards/{party}/items/{soup['id']}/remove").status_code == 200
    assert titles(client, party) == ["Pizza"]


def test_the_most_wanted_come_first_and_votes_stay_on_the_board(
    client: TestClient, database: Database, party: int
) -> None:
    for slug in ("pizza", "pasta", "soup"):
        add(client, party, slug)
    soup, pasta = item_of(client, party, "Soup"), item_of(client, party, "Pasta")

    for _ in range(2):  # Pressing twice is one vote.
        assert post(client, f"/boards/{party}/items/{soup['id']}/vote", on="1").status_code == 200
    become(client, "boris")
    post(client, f"/boards/{party}/items/{soup['id']}/vote", on="1")
    post(client, f"/boards/{party}/items/{pasta['id']}/vote", on="1")

    assert titles(client, party) == ["Soup", "Pasta", "Pizza"]
    first = item_of(client, party, "Soup")
    assert (first["votes"], first["voted"]) == (2, True)
    post(client, f"/boards/{party}/items/{pasta['id']}/vote", on="")
    assert item_of(client, party, "Pasta")["votes"] == 0

    assert database.fetch("SELECT 1 FROM recipe_like") == []
    assert database.fetch("SELECT 1 FROM recipe WHERE like_count > 0") == []


def test_strangers_change_nothing(client: TestClient, database: Database, party: int) -> None:
    add(client, party, "pizza")
    post(client, f"/boards/{party}/open", on="1")
    item = item_of(client, party, "Pizza")["id"]
    become(client, "vera")

    for path in ("accept", "leave", f"items/{item}/vote", f"items/{item}/remove"):
        assert post(client, f"/boards/{party}/{path}", on="1").status_code == 404, path
    assert add(client, party, "soup").status_code == 404
    # What belongs to the owner is refused to a member as well.
    for handle in ("vera", "boris"):
        become(client, handle)
        for path in ("rename", "open", "link", "unlink", "delete", "invite", "members/anna/remove"):
            reply = post(client, f"/boards/{party}/{path}", title="x", on="", handle="vera")
            assert reply.status_code == 404, (handle, path)
    # An item of one board is not reached through another.
    own = create(client, "Своя")
    assert post(client, f"/boards/{own}/items/{item}/remove").status_code == 404
    assert post(client, f"/boards/{own}/items/{item}/vote", on="1").status_code == 404


def test_leaving_and_being_excluded(client: TestClient, database: Database, party: int) -> None:
    token = post(client, f"/boards/{party}/link").json()["link"]
    # The owner hands the board over or deletes it, but does not leave it.
    assert post(client, f"/boards/{party}/leave").status_code == 422
    become(client, "boris")
    add(client, party, "pasta")
    post(client, f"/boards/{party}/items/{item_of(client, party, 'Pasta')['id']}/vote", on="1")
    become(client, "anna")
    assert post(client, f"/boards/{party}/members/boris/remove").status_code == 200

    # The dish stays, the vote goes, and the link does not let the person back.
    assert item_of(client, party, "Pasta")["votes"] == 0
    assert board(client, party)["count"] == 1 and board(client, party)["link"] is None
    become(client, "boris")
    assert client.get(f"/boards/{party}").status_code == 404
    assert post(client, f"/boards/join/{token}").status_code == 404


def test_recipes_that_one_may_not_see_stay_unknown(
    client: TestClient, database: Database, party: int
) -> None:
    me = user_id(database, "anna")
    dish(database, "Friends", me, visibility="followers")
    dish(database, "Mine", me, visibility="hidden")
    database.reindex()
    assert add(client, party, "friends").status_code == 200
    # A recipe for its author alone would be a riddle for everyone else.
    assert add(client, party, "mine").status_code == 422

    become(client, "boris")
    reply = client.get(f"/boards/{party}")
    assert reply.json()["items"] == [] and reply.json()["unseen"] == 1
    assert "riends" not in reply.text


def test_the_board_goes_to_who_has_been_on_it_the_longest(
    client: TestClient, database: Database, party: int
) -> None:
    token = post(client, f"/boards/{party}/link").json()["link"]
    add(client, party, "pizza")
    become(client, "vera")
    post(client, f"/boards/join/{token}")
    become(client, "anna")
    alone = create(client, "Только моя")
    assert post(client, "/profile/delete", confirm="on").status_code == 303

    login(client, "boris@example.com")
    seen = board(client, party)
    assert seen["role"] == "owner" and seen["owner"]["handle"] == "boris"
    assert titles(client, party) == ["Pizza"] and seen["items"][0]["added_by"] is None
    notices = client.get("/api/notifications").json()["rows"]
    assert any("Новогодний стол" in n["text"] for n in notices)
    assert database.fetch(f"SELECT 1 FROM board WHERE id = {alone}") == []


def test_people_to_invite(client: TestClient, database: Database, party: int) -> None:
    database.fetch(
        "INSERT INTO follow (follower_id, followee_id, status)"
        f" VALUES ({user_id(database, 'vera')}, {user_id(database, 'anna')}, 'active')"
    )

    def found(**params: str) -> list[tuple[str, str]]:
        reply = client.get(f"/boards/{party}/people", params=params)
        assert reply.status_code == 200
        return [(p["person"]["handle"], p["status"]) for p in reply.json()["people"]]

    assert found(q="bor") == [("boris", "active")]
    assert found(q="ver") == [("vera", "")]
    assert found(q="ann") == []
    assert found() == []
    # One's own followers are listed without typing anything.
    assert found(followers="1") == [("vera", "")]
    assert found(q="bor", followers="1") == []
    post(client, f"/boards/{party}/invite", handle="vera")
    assert found(q="ver") == [("vera", "invited")]
    become(client, "boris")
    assert client.get(f"/boards/{party}/people", params={"q": "ver"}).status_code == 404


def test_from_the_page_of_a_recipe(client: TestClient, database: Database, party: int) -> None:
    add(client, party, "pizza")
    other = create(client, "Быстрые ужины")

    boards = client.get("/my/boards/for/pizza").json()["boards"]

    assert {(b["id"], b["has"]) for b in boards} == {(party, True), (other, False)}
    made = post(client, "/my/boards", title="Пицца", slug="pizza").json()["id"]
    assert titles(client, made) == ["Pizza"]


def test_names_and_limits(
    client: TestClient, database: Database, party: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    for title in ("", "   ", "x" * 61, "a\x00b"):
        assert post(client, "/my/boards", title=title).status_code == 422
    assert post(client, f"/boards/{party}/rename", title="  Ужин   вдвоём ").status_code == 200
    assert board(client, party)["title"] == "Ужин вдвоём"

    monkeypatch.setattr(service, "MAX_MEMBERS", 2)
    monkeypatch.setattr(service, "MAX_RECIPES", 1)
    monkeypatch.setattr(service, "MAX_BOARDS", 1)
    token = post(client, f"/boards/{party}/link").json()["link"]
    assert post(client, f"/boards/{party}/invite", handle="vera").status_code == 422
    assert add(client, party, "pizza").status_code == 200
    assert add(client, party, "pasta").status_code == 422
    assert post(client, "/my/boards", title="Ещё одна").status_code == 422
    become(client, "vera")
    assert post(client, f"/boards/join/{token}").status_code == 422


def test_many_recipes_are_all_shown(client: TestClient, database: Database, party: int) -> None:
    for n in range(60):
        dish(database, f"Dish{n}")
    database.reindex()
    database.fetch(
        "INSERT INTO board_recipe (board_id, recipe_id)"
        f" SELECT {party}, id FROM recipe WHERE slug LIKE 'dish%'"
    )

    assert len(titles(client, party)) == 60


def test_deleting_a_board_and_the_download(
    client: TestClient, database: Database, party: int
) -> None:
    add(client, party, "pizza")
    [data] = json.loads(client.get("/profile/export").text)["boards"]
    assert data == {"title": "Новогодний стол", "owner": True, "open": False, "added": ["pizza"]}

    assert post(client, f"/boards/{party}/delete").status_code == 422
    assert post(client, f"/boards/{party}/delete", confirm="on").status_code == 200
    assert client.get(f"/boards/{party}").status_code == 404
    for table in ("board", "board_member", "board_recipe", "board_vote"):
        assert database.fetch(f"SELECT 1 FROM {table}") == []


def test_the_name_of_a_board_is_checked_as_any_text(
    client: TestClient, database: Database, party: int
) -> None:
    for title in ("Купи на casino.com", "Пишите +7 912 345-67-89"):
        assert post(client, "/my/boards", title=title).status_code == 422
        assert post(client, f"/boards/{party}/rename", title=title).status_code == 422


def test_a_person_is_not_called_again_and_again(
    client: TestClient, database: Database, party: int
) -> None:
    answers = []
    for n in range(4):
        board_id = create(client, f"Доска {n}")
        answers.append(post(client, f"/boards/{board_id}/invite", handle="vera").status_code)

    assert answers == [200, 200, 200, 429]
    # Others may still be called.
    assert post(client, f"/boards/{board_id}/invite", handle="boris").status_code == 200
