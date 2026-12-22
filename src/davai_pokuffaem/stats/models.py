"""Views of an author's recipes and posts by the day.

Only views need it: followers, likes and comments carry their own dates.
"""

from datetime import date

from sqlalchemy import Date, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts import models as accounts_models  # noqa: F401
from davai_pokuffaem.core.db import Base


class AuthorDay(Base):
    __tablename__ = "author_day"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    # The day in the site's time zone.
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    views: Mapped[int] = mapped_column(server_default="0")
