"""A photo that goes with «Я приготовил», and its likes."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class Snap(Base):
    __tablename__ = "snap"
    __table_args__ = (Index("ix_snap_recipe_id_created_at", "recipe_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Who cooked and took the photo, not the author of the recipe.
    author_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"))
    photo_key: Mapped[str] = mapped_column(String(32))
    width: Mapped[int]
    height: Mapped[int]
    # What was changed or how it went; may be empty.
    text: Mapped[str] = mapped_column(String(300), server_default="")
    hidden: Mapped[bool] = mapped_column(server_default=false())
    # Kept by a trigger.
    like_count: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SnapLike(Base):
    __tablename__ = "snap_like"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    snap_id: Mapped[int] = mapped_column(
        ForeignKey("snap.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
