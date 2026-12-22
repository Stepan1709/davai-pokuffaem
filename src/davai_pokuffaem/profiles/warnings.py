"""Does a recipe suit a user: what does not, with what to put instead, or what else to cook."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.ingredients.models import Ingredient
from davai_pokuffaem.profiles.service import Exclusions
from davai_pokuffaem.recipes.models import Recipe, RecipeIngredient, RecipeRevision, Substitution
from davai_pokuffaem.recipes.substitutions import tags_of
from davai_pokuffaem.recipes.variants import ACTIVE

SIMILAR_LIMIT = 3
CANDIDATES = 40


@dataclass(frozen=True)
class Problem:
    line: str
    reasons: list[str]
    optional: bool


@dataclass(frozen=True)
class Instead:
    old: str
    # None: leave the line out.
    new: str | None


@dataclass
class Verdict:
    problems: list[Problem]
    # Set when replacements exist for every problem line.
    instead: list[Instead] | None = None
    similar: list[tuple[str, str]] = field(default_factory=list)


async def conflicting(
    db: AsyncSession, ex: Exclusions, ingredient_ids: Sequence[int]
) -> dict[int, list[str]]:
    """Of these products, those that do not suit the user, with the reasons."""
    ids = set(ingredient_ids)
    if not ids:
        return {}
    parents = {
        i: parent
        for i, parent in await db.execute(
            select(Ingredient.id, Ingredient.parent_id).where(Ingredient.id.in_(ids))
        )
    }
    tags = await tags_of(db, list(ids))
    found: dict[int, list[str]] = {}
    for i in ids:
        reasons = [reason for code, reason in ex.tags.items() if code in tags.get(i, frozenset())]
        for candidate in (i, parents.get(i)):
            if candidate in ex.products:
                reasons.append(f"вы не любите «{ex.products[candidate]}»")
                break
        if reasons:
            found[i] = reasons
    return found


async def check(
    db: AsyncSession, ex: Exclusions, recipe_id: int, revision_id: int, dish_type_id: int | None
) -> Verdict | None:
    """None when the recipe suits the user as it is. Optional lines count too."""
    lines = list(
        await db.scalars(
            select(RecipeIngredient)
            .where(RecipeIngredient.revision_id == revision_id)
            .order_by(RecipeIngredient.position)
        )
    )
    bad = await conflicting(db, ex, [line.ingredient_id for line in lines])
    if not bad:
        return None
    names = {
        i: name
        for i, name in await db.execute(
            select(Ingredient.id, Ingredient.name).where(
                Ingredient.id.in_({line.ingredient_id for line in lines})
            )
        )
    }
    broken = [line for line in lines if line.ingredient_id in bad]
    verdict = Verdict(
        [
            Problem(names[line.ingredient_id], bad[line.ingredient_id], line.optional)
            for line in broken
        ]
    )
    verdict.instead = await _instead(db, ex, revision_id, broken, names)
    if verdict.instead is None:
        verdict.similar = await _similar(db, ex, recipe_id, revision_id, dish_type_id)
    return verdict


async def _instead(
    db: AsyncSession,
    ex: Exclusions,
    revision_id: int,
    broken: Sequence[RecipeIngredient],
    names: dict[int, str],
) -> list[Instead] | None:
    subs = list(
        await db.scalars(
            select(Substitution)
            .where(Substitution.revision_id == revision_id, Substitution.status == ACTIVE)
            .order_by(Substitution.id)
        )
    )
    replacements = {s.ingredient_id for s in subs if s.ingredient_id is not None}
    unsuitable = await conflicting(db, ex, list(replacements))
    replaced = (
        {
            i: name
            for i, name in await db.execute(
                select(Ingredient.id, Ingredient.name).where(Ingredient.id.in_(replacements))
            )
        }
        if replacements
        else {}
    )
    chosen: list[Instead] = []
    for line in broken:
        match = next(
            (
                s
                for s in subs
                if s.line_key == line.line_key
                and (s.ingredient_id is None or s.ingredient_id not in unsuitable)
            ),
            None,
        )
        if match is None:
            return None
        new = replaced.get(match.ingredient_id) if match.ingredient_id is not None else None
        chosen.append(Instead(names[line.ingredient_id], new))
    return chosen


async def _similar(
    db: AsyncSession,
    ex: Exclusions,
    recipe_id: int,
    revision_id: int,
    dish_type_id: int | None,
) -> list[tuple[str, str]]:
    """Other published recipes of the same kind of dish that suit the user, newest first."""
    rows = (
        await db.execute(
            select(
                Recipe.slug, RecipeRevision.id, RecipeRevision.title, RecipeRevision.dish_type_id
            )
            .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
            .where(
                Recipe.hidden.is_(False),
                Recipe.visibility == "public",
                Recipe.slug.is_not(None),
                Recipe.id != recipe_id,
            )
            .order_by(Recipe.id.desc())
            .limit(CANDIDATES)
        )
    ).all()
    rows = sorted(rows, key=lambda row: row.dish_type_id != dish_type_id)
    by_revision: dict[int, list[int]] = {}
    for revision, ingredient_id in await db.execute(
        select(RecipeIngredient.revision_id, RecipeIngredient.ingredient_id).where(
            RecipeIngredient.revision_id.in_([row.id for row in rows])
        )
    ):
        by_revision.setdefault(revision, []).append(ingredient_id)
    bad = await conflicting(db, ex, [i for ids in by_revision.values() for i in ids])
    fitting = [
        (row.slug, row.title)
        for row in rows
        if row.slug and not any(i in bad for i in by_revision.get(row.id, []))
    ]
    return fitting[:SIMILAR_LIMIT]
