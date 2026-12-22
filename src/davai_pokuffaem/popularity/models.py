"""Views by the hour, for the trend of the last two days."""

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class ViewHour(Base):
    __tablename__ = "view_hour"

    # "recipe" or "post"; no foreign key: the rows live two days and serve one sum.
    target_type: Mapped[str] = mapped_column(String(8), primary_key=True)
    target_id: Mapped[int] = mapped_column(primary_key=True)
    hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, index=True)
    views: Mapped[int]
