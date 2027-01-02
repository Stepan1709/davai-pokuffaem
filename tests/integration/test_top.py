from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import logout
from .test_awards import user_id
from .test_boards import become, person
from .test_follows import post
from .test_for_you import kitchen
from .test_match import fond_of_italy, slug_of

pytestmark = pytest.mark.integration


def cooked(client: TestClient, database: Database, handle: str, *names: str) -> None:
    for name in names:
        database.fetch(
            "INSERT INTO cooked (user_id, recipe_id, cooked_at)"
            f" SELECT {user_id(database, handle)}, id, now() - interval '1 day'"
            f" FROM recipe WHERE slug = '{slug_of(database, name)}'"
        )


def say(client: TestClient, database: Database, title: str, value: str = "yes") -> dict[str, Any]:
    reply = post(client, f"/cooked/{slug_of(database, title)}/opinion", value=value)
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def ask(client: TestClient, database: Database, title: str, **answers: Any) -> dict[str, Any]:
    reply = post(client, f"/my/top/{slug_of(database, title)}/compare", **answers)
    assert reply.status_code == 200, reply.text
    return reply.json()  # type: ignore[no-any-return]


def place(client: TestClient, database: Database, title: str, order: list[str]) -> int:
    """Answer by this order until the dish has its place; how many questions there were."""
    better: list[str] = []
    worse: list[str] = []
    while (step := ask(client, database, title, better=better, worse=worse))["slug"]:
        later = order.index(title) < order.index(step["title"])
        (better if later else worse).append(step["slug"])
    assert step["place"]
    return len(better) + len(worse)


def tops(client: TestClient) -> dict[str, list[tuple[str, float]]]:
    return {
        top["code"]: [(one["card"]["title"], one["points"]) for one in top["dishes"]]
        for top in client.get("/my/top").json()["tops"]
    }


ORDER = ["Лазанья", "Борщ", "Паста с курицей", "Щи", "Ризотто", "Окрошка"]


@pytest.fixture
def anna(client: TestClient, database: Database) -> None:
    kitchen(client, database)
    person(client, database, "anna")
    cooked(client, database, "anna", *ORDER)


def test_a_few_questions_put_every_dish_in_its_place(
    client: TestClient, database: Database, anna: None
) -> None:
    asked = []
    for title in ("Щи", "Лазанья", "Окрошка", "Борщ", "Ризотто", "Паста с курицей"):
        assert say(client, database, title)["placed"] is False
        asked.append(place(client, database, title, ORDER))

    found = tops(client)["dishes"]
    assert [title for title, _ in found] == ORDER
    # The first needs no question, and nobody is asked more than three.
    assert asked[0] == 0 and max(asked) <= 3
    assert found[0][1] == 10 and found[-1][1] == 7
    assert say(client, database, "Щи")["placed"] is True

    # Compared anew it moves and is not counted twice.
    again = ["Окрошка", *ORDER[:-1]]
    place(client, database, "Окрошка", again)
    assert [title for title, _ in tops(client)["dishes"]] == again


def test_three_questions_at_most_however_long_the_top(
    client: TestClient, database: Database, anna: None
) -> None:
    from davai_pokuffaem.top import service

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(service, "QUESTIONS", 1)
        for title in ORDER[:4]:
            say(client, database, title)
            place(client, database, title, ORDER)
        say(client, database, "Окрошка")
        assert place(client, database, "Окрошка", ORDER) == 1
    assert len(tops(client)["dishes"]) == 5


def test_a_question_can_be_left_without_an_answer(
    client: TestClient, database: Database, anna: None
) -> None:
    for title in ("Лазанья", "Щи", "Окрошка"):
        say(client, database, title)
        place(client, database, title, ORDER)
    say(client, database, "Борщ")
    # Nothing was answered: it waits for another time.
    assert ask(client, database, "Борщ", skip="1")["place"] is None
    page = client.get("/my/top").json()["tops"][0]
    assert [card["title"] for card in page["waiting"]] == ["Борщ"]
    # After an answer it stands in the middle of what is left.
    step = ask(client, database, "Борщ", better=[slug_of(database, "Щи")], skip="1")
    assert step["place"] == 1


def test_other_answers_are_apart_and_lose_the_place(
    client: TestClient, database: Database, anna: None
) -> None:
    for title in ("Лазанья", "Борщ"):
        say(client, database, title)
        place(client, database, title, ORDER)
    say(client, database, "Щи", "ok")
    step = ask(client, database, "Щи")
    # Below all that was liked, without a question.
    assert (step["place"], step["points"]) == (3, 6.9)
    say(client, database, "Окрошка", "no")
    assert ask(client, database, "Окрошка")["place"] is None
    page = client.get("/my/top").json()["tops"][0]
    assert [card["title"] for card in page["bad"]] == ["Окрошка"]

    assert say(client, database, "Лазанья", "ok")["placed"] is False
    assert [title for title, _ in tops(client)["dishes"]] == ["Борщ", "Щи"]
    say(client, database, "Борщ", "")
    assert [title for title, _ in tops(client)["dishes"]] == ["Щи"]


