"""Likes and comments. Their counters on recipes, posts and comments are kept by triggers."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts import models as accounts_models  # noqa: F401
from davai_pokuffaem.core.db import Base
from davai_pokuffaem.posts import models as post_models  # noqa: F401
from davai_pokuffaem.recipes import models as recipe_models  # noqa: F401


class Comment(Base):
    __tablename__ = "comment"
    __table_args__ = (
        CheckConstraint("num_nonnulls(recipe_id, post_id) = 1", name="one_target"),
        Index("ix_comment_created_at", "created_at"),
        Index("ix_comment_recipe_id_id", "recipe_id", "id"),
        Index("ix_comment_post_id_id", "post_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    # Exactly one of these says what is commented.
    recipe_id: Mapped[int | None] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"))
    post_id: Mapped[int | None] = mapped_column(ForeignKey("post.id", ondelete="CASCADE"))
    # A reply belongs to a comment of the first level: replies go one level deep.
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(String(1000))
    hidden: Mapped[bool] = mapped_column(server_default=false())
    like_count: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class RecipeLike(Base):
    __tablename__ = "recipe_like"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class PostLike(Base):
    __tablename__ = "post_like"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    post_id: Mapped[int] = mapped_column(
        ForeignKey("post.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class CommentLike(Base):
    __tablename__ = "comment_like"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    comment_id: Mapped[int] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = _created()
