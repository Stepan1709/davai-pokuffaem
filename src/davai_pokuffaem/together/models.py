"""A streak of two people, and the badges it has brought each of them."""

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

INVITED = "invited"
ACTIVE = "active"
ENDED = "ended"


class Streak(Base):
    """Weeks are named by their Mondays, in the time of the site."""

    __tablename__ = "streak"
    __table_args__ = (
        CheckConstraint("first_id <> second_id", name="not_self"),
        # Two people have one streak at a time, whoever asked.
        Index(
            "uq_streak_pair",
            text("least(first_id, second_id)"),
            text("greatest(first_id, second_id)"),
            unique=True,
            postgresql_where=text("status <> 'ended'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The one who asked.
    first_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    second_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(8), server_default=INVITED)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Weeks in a row up to and with counted_week; the week that goes on is added when shown.
    length: Mapped[int] = mapped_column(server_default="0")
    best: Mapped[int] = mapped_column(server_default="0")
    counted_week: Mapped[date | None]
    # The last week that was let off, or the next one that will be.
    frozen_week: Mapped[date | None]
    # The weeks each was last reminded in, and last cheered the other up.
    first_reminded: Mapped[date | None]
    second_reminded: Mapped[date | None]
    first_cheered: Mapped[date | None]
    second_cheered: Mapped[date | None]


class StreakBadge(Base):
    """Kept by each of the two for good, even when the other has left."""

    __tablename__ = "streak_badge"
    __table_args__ = (UniqueConstraint("user_id", "partner_id", "weeks"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    partner_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), index=True
    )
    weeks: Mapped[int]
    reached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
