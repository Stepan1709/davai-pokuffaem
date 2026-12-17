"""Single-use links sent by e-mail. Only hashes of the tokens are stored."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, and_, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import OneTimeToken

CONFIRM_EMAIL = "confirm_email"
RESET_PASSWORD = "reset_password"  # noqa: S105 - a purpose name, not a password
LIFETIME = {CONFIRM_EMAIL: timedelta(days=3), RESET_PASSWORD: timedelta(hours=1)}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _usable(token: str, purpose: str) -> ColumnElement[bool]:
    return and_(
        OneTimeToken.token_hash == _hash(token),
        OneTimeToken.purpose == purpose,
        OneTimeToken.used_at.is_(None),
        OneTimeToken.expires_at > func.now(),
    )


async def revoke(db: AsyncSession, user_id: int, purpose: str) -> None:
    await db.execute(
        delete(OneTimeToken).where(OneTimeToken.user_id == user_id, OneTimeToken.purpose == purpose)
    )


async def issue(db: AsyncSession, user_id: int, purpose: str) -> str:
    """Create a token, replacing the earlier ones of the same purpose."""
    await revoke(db, user_id, purpose)
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + LIFETIME[purpose]
    db.add(
        OneTimeToken(
            user_id=user_id, purpose=purpose, token_hash=_hash(token), expires_at=expires_at
        )
    )
    return token


async def owner(db: AsyncSession, token: str, purpose: str) -> int | None:
    return await db.scalar(select(OneTimeToken.user_id).where(_usable(token, purpose)))


async def consume(db: AsyncSession, token: str, purpose: str) -> int | None:
    """Mark the token used; of two simultaneous requests only one gets the user id."""
    return await db.scalar(
        update(OneTimeToken)
        .where(_usable(token, purpose))
        .values(used_at=func.now())
        .returning(OneTimeToken.user_id)
    )
