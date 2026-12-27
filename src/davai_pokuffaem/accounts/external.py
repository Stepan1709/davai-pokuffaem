"""Sign-in through other services: Yandex ID, VK ID, Telegram.

A provider is one class with the same few methods, so a new way to sign in needs no change in
the user model. A provider without keys in the settings has a button that says it does not work yet.
"""

import base64
import hashlib
import hmac
import secrets
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlencode

from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import SecretStr

from davai_pokuffaem.core.http import Http, HttpError, UrllibHttp
from davai_pokuffaem.settings import Settings

LOGIN = "login"
LINK = "link"
CALLBACK = "/auth/external/{}/callback"
MAX_AGE_SECONDS = 3600


class ProviderError(Exception):
    """The provider did not confirm who the person is."""


@dataclass(frozen=True)
class Pending:
    """What the site remembers between sending a person away and their return."""

    provider: str
    mode: str
    user_id: int | None
    consent: bool
    verifier: str
    # The browser that started it: another one cannot finish it.
    session_id: str = ""


@dataclass(frozen=True)
class ExternalIdentity:
    provider: str
    subject: str
    # Only an address that the provider itself confirmed.
    email: str | None = None
    email_verified: bool = False
    # A name the service knows, to suggest a nickname from.
    name: str | None = None


class Query(Protocol):
    @property
    def query_params(self) -> Mapping[str, str]: ...


class Provider(Protocol):
    name: str
    title: str

    def start(self, state: str, verifier: str) -> Response: ...

    async def finish(self, request: Query, pending: Pending) -> ExternalIdentity: ...


def challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def new_verifier() -> str:
    return secrets.token_urlsafe(48)


class Yandex:
    name = "yandex"
    title = "Яндекс ID"

    def __init__(
        self, client_id: str, secret: SecretStr, redirect_uri: str, http: Http | None = None
    ) -> None:
        self._id, self._secret, self._redirect = client_id, secret, redirect_uri
        self._http = http or UrllibHttp()

    def authorize_url(self, state: str, verifier: str) -> str:
        query = {
            "response_type": "code",
            "client_id": self._id,
            "redirect_uri": self._redirect,
            "state": state,
            "scope": "login:email",
        }
        return "https://oauth.yandex.ru/authorize?" + urlencode(query)

    def start(self, state: str, verifier: str) -> Response:
        return RedirectResponse(self.authorize_url(state, verifier), 303)

    async def finish(self, request: Query, pending: Pending) -> ExternalIdentity:
        code = request.query_params.get("code", "")
        if not code:
            raise ProviderError("no code")
        try:
            token = await self._http.post_form(
                "https://oauth.yandex.ru/token",
                {
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": self._id,
                    "client_secret": self._secret.get_secret_value(),
                },
            )
            access = token.get("access_token")
            if not isinstance(access, str) or not access:
                raise ProviderError("no token")
            info = await self._http.get_json(
                "https://login.yandex.ru/info?format=json",
                {"Authorization": f"OAuth {access}"},
            )
        except HttpError as error:
            raise ProviderError(str(error)) from error
        subject = info.get("id")
        if not isinstance(subject, str) or not subject:
            raise ProviderError("no user")
        email = info.get("default_email")
        login = info.get("login")
        name = login if isinstance(login, str) else None
        if isinstance(email, str) and "@" in email:
            return ExternalIdentity(self.name, subject, email.strip().lower(), True, name)
        return ExternalIdentity(self.name, subject, name=name)


class Vk:
    """VK ID: authorization code with PKCE; a confidential app also sends its service key."""

    name = "vk"
    title = "VK ID"

    def __init__(
        self, client_id: str, service_token: SecretStr, redirect_uri: str, http: Http | None = None
    ) -> None:
        self._id, self._service, self._redirect = client_id, service_token, redirect_uri
        self._http = http or UrllibHttp()

    def authorize_url(self, state: str, verifier: str) -> str:
        query = {
            "response_type": "code",
            "client_id": self._id,
            "redirect_uri": self._redirect,
            "state": state,
            "code_challenge": challenge(verifier),
            "code_challenge_method": "S256",
        }
        return "https://id.vk.ru/authorize?" + urlencode(query)

    def start(self, state: str, verifier: str) -> Response:
        return RedirectResponse(self.authorize_url(state, verifier), 303)

    async def finish(self, request: Query, pending: Pending) -> ExternalIdentity:
        code = request.query_params.get("code", "")
        device = request.query_params.get("device_id", "")
        state = request.query_params.get("state", "")
        if not code or not device:
            raise ProviderError("no code")
        try:
            token = await self._http.post_form(
                "https://id.vk.ru/oauth2/auth",
                {
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": pending.verifier,
                    "redirect_uri": self._redirect,
                    "client_id": self._id,
                    "device_id": device,
                    "state": state,
                    "service_token": self._service.get_secret_value(),
                },
            )
            access = token.get("access_token")
            if not isinstance(access, str) or not access:
                raise ProviderError("no token")
            info = await self._http.post_form(
                "https://id.vk.ru/oauth2/user_info", {"access_token": access, "client_id": self._id}
            )
        except HttpError as error:
            raise ProviderError(str(error)) from error
        user = info.get("user")
        subject = user.get("user_id") if isinstance(user, dict) else None
        if subject is None or not str(subject):
            raise ProviderError("no user")
        # VK does not say whether an address is confirmed, so it is not used.
        return ExternalIdentity(self.name, str(subject))


