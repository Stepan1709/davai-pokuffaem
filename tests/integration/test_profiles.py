import json

import pytest
from fastapi.testclient import TestClient

from .conftest import Database
from .forms import csrf_token, login, logout, register
from .test_ingredients import sign_up
from .test_recipes import cook, new_recipe
from .test_substitutions import NUTS, lines, product, save, swap

pytestmark = pytest.mark.integration


def fill(client: TestClient, consent: bool = True, **fields: object):  # type: ignore[no-untyped-def]
    data: dict[str, object] = {
        "csrf_token": csrf_token(client, "/profile"),
        "goal": "lose",
    } | fields
    if consent:
        data["health_consent"] = "on"
    return client.post("/profile", data=data, follow_redirects=False)


def publish_nut_recipe(client: TestClient, database: Database, **extra: str) -> str:
    """A published recipe with nuts; returns its address. Leaves the cook signed in."""
    edit = new_recipe(client)
    save(client, database, edit, NUTS, "submit", **extra)
    database.run_jobs()
    [row] = database.fetch("SELECT slug FROM recipe ORDER BY id DESC LIMIT 1")
    return f"/recipe/{row['slug']}/"


def setup(client: TestClient, database: Database) -> None:
    cook(client, database)
    product(database, "Грецкий орех", 650, 15, 14, ("nuts",))
    product(database, "Семечки", 550, 20, 20)
    product(database, "Мука", 360, 10, 76)


def reader(client: TestClient, database: Database, email: str = "reader@example.com") -> None:
    logout(client)
    sign_up(client, database, email)


def test_profile_can_be_skipped_and_filled_later(client: TestClient, database: Database) -> None:
    setup(client, database)
    page = publish_nut_recipe(client, database)
    reader(client, database)

    assert client.get(page).status_code == 200
    assert "не подходит" not in client.get(page).text
    assert client.get("/profile").status_code == 200


def test_health_data_is_not_stored_without_a_separate_consent(
    client: TestClient, database: Database
) -> None:
    setup(client, database)

    response = fill(client, consent=False, allergy=["nuts"])

    assert response.status_code == 422 and "согласи" in response.text.lower()
    assert database.fetch("SELECT 1 FROM health_profile") == []
    assert database.fetch("SELECT 1 FROM dietary_exclusion") == []
    assert database.fetch("SELECT 1 FROM consent WHERE kind = 'health_data'") == []


def test_consent_is_recorded_with_the_version_and_time(
    client: TestClient, database: Database
) -> None:
    setup(client, database)

    response = fill(client, allergy=["nuts"], kcal="2000")

    assert response.status_code == 303
    [consent] = database.fetch(
        "SELECT version, granted_at, revoked_at FROM consent WHERE kind = 'health_data'"
    )
    assert consent["version"] and consent["granted_at"] and consent["revoked_at"] is None
    [profile] = database.fetch("SELECT goal, kcal FROM health_profile")
    assert (profile["goal"], profile["kcal"]) == ("lose", 2000)
    assert "орехи" in client.get("/profile").text


def test_unknown_goal_allergy_or_number_is_refused(client: TestClient, database: Database) -> None:
    setup(client, database)

    assert fill(client, goal="fly").status_code == 422
    assert fill(client, allergy=["no-such-tag"]).status_code == 422
    assert fill(client, kcal="many").status_code == 422
    assert database.fetch("SELECT 1 FROM health_profile") == []


def test_allergic_reader_sees_the_warning_with_the_reason_and_it_counts_optional_lines(
    client: TestClient, database: Database
) -> None:
    setup(client, database)
    rows = lines(("Мука", "200"), ("Грецкий орех", "10"))
    edit = new_recipe(client)
    save(client, database, edit, rows, "submit", **{"ing_optional_1": "on"})
    database.run_jobs()
    [row] = database.fetch("SELECT slug FROM recipe")
    reader(client, database)
    fill(client, allergy=["nuts"])

    html = client.get(f"/recipe/{row['slug']}/").text

    assert "вам не подходит" in html.lower()
    assert "Грецкий орех" in html and "орехи" in html


def test_warning_offers_the_replacement_that_makes_the_recipe_fit(
    client: TestClient, database: Database
) -> None:
    setup(client, database)
    page = publish_nut_recipe(client, database, **swap(1, name="Семечки"))
    reader(client, database)
    fill(client, allergy=["nuts"])

    html = client.get(page).text

    assert "вам не подходит" in html.lower()
    assert "подойдёт с заменами" in html.lower() and "Семечки" in html


def test_without_a_replacement_a_similar_fitting_recipe_is_offered(
    client: TestClient, database: Database
) -> None:
    setup(client, database)
    page = publish_nut_recipe(client, database)
    edit = new_recipe(client)
    save(client, database, edit, lines(("Мука", "300")), "submit", title="Лепёшки")
    database.run_jobs()
    reader(client, database)
    fill(client, allergy=["nuts"])

    html = client.get(page).text

    assert "вам не подходит" in html.lower() and "Лепёшки" in html


