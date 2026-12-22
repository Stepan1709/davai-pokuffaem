"""What search reads: one row per published recipe, rebuilt when the recipe is published."""

from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base
from davai_pokuffaem.recipes import models as recipe_models  # noqa: F401


class RecipeSearch(Base):
    __tablename__ = "recipe_search"
    __table_args__ = (
        Index("ix_recipe_search_document", "document", postgresql_using="gin"),
        Index("ix_recipe_search_tags", "tags", postgresql_using="gin"),
        Index("ix_recipe_search_ingredient_ids", "ingredient_ids", postgresql_using="gin"),
        Index("ix_recipe_search_total_minutes", "total_minutes", "recipe_id"),
    )

    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE"), primary_key=True
    )
    revision_id: Mapped[int]
    title: Mapped[str] = mapped_column(String(100))
    # Weights: title, products and their synonyms, then kinds and tags.
    document: Mapped[str] = mapped_column(TSVECTOR)
    cuisine_id: Mapped[int | None]
    dish_type_id: Mapped[int | None]
    difficulty: Mapped[str | None] = mapped_column(String(8))
    total_minutes: Mapped[int | None]
    # Per serving.
    kcal: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    protein: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    fat: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    carbs: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    line_count: Mapped[int]
    # Tag codes of the products, optional lines included.
    tags: Mapped[list[str]] = mapped_column(ARRAY(String))
    # The products and the groups they belong to.
    ingredient_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    variant_kinds: Mapped[list[str]] = mapped_column(ARRAY(String))
    # The same without the optional lines: what filters by restrictions look at,
    # since an optional product can be left out.
    required_tags: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")
    required_ingredient_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default="{}")


class SearchLexeme(Base):
    """Stems that occur in recipes; a word of a query that is not here may be a misprint."""

    __tablename__ = "search_lexeme"

    lexeme: Mapped[str] = mapped_column(String(64), primary_key=True)
