"""Products, their names, measures and tags."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

# The user table must be known wherever products are: they refer to it.
from davai_pokuffaem.accounts import models as accounts_models  # noqa: F401
from davai_pokuffaem.core.db import Base


class Unit(Base):
    __tablename__ = "unit"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(8))
    # Grams in a mass unit, millilitres in a volume unit, empty for pieces.
    factor: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))


class Tag(Base):
    __tablename__ = "tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16))


class IngredientSynonym(Base):
    __tablename__ = "ingredient_synonym"
    __table_args__ = (UniqueConstraint("ingredient_id", "name_normalized"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    name_normalized: Mapped[str] = mapped_column(String(100))


class IngredientUnit(Base):
    __tablename__ = "ingredient_unit"

    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredient.id", ondelete="CASCADE"), primary_key=True
    )
    unit_id: Mapped[int] = mapped_column(ForeignKey("unit.id"), primary_key=True)
    grams: Mapped[Decimal] = mapped_column(Numeric(9, 2))


class IngredientTag(Base):
    __tablename__ = "ingredient_tag"

    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredient.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("tag.id"), primary_key=True)


class IngredientAlternative(Base):
    """A safe product to put instead of this one, for those who must not eat it."""

    __tablename__ = "ingredient_alternative"

    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredient.id", ondelete="CASCADE"), primary_key=True
    )
    alternative_id: Mapped[int] = mapped_column(
        ForeignKey("ingredient.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int]


class Ingredient(Base):
    __tablename__ = "ingredient"
    __table_args__ = (
        # One row per record of an outside database, so that import can be repeated.
        Index(
            "uq_ingredient_source_source_ref",
            "source",
            "source_ref",
            unique=True,
            postgresql_where=text("source_ref IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    name_normalized: Mapped[str] = mapped_column(String(100), unique=True)
    # Per 100 g; empty means unknown, not zero.
    kcal: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    protein: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    fat: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    carbs: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    # Where the nutrition values come from.
    source: Mapped[str] = mapped_column(String(16))
    source_ref: Mapped[str | None] = mapped_column(String(100))
    density: Mapped[Decimal | None] = mapped_column(Numeric(5, 3))
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingredient.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    proposed_by: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    synonyms: Mapped[list[IngredientSynonym]] = relationship(
        lazy="raise", cascade="all, delete-orphan", order_by=IngredientSynonym.name
    )
    units: Mapped[list[IngredientUnit]] = relationship(lazy="raise", cascade="all, delete-orphan")
    tags: Mapped[list[IngredientTag]] = relationship(lazy="raise", cascade="all, delete-orphan")
