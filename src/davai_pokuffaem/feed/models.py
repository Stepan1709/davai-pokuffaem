"""What a person has seen in the feed, kept for two weeks."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts import models as accounts_models  # noqa: F401
from davai_pokuffaem.core.db import Base


class FeedSeen(Base):
    __tablename__ = "feed_seen"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    # "post" or "recipe": rows live two weeks, so no foreign key to either.
    target_type: Mapped[str] = mapped_column(String(8), primary_key=True)
    target_id: Mapped[int] = mapped_column(primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
