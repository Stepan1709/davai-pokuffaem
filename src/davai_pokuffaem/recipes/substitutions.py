"""Replacements of ingredients written by authors: checks, states, variants."""

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core import site_settings
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.grams import UnknownConversionError
from davai_pokuffaem.ingredients.models import Ingredient, IngredientTag, Tag, Unit
from davai_pokuffaem.recipes import nutrition, variants
from davai_pokuffaem.recipes.models import RecipeIngredient, Substitution, VariantBan
from davai_pokuffaem.recipes.variants import (
    ACTIVE,
    AI,
    AUTHOR,
    AWAITING_AUTHOR,
    KINDS,
    PENDING,
    Item,
    Swap,
)

VERIFIED = "verified"


@dataclass
class SubData:
    """What the author typed for one line and one kind of variant."""

    name: str = ""
    quantity: str = ""
    unit_id: int | None = None
    remove: bool = False
    # The author confirms a replacement whose line has changed.
    ok: bool = False
    awaiting: bool = False
    # Filled in when the form is shown: the replacement was not checked yet.
    pending: bool = False


@dataclass(frozen=True)
class Built:
    """A line of the revision that is being saved, with its product and the typed row."""

    row: int
    line: RecipeIngredient
    product: Ingredient


def signature(line: RecipeIngredient) -> str:
    return f"{line.ingredient_id}:{line.grams}"


async def bans(db: AsyncSession) -> dict[str, frozenset[str]]:
    found: dict[str, set[str]] = {}
    rows = await db.execute(
        select(VariantBan.kind, Tag.code).join(Tag, Tag.id == VariantBan.tag_id)
    )
    for kind, code in rows:
        found.setdefault(kind, set()).add(code)
    return {kind: frozenset(codes) for kind, codes in found.items()}


async def tags_of(db: AsyncSession, ingredient_ids: Sequence[int]) -> dict[int, frozenset[str]]:
    found: dict[int, set[str]] = {}
    rows = await db.execute(
        select(IngredientTag.ingredient_id, Tag.code)
        .join(Tag, Tag.id == IngredientTag.tag_id)
        .where(IngredientTag.ingredient_id.in_(set(ingredient_ids)))
    )
    for ingredient_id, code in rows:
        found.setdefault(ingredient_id, set()).add(code)
    return {key: frozenset(value) for key, value in found.items()}


async def conflict_kinds(db: AsyncSession, name: str, user_id: int) -> list[str]:
    """Kinds of variant that a product breaks: the editor offers a replacement for them."""
    product = await products.find(db, name, user_id)
    if product is None:
        return []
    return variants.conflicts(
        (await tags_of(db, [product.id])).get(product.id, frozenset()), await bans(db)
    )


async def prepare(
    db: AsyncSession,
    revision_id: int,
    built: Sequence[Built],
    typed: Mapping[int, Mapping[str, SubData]],
    author_id: int,
    units: Mapping[int, Unit],
    parse_amount: Callable[[str, Decimal], Decimal | None],
    max_quantity: Decimal,
    errors: dict[str, str],
) -> list[Substitution]:
    """Replacements the revision will have after saving: the author's ones from the form and the
    model's ones that are still right. Problems of the form go to `errors`."""
    forbidden = await bans(db)
    tags = await tags_of(db, [b.product.id for b in built])
    existing = {
        (s.line_key, s.kind): s
        for s in await db.scalars(
            select(Substitution).where(Substitution.revision_id == revision_id)
        )
    }
    result: list[Substitution] = []
    taken: set[tuple[uuid.UUID, str]] = set()
    for item in built:
        for kind, data in typed.get(item.row, {}).items():
            if kind not in KINDS or not (data.name.strip() or data.remove):
                continue
            where = f"sub_{item.row}_{kind}"
            if kind not in variants.conflicts(tags.get(item.product.id, frozenset()), forbidden):
                errors[where] = (
                    f"«{item.product.name}» не мешает виду «{KINDS[kind]}»: замена не нужна."
                )
                continue
            replacement: Ingredient | None = None
            if not data.remove:
                replacement = await products.find(db, data.name, author_id)
                if replacement is None:
                    errors[where] = (
                        f"Продукт «{data.name.strip()[:60]}» не найден. Выберите из подсказок."
                    )
                    continue
                broken = (await tags_of(db, [replacement.id])).get(replacement.id, frozenset())
                if broken & forbidden.get(kind, frozenset()):
                    errors[where] = f"«{replacement.name}» не подходит для вида «{KINDS[kind]}»."
                    continue
            quantity, unit_id, grams = item.line.quantity, item.line.unit_id, item.line.grams
            if replacement is not None and data.quantity.strip():
                try:
                    quantity = parse_amount(data.quantity, max_quantity)
                except ValueError:
                    errors[where] = "Количество замены: число больше нуля."
                    continue
                unit = units.get(data.unit_id) if data.unit_id is not None else None
                if quantity is None or unit is None:
                    errors[where] = "Укажите количество и единицу замены."
                    continue
                unit_id = unit.id
                try:
                    grams = (
                        await products.grams_of(db, replacement.id, quantity, unit.id)
                    ).quantize(nutrition.CENT)
                except UnknownConversionError:
                    errors[where] = f"Для «{replacement.name}» нет веса единицы «{unit.name}»."
                    continue
            elif replacement is None:
                quantity, unit_id, grams = None, None, None
            sig = signature(item.line)
            previous = existing.get((item.line.line_key, kind))
            status = PENDING if replacement and replacement.status != VERIFIED else ACTIVE
            if previous and previous.origin == AUTHOR and previous.line_sig != sig and not data.ok:
                status, sig = AWAITING_AUTHOR, previous.line_sig
            taken.add((item.line.line_key, kind))
            result.append(
                Substitution(
                    revision_id=revision_id,
                    line_key=item.line.line_key,
                    kind=kind,
                    ingredient_id=replacement.id if replacement else None,
                    quantity=quantity,
                    unit_id=unit_id,
                    grams=grams,
                    origin=AUTHOR,
                    status=status,
                    line_sig=sig,
                )
            )
    current = {b.line.line_key: signature(b.line) for b in built}
    for (key, kind), old in existing.items():
        # A replacement made by the model stays only while its line is the same.
        if old.origin == AI and (key, kind) not in taken and current.get(key) == old.line_sig:
            result.append(
                Substitution(
                    revision_id=revision_id,
                    line_key=key,
                    kind=kind,
                    ingredient_id=old.ingredient_id,
                    quantity=old.quantity,
                    unit_id=old.unit_id,
                    grams=old.grams,
                    origin=AI,
                    status=old.status,
                    line_sig=old.line_sig,
                )
            )
    return result


