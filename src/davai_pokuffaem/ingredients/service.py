"""The product directory. Knows nothing about HTTP."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from sqlalchemy import ColumnElement, case, delete, exists, or_, select
from sqlalchemy import update as update_rows
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from davai_pokuffaem.core import audit, queue
from davai_pokuffaem.ingredients.grams import UnknownConversionError, to_grams
from davai_pokuffaem.ingredients.models import (
    Ingredient,
    IngredientAlternative,
    IngredientSynonym,
    IngredientTag,
    IngredientUnit,
    Unit,
)

VERIFIED = "verified"
PENDING = "pending"
AUTHOR_SOURCE = "author"
AI_SOURCE = "ai"
# The worker rechecks the replacements that use a changed product.
RECHECK = "recheck"
SOURCES = {
    "usda": "USDA FoodData Central",
    "label": "этикетка производителя",
    "manual": "внесено вручную",
    AUTHOR_SOURCE: "предложено автором",
    AI_SOURCE: "предложено ИИ",
}
# Field, label and the largest value per 100 g.
NUTRIENTS = (
    ("kcal", "Калории, ккал", 900),
    ("protein", "Белки, г", 100),
    ("fat", "Жиры, г", 100),
    ("carbs", "Углеводы, г", 100),
)
MAX_NAME_LENGTH = 100
MAX_SYNONYMS = 30
MAX_ALTERNATIVES = 10
MAX_GRAMS = Decimal(100_000)


class ProductInUseError(Exception):
    """Recipes refer to the product."""


class ProductError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass
class ProductData:
    """A product as it was entered, not yet checked."""

    name: str = ""
    source: str = ""
    # The record in an outside database; set when the product is created.
    source_ref: str = ""
    nutrients: Mapping[str, str] = field(default_factory=dict)
    density: str = ""
    parent: str = ""
    synonyms: str = ""
    # Safe products to put instead of this one, one name per line.
    alternatives: str = ""
    tag_ids: Sequence[int] = ()
    # Grams in one unit, by unit id; an empty string removes it.
    unit_grams: Mapping[int, str] = field(default_factory=dict)
    verified: bool = False


def clean_name(name: str) -> str:
    return " ".join(name.split())


def normalize(name: str) -> str:
    return clean_name(name).casefold().replace("ё", "е")


def _is_name(name: str) -> bool:
    # isprintable keeps out control characters, which PostgreSQL refuses to store.
    return 0 < len(name) <= MAX_NAME_LENGTH and name.isprintable()


def _number(text: str, maximum: Decimal) -> Decimal | None:
    """Empty means unknown. A comma is accepted as the decimal separator."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError from None
    if not value.is_finite() or not 0 <= value <= maximum:
        raise ValueError
    return value.quantize(Decimal("0.001"))


def show(value: Decimal | None) -> str:
    return "" if value is None else f"{value.normalize():f}"


def _visible(user_id: int | None) -> ColumnElement[bool]:
    checked = Ingredient.status == VERIFIED
    return checked if user_id is None else or_(checked, Ingredient.proposed_by == user_id)


async def search(
    db: AsyncSession, query: str, user_id: int | None = None, limit: int = 20
) -> list[Ingredient]:
    """Find by a part of the name or of a synonym; unchecked products only for their author."""
    query = normalize(query)
    if not query or not query.isprintable():
        return []
    synonym = exists().where(
        IngredientSynonym.ingredient_id == Ingredient.id,
        IngredientSynonym.name_normalized.contains(query, autoescape=True),
    )
    closeness = case(
        (Ingredient.name_normalized == query, 0),
        (Ingredient.name_normalized.startswith(query, autoescape=True), 1),
        else_=2,
    )
    found = await db.scalars(
        select(Ingredient)
        .where(
            _visible(user_id),
            or_(Ingredient.name_normalized.contains(query, autoescape=True), synonym),
        )
        .order_by(closeness, Ingredient.name_normalized)
        .limit(limit)
    )
    return list(found)


async def suggest(db: AsyncSession, prefix: str, limit: int = 10) -> list[str]:
    """Names of checked products whose name or a synonym begins with what was typed."""
    prefix = normalize(prefix)
    if not prefix or not prefix.isprintable():
        return []
    synonym = exists().where(
        IngredientSynonym.ingredient_id == Ingredient.id,
        IngredientSynonym.name_normalized.startswith(prefix, autoescape=True),
    )
    found = await db.scalars(
        select(Ingredient.name)
        .where(
            Ingredient.status == VERIFIED,
            or_(Ingredient.name_normalized.startswith(prefix, autoescape=True), synonym),
        )
        .order_by(Ingredient.name_normalized)
        .limit(limit)
    )
    return list(found)


