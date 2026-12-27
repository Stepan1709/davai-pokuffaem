"""Complaints about recipes, posts, comments and profiles."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts import models as accounts_models  # noqa: F401
from davai_pokuffaem.core.db import Base
from davai_pokuffaem.posts import models as post_models  # noqa: F401
from davai_pokuffaem.recipes import models as recipe_models  # noqa: F401
from davai_pokuffaem.snaps import models as snap_models  # noqa: F401
from davai_pokuffaem.talk import models as talk_models  # noqa: F401


class Report(Base):
    __tablename__ = "report"
    __table_args__ = (
        UniqueConstraint("recipe_id", "user_id"),
        UniqueConstraint("post_id", "user_id"),
        UniqueConstraint("profile_id", "user_id"),
        UniqueConstraint("comment_id", "user_id"),
        UniqueConstraint("snap_id", "user_id"),
        CheckConstraint(
            "num_nonnulls(recipe_id, post_id, profile_id, comment_id, snap_id) = 1",
            name="one_target",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Exactly one of these says what is reported.
    recipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE"), index=True
    )
    post_id: Mapped[int | None] = mapped_column(
        ForeignKey("post.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    comment_id: Mapped[int | None] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), index=True
    )
    snap_id: Mapped[int | None] = mapped_column(
        ForeignKey("snap.id", ondelete="CASCADE"), index=True
    )
    # Empty after the reporter deletes the account: the complaint still counts.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    # What is reported: "recipe", "post", "comment", "snap" or "profile", as the filled column says.
    target_type: Mapped[str] = mapped_column(String(16), server_default="recipe")
    reason_code: Mapped[str] = mapped_column(String(16))
    # What the reader added, up to 200 characters; may be empty.
    comment: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Set when a moderator has looked at the recipe; resolved complaints no longer count.
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
