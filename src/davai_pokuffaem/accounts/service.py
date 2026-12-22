"""Registration and password sign-in. Knows nothing about HTTP."""

import asyncio
import re
from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import emails, tokens
from davai_pokuffaem.accounts.models import AuthIdentity, Consent, User
from davai_pokuffaem.people import handles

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


class LinkError(Exception):
    """The link is wrong, expired or already used."""


class WeakPasswordError(Exception):
    pass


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
    user = User(email=email, handle=await handles.free(db, email))
    db.add(user)
    try:
        await db.flush()
        db.add(
            AuthIdentity(
                user_id=user.id, provider=EMAIL_PROVIDER, subject=email, secret_hash=password_hash
            )
        )
        db.add(Consent(user_id=user.id, kind=POLICY_CONSENT, version=POLICY_VERSION))
        await emails.enqueue(db, user.id, tokens.CONFIRM_EMAIL)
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


async def request_confirmation(db: AsyncSession, user_id: int) -> None:
    await emails.enqueue(db, user_id, tokens.CONFIRM_EMAIL)
    await db.commit()


async def confirm_email(db: AsyncSession, token: str) -> None:
    user_id = await tokens.consume(db, token, tokens.CONFIRM_EMAIL)
    if user_id is None:
        raise LinkError
    await db.execute(update(User).where(User.id == user_id).values(email_confirmed_at=func.now()))
    await db.commit()


async def request_password_reset(db: AsyncSession, email: str) -> None:
    """Queue a letter if the address is known; the caller must not reveal which it was."""
    email = normalize_email(email)
    if not _is_email(email):
        return
    user_id = await db.scalar(select(User.id).where(User.email == email))
    if user_id is not None:
        await emails.enqueue(db, user_id, tokens.RESET_PASSWORD)
        await db.commit()


async def reset_password(db: AsyncSession, token: str, password: str) -> User:
    user_id = await tokens.owner(db, token, tokens.RESET_PASSWORD)
    user = await db.get(User, user_id) if user_id is not None else None
    if user is None or user.email is None:
        raise LinkError
    # Checked before the token is used up, so that a weak password can be corrected.
    if error := _password_error(password, user.email):
        raise WeakPasswordError(error)
    password_hash = await asyncio.to_thread(hasher.hash, password)
    if await tokens.consume(db, token, tokens.RESET_PASSWORD) is None:
        raise LinkError
    identity = await db.scalar(
        select(AuthIdentity).where(
            AuthIdentity.user_id == user.id, AuthIdentity.provider == EMAIL_PROVIDER
        )
    )
    if identity is None:
        identity = AuthIdentity(user_id=user.id, provider=EMAIL_PROVIDER, subject=user.email)
        db.add(identity)
    identity.secret_hash = password_hash
    # The link came to their mailbox, so the address is theirs.
    user.email_confirmed_at = user.email_confirmed_at or datetime.now(UTC)
    await tokens.revoke(db, user.id, tokens.CONFIRM_EMAIL)
    await db.commit()
    return user
