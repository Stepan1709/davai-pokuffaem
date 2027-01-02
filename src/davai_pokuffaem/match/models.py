"""What a person says of their taste: of a dish they cooked, and of kinds of food at all."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class DishOpinion(Base):
    """«Понравилось?» after cooking. Seen by the person alone."""

    __tablename__ = "dish_opinion"
    __table_args__ = (CheckConstraint("liked BETWEEN -1 AND 1", name="liked"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # 1 is yes, 0 is so-so, -1 is no.
    liked: Mapped[int] = mapped_column(SmallInteger)
    # The order of the top among the same answers, the best first; empty until it was compared.
    place: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TasteChoice(Base):
    """A cuisine, a kind of dish or a product the person likes or does not, marked by hand."""

    __tablename__ = "taste_choice"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(cuisine_id, dish_type_id, ingredient_id) = 1", name="one_target"
        ),
        UniqueConstraint("user_id", "cuisine_id"),
        UniqueConstraint("user_id", "dish_type_id"),
        UniqueConstraint("user_id", "ingredient_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    cuisine_id: Mapped[int | None] = mapped_column(ForeignKey("cuisine.id", ondelete="CASCADE"))
    dish_type_id: Mapped[int | None] = mapped_column(ForeignKey("dish_type.id", ondelete="CASCADE"))
    ingredient_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingredient.id", ondelete="CASCADE")
    )
    likes: Mapped[bool]


class TasteSharing(Base):
    """What of the taste others may see. Nothing until the person allows it."""

    __tablename__ = "taste_sharing"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    # The dishes they liked, in the profile.
    top: Mapped[bool] = mapped_column(server_default=false())
    # How much tastes are alike, for those who have allowed the same.
    alike: Mapped[bool] = mapped_column(server_default=false())
