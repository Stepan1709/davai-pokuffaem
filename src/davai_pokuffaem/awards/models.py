"""Which level of which award a person has reached."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class Award(Base):
    """One row for an award of a person; its level only grows."""

    __tablename__ = "award"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    # One of awards.service.AWARDS.
    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    level: Mapped[int] = mapped_column(SmallInteger)
    reached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
