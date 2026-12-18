"""Complaints about published recipes."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts import models as accounts_models  # noqa: F401
from davai_pokuffaem.core.db import Base
from davai_pokuffaem.recipes import models as recipe_models  # noqa: F401


class Report(Base):
    __tablename__ = "report"
    __table_args__ = (UniqueConstraint("recipe_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
    # Empty after the reporter deletes the account: the complaint still counts.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Set when a moderator has looked at the recipe; resolved complaints no longer count.
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
