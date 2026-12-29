"""How many new dishes a person means to cook in a year. The dishes are counted when asked."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, SmallInteger, false, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class YearGoal(Base):
    __tablename__ = "year_goal"
    __table_args__ = (CheckConstraint("target BETWEEN 1 AND 1000", name="target"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    year: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    target: Mapped[int] = mapped_column(SmallInteger)
    # The plan goes from here: the day the number was set or changed and what there was by then.
    since: Mapped[date]
    base: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    # Nobody but the person sees it.
    hidden: Mapped[bool] = mapped_column(server_default=false())
    # Said already, once for each number: halfway and there.
    told_half: Mapped[bool] = mapped_column(server_default=false())
    told_done: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
