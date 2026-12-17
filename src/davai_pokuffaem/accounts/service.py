"""Registration and password sign-in. Knows nothing about HTTP."""

import asyncio
import re

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import AuthIdentity, Consent, User

EMAIL_PROVIDER = "email"
POLICY_CONSENT = "privacy_policy"
# Change together with the text of the policy page.
POLICY_VERSION = "draft-2026-12"

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
COMMON_PASSWORDS = frozenset(
    {"password", "password1", "qwertyui", "qwerty123", "1q2w3e4r", "iloveyou", "йцукенгш"}
)
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

hasher = PasswordHasher()
# Verified when the e-mail is unknown, so that both failures take the same time.
_DUMMY_HASH = hasher.hash("no such account")


class RegistrationError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _is_email(email: str) -> bool:
    # isprintable keeps out control characters, which PostgreSQL refuses to store.
    return len(email) <= 254 and email.isprintable() and bool(EMAIL_PATTERN.fullmatch(email))


def _password_error(password: str, email: str) -> str | None:
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Пароль должен быть не длиннее {MAX_PASSWORD_LENGTH} символов."
    lowered = password.lower()
    if (
        password.isdigit()
        or len(set(password)) == 1
        or lowered in COMMON_PASSWORDS
        or lowered in (email, email.partition("@")[0])
    ):
        return "Этот пароль слишком простой, придумайте другой."
    return None


async def register(db: AsyncSession, email: str, password: str, consent: bool) -> User:
    email = normalize_email(email)
    errors: dict[str, str] = {}
    if not _is_email(email):
        errors["email"] = "Проверьте адрес почты."
    if password_error := _password_error(password, email):
        errors["password"] = password_error
    if not consent:
        errors["consent"] = "Нужно согласие с политикой обработки персональных данных."
    if errors:
        raise RegistrationError(errors)

    password_hash = await asyncio.to_thread(hasher.hash, password)
    taken = RegistrationError({"email": "Эта почта уже зарегистрирована."})
    if await db.scalar(select(User.id).where(User.email == email)):
        raise taken
    user = User(email=email)
    db.add(user)
    try:
        await db.flush()
        db.add(
            AuthIdentity(
                user_id=user.id, provider=EMAIL_PROVIDER, subject=email, secret_hash=password_hash
            )
        )
        db.add(Consent(user_id=user.id, kind=POLICY_CONSENT, version=POLICY_VERSION))
        await db.commit()
    except IntegrityError as error:
        # The same address was registered between the check and the insert.
        raise taken from error
    return user


async def authenticate(db: AsyncSession, email: str, password: str) -> int | None:
    """Return the user id, or None without saying which part was wrong."""
    email = normalize_email(email)
    identity = None
    if _is_email(email):
        identity = await db.scalar(
            select(AuthIdentity).where(
                AuthIdentity.provider == EMAIL_PROVIDER, AuthIdentity.subject == email
            )
        )
    stored = identity.secret_hash if identity else None
    try:
        await asyncio.to_thread(hasher.verify, stored or _DUMMY_HASH, password)
    except VerifyMismatchError:
        return None
    return identity.user_id if identity and stored else None
