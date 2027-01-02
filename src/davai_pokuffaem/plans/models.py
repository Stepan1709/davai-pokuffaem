"""What a person means to cook on which day."""

from datetime import date, datetime

from sqlalchemy import DateTime, ForeignKey, SmallInteger, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class PlanDish(Base):
    """A dish of a day. A place of its own, so that a meal of the day can be added to it later."""

    __tablename__ = "plan_dish"
    __table_args__ = (UniqueConstraint("user_id", "day", "recipe_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    day: Mapped[date]
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
    servings: Mapped[int] = mapped_column(SmallInteger)
    # For how many servings its products have gone to the shopping list already: what was bought
    # must not come back when the button is pressed again.
    listed: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
