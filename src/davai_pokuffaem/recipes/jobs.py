"""The worker's part of replacements: recheck them when a product is checked or changed."""

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from davai_pokuffaem.catalog import index as catalog_index
from davai_pokuffaem.core import queue
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.models import Ingredient
from davai_pokuffaem.recipes import substitutions, variants
from davai_pokuffaem.recipes.models import Recipe, RecipeIngredient, RecipeRevision, Substitution
from davai_pokuffaem.settings import Settings


async def _lines(db: AsyncSession, revision_id: int) -> list[substitutions.Built]:
    rows = await db.execute(
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.revision_id == revision_id)
        .order_by(RecipeIngredient.position)
    )
    return [substitutions.Built(i, line, product) for i, (line, product) in enumerate(rows)]


async def _subs(db: AsyncSession, revision_id: int) -> list[Substitution]:
    return list(
        await db.scalars(select(Substitution).where(Substitution.revision_id == revision_id))
    )


async def _refresh(db: AsyncSession, revision: RecipeRevision) -> None:
    """Recount the variants a revision offers and put them into the catalog."""
    await db.flush()
    revision.variants = await substitutions.summarize(
        db,
        await _lines(db, revision.id),
        await _subs(db, revision.id),
        revision.finished_weight,
    )
    await db.flush()
    await catalog_index.reindex(db, [revision.recipe_id])


async def _recheck(db: AsyncSession, ingredient_id: int) -> None:
    """A product was checked or changed: its replacements may now work, or no longer."""
    forbidden = await substitutions.bans(db)
    product = await db.get(Ingredient, ingredient_id)
    tags = (await substitutions.tags_of(db, [ingredient_id])).get(ingredient_id, frozenset())
    touched: set[int] = set()
    used = await db.scalars(
        select(Substitution).where(
            Substitution.ingredient_id == ingredient_id,
            Substitution.status.in_([variants.ACTIVE, variants.PENDING]),
        )
    )
    for sub in used:
        touched.add(sub.revision_id)
        broken = bool(tags & forbidden.get(sub.kind, frozenset()))
        if broken or product is None or product.status != substitutions.VERIFIED:
            sub.status = variants.PENDING
        else:
            sub.status = variants.ACTIVE
    # The tags of a line decide which variants a recipe needs at all.
    touched.update(
        await db.scalars(
            select(RecipeIngredient.revision_id).where(
                RecipeIngredient.ingredient_id == ingredient_id
            )
        )
    )
    published = await db.scalars(
        select(RecipeRevision)
        .join(Recipe, Recipe.published_revision_id == RecipeRevision.id)
        .where(RecipeRevision.id.in_(touched))
        .order_by(RecipeRevision.id)
    )
    for revision in published:
        await _refresh(db, revision)


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    async def recheck(payload: dict[str, object]) -> None:
        ingredient_id = payload["ingredient_id"]
        assert isinstance(ingredient_id, int)  # noqa: S101 - we put it there
        async with sessions() as db:
            await db.execute(text("SELECT pg_advisory_xact_lock(hashtext('recheck'))"))
            await _recheck(db, ingredient_id)
            await db.commit()

    return {products.RECHECK: recheck}