async def find(db: AsyncSession, name: str, user_id: int | None = None) -> Ingredient | None:
    """The product with exactly this name or synonym, if the user may see it."""
    query = normalize(name)
    if not query or not query.isprintable():
        return None
    named = await db.scalar(
        select(Ingredient).where(_visible(user_id), Ingredient.name_normalized == query)
    )
    if named is not None:
        return named
    return await db.scalar(
        select(Ingredient)
        .join(IngredientSynonym, IngredientSynonym.ingredient_id == Ingredient.id)
        .where(_visible(user_id), IngredientSynonym.name_normalized == query)
        .order_by(Ingredient.name_normalized)
        .limit(1)
    )


async def unverified(db: AsyncSession, ingredient_ids: Sequence[int]) -> list[Ingredient]:
    """Products that keep a recipe from being published."""
    found = await db.scalars(
        select(Ingredient)
        .where(Ingredient.id.in_(ingredient_ids), Ingredient.status != VERIFIED)
        .order_by(Ingredient.name_normalized)
    )
    return list(found)


async def grams_of(
    db: AsyncSession, ingredient_id: int, quantity: Decimal, unit_id: int
) -> Decimal:
    ingredient = await db.get(Ingredient, ingredient_id)
    unit = await db.get(Unit, unit_id)
    if ingredient is None or unit is None:
        raise UnknownConversionError
    measured = await db.get(IngredientUnit, (ingredient_id, unit_id))
    return to_grams(
        quantity,
        unit.kind,
        unit.factor,
        density=ingredient.density,
        unit_grams=measured.grams if measured else None,
    )


async def load(db: AsyncSession, ingredient_id: int) -> Ingredient | None:
    return await db.scalar(
        select(Ingredient)
        .where(Ingredient.id == ingredient_id)
        .options(
            selectinload(Ingredient.synonyms),
            selectinload(Ingredient.units),
            selectinload(Ingredient.tags),
        )
        # Reread even if this session has seen the row already.
        .execution_options(populate_existing=True)
    )


def summary(
    ingredient: Ingredient, parent_name: str, alternatives: Sequence[str] = ()
) -> dict[str, object]:
    """The product as plain values: for the edit form and for the change log."""
    return {
        "name": ingredient.name,
        "source": ingredient.source,
        **{key: show(getattr(ingredient, key)) for key, _, _ in NUTRIENTS},
        "density": show(ingredient.density),
        "parent": parent_name,
        "synonyms": [synonym.name for synonym in ingredient.synonyms],
        "alternatives": list(alternatives),
        "tag_ids": sorted(tag.tag_id for tag in ingredient.tags),
        "unit_grams": {str(unit.unit_id): show(unit.grams) for unit in ingredient.units},
        "verified": ingredient.status == VERIFIED,
    }


async def alternatives_of(db: AsyncSession, ingredient_id: int | None) -> list[str]:
    """Names of the safe alternatives of a product, in the order the administrator gave."""
    if ingredient_id is None:
        return []
    found = await db.scalars(
        select(Ingredient.name)
        .join(IngredientAlternative, IngredientAlternative.alternative_id == Ingredient.id)
        .where(IngredientAlternative.ingredient_id == ingredient_id)
        .order_by(IngredientAlternative.position)
    )
    return list(found)


async def set_alternatives(db: AsyncSession, ingredient_id: int, ids: Sequence[int]) -> None:
    await db.execute(
        delete(IngredientAlternative).where(IngredientAlternative.ingredient_id == ingredient_id)
    )
    db.add_all(
        IngredientAlternative(ingredient_id=ingredient_id, alternative_id=i, position=n)
        for n, i in enumerate(ids)
    )


