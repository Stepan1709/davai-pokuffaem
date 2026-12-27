"""A board, the people on it, its recipes and their votes."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

INVITED = "invited"
ACTIVE = "active"
# Said no: they are not asked again, but may still come by the link.
DECLINED = "declined"


class Board(Base):
    __tablename__ = "board"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(60))
    # Shown in the profile of its owner.
    open: Mapped[bool] = mapped_column(server_default=false())
    # Who has it may join; none while the owner has not made a link.
    token: Mapped[str | None] = mapped_column(String(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BoardMember(Base):
    """The owner is a member as well."""

    __tablename__ = "board_member"
    __table_args__ = (
        CheckConstraint("status IN ('invited', 'active', 'declined')", name="status"),
    )

    board_id: Mapped[int] = mapped_column(
        ForeignKey("board.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16))
    # When they came; for an invited person, when they were asked.
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BoardRecipe(Base):
    """A place on a board. It has a number of its own, so a day and a meal can be added to it."""

    __tablename__ = "board_recipe"
    __table_args__ = (UniqueConstraint("board_id", "recipe_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    board_id: Mapped[int] = mapped_column(ForeignKey("board.id", ondelete="CASCADE"))
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
    added_by: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), index=True
    )
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BoardVote(Base):
    """«I want this», within the board alone: it is not a like of the recipe."""

    __tablename__ = "board_vote"

    item_id: Mapped[int] = mapped_column(
        ForeignKey("board_recipe.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True, index=True
    )
