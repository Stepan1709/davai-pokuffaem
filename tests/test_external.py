"""Providers of external sign-in: the checks that need neither a browser nor a real server."""

import asyncio
import hashlib
import hmac
import time
from urllib.parse import parse_qs, urlparse

import pytest
from pydantic import SecretStr

from davai_pokuffaem.accounts import external
from davai_pokuffaem.settings import Settings

TOKEN = "123456:bot-token"


class Request:
    def __init__(self, **query: str) -> None:
        self.query_params = query


class FakeHttp:
    """Answers like the server of a provider and remembers what it was asked."""

    def __init__(self, answers: dict[str, dict]) -> None:  # type: ignore[type-arg]
        self.answers = answers
        self.asked: list[tuple[str, dict, dict]] = []  # type: ignore[type-arg]

    async def post_form(self, url, data, headers=None):  # type: ignore[no-untyped-def]
        self.asked.append((url, data, headers or {}))
        return self.answers[url]

    async def get_json(self, url, headers=None):  # type: ignore[no-untyped-def]
        self.asked.append((url, {}, headers or {}))
        return self.answers[url]


def pending(provider: str, verifier: str = "v" * 50) -> external.Pending:
    return external.Pending(provider, external.LOGIN, None, True, verifier)


def run(coroutine):  # type: ignore[no-untyped-def]
    return asyncio.run(coroutine)


def signed(fields: dict[str, str], token: str = TOKEN) -> dict[str, str]:
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    key = hashlib.sha256(token.encode()).digest()
    return fields | {"hash": hmac.new(key, check.encode(), hashlib.sha256).hexdigest()}


def telegram() -> external.Telegram:
    return external.Telegram("davai_bot", SecretStr(TOKEN))


def widget(**changes: str) -> dict[str, str]:
    fields = {"id": "777", "first_name": "Аня", "auth_date": str(int(time.time()))}
    return signed(fields | changes)


def test_providers_without_keys_do_not_work() -> None:
    assert external.build(Settings(app_env="dev")) == {}
    configured = external.build(
        Settings(
            app_env="dev",
            yandex_client_id="id",
            yandex_client_secret=SecretStr("s"),
            telegram_bot_username="davai_bot",
            telegram_bot_token=SecretStr(TOKEN),
        )
    )
    assert list(configured) == ["yandex", "telegram"]
    # The buttons keep their places, whichever of them work.
    assert [(o.name, o.ready) for o in external.offered(configured)] == [
        ("yandex", True),
        ("vk", False),
        ("telegram", True),
    ]
    assert list(external.build(Settings(app_env="test"))) == ["fake"]


def test_telegram_accepts_only_a_signed_recent_login() -> None:
    who = run(telegram().finish(Request(state="s", **widget()), pending("telegram")))

    assert (who.provider, who.subject, who.email) == ("telegram", "777", None)


@pytest.mark.parametrize(
    "tamper",
    [
        lambda q: q | {"id": "888"},
        lambda q: {k: v for k, v in q.items() if k != "hash"},
        lambda q: q | {"hash": "0" * 64},
        lambda q: signed({"id": "777", "auth_date": str(int(time.time()) - 7 * 86400)}),
        lambda q: signed({"id": "777", "auth_date": str(int(time.time()))}, token="1:other"),
        lambda q: q | {"auth_date": "soon"},
    ],
)
def test_telegram_refuses_forged_or_old_data(tamper) -> None:  # type: ignore[no-untyped-def]
    query = tamper(widget())

    with pytest.raises(external.ProviderError):
        run(telegram().finish(Request(state="s", **query), pending("telegram")))


def test_yandex_exchanges_the_code_and_reads_the_user() -> None:
    http = FakeHttp(
        {
            "https://oauth.yandex.ru/token": {"access_token": "tok"},
            "https://login.yandex.ru/info?format=json": {
                "id": "42",
                "default_email": "Me@Yandex.ru",
            },
        }
    )
    yandex = external.Yandex("id", SecretStr("secret"), "https://site/cb", http)

    who = run(yandex.finish(Request(code="c", state="s"), pending("yandex")))

    assert (who.subject, who.email, who.email_verified) == ("42", "me@yandex.ru", True)
    _, data, _ = http.asked[0]
    assert data["code"] == "c" and data["client_secret"] == "secret"
    assert http.asked[1][2] == {"Authorization": "OAuth tok"}
    start = urlparse(yandex.authorize_url("st", "v" * 50))
    assert start.netloc == "oauth.yandex.ru" and parse_qs(start.query)["state"] == ["st"]


def test_vk_uses_pkce_and_never_trusts_its_email() -> None:
    http = FakeHttp(
        {
            "https://id.vk.ru/oauth2/auth": {"access_token": "tok", "user_id": "55"},
            "https://id.vk.ru/oauth2/user_info": {"user": {"user_id": "55", "email": "a@b.ru"}},
        }
    )
    vk = external.Vk("app", SecretStr("service"), "https://site/cb", http)

    who = run(vk.finish(Request(code="c", state="s", device_id="d"), pending("vk")))

    assert (who.subject, who.email) == ("55", None)
    _, data, _ = http.asked[0]
    assert data["code_verifier"] == "v" * 50 and data["device_id"] == "d"
    assert data["service_token"] == "service"
    query = parse_qs(urlparse(vk.authorize_url("st", "v" * 50)).query)
    assert query["code_challenge_method"] == ["S256"] and "code_challenge" in query
    assert "v" * 50 not in query["code_challenge"]


def test_a_provider_that_gives_no_user_is_an_error() -> None:
    http = FakeHttp({"https://oauth.yandex.ru/token": {"error": "invalid_grant"}})
    yandex = external.Yandex("id", SecretStr("secret"), "https://site/cb", http)

    with pytest.raises(external.ProviderError):
        run(yandex.finish(Request(code="bad", state="s"), pending("yandex")))
    with pytest.raises(external.ProviderError):
        run(yandex.finish(Request(state="s"), pending("yandex")))
