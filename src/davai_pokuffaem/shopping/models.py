"""The shopping list of a person or of a board: lines of recipes and lines written by hand."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

# Each row is of one list: a person's or a board's.
_ONE_OWNER = "num_nonnulls(user_id, board_id) = 1"


class ShoppingRecipe(Base):
    """A recipe whose products are in the list, and for how many servings."""

    __tablename__ = "shopping_recipe"
    __table_args__ = (
        CheckConstraint(_ONE_OWNER, name="one_owner"),
        UniqueConstraint("user_id", "recipe_id"),
        UniqueConstraint("board_id", "recipe_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    board_id: Mapped[int | None] = mapped_column(ForeignKey("board.id", ondelete="CASCADE"))
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
    servings: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ShoppingLine(Base):
    """One product of one recipe, as it was when added, or a line written by hand."""

    __tablename__ = "shopping_line"
    __table_args__ = (CheckConstraint(_ONE_OWNER, name="one_owner"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    board_id: Mapped[int | None] = mapped_column(
        ForeignKey("board.id", ondelete="CASCADE"), index=True
    )
    # Empty in a line written by hand.
    recipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("recipe.id", ondelete="SET NULL"), index=True
    )
    ingredient_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingredient.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    # Empty means "to taste".
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("unit.id"))
    grams: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    bought: Mapped[bool] = mapped_column(server_default=false())
