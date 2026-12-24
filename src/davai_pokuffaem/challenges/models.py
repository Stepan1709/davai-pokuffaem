"""A challenge of the site and what each person did in it."""

from datetime import date, datetime

from sqlalchemy import ARRAY, DateTime, ForeignKey, Integer, String, false, func, text
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

_NONE = text("'{}'")


class Challenge(Base):
    """What to cook and until when. A recipe fits when it meets every condition given."""

    __tablename__ = "challenge"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(1000), server_default="")
    # The drawing on the badge.
    badge: Mapped[str] = mapped_column(String(16))
    # One goal for everyone together, instead of one for each.
    shared: Mapped[bool] = mapped_column(server_default=false())
    target: Mapped[int]
    # Both days belong to it, by the time of the site.
    starts: Mapped[date]
    ends: Mapped[date] = mapped_column(index=True)
    # with, without or only; empty when products do not matter. Lists without links to other
    # tables: a product deleted later is simply no longer met in recipes.
    mode: Mapped[str] = mapped_column(String(8), server_default="")
    product_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default=_NONE)
    tag_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default=_NONE)
    cuisine_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default=_NONE)
    dish_type_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default=_NONE)
    # Any of these in the title of the recipe.
    words: Mapped[list[str]] = mapped_column(ARRAY(String(50)), server_default=_NONE)
    # Counted for the last time after its end: from then on nothing changes.
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChallengeResult(Base):
    """How many dishes of a person count; there is no row without dishes."""

    __tablename__ = "challenge_result"

    challenge_id: Mapped[int] = mapped_column(
        ForeignKey("challenge.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    dishes: Mapped[int]
    # When the last of the dishes was added: of equals the earlier one is higher.
    reached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The goal is reached: the badge is theirs.
    done: Mapped[bool] = mapped_column(server_default=false())
    # They were told about the badge.
    told: Mapped[bool] = mapped_column(server_default=false())