async def _alternative_ids(
    db: AsyncSession, own_name: str, names: str, errors: dict[str, str]
) -> list[int]:
    """Products named as alternatives; an error when one is unknown or is the product itself."""
    wanted: dict[str, str] = {}
    for line in names.splitlines():
        if name := clean_name(line):
            wanted.setdefault(normalize(name), name)
    if not wanted:
        return []
    if len(wanted) > MAX_ALTERNATIVES:
        errors["alternatives"] = f"Не больше {MAX_ALTERNATIVES} аналогов."
        return []
    if normalize(own_name) in wanted:
        errors["alternatives"] = "Продукт не может быть аналогом самого себя."
        return []
    rows = await db.execute(
        select(Ingredient.name_normalized, Ingredient.id).where(
            Ingredient.name_normalized.in_(list(wanted))
        )
    )
    found = {key: ingredient_id for key, ingredient_id in rows}
    missing = [name for key, name in wanted.items() if key not in found]
    if missing:
        errors["alternatives"] = "Нет в справочнике: " + ", ".join(missing) + "."
        return []
    return [found[key] for key in wanted]


async def parent_name(db: AsyncSession, ingredient: Ingredient) -> str:
    if ingredient.parent_id is None:
        return ""
    name = await db.scalar(select(Ingredient.name).where(Ingredient.id == ingredient.parent_id))
    return name or ""


async def _is_within(db: AsyncSession, ingredient_id: int, ancestor_id: int) -> bool:
    """Whether the first product is, directly or not, a kind of the second."""
    current: int | None = ingredient_id
    seen: set[int] = set()
    while current is not None and current not in seen:
        if current == ancestor_id:
            return True
        seen.add(current)
        current = await db.scalar(select(Ingredient.parent_id).where(Ingredient.id == current))
    return False


async def _apply(db: AsyncSession, ingredient: Ingredient, data: ProductData) -> list[int]:
    """Check the entered values and put them on the product; returns the alternatives."""
    errors: dict[str, str] = {}

    name = clean_name(data.name)
    if not _is_name(name):
        errors["name"] = f"Укажите название не длиннее {MAX_NAME_LENGTH} символов."
    elif await db.scalar(
        select(Ingredient.id).where(
            Ingredient.name_normalized == normalize(name),
            Ingredient.id.is_distinct_from(ingredient.id),
        )
    ):
        errors["name"] = "Такой продукт уже есть в справочнике или ждёт проверки."
    if data.source not in SOURCES:
        errors["source"] = "Укажите источник КБЖУ."

    if len(data.source_ref) > MAX_NAME_LENGTH or not data.source_ref.isprintable():
        errors["source_ref"] = "Неверный идентификатор источника."

    values: dict[str, Decimal | None] = {}
    for key, _, maximum in NUTRIENTS:
        try:
            values[key] = _number(data.nutrients.get(key, ""), Decimal(maximum))
        except ValueError:
            errors[key] = f"Число от 0 до {maximum} или пусто."
    weights = [values.get(key) or Decimal(0) for key in ("protein", "fat", "carbs")]
    if sum(weights) > 100:
        errors["protein"] = "Белков, жиров и углеводов вместе не может быть больше 100 г."

    try:
        density = _number(data.density, Decimal(5))
        if density == 0:
            raise ValueError
    except ValueError:
        errors["density"] = "Плотность: число больше 0 и не больше 5, или пусто."

    units: dict[int, Decimal] = {}
    for unit_id, text in data.unit_grams.items():
        try:
            grams = _number(text, MAX_GRAMS)
            if grams == 0:
                raise ValueError
        except ValueError:
            errors["units"] = "Вес единицы: число больше 0 или пусто."
        else:
            if grams is not None:
                units[unit_id] = grams

    synonyms: dict[str, str] = {}
    for line in data.synonyms.splitlines():
        synonym = clean_name(line)
        if synonym:
            synonyms.setdefault(normalize(synonym), synonym)
    if len(synonyms) > MAX_SYNONYMS or not all(map(_is_name, synonyms.values())):
        errors["synonyms"] = f"Синоним не длиннее {MAX_NAME_LENGTH} символов, не больше 30 строк."

    parent_id = None
    if parent := normalize(data.parent):
        parent_id = (
            await db.scalar(
                select(Ingredient.id).where(
                    Ingredient.name_normalized == parent,
                    Ingredient.id.is_distinct_from(ingredient.id),
                )
            )
            if parent.isprintable()
            else None
        )
        if parent_id is None:
            errors["parent"] = "Обобщающий продукт не найден."
        elif ingredient.id is not None and await _is_within(db, parent_id, ingredient.id):
            errors["parent"] = "Обобщающие продукты замыкаются по кругу."

    alternatives = await _alternative_ids(db, name, data.alternatives, errors)

    if errors:
        raise ProductError(errors)

    ingredient.name = name
    ingredient.name_normalized = normalize(name)
    ingredient.source = data.source
    for key, value in values.items():
        setattr(ingredient, key, value)
    ingredient.density = density
    ingredient.parent_id = parent_id
    ingredient.status = VERIFIED if data.verified else PENDING
    # Rows are updated in place: replacing them would break the unique constraints.
    known = {row.name_normalized: row for row in ingredient.synonyms}
    ingredient.synonyms = [
        known.get(key) or IngredientSynonym(name=value, name_normalized=key)
        for key, value in synonyms.items()
    ]
    tags = {row.tag_id: row for row in ingredient.tags}
    ingredient.tags = [tags.get(i) or IngredientTag(tag_id=i) for i in set(data.tag_ids)]
    measured = {row.unit_id: row for row in ingredient.units}
    ingredient.units = [measured.get(i) or IngredientUnit(unit_id=i) for i in units]
    for row in ingredient.units:
        row.grams = units[row.unit_id]
    return alternatives


