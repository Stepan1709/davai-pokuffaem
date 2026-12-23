"""The shopping list of a person: lines of recipes and lines of their own."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class ShoppingRecipe(Base):
    """A recipe whose products are in the list, and for how many servings."""

    __tablename__ = "shopping_recipe"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    servings: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ShoppingLine(Base):
    """One product of one recipe, as it was when added, or a line written by hand."""

    __tablename__ = "shopping_line"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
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
