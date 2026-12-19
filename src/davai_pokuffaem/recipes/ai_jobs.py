"""The worker's part of replacements: ask the model for the missing ones, recheck old ones."""

import logging
import uuid
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from davai_pokuffaem.ai import ledger, providers
from davai_pokuffaem.ai.interface import Need, SubstitutionRequest, Suggestion, Suggestions
from davai_pokuffaem.catalog import index as catalog_index
from davai_pokuffaem.core import queue
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.models import Ingredient, Unit
from davai_pokuffaem.recipes import substitutions, variants
from davai_pokuffaem.recipes.models import Recipe, RecipeIngredient, RecipeRevision, Substitution
from davai_pokuffaem.settings import Settings

SUBSTITUTE = "substitute"
PUBLISHED = "published"

logger = logging.getLogger(__name__)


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


async def _wanted(db: AsyncSession, revision_id: int) -> tuple[RecipeRevision, list[Need]] | None:
    """What the public recipe still lacks; None if there is nothing to ask about."""
    revision = await db.get(RecipeRevision, revision_id)
    if revision is None:
        return None
    recipe = await db.get(Recipe, revision.recipe_id)
    if recipe is None or recipe.single_version or recipe.published_revision_id != revision_id:
        return None
    lines = await _lines(db, revision_id)
    forbidden = await substitutions.bans(db)
    tags = await substitutions.tags_of(db, [b.product.id for b in lines])
    # An author's replacement, confirmed or not, is never doubled.
    have = {(s.line_key, s.kind) for s in await _subs(db, revision_id)}
    needs = []
    for item in lines:
        kinds = [
            kind
            for kind in variants.conflicts(tags.get(item.product.id, frozenset()), forbidden)
            if (item.line.line_key, kind) not in have
        ]
        if kinds:
            needs.append(Need(item.row, item.product.name, item.line.grams, kinds))
    return (revision, needs) if needs else None


async def _product(db: AsyncSession, name: str) -> Ingredient | None:
    """The product of this name; an unknown one is added for a person to check."""
    found = await products.find(db, name)
    if found is not None:
        return found
    name = " ".join(name.split())
    normalized = products.normalize(name)
    if not normalized or not name.isprintable() or len(name) > products.MAX_NAME_LENGTH:
        return None
    waiting = await db.scalar(select(Ingredient).where(Ingredient.name_normalized == normalized))
    if waiting is None:
        waiting = Ingredient(name=name, name_normalized=normalized, source=products.AI_SOURCE)
        db.add(waiting)
        await db.flush()
    return waiting


async def _store(
    db: AsyncSession, revision_id: int, needs: list[Need], answer: Suggestions
) -> None:
    revision = await db.scalar(
        select(RecipeRevision).where(RecipeRevision.id == revision_id).with_for_update()
    )
    if revision is None or revision.status != PUBLISHED:
        return
    lines = await _lines(db, revision_id)
    forbidden = await substitutions.bans(db)
    gram = await db.scalar(select(Unit.id).where(Unit.code == "g"))
    have = {(s.line_key, s.kind) for s in await _subs(db, revision_id)}
    asked = {(need.line, kind) for need in needs for kind in need.kinds}
    suggestion: Suggestion
    for suggestion in answer.items:
        if (suggestion.line, suggestion.kind) not in asked or suggestion.line >= len(lines):
            continue
        line = lines[suggestion.line].line
        key: uuid.UUID = line.line_key
        if (key, suggestion.kind) in have:
            continue
        product: Ingredient | None = None
        if suggestion.product is not None:
            product = await _product(db, suggestion.product)
            if product is None:
                continue
            tags = (await substitutions.tags_of(db, [product.id])).get(product.id, frozenset())
            if tags & forbidden.get(suggestion.kind, frozenset()):
                logger.warning("model offered a forbidden product for revision %s", revision_id)
                continue
        grams: Decimal | None = None
        if product is not None:
            grams = suggestion.grams or line.grams
        have.add((key, suggestion.kind))
        db.add(
            Substitution(
                revision_id=revision_id,
                line_key=key,
                kind=suggestion.kind,
                ingredient_id=product.id if product else None,
                quantity=grams,
                unit_id=gram if grams is not None else None,
                grams=grams,
                origin=variants.AI,
                status=variants.PENDING
                if product is not None and product.status != substitutions.VERIFIED
                else variants.ACTIVE,
                line_sig=substitutions.signature(line),
            )
        )
    await _refresh(db, revision)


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
        if broken and sub.origin == variants.AI:
            await db.delete(sub)
        elif broken or product is None or product.status != substitutions.VERIFIED:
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
    ai = providers.build(settings.ai_provider)

    async def substitute(payload: dict[str, object]) -> None:
        revision_id = payload["revision_id"]
        assert isinstance(revision_id, int)  # noqa: S101 - we put it there
        if not ai.enabled:
            return
        async with sessions() as db:
            wanted = await _wanted(db, revision_id)
            if wanted is None:
                return
            revision, needs = wanted
            forbidden = await substitutions.bans(db)
            request = SubstitutionRequest(
                revision.title,
                needs,
                {kind: sorted(codes) for kind, codes in forbidden.items()},
            )
        answer = await ledger.call(
            sessions, SUBSTITUTE, ai.name, lambda: ai.make_substitutions(request)
        )
        async with sessions() as db:
            await _store(db, revision_id, needs, answer)
            await db.commit()

    async def recheck(payload: dict[str, object]) -> None:
        ingredient_id = payload["ingredient_id"]
        assert isinstance(ingredient_id, int)  # noqa: S101 - we put it there
        async with sessions() as db:
            await db.execute(text("SELECT pg_advisory_xact_lock(hashtext('recheck'))"))
            await _recheck(db, ingredient_id)
            await db.commit()

    return {SUBSTITUTE: substitute, products.RECHECK: recheck}
