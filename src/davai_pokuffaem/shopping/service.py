"""What is in a shopping list and how it changes.

The products of recipes are kept line by line and summed when shown, so that a recipe can be
taken out again and leaves what the others need.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import ColumnElement, delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.ingredients.grams import MASS, VOLUME
from davai_pokuffaem.ingredients.models import Ingredient, Unit
from davai_pokuffaem.people import visibility
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision
from davai_pokuffaem.recipes.page import number
from davai_pokuffaem.shopping.models import ShoppingLine, ShoppingRecipe

MAX_LINES = 300
NAME_LIMIT = 100
TO_TASTE = "по вкусу"
_KEY = re.compile(r"([il])([0-9]{1,9})")


class ShoppingError(Exception):
    """Says to the person why the list was not changed."""


@dataclass
class Row:
    """A product with everything the recipes need of it, or a line written by hand."""

    key: str
    name: str
    amount: str
    # Titles of the recipes that asked for it.
    recipes: list[str] = field(default_factory=list)


@dataclass
class ListedRecipe:
    slug: str
    # Nothing when the recipe is no longer shown to this person.
    title: str | None
    servings: int


@dataclass
class Shopping:
    to_buy: list[Row]
    bought: list[Row]
    recipes: list[ListedRecipe]


def _weight(value: Decimal, small: str, big: str) -> str:
    return f"{number(value / 1000)} {big}" if value >= 1000 else f"{number(value)} {small}"


def amount(lines: Sequence[ShoppingLine], units: dict[int, Unit]) -> str:
    """How much of one product: summed in its measure, or in grams when the measures differ."""
    totals: dict[str, Decimal] = {}
    measured = [line for line in lines if line.quantity is not None]
    for line in measured:
        unit = units.get(line.unit_id or 0)
        kind, name, factor = (unit.kind, unit.name, unit.factor) if unit else ("", "", None)
        if kind == MASS or (kind == VOLUME and unit and unit.code in ("ml", "l")):
            name = "г" if kind == MASS else "мл"
        else:
            factor = None
        totals[name] = totals.get(name, Decimal(0)) + (line.quantity or 0) * (factor or 1)
    if not totals:
        return TO_TASTE if any(line.ingredient_id for line in lines) else ""

    grams: Decimal | None = Decimal(0)
    for line in measured:
        grams = None if grams is None or line.grams is None else grams + line.grams
    about = f"≈ {_weight(grams.quantize(Decimal(1)), 'г', 'кг')}" if grams else ""
    if len(totals) > 1 and about:
        return about
    words = []
    for name, total in totals.items():
        if name == "г":
            words.append(_weight(total, "г", "кг"))
        elif name == "мл":
            words.append(_weight(total, "мл", "л"))
        else:
            words.append(f"{number(total)} {name}".strip())
    text = " + ".join(words)
    return f"{text} ({about})" if about and not totals.keys() & {"г", "мл"} else text


async def _lines(db: AsyncSession, user_id: int) -> Sequence[ShoppingLine]:
    found = await db.scalars(
        select(ShoppingLine).where(ShoppingLine.user_id == user_id).order_by(ShoppingLine.id)
    )
    return found.all()


async def _units(db: AsyncSession) -> dict[int, Unit]:
    return {unit.id: unit for unit in await db.scalars(select(Unit))}


async def of(db: AsyncSession, user_id: int) -> Shopping:
    listed: list[ListedRecipe] = []
    titles: dict[int, str] = {}
    rows = await db.execute(
        select(Recipe, RecipeRevision.title, ShoppingRecipe.servings)
        .join(ShoppingRecipe, ShoppingRecipe.recipe_id == Recipe.id)
        .outerjoin(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
        .where(ShoppingRecipe.user_id == user_id)
        .order_by(ShoppingRecipe.created_at, Recipe.id)
    )
    for recipe, title, servings in rows.all():
        seen = (
            title
            and not recipe.hidden
            and await visibility.can_see(db, recipe.visibility, recipe.author_id, user_id)
        )
        if seen:
            titles[recipe.id] = title
        listed.append(ListedRecipe(recipe.slug or "", title if seen else None, servings))

    groups: dict[tuple[bool, str], list[ShoppingLine]] = {}
    for line in await _lines(db, user_id):
        key = f"i{line.ingredient_id}" if line.ingredient_id else f"l{line.id}"
        groups.setdefault((line.bought, key), []).append(line)
    units = await _units(db)
    parts: dict[bool, list[Row]] = {False: [], True: []}
    for (bought, key), lines in groups.items():
        # A recipe that names a product twice is named once.
        names = dict.fromkeys(titles[line.recipe_id] for line in lines if line.recipe_id in titles)
        parts[bought].append(Row(key, lines[0].name, amount(lines, units), list(names)))
    return Shopping(parts[False], parts[True], listed)


async def servings_of(db: AsyncSession, user_id: int, recipe_id: int) -> int | None:
    """For how many servings the recipe waits to be bought; None when there is nothing to buy."""
    return await db.scalar(
        select(ShoppingRecipe.servings).where(
            ShoppingRecipe.user_id == user_id,
            ShoppingRecipe.recipe_id == recipe_id,
            exists().where(
                ShoppingLine.user_id == user_id,
                ShoppingLine.recipe_id == recipe_id,
                ShoppingLine.bought.is_(False),
            ),
        )
    )


async def _lock(db: AsyncSession, user_id: int) -> None:
    """Two presses at the same moment go one after another."""
    await db.execute(select(User.id).where(User.id == user_id).with_for_update())


async def _room_for(db: AsyncSession, user_id: int, more: int) -> None:
    count = await db.scalar(select(func.count()).where(ShoppingLine.user_id == user_id)) or 0
    if count + more > MAX_LINES:
        raise ShoppingError(f"В списке может быть не больше {MAX_LINES} строк. Уберите купленное.")


async def add_recipe(db: AsyncSession, user_id: int, recipe_id: int, servings: int | None) -> None:
    """Put the products of a published recipe in the list, instead of what it had there."""
    revision_id = await db.scalar(
        select(Recipe.published_revision_id).where(Recipe.id == recipe_id)
    )
    revision = await recipes.load_revision(db, revision_id) if revision_id else None
    if revision is None:
        raise ShoppingError("Этого рецепта больше нет.")
    if not servings or not 1 <= servings <= recipes.MAX_SERVINGS:
        servings = revision.servings
    await _lock(db, user_id)
    if await servings_of(db, user_id, recipe_id) == servings:
        return
    await _remove_recipe(db, user_id, recipe_id)
    await _room_for(db, user_id, len(revision.ingredients))
    names = {
        found.id: found.name
        for found in await db.execute(
            select(Ingredient.id, Ingredient.name).where(
                Ingredient.id.in_([line.ingredient_id for line in revision.ingredients])
            )
        )
    }
    factor = Decimal(servings) / revision.servings
    db.add(ShoppingRecipe(user_id=user_id, recipe_id=recipe_id, servings=servings))
    db.add_all(
        ShoppingLine(
            user_id=user_id,
            recipe_id=recipe_id,
            ingredient_id=line.ingredient_id,
            name=names[line.ingredient_id],
            quantity=line.quantity * factor if line.quantity is not None else None,
            unit_id=line.unit_id,
            grams=line.grams * factor if line.grams is not None else None,
        )
        for line in revision.ingredients
    )


async def _remove_recipe(db: AsyncSession, user_id: int, recipe_id: int) -> None:
    for table in (ShoppingLine, ShoppingRecipe):
        await db.execute(
            delete(table).where(table.user_id == user_id, table.recipe_id == recipe_id)
        )


async def remove_recipe(db: AsyncSession, user_id: int, slug: str) -> None:
    # A recipe hidden since may still be in the list, so it is found by its address alone.
    recipe_id = await db.scalar(select(Recipe.id).where(Recipe.slug == slug))
    if recipe_id is not None:
        await _remove_recipe(db, user_id, recipe_id)


async def add_own(db: AsyncSession, user_id: int, name: str) -> None:
    name = " ".join(name.split())
    if not name:
        raise ShoppingError("Напишите, что купить.")
    if len(name) > NAME_LIMIT:
        raise ShoppingError(f"Слишком длинно: не больше {NAME_LIMIT} символов.")
    await _lock(db, user_id)
    await _room_for(db, user_id, 1)
    db.add(ShoppingLine(user_id=user_id, name=name))


def _row(user_id: int, key: str) -> list[ColumnElement[bool]]:
    match = _KEY.fullmatch(key)
    if match is None:
        raise ShoppingError("Такой строки нет.")
    column = ShoppingLine.ingredient_id if match[1] == "i" else ShoppingLine.id
    return [ShoppingLine.user_id == user_id, column == int(match[2])]


async def mark(db: AsyncSession, user_id: int, key: str, bought: bool) -> None:
    await db.execute(update(ShoppingLine).where(*_row(user_id, key)).values(bought=bought))


async def drop(db: AsyncSession, user_id: int, key: str, bought: bool) -> None:
    await db.execute(
        delete(ShoppingLine).where(*_row(user_id, key), ShoppingLine.bought.is_(bought))
    )
    await _forget_empty(db, user_id)


async def clear(db: AsyncSession, user_id: int, *, everything: bool) -> None:
    unwanted = [ShoppingLine.user_id == user_id]
    if not everything:
        unwanted.append(ShoppingLine.bought.is_(True))
    await db.execute(delete(ShoppingLine).where(*unwanted))
    await _forget_empty(db, user_id)


async def _forget_empty(db: AsyncSession, user_id: int) -> None:
    """A recipe without products in the list is no longer in it."""
    await db.execute(
        delete(ShoppingRecipe).where(
            ShoppingRecipe.user_id == user_id,
            ~exists().where(
                ShoppingLine.user_id == user_id,
                ShoppingLine.recipe_id == ShoppingRecipe.recipe_id,
            ),
        )
    )


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    units = await _units(db)
    return [
        {"name": line.name, "amount": amount([line], units), "bought": line.bought}
        for line in await _lines(db, user_id)
    ]