def test_diet_and_disliked_products_also_warn(client: TestClient, database: Database) -> None:
    setup(client, database)
    product(database, "Молоко", 60, 3, 5, ("milk",))
    edit = new_recipe(client)
    save(client, database, edit, lines(("Мука", "200"), ("Молоко", "100")), "submit")
    database.run_jobs()
    [row] = database.fetch("SELECT slug FROM recipe")
    page = f"/recipe/{row['slug']}/"
    reader(client, database)

    fill(client, diet="vegan")
    assert "тип питания" in client.get(page).text.lower()

    fill(client, diet="", dislikes="Мука")
    assert "не любите" in client.get(page).text.lower()


def test_personal_block_is_for_the_owner_only_and_never_cached(
    client: TestClient, database: Database
) -> None:
    setup(client, database)
    page = publish_nut_recipe(client, database)
    reader(client, database)
    fill(client, allergy=["nuts"])

    mine = client.get(page)
    logout(client)
    guest = client.get(page)
    sign_up(client, database, "other@example.com")
    other = client.get(page)

    assert "вам не подходит" in mine.text.lower()
    assert "private" in mine.headers["cache-control"] or "no-store" in mine.headers["cache-control"]
    assert (
        "вам не подходит" not in guest.text.lower() and "вам не подходит" not in other.text.lower()
    )


def test_revoking_the_consent_deletes_the_questionnaire_and_switches_warnings_off(
    client: TestClient, database: Database
) -> None:
    setup(client, database)
    page = publish_nut_recipe(client, database)
    reader(client, database)
    fill(client, allergy=["nuts"], dislikes="Мука")

    response = client.post(
        "/profile/revoke",
        data={"csrf_token": csrf_token(client, "/profile")},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert database.fetch("SELECT 1 FROM health_profile") == []
    assert database.fetch("SELECT 1 FROM dietary_exclusion") == []
    [consent] = database.fetch("SELECT revoked_at FROM consent WHERE kind = 'health_data'")
    assert consent["revoked_at"] is not None
    assert "вам не подходит" not in client.get(page).text.lower()
    assert fill(client, consent=False, allergy=["nuts"]).status_code == 422, "needs a new consent"


def test_user_downloads_their_data(client: TestClient, database: Database) -> None:
    setup(client, database)
    edit = new_recipe(client)
    save(client, database, edit, lines(("Мука", "100")), title="Мой черновик")
    fill(client, allergy=["nuts"], goal="gain")

    response = client.get("/profile/export")

    data = json.loads(response.text)
    assert "attachment" in response.headers["content-disposition"]
    assert data["account"]["email"] == "cook@example.com"
    assert data["health_profile"]["goal"] == "gain" and data["health_profile"]["allergies"] == [
        "nuts"
    ]
    assert [c["kind"] for c in data["consents"]] == ["privacy_policy", "health_data"]
    assert data["recipes"][0]["title"] == "Мой черновик"
    assert "password" not in response.text and "secret_hash" not in response.text


def delete_account(client: TestClient, form_page: str = "/profile"):  # type: ignore[no-untyped-def]
    return client.post(
        "/profile/delete",
        data={"csrf_token": csrf_token(client, form_page), "confirm": "on"},
        follow_redirects=False,
    )


def test_deleting_the_account_removes_personal_data_and_keeps_published_recipes(
    client: TestClient, database: Database
) -> None:
    setup(client, database)
    page = publish_nut_recipe(client, database)
    draft = new_recipe(client)
    save(client, database, draft, lines(("Мука", "100")), title="Личный черновик")
    fill(client, allergy=["nuts"])

    assert delete_account(client).status_code == 303

    assert database.fetch('SELECT 1 FROM "user"') == []
    for table in ("health_profile", "dietary_exclusion", "consent", "auth_identity"):
        assert database.fetch(f"SELECT 1 FROM {table}") == [], table
    assert [r["author_id"] for r in database.fetch("SELECT author_id FROM recipe")] == [None]
    assert database.fetch("SELECT 1 FROM recipe_revision WHERE title = 'Личный черновик'") == []
    assert client.get(page).status_code == 200
    assert client.get("/my/recipes").status_code == 403, "the session is gone"


def test_account_without_confirmed_email_can_still_be_deleted(
    client: TestClient, database: Database
) -> None:
    register(client, email="late@example.com")
    assert client.get("/profile").status_code == 403, "no questionnaire before confirmation"

    response = delete_account(client, "/auth/pending")

    assert response.status_code == 303
    assert database.fetch('SELECT 1 FROM "user"') == []


def test_deleting_needs_the_confirmation_box(client: TestClient, database: Database) -> None:
    cook(client, database)

    response = client.post(
        "/profile/delete",
        data={"csrf_token": csrf_token(client, "/profile")},
        follow_redirects=False,
    )

    assert response.status_code == 422 and len(database.fetch('SELECT 1 FROM "user"')) == 1
    login(client)


def test_policy_and_consent_text_are_published(client: TestClient) -> None:
    html = client.get("/policy").text

    assert "готовится" not in html
    assert "здоровь" in html and "отозвать" in html.lower()
