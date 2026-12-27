import json

import pytest
from fastapi.testclient import TestClient

from davai_pokuffaem.accounts import set_role
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import csrf_token, login, logout, register

pytestmark = pytest.mark.integration

ADMIN_PAGES = ["/admin", "/admin/settings", "/admin/users", "/admin/audit"]


def sign_up(client: TestClient, database: Database, email: str, role: str = "user") -> None:
    """Register a confirmed account with the role and stay signed in."""
    register(client, email=email)
    database.fetch(
        f"UPDATE \"user\" SET role = '{role}', email_confirmed_at = now() WHERE email = '{email}'"
    )


def as_admin(client: TestClient, database: Database) -> None:
    sign_up(client, database, "boss@example.com", "admin")


def form_values(page: dict) -> dict[str, str]:  # type: ignore[type-arg]
    """What the site would send from the settings form as it is."""
    return {key: str(value) for key, value in page["values"].items()}


def save_settings(client: TestClient, **changes: str):  # type: ignore[no-untyped-def]
    values = form_values(client.get("/admin/settings").json()) | changes
    values["csrf_token"] = csrf_token(client, "/admin/settings")
    return client.post("/admin/settings", data=values, follow_redirects=False)


def assign(client: TestClient, email: str, role: str):  # type: ignore[no-untyped-def]
    data = {"csrf_token": csrf_token(client, "/admin/users"), "email": email, "role": role}
    return client.post("/admin/users", data=data, follow_redirects=False)


def audit(database: Database) -> list[tuple[str, str, object]]:
    rows = database.fetch("SELECT action, target, details::text FROM audit_log ORDER BY id")
    return [(row["action"], row["target"], json.loads(row["details"])) for row in rows]


@pytest.mark.parametrize("path", ADMIN_PAGES)
@pytest.mark.parametrize("role", [None, "user", "editor", "moderator"])
def test_admin_pages_are_for_admins_only(
    client: TestClient, database: Database, path: str, role: str | None
) -> None:
    if role:
        sign_up(client, database, "cook@example.com", role)

    assert client.get(path).status_code == 403


def test_admin_with_unconfirmed_email_is_refused(client: TestClient, database: Database) -> None:
    register(client)
    database.fetch("UPDATE \"user\" SET role = 'admin'")

    assert client.get("/admin").status_code == 403


@pytest.mark.parametrize("path", ADMIN_PAGES)
def test_admin_opens_every_page(client: TestClient, database: Database, path: str) -> None:
    as_admin(client, database)

    assert client.get(path).status_code == 200


def test_new_accounts_are_ordinary_users(client: TestClient, database: Database) -> None:
    register(client)

    assert database.fetch('SELECT role FROM "user"')[0]["role"] == "user"


def test_settings_page_shows_every_setting_with_its_default(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)

    values = form_values(client.get("/admin/settings").json())

    values.pop("csrf_token", None)
    assert values == {
        "report_threshold_recipe": "3",
        "report_threshold_post": "3",
        "report_threshold_comment": "3",
        "report_threshold_profile": "5",
        "ai_daily_limit_rub": "100",
        "sporty_max_kcal": "200",
        "sporty_max_carbs": "15",
        "sporty_min_protein": "10",
        "register_ip_attempts": "5",
        "login_ip_attempts": "20",
        "login_email_attempts": "5",
        "forgot_ip_attempts": "5",
        "forgot_email_attempts": "3",
        "resend_attempts": "3",
        "proposal_attempts": "20",
        "invite_attempts": "60",
        "invite_person_attempts": "3",
        "recipe_attempts": "20",
        "photo_attempts": "200",
        "like_attempts": "300",
        "follow_attempts": "100",
        "cooked_attempts": "60",
        "post_attempts": "20",
        "comment_attempts": "60",
        "avatar_attempts": "20",
        "feedback_attempts": "5",
        "feedback_ask_days": "30",
    }


def test_change_applies_without_restart_and_is_logged(
    client: TestClient, database: Database
) -> None:
    as_admin(client, database)

    assert save_settings(client, login_email_attempts="1").status_code == 303

    assert form_values(client.get("/admin/settings").json())["login_email_attempts"] == "1"
    assert audit(database) == [("setting.changed", "login_email_attempts", {"old": 5, "new": 1})]
    assert database.fetch("SELECT actor_id FROM audit_log")[0]["actor_id"] is not None
    logout(client)
    assert login(client, password="не тот пароль").status_code == 422
    assert login(client, password="не тот пароль").status_code == 429