async def replace_all(db: AsyncSession, revision_id: int, subs: Sequence[Substitution]) -> None:
    await db.execute(delete(Substitution).where(Substitution.revision_id == revision_id))
    db.add_all(subs)


def _item(
    key: str, product: Ingredient, grams: Decimal | None, tags: frozenset[str], optional: bool
) -> Item:
    return Item(
        key,
        product.name,
        grams,
        product.kcal,
        product.protein,
        product.fat,
        product.carbs,
        tags,
        optional,
    )


async def summarize(
    db: AsyncSession,
    built: Sequence[Built],
    subs: Sequence[Substitution],
    finished_weight: Decimal | None,
) -> dict[str, dict[str, object]]:
    """Nutrition of every variant that is offered, as stored on the revision."""
    forbidden = await bans(db)
    replacements = {s.ingredient_id for s in subs if s.ingredient_id is not None}
    names = (
        {
            row.id: row
            for row in await db.scalars(select(Ingredient).where(Ingredient.id.in_(replacements)))
        }
        if replacements
        else {}
    )
    tags = await tags_of(db, [b.product.id for b in built] + list(replacements))
    items = [
        _item(
            str(b.line.line_key),
            b.product,
            b.line.grams,
            tags.get(b.product.id, frozenset()),
            b.line.optional,
        )
        for b in built
    ]
    swaps = []
    for sub in subs:
        product = names.get(sub.ingredient_id) if sub.ingredient_id is not None else None
        replacement = (
            _item(str(sub.line_key), product, sub.grams, tags.get(product.id, frozenset()), False)
            if product
            else None
        )
        swaps.append(
            Swap(str(sub.line_key), sub.kind, replacement, sub.grams, sub.status == ACTIVE)
        )
    found: dict[str, dict[str, object]] = {}
    for kind in KINDS:
        result = variants.build(kind, items, swaps, forbidden, finished_weight)
        if result is not None:
            found[kind] = {
                "kcal": str(result.total.kcal),
                "protein": str(result.total.protein),
                "fat": str(result.total.fat),
                "carbs": str(result.total.carbs),
                "weight": str(result.weight),
                "missing": list(result.missing),
            }
    return found


async def sporty_limits(db: AsyncSession) -> variants.SportyLimits:
    return variants.SportyLimits(
        Decimal(await site_settings.get_number(db, site_settings.SPORTY_MAX_KCAL)),
        Decimal(await site_settings.get_number(db, site_settings.SPORTY_MAX_CARBS)),
        Decimal(await site_settings.get_number(db, site_settings.SPORTY_MIN_PROTEIN)),
    )


async def copy_to(db: AsyncSession, source_id: int, draft_id: int) -> None:
    """A new draft starts with the replacements of the published text."""
    for sub in await db.scalars(select(Substitution).where(Substitution.revision_id == source_id)):
        db.add(
            Substitution(
                revision_id=draft_id,
                line_key=sub.line_key,
                kind=sub.kind,
                ingredient_id=sub.ingredient_id,
                quantity=sub.quantity,
                unit_id=sub.unit_id,
                grams=sub.grams,
                origin=sub.origin,
                status=sub.status,
                line_sig=sub.line_sig,
            )
        )
