"""The two streaks of one person."""

from datetime import date

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class CookingStreak(Base):
    """Weeks in a row with something cooked, up to and with counted_week (a Monday)."""

    __tablename__ = "cooking_streak"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    length: Mapped[int] = mapped_column(server_default="0")
    # Never falls, so the badges that come from it stay.
    best: Mapped[int] = mapped_column(server_default="0")
    counted_week: Mapped[date]
    frozen_week: Mapped[date | None]
    # The highest badge they were told about.
    told: Mapped[int] = mapped_column(server_default="0")


class VisitStreak(Base):
    """Days in a row on the site; its owner alone sees it."""

    __tablename__ = "visit_streak"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    length: Mapped[int] = mapped_column(server_default="1")
    best: Mapped[int] = mapped_column(server_default="1")
    last_day: Mapped[date]
    # The last missed day that was forgiven.
    forgiven: Mapped[date | None]