def test_every_change_of_the_same_setting_is_kept(client: TestClient, database: Database) -> None:
    as_admin(client, database)

    save_settings(client, report_threshold_post="4")
    save_settings(client, report_threshold_post="3")

    assert [entry[2] for entry in audit(database)] == [
        {"old": 3, "new": 4},
        {"old": 4, "new": 3},
    ]


def test_saving_without_changes_logs_nothing(client: TestClient, database: Database) -> None:
    as_admin(client, database)

    assert save_settings(client).status_code == 303

    assert audit(database) == []


@pytest.mark.parametrize(
    "change",
    [
        {"report_threshold_recipe": "0"},
        {"report_threshold_recipe": "101"},
        {"report_threshold_recipe": "три"},
        {"report_threshold_recipe": ""},
        {"report_threshold_recipe": "9" * 5000},
    ],
)
def test_bad_value_changes_nothing(
    client: TestClient, database: Database, change: dict[str, str]
) -> None:
    as_admin(client, database)

    response = save_settings(client, ai_daily_limit_rub="7", **change)

    assert response.status_code == 422
    assert audit(database) == []
    assert database.fetch("SELECT 1 FROM site_setting") == []


@pytest.mark.parametrize("path", ["/admin/settings", "/admin/users"])
def test_admin_forms_need_the_csrf_token(client: TestClient, database: Database, path: str) -> None:
    as_admin(client, database)

    response = client.post(path, data={"email": "boss@example.com", "role": "user"})

    assert response.status_code == 403


def test_admin_assigns_a_role_that_works_at_once(client: TestClient, database: Database) -> None:
    sign_up(client, database, "cook@example.com")
    logout(client)
    as_admin(client, database)

    assert assign(client, " Cook@Example.com ", "admin").status_code == 303

    [entry] = audit(database)
    assert entry[0] == "user.role_changed"
    assert entry[2] == {"old": "user", "new": "admin"}
    assert "cook@" not in entry[1], "the log keeps ids, not addresses"
    logout(client)
    login(client, email="cook@example.com")
    assert client.get("/admin").status_code == 200


@pytest.mark.parametrize(
    ("email", "role", "message"),
    [
        ("nobody@example.com", "editor", "нет"),
        ("boss@example.com", "user", "самого себя"),
        ("boss@example.com", "owner", "Неизвестная роль"),
    ],
)
def test_bad_role_assignment_is_explained(
    client: TestClient, database: Database, email: str, role: str, message: str
) -> None:
    as_admin(client, database)

    response = assign(client, email, role)

    assert response.status_code == 422
    assert message in response.text
    assert database.fetch('SELECT role FROM "user"')[0]["role"] == "admin"
    assert audit(database) == []


def test_audit_page_shows_the_changes(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    save_settings(client, report_threshold_recipe="4")

    page = client.get("/admin/audit").text

    assert "report_threshold_recipe" in page
    assert "boss@example.com" in page


def test_first_admin_is_made_from_the_command_line(
    client: TestClient, database: Database, settings: Settings
) -> None:
    register(client)
    database.fetch('UPDATE "user" SET email_confirmed_at = now()')

    assert set_role.main(["cook@example.com", "admin"], settings) == 0

    assert client.get("/admin").status_code == 200
    [entry] = audit(database)
    assert entry[2] == {"old": "user", "new": "admin"}


@pytest.mark.parametrize("arguments", [["nobody@example.com", "admin"], ["a@b.ru", "owner"], []])
def test_command_line_refuses_bad_input(
    database: Database, settings: Settings, arguments: list[str]
) -> None:
    assert set_role.main(arguments, settings) != 0


def test_audit_and_staff_rows_are_given_as_lists(client: TestClient, database: Database) -> None:
    as_admin(client, database)
    save_settings(client, report_threshold_recipe="5")

    entries = client.get("/admin/audit").json()["entries"]
    staff = client.get("/admin/users").json()["staff"]

    assert entries and entries[0][1] == "boss@example.com" and entries[0][2] == "setting.changed"
    assert staff == [["boss@example.com", "admin"]]
