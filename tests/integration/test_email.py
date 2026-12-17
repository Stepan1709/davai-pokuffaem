import asyncio
import re
from dataclasses import dataclass

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem import worker
from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.core import mail, queue
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import PASSWORD, csrf_token, is_logged_in, login, logout, register

pytestmark = pytest.mark.integration

NEW_PASSWORD = "щи-да-каша-пища-8"


@dataclass
class Mail:
    to: str
    subject: str
    body: str

    @property
    def link(self) -> str:
        match = re.search(r"http://localhost:8000(\S+)", self.body)
        assert match
        return match.group(1)

    @property
    def token(self) -> str:
        return self.link.partition("token=")[2]


class Outbox:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mails: list[Mail] = []

    async def send(self, settings: Settings, to: str, subject: str, body: str) -> None:
        self.mails.append(Mail(to, subject, body))

    def deliver(self) -> list[Mail]:
        """Do what the worker process does, until the queue is empty."""

        async def drain() -> None:
            engine = create_async_engine(self.settings.database_url.get_secret_value())
            try:
                sessions = async_sessionmaker(engine, expire_on_commit=False)
                handlers = worker.handlers(self.settings, sessions)
                while await queue.run_once(sessions, handlers):
                    pass
            finally:
                await engine.dispose()

        asyncio.run(drain())
        delivered, self.mails = self.mails, []
        return delivered


