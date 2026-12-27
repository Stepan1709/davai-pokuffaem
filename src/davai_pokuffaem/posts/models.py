"""A post of a person and its photos."""

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class Post(Base):
    __tablename__ = "post"
    __table_args__ = (
        Index("ix_post_author_id_id", "author_id", "id"),
        # The feed goes along it from the newest.
        Index("ix_post_created_at_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(String(3000))
    comments_enabled: Mapped[bool] = mapped_column(server_default=true())
    # Kept by triggers on likes and comments.
    like_count: Mapped[int] = mapped_column(server_default="0")
    comment_count: Mapped[int] = mapped_column(server_default="0")
    # Moved in by the worker from Redis; one person counts once a day.
    view_count: Mapped[int] = mapped_column(server_default="0")
    # How quickly it gains attention now; the worker recounts it.
    trend_score: Mapped[float] = mapped_column(server_default="0")
    # What it is popular over: "hour", "day" or "week".
    trend_label: Mapped[str | None] = mapped_column(String(4))
    # Hidden after reports until a moderator decides.
    hidden: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PostPhoto(Base):
    __tablename__ = "post_photo"

    post_id: Mapped[int] = mapped_column(
        ForeignKey("post.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    key: Mapped[str] = mapped_column(String(32))
    width: Mapped[int]
    height: Mapped[int]


class PostRecipe(Base):
    """A recipe the post is about, shown as a block under the text; up to three, in order."""

    __tablename__ = "post_recipe"
    __table_args__ = (UniqueConstraint("post_id", "recipe_id"),)

    post_id: Mapped[int] = mapped_column(
        ForeignKey("post.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
