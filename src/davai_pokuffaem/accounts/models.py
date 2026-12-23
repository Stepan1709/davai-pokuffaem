"""Accounts, their sign-in identities and recorded consents."""

import secrets
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

# The drawn pictures a person may have instead of an uploaded one.
DEFAULT_AVATARS = 16


def any_avatar() -> int:
    """One of the drawn pictures at random, so that new people do not all look alike."""
    return secrets.randbelow(DEFAULT_AVATARS) + 1


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Optional: some sign-in providers give no address.
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    email_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Asked for the birthday set only; the year is not stored.
    birth_day: Mapped[int | None] = mapped_column(SmallInteger)
    birth_month: Mapped[int | None] = mapped_column(SmallInteger)
    # When the user was last asked for feedback.
    feedback_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    role: Mapped[str] = mapped_column(String(16), server_default="user")
    # The public face: a unique nickname (lower case, /u/<handle>), a name and a few words.
    handle: Mapped[str] = mapped_column(String(30), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(50))
    bio: Mapped[str | None] = mapped_column(String(300))
    # An uploaded picture, or one of the drawn ones (1-16) when there is none.
    avatar_key: Mapped[str | None] = mapped_column(String(32))
    default_avatar: Mapped[int] = mapped_column(
        SmallInteger, default=any_avatar, server_default="1"
    )
    # A closed profile shows its posts and lists to approved followers only.
    closed: Mapped[bool] = mapped_column(server_default=false())
    # Hidden after reports: only the nickname is shown until a moderator decides.
    hidden: Mapped[bool] = mapped_column(server_default=false())


class AuthIdentity(Base):
    __tablename__ = "auth_identity"
    __table_args__ = (UniqueConstraint("provider", "subject"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(254))
    # Password hash; providers that check identity themselves leave it empty.
    secret_hash: Mapped[str | None] = mapped_column(String(255))


class OneTimeToken(Base):
    __tablename__ = "one_time_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(32))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Consent(Base):
    __tablename__ = "consent"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    version: Mapped[str] = mapped_column(String(32))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Withdrawn: the data it covered is deleted, a new consent is needed to keep it again.
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