async def _flush(db: AsyncSession) -> None:
    try:
        await db.flush()
    except IntegrityError as error:
        # The same name was added between the check and the write.
        raise ProductError({"name": "Такой продукт уже есть в справочнике."}) from error


async def create(
    db: AsyncSession, actor_id: int | None, data: ProductData, proposed_by: int | None = None
) -> int:
    ingredient = Ingredient(synonyms=[], units=[], tags=[], proposed_by=proposed_by)
    alternatives = await _apply(db, ingredient, data)
    ingredient.source_ref = data.source_ref or None
    db.add(ingredient)
    await _flush(db)
    await set_alternatives(db, ingredient.id, alternatives)
    if proposed_by is None:
        audit.record(
            db,
            actor_id,
            "ingredient.created",
            f"ingredient:{ingredient.id}",
            {"old": None, "new": ingredient.name},
        )
    await db.commit()
    return ingredient.id


async def update(
    db: AsyncSession, actor_id: int, ingredient: Ingredient, data: ProductData
) -> None:
    before = summary(
        ingredient, await parent_name(db, ingredient), await alternatives_of(db, ingredient.id)
    )
    alternatives = await _apply(db, ingredient, data)
    await _flush(db)
    await set_alternatives(db, ingredient.id, alternatives)
    await db.flush()
    await _recheck(db, ingredient.id)
    fresh = await load(db, ingredient.id)
    assert fresh is not None  # noqa: S101 - it was just written
    after = summary(fresh, await parent_name(db, fresh), await alternatives_of(db, fresh.id))
    changed = [key for key in before if before[key] != after[key]]
    if changed:
        audit.record(
            db,
            actor_id,
            "ingredient.updated",
            f"ingredient:{ingredient.id}",
            {
                "old": {key: before[key] for key in changed},
                "new": {key: after[key] for key in changed},
            },
        )
    await db.commit()


async def _recheck(db: AsyncSession, ingredient_id: int) -> None:
    await queue.enqueue(db, RECHECK, {"ingredient_id": ingredient_id})


async def verify(db: AsyncSession, actor_id: int, ingredient_ids: Sequence[int]) -> None:
    """Confirm several checked products at once."""
    checked = await db.scalars(
        update_rows(Ingredient)
        .where(Ingredient.id.in_(ingredient_ids), Ingredient.status == PENDING)
        .values(status=VERIFIED)
        .returning(Ingredient.id)
    )
    for ingredient_id in checked.all():
        audit.record(
            db,
            actor_id,
            "ingredient.verified",
            f"ingredient:{ingredient_id}",
            {"old": PENDING, "new": VERIFIED},
        )
        await _recheck(db, ingredient_id)
    await db.commit()


async def reject(db: AsyncSession, actor_id: int, ingredient_id: int) -> bool:
    """Delete a product that was never checked; checked ones stay."""
    try:
        name = await db.scalar(
            delete(Ingredient)
            .where(Ingredient.id == ingredient_id, Ingredient.status == PENDING)
            .returning(Ingredient.name)
        )
    except IntegrityError as error:
        await db.rollback()
        raise ProductInUseError from error
    if name is None:
        return False
    audit.record(
        db,
        actor_id,
        "ingredient.deleted",
        f"ingredient:{ingredient_id}",
        {"old": name, "new": None},
    )
    await db.commit()
    return True
