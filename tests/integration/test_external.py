import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.main import create_app
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import csrf_token, logout, register
from .test_ingredients import sign_up

pytestmark = pytest.mark.integration


def start(
    client: TestClient, page: str = "/auth/login", provider: str = "fake", consent: bool = True
):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client, page), "provider": provider}
    if consent:
        data["consent"] = "on"
    return client.post("/auth/external/start", data=data, follow_redirects=False)


def state_of(response) -> str:  # type: ignore[no-untyped-def]
    return response.headers["location"].split("state=")[1].split("&")[0]


def back(client: TestClient, response, subject: str = "u1", email: str = "", verified: bool = True):  # type: ignore[no-untyped-def]
    query = {"state": state_of(response), "subject": subject, "email": email}
    if verified:
        query["email_verified"] = "1"
    return client.get("/auth/external/fake/callback", params=query, follow_redirects=False)


def signed_in(client: TestClient) -> bool:
    return client.get("/api/session").json()["user"] is not None


def identities(database: Database) -> list[tuple[str, str]]:
    rows = database.fetch("SELECT provider, subject FROM auth_identity ORDER BY id")
    return [(r["provider"], r["subject"]) for r in rows]


def test_a_new_person_signs_up_and_later_signs_in_through_the_provider(
    client: TestClient, database: Database
) -> None:
    first = back(client, start(client), email="me@example.com")

    assert first.status_code == 303 and signed_in(client)
    [user] = database.fetch('SELECT email, email_confirmed_at FROM "user"')
    assert user["email"] == "me@example.com" and user["email_confirmed_at"] is not None
    assert database.fetch("SELECT 1 FROM consent WHERE kind = 'privacy_policy'")
    logout(client)
    assert not signed_in(client)

    again = back(client, start(client))

    assert again.status_code == 303 and signed_in(client)
    assert len(database.fetch('SELECT 1 FROM "user"')) == 1


def test_a_new_account_needs_the_consent(client: TestClient, database: Database) -> None:
    response = back(client, start(client, consent=False))

    assert response.status_code == 400 and not signed_in(client)
    assert database.fetch('SELECT 1 FROM "user"') == []


def test_an_address_of_another_account_is_not_taken_and_does_not_link_by_itself(
    client: TestClient, database: Database
) -> None:
    register(client, email="owner@example.com")
    logout(client)

    back(client, start(client), email="owner@example.com")

    rows = database.fetch('SELECT email FROM "user" ORDER BY id')
    assert [r["email"] for r in rows] == ["owner@example.com", None]
    assert signed_in(client)
    assert ("fake", "u1") in identities(database)


def test_an_unverified_address_is_not_stored(client: TestClient, database: Database) -> None:
    back(client, start(client), email="x@example.com", verified=False)

    assert database.fetch('SELECT email FROM "user"')[0]["email"] is None


def test_the_return_link_works_once_and_only_for_its_provider(
    client: TestClient, database: Database
) -> None:
    response = start(client)
    wrong = client.get("/auth/external/yandex/callback", params={"state": state_of(response)})
    first = back(client, response)
    second = back(client, response)

    assert wrong.status_code == 404
    assert first.status_code == 303 and second.status_code == 400
    assert client.get("/auth/external/fake/callback?state=nope").status_code == 400


def test_the_return_link_does_not_work_in_another_browser(
    client: TestClient, database: Database, settings: Settings
) -> None:
    response = start(client)

    with TestClient(create_app(settings), base_url="https://testserver") as stranger:
        done = back(stranger, response)

    assert done.status_code == 400
    assert database.fetch('SELECT 1 FROM "user"') == []


@pytest.mark.parametrize(
    ("name", "title"), [("yandex", "Яндекс ID"), ("vk", "VK ID"), ("telegram", "Telegram")]
)
def test_a_provider_without_keys_says_that_it_does_not_work_yet(
    client: TestClient, database: Database, name: str, title: str
) -> None:
    answer = start(client, provider=name)

    assert answer.status_code == 503
    assert answer.json() == {
        "error": f"Вход через {title} временно не работает.",
        "provider": name,
    }
    assert client.get(f"/auth/external/{name}/callback").status_code == 404


def test_an_unknown_provider_cannot_be_started(client: TestClient, database: Database) -> None:
    assert start(client, provider="nonsense").status_code == 404


def test_the_buttons_tell_which_providers_work(client: TestClient) -> None:
    offers = client.get("/api/session").json()["providers"]

    assert [(p["name"], p["ready"]) for p in offers] == [
        ("yandex", False),
        ("vk", False),
        ("telegram", False),
        ("fake", True),
    ]


def test_a_signed_in_person_links_a_provider_and_signs_in_with_it(
    client: TestClient, database: Database
) -> None:
    register(client, email="owner@example.com")
    database.fetch('UPDATE "user" SET email_confirmed_at = now()')

    response = start(client, "/account")
    done = back(client, response, subject="linked-1")

    assert done.headers["location"].startswith("/account")
    assert identities(database) == [("email", "owner@example.com"), ("fake", "linked-1")]
    assert "Тестовый вход" in client.get("/account").text
    logout(client)
    back(client, start(client), subject="linked-1")
    assert signed_in(client) and len(database.fetch('SELECT 1 FROM "user"')) == 1


def test_an_identity_of_another_account_cannot_be_linked(
    client: TestClient, database: Database
) -> None:
    back(client, start(client), subject="taken")
    logout(client)
    register(client, email="owner@example.com")

    response = back(client, start(client, "/account"), subject="taken")

    assert response.status_code == 409
    assert identities(database).count(("fake", "taken")) == 1


def test_a_link_started_by_one_person_cannot_be_finished_by_another(
    client: TestClient, database: Database
) -> None:
    register(client, email="owner@example.com")
    response = start(client, "/account")
    logout(client)
    sign_up(client, database, "other@example.com")

    done = back(client, response, subject="stolen")

    assert done.status_code == 400
    assert ("fake", "stolen") not in identities(database)


def unlink(client: TestClient, provider: str = "fake"):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client, "/account")}
    return client.post(f"/account/unlink/{provider}", data=data, follow_redirects=False)


def test_a_provider_is_unlinked_but_the_last_way_in_stays(
    client: TestClient, database: Database
) -> None:
    register(client, email="owner@example.com")
    back(client, start(client, "/account"), subject="linked-1")

    assert unlink(client).status_code == 303
    assert identities(database) == [("email", "owner@example.com")]
    assert unlink(client, "email").status_code == 409
    assert identities(database) == [("email", "owner@example.com")]


def test_a_person_who_came_through_a_provider_cannot_remove_it(
    client: TestClient, database: Database
) -> None:
    back(client, start(client), subject="only")

    assert unlink(client).status_code == 409
    assert identities(database) == [("fake", "only")]


def test_guests_have_no_account_page(client: TestClient) -> None:
    assert client.get("/account").status_code == 403