@pytest.fixture
def outbox(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Outbox:
    outbox = Outbox(settings)
    monkeypatch.setattr(mail, "send_mail", outbox.send)
    return outbox


def submit(client: TestClient, path: str, token_page: str | None = None, **data: str):  # type: ignore[no-untyped-def]
    data["csrf_token"] = csrf_token(client, token_page or path)
    return client.post(path, data=data, follow_redirects=False)


def confirm(client: TestClient, message: Mail):  # type: ignore[no-untyped-def]
    return submit(client, "/auth/confirm", token_page=message.link, token=message.token)


def ask_reset(client: TestClient, email: str = "cook@example.com"):  # type: ignore[no-untyped-def]
    return submit(client, "/auth/forgot", email=email)


def reset(client: TestClient, message: Mail, password: str = NEW_PASSWORD):  # type: ignore[no-untyped-def]
    return submit(
        client, "/auth/reset", token_page=message.link, token=message.token, password=password
    )


def confirmed(database: Database) -> bool:
    return database.fetch('SELECT email_confirmed_at FROM "user"')[0][0] is not None


def test_registration_sends_a_confirmation_link_that_confirms_once(
    client: TestClient, database: Database, outbox: Outbox
) -> None:
    assert register(client).headers["location"] == "/auth/pending"
    [message] = outbox.deliver()
    assert message.to == "cook@example.com"

    client.get(message.link)
    assert not confirmed(database), "opening the link alone must not confirm: scanners do that"
    assert confirm(client, message).status_code == 303
    assert confirmed(database)
    assert confirm(client, message).status_code == 422


def test_neither_jobs_nor_tokens_store_the_secret(
    client: TestClient, database: Database, outbox: Outbox
) -> None:
    register(client)
    [job] = database.fetch("SELECT payload::text AS payload, dedup_key FROM job")
    assert "cook@example.com" not in job["payload"] + job["dedup_key"]

    [message] = outbox.deliver()

    [row] = database.fetch("SELECT token_hash FROM one_time_token")
    assert row["token_hash"] != message.token


def test_expired_confirmation_link_is_rejected(
    client: TestClient, database: Database, outbox: Outbox
) -> None:
    register(client)
    [message] = outbox.deliver()
    database.fetch("UPDATE one_time_token SET expires_at = now() - interval '1 second'")

    assert confirm(client, message).status_code == 422
    assert not confirmed(database)


def test_resend_replaces_the_previous_link(
    client: TestClient, database: Database, outbox: Outbox
) -> None:
    register(client)
    [first] = outbox.deliver()

    assert submit(client, "/auth/resend", token_page="/auth/pending").status_code == 303
    [second] = outbox.deliver()

    assert confirm(client, first).status_code == 422
    assert confirm(client, second).status_code == 303


def test_resend_needs_sign_in(client: TestClient, outbox: Outbox) -> None:
    response = submit(client, "/auth/resend", token_page="/auth/login")

    assert response.status_code == 403
    assert outbox.deliver() == []


def test_resend_is_limited(client: TestClient, outbox: Outbox) -> None:
    register(client)
    for _ in range(3):
        assert submit(client, "/auth/resend", token_page="/auth/pending").status_code == 303

    response = submit(client, "/auth/resend", token_page="/auth/pending")

    assert response.status_code == 429
    assert "retry-after" in response.headers


def test_unconfirmed_user_has_only_guest_rights(
    client: TestClient, database: Database, outbox: Outbox
) -> None:
    client.app.add_api_route(  # type: ignore[attr-defined]
        "/members", lambda: "in", dependencies=[Depends(require_confirmed)]
    )
    assert client.get("/members").status_code == 403

    register(client)
    refused = client.get("/members")
    assert refused.status_code == 403
    assert "Подтвердите почту" in refused.text

    confirm(client, outbox.deliver()[0])
    assert client.get("/members").status_code == 200


def test_forgotten_password_can_be_replaced_once(
    client: TestClient, database: Database, outbox: Outbox
) -> None:
    register(client)
    outbox.deliver()
    logout(client)

    ask_reset(client, "  Cook@Example.com")
    [message] = outbox.deliver()

    assert reset(client, message).headers["location"] == "/auth/login?reset=1"
    assert "Пароль изменён" in client.get("/auth/login?reset=1").text
    assert login(client, password=PASSWORD).status_code == 422
    assert login(client, password=NEW_PASSWORD).status_code == 303
    assert confirmed(database), "the link proves that the mailbox is theirs"
    assert reset(client, message, "ещё-один-пароль-9").status_code == 422


def test_weak_new_password_does_not_use_up_the_link(client: TestClient, outbox: Outbox) -> None:
    register(client)
    outbox.deliver()
    ask_reset(client)
    [message] = outbox.deliver()

    weak = reset(client, message, "123")

    assert weak.status_code == 422
    assert "не короче 8" in weak.text
    assert reset(client, message).status_code == 303


def test_expired_reset_link_is_rejected(
    client: TestClient, database: Database, outbox: Outbox
) -> None:
    register(client)
    outbox.deliver()
    ask_reset(client)
    [message] = outbox.deliver()
    database.fetch("UPDATE one_time_token SET expires_at = now() - interval '1 second'")

    assert reset(client, message).status_code == 422


def test_confirmation_token_cannot_reset_the_password(client: TestClient, outbox: Outbox) -> None:
    register(client)
    [message] = outbox.deliver()

    response = submit(
        client,
        "/auth/reset",
        token_page="/auth/login",
        token=message.token,
        password=NEW_PASSWORD,
    )

    assert response.status_code == 422


def test_reset_signs_out_every_device_and_lifts_the_login_limit(
    client: TestClient, outbox: Outbox
) -> None:
    register(client)
    outbox.deliver()
    other_device = client.cookies["session"]
    client.cookies.clear()
    for _ in range(5):
        login(client, password="не тот пароль")
    ask_reset(client)

    reset(client, outbox.deliver()[0])

    assert login(client, password=NEW_PASSWORD).status_code == 303
    client.cookies.clear()
    client.cookies.set("session", other_device)
    assert not is_logged_in(client)


def test_forgot_answers_the_same_for_unknown_email(client: TestClient, outbox: Outbox) -> None:
    register(client)
    outbox.deliver()

    known = ask_reset(client)
    unknown = ask_reset(client, "nobody@example.com")

    assert (known.status_code, known.headers["location"]) == (
        unknown.status_code,
        unknown.headers["location"],
    )
    assert [message.to for message in outbox.deliver()] == ["cook@example.com"]


def test_password_recovery_is_limited(client: TestClient, outbox: Outbox) -> None:
    for _ in range(3):
        assert ask_reset(client).status_code == 303

    response = ask_reset(client)

    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


@pytest.mark.parametrize("path", ["/auth/confirm?token=x", "/auth/reset?token=x"])
def test_pages_with_a_token_do_not_leak_it_in_referrer(client: TestClient, path: str) -> None:
    assert client.get(path).headers["referrer-policy"] == "no-referrer"