def test_desserts_and_drinks_have_tops_of_their_own(
    client: TestClient, database: Database, anna: None
) -> None:
    for title, kind in (("Лазанья", "dessert"), ("Борщ", "drink")):
        database.fetch(
            "UPDATE recipe_search SET dish_type_id = d.id FROM dish_type d"
            f" WHERE d.code = '{kind}' AND title = '{title}'"
        )
    for title in ("Щи", "Лазанья", "Борщ"):
        say(client, database, title)
        step = ask(client, database, title)
        assert step["slug"] is None and step["place"] == 1
    assert {code: len(found) for code, found in tops(client).items()} == {
        "dishes": 1,
        "desserts": 1,
        "drinks": 1,
    }


def test_others_see_what_was_liked_and_only_when_allowed(
    client: TestClient, database: Database, anna: None
) -> None:
    for title, value in (("Лазанья", "yes"), ("Борщ", "yes"), ("Щи", "ok"), ("Окрошка", "no")):
        say(client, database, title, value)
        if value != "no":
            place(client, database, title, ORDER)
    own = client.get("/u/anna").json()
    assert own["tops"] and own["top_shown"] is False
    logout(client)
    assert client.get("/u/anna").json()["tops"] == []

    become(client, "anna")
    assert post(client, "/my/top/share", top="on").status_code == 303
    assert say(client, database, "Лазанья")["shown"] is True
    logout(client)
    [top] = client.get("/u/anna").json()["tops"]
    assert [one["card"]["title"] for one in top["dishes"]] == ["Лазанья", "Борщ"]
    assert top["bad"] == [] and top["waiting"] == []
    # A hidden recipe and a closed profile.
    database.fetch(
        "UPDATE recipe SET hidden = true WHERE slug = '" + slug_of(database, "Борщ") + "'"
    )
    [top] = client.get("/u/anna").json()["tops"]
    assert [one["card"]["title"] for one in top["dishes"]] == ["Лазанья"]
    database.fetch("UPDATE \"user\" SET closed = true WHERE handle = 'anna'")
    assert client.get("/u/anna").json()["tops"] == []


def test_the_likeness_needs_both(client: TestClient, database: Database, anna: None) -> None:
    fond_of_italy(client, database)
    post(client, "/my/top/share", alike="on")
    logout(client)
    person(client, database, "boris")
    fond_of_italy(client, database)
    post(client, "/u/anna/follow")
    assert client.get("/u/anna").json()["alike"] is None
    assert client.get("/my/top").json()["friends"] == []

    post(client, "/my/top/share", alike="on")
    percent = client.get("/u/anna").json()["alike"]
    assert percent and percent > 50
    [friend] = client.get("/my/top").json()["friends"]
    assert friend["face"]["handle"] == "anna" and friend["percent"] == percent
    # Too few marks say nothing.
    database.fetch(f"DELETE FROM taste_choice WHERE user_id = {user_id(database, 'boris')}")
    assert client.get("/u/anna").json()["alike"] is None
    logout(client)
    assert client.get("/u/anna").json()["alike"] is None


def test_strangers_and_uncooked_dishes_are_refused(
    client: TestClient, database: Database, anna: None
) -> None:
    slug = slug_of(database, "Щи")
    # Cooked, but nothing was said of it.
    assert post(client, f"/my/top/{slug}/compare").status_code == 404
    assert post(client, "/my/top/net-takogo/compare").status_code == 404
    say(client, database, "Щи")
    # Answers about dishes that are not in the top change nothing.
    step = ask(client, database, "Щи", better=["net-takogo", slug_of(database, "Борщ")])
    assert step["place"] == 1
    logout(client)
    assert client.get("/my/top").status_code == 403
    assert post(client, f"/my/top/{slug}/compare").status_code == 403


def test_the_percent_follows_the_place(client: TestClient, database: Database, anna: None) -> None:
    """The favourite speaks louder than the last of the liked; the kept taste is made anew."""
    for title in ("Лазанья", "Щи"):
        say(client, database, title)
        place(client, database, title, ["Лазанья", "Щи"])
    for title in ("Паста с курицей", "Ризотто", "Окрошка"):
        say(client, database, title, "ok")

    def percent() -> int:
        found = client.get(f"/recipe/{slug_of(database, 'Паста с курицей')}/").json()
        return int(found["match"]["percent"])

    italian_first = percent()
    place(client, database, "Щи", ["Щи", "Лазанья"])
    assert percent() < italian_first
