"""What is in a shopping list and how it changes.

The products of recipes are kept line by line and summed when shown, so that a recipe can be
taken out again and leaves what the others need.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import ColumnElement, delete, exists, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.boards.models import Board
from davai_pokuffaem.ingredients.grams import MASS, VOLUME
from davai_pokuffaem.ingredients.models import Ingredient, Unit
from davai_pokuffaem.people import visibility
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.recipes.models import Recipe, RecipeIngredient, RecipeRevision
from davai_pokuffaem.recipes.page import number
from davai_pokuffaem.shopping.models import ShoppingLine, ShoppingRecipe

MAX_LINES = 300
# Two hundred dishes of a board, a dozen products in each, and some more.
MAX_BOARD_LINES = 3000
NAME_LIMIT = 100
TO_TASTE = "по вкусу"
_KEY = re.compile(r"([il])([0-9]{1,9})")


class ShoppingError(Exception):
    """Says to the person why the list was not changed."""


@dataclass(frozen=True)
class Whose:
    """The list of a person or of a board, never both."""

    user_id: int | None = None
    board_id: int | None = None

    @property
    def values(self) -> dict[str, int | None]:
        return {"user_id": self.user_id, "board_id": self.board_id}

    def owns(self, table: type[ShoppingLine] | type[ShoppingRecipe]) -> ColumnElement[bool]:
        if self.board_id is not None:
            return table.board_id == self.board_id
        return table.user_id == self.user_id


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


async def _lines(db: AsyncSession, whose: Whose) -> Sequence[ShoppingLine]:
    found = await db.scalars(
        select(ShoppingLine).where(whose.owns(ShoppingLine)).order_by(ShoppingLine.id)
    )
    return found.all()


async def _units(db: AsyncSession) -> dict[int, Unit]:
    return {unit.id: unit for unit in await db.scalars(select(Unit))}


async def of(db: AsyncSession, whose: Whose, viewer_id: int) -> Shopping:
    """The list as this viewer sees it: a board may have recipes that are not shown to them."""
    listed: list[ListedRecipe] = []
    titles: dict[int, str] = {}
    rows = await db.execute(
        select(Recipe, RecipeRevision.title, ShoppingRecipe.servings)
        .join(ShoppingRecipe, ShoppingRecipe.recipe_id == Recipe.id)
        .outerjoin(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
        .where(whose.owns(ShoppingRecipe))
        .order_by(ShoppingRecipe.created_at, Recipe.id)
    )
    for recipe, title, servings in rows.all():
        seen = (
            title
            and not recipe.hidden
            and await visibility.can_see(db, recipe.visibility, recipe.author_id, viewer_id)
        )
        if seen:
            titles[recipe.id] = title
        listed.append(ListedRecipe(recipe.slug or "", title if seen else None, servings))

    groups: dict[tuple[bool, str], list[ShoppingLine]] = {}
    for line in await _lines(db, whose):
        key = f"i{line.ingredient_id}" if line.ingredient_id else f"l{line.id}"
        groups.setdefault((line.bought, key), []).append(line)
    units = await _units(db)
    parts: dict[bool, list[Row]] = {False: [], True: []}
    for (bought, key), lines in groups.items():
        # A recipe that names a product twice is named once.
        names = dict.fromkeys(titles[line.recipe_id] for line in lines if line.recipe_id in titles)
        parts[bought].append(Row(key, lines[0].name, amount(lines, units), list(names)))
    return Shopping(parts[False], parts[True], listed)


async def servings_of(db: AsyncSession, whose: Whose, recipe_id: int) -> int | None:
    """For how many servings the recipe waits to be bought; None when there is nothing to buy."""
    return await db.scalar(
        select(ShoppingRecipe.servings).where(
            whose.owns(ShoppingRecipe),
            ShoppingRecipe.recipe_id == recipe_id,
            exists().where(
                whose.owns(ShoppingLine),
                ShoppingLine.recipe_id == recipe_id,
                ShoppingLine.bought.is_(False),
            ),
        )
    )


async def lock(db: AsyncSession, whose: Whose) -> None:
    """Two presses at the same moment go one after another."""
    if whose.board_id is not None:
        await db.execute(select(Board.id).where(Board.id == whose.board_id).with_for_update())
    else:
        await db.execute(select(User.id).where(User.id == whose.user_id).with_for_update())


async def _room_for(db: AsyncSession, whose: Whose, more: int) -> None:
    count = await db.scalar(select(func.count()).where(whose.owns(ShoppingLine))) or 0
    most = MAX_LINES if whose.board_id is None else MAX_BOARD_LINES
    if count + more > most:
        raise ShoppingError(f"В списке может быть не больше {most} строк. Уберите купленное.")


async def add_recipe(db: AsyncSession, whose: Whose, recipe_id: int, servings: int | None) -> None:
    """Put the products of a published recipe in the list, instead of what it had there."""
    usual = await db.scalar(
        select(RecipeRevision.servings)
        .join(Recipe, Recipe.published_revision_id == RecipeRevision.id)
        .where(Recipe.id == recipe_id)
    )
    if usual is None:
        raise ShoppingError("Этого рецепта больше нет.")
    await lock(db, whose)
    if await servings_of(db, whose, recipe_id) == _wanted(servings, usual):
        return
    await _remove_recipe(db, whose, recipe_id)
    await add_new(db, whose, [recipe_id], servings)


def _wanted(servings: int | None, usual: int) -> int:
    return servings if servings and 1 <= servings <= recipes.MAX_SERVINGS else usual


async def add_new(
    db: AsyncSession, whose: Whose, recipe_ids: Sequence[int], servings: int | None
) -> None:
    """Put in the products of recipes that are not in the list, all of them at once.

    The caller holds the lock of the list.
    """
    usual = {
        recipe_id: count
        for recipe_id, count in await db.execute(
            select(Recipe.id, RecipeRevision.servings)
            .join(RecipeRevision, Recipe.published_revision_id == RecipeRevision.id)
            .where(Recipe.id.in_(recipe_ids))
        )
    }
    rows = (
        await db.execute(
            select(Recipe.id, RecipeIngredient, Ingredient.name)
            .join(RecipeIngredient, RecipeIngredient.revision_id == Recipe.published_revision_id)
            .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
            .where(Recipe.id.in_(recipe_ids))
            .order_by(RecipeIngredient.position)
        )
    ).all()
    await _room_for(db, whose, len(rows))
    lines: dict[int, list[dict[str, object]]] = {recipe_id: [] for recipe_id in recipe_ids}
    for recipe_id, line, name in rows:
        factor = Decimal(_wanted(servings, usual[recipe_id])) / usual[recipe_id]
        lines[recipe_id].append(
            {
                **whose.values,
                "recipe_id": recipe_id,
                "ingredient_id": line.ingredient_id,
                "name": name,
                "quantity": line.quantity * factor if line.quantity is not None else None,
                "unit_id": line.unit_id,
                "grams": line.grams * factor if line.grams is not None else None,
            }
        )
    put = [
        {**whose.values, "recipe_id": id_, "servings": _wanted(servings, usual[id_])}
        for id_ in recipe_ids
        if id_ in usual
    ]
    if put:
        await db.execute(insert(ShoppingRecipe), put)
    # In the order of the recipes, so that the list reads as they were chosen.
    if every := [line for found in lines.values() for line in found]:
        # Without the option a line with no amount would go by a statement of its own.
        await db.execute(insert(ShoppingLine), every, execution_options={"render_nulls": True})


async def _remove_recipe(db: AsyncSession, whose: Whose, recipe_id: int) -> None:
    for table in (ShoppingLine, ShoppingRecipe):
        await db.execute(delete(table).where(whose.owns(table), table.recipe_id == recipe_id))


async def remove_recipe(db: AsyncSession, whose: Whose, slug: str) -> None:
    # A recipe hidden since may still be in the list, so it is found by its address alone.
    recipe_id = await db.scalar(select(Recipe.id).where(Recipe.slug == slug))
    if recipe_id is not None:
        await _remove_recipe(db, whose, recipe_id)


async def put_off(db: AsyncSession, whose: Whose, recipe_id: int) -> None:
    """The dish will not be cooked: what is not bought for it yet is not needed."""
    await db.execute(
        delete(ShoppingLine).where(
            whose.owns(ShoppingLine),
            ShoppingLine.recipe_id == recipe_id,
            ShoppingLine.bought.is_(False),
        )
    )
    await db.execute(
        delete(ShoppingRecipe).where(
            whose.owns(ShoppingRecipe), ShoppingRecipe.recipe_id == recipe_id
        )
    )


async def add_own(db: AsyncSession, whose: Whose, name: str) -> None:
    name = " ".join(name.split())
    if not name:
        raise ShoppingError("Напишите, что купить.")
    if len(name) > NAME_LIMIT:
        raise ShoppingError(f"Слишком длинно: не больше {NAME_LIMIT} символов.")
    await lock(db, whose)
    await _room_for(db, whose, 1)
    db.add(ShoppingLine(**whose.values, name=name))


def _row(whose: Whose, key: str) -> list[ColumnElement[bool]]:
    match = _KEY.fullmatch(key)
    if match is None:
        raise ShoppingError("Такой строки нет.")
    column = ShoppingLine.ingredient_id if match[1] == "i" else ShoppingLine.id
    return [whose.owns(ShoppingLine), column == int(match[2])]


async def mark(db: AsyncSession, whose: Whose, key: str, bought: bool) -> None:
    await db.execute(update(ShoppingLine).where(*_row(whose, key)).values(bought=bought))


async def drop(db: AsyncSession, whose: Whose, key: str, bought: bool) -> None:
    await db.execute(delete(ShoppingLine).where(*_row(whose, key), ShoppingLine.bought.is_(bought)))
    await _forget_empty(db, whose)


async def clear(db: AsyncSession, whose: Whose, *, everything: bool) -> None:
    unwanted = [whose.owns(ShoppingLine)]
    if not everything:
        unwanted.append(ShoppingLine.bought.is_(True))
    await db.execute(delete(ShoppingLine).where(*unwanted))
    if everything:
        await db.execute(delete(ShoppingRecipe).where(whose.owns(ShoppingRecipe)))
    await _forget_empty(db, whose)


async def _forget_empty(db: AsyncSession, whose: Whose) -> None:
    """A recipe without products in the list is no longer in it.

    A board remembers it: what one has bought and tidied away is not collected again by another.
    """
    if whose.board_id is not None:
        return
    await db.execute(
        delete(ShoppingRecipe).where(
            whose.owns(ShoppingRecipe),
            ~exists().where(
                whose.owns(ShoppingLine),
                ShoppingLine.recipe_id == ShoppingRecipe.recipe_id,
            ),
        )
    )


async def exported(db: AsyncSession, whose: Whose) -> list[dict[str, object]]:
    units = await _units(db)
    return [
        {"name": line.name, "amount": amount([line], units), "bought": line.bought}
        for line in await _lines(db, whose)
    ]