class Telegram:
    """The Telegram login widget: the answer is signed with a key made from the bot token."""

    name = "telegram"
    title = "Telegram"
    FIELDS = ("id", "first_name", "last_name", "username", "photo_url", "auth_date")

    def __init__(self, bot: str, token: SecretStr) -> None:
        self._bot, self._token = bot, token

    def start(self, state: str, verifier: str) -> Response:
        """The site draws the button itself from these two values."""
        auth_url = CALLBACK.format(self.name) + "?" + urlencode({"state": state})
        return JSONResponse({"widget": {"bot": self._bot, "auth_url": auth_url}})

    async def finish(self, request: Query, pending: Pending) -> ExternalIdentity:
        query = request.query_params
        given = query.get("hash", "")
        # Only the fields that Telegram signs; the state is ours.
        fields = {key: query[key] for key in self.FIELDS if key in query}
        check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
        key = hashlib.sha256(self._token.get_secret_value().encode()).digest()
        wanted = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
        if not given or not hmac.compare_digest(given, wanted):
            raise ProviderError("bad signature")
        try:
            age = time.time() - int(fields["auth_date"])
        except (KeyError, ValueError) as error:
            raise ProviderError("bad date") from error
        if not 0 <= age <= MAX_AGE_SECONDS or not fields.get("id"):
            raise ProviderError("old login")
        return ExternalIdentity(self.name, fields["id"], name=fields.get("username"))


class Fake:
    """For tests only: the person comes back with the subject in the address."""

    name = "fake"
    title = "Тестовый вход"

    def start(self, state: str, verifier: str) -> Response:
        return RedirectResponse(CALLBACK.format(self.name) + "?" + urlencode({"state": state}), 303)

    async def finish(self, request: Query, pending: Pending) -> ExternalIdentity:
        subject = request.query_params.get("subject", "")
        if not subject:
            raise ProviderError("no subject")
        email = request.query_params.get("email", "") or None
        verified = request.query_params.get("email_verified") == "1"
        name = request.query_params.get("name") or None
        return ExternalIdentity(self.name, subject, email, verified, name)


# Every service the site is made for, in the order of the buttons.
SERVICES = {p.name: p.title for p in (Yandex, Vk, Telegram)}


@dataclass(frozen=True)
class Offer:
    """A button: a service whose keys are not there yet has one too, and says so when pressed."""

    name: str
    title: str
    ready: bool


def offered(providers: Mapping[str, Provider]) -> list[Offer]:
    titles = SERVICES | {p.name: p.title for p in providers.values()}
    return [Offer(name, title, name in providers) for name, title in titles.items()]


def build(settings: Settings) -> dict[str, Provider]:
    """The providers that have their keys; the others are shown as not working yet."""
    base = settings.public_url.rstrip("/")
    found: dict[str, Provider] = {}
    if settings.yandex_client_id and settings.yandex_client_secret.get_secret_value():
        found["yandex"] = Yandex(
            settings.yandex_client_id,
            settings.yandex_client_secret,
            base + CALLBACK.format("yandex"),
        )
    if settings.vk_client_id and settings.vk_service_token.get_secret_value():
        found["vk"] = Vk(
            settings.vk_client_id, settings.vk_service_token, base + CALLBACK.format("vk")
        )
    if settings.telegram_bot_username and settings.telegram_bot_token.get_secret_value():
        found["telegram"] = Telegram(settings.telegram_bot_username, settings.telegram_bot_token)
    if settings.app_env == "test":
        found["fake"] = Fake()
    return found
