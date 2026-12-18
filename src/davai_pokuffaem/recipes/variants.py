"""Variants of a recipe (without nuts, vegan ...): which are offered and what they contain.

A variant is not a separate recipe: it is the same lines with some of them replaced. It is
offered only when every line that breaks its rules has an active replacement.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from davai_pokuffaem.recipes import nutrition
from davai_pokuffaem.recipes.nutrition import Facts, Nutrition

# What an author can make a replacement for. What each kind forbids is data: `variant_ban`.
KINDS = {
    "nut_free": "Без орехов",
    "lactose_free": "Без лактозы",
    "gluten_free": "Без глютена",
    "vegan": "Веганский",
}
ACTIVE = "active"
PENDING = "pending"
AWAITING_AUTHOR = "awaiting_author"
AUTHOR = "author"
AI = "ai"


@dataclass(frozen=True)
class Item:
    """A line of a recipe, or a replacement, with what the directory knows about the product."""

    key: str
    name: str
    grams: Decimal | None
    kcal: Decimal | None
    protein: Decimal | None
    fat: Decimal | None
    carbs: Decimal | None
    tags: frozenset[str]
    optional: bool = False


@dataclass(frozen=True)
class Swap:
    line_key: str
    kind: str
    # None removes the line.
    replacement: Item | None
    grams: Decimal | None
    active: bool


def conflicts(tags: frozenset[str], bans: Mapping[str, frozenset[str]]) -> list[str]:
    """Kinds that a product with these tags breaks."""
    return [kind for kind in KINDS if kind in bans and tags & bans[kind]]


def _counted(item: Item, grams: Decimal | None) -> nutrition.Line:
    return nutrition.Line(
        item.name, grams, item.kcal, item.protein, item.fat, item.carbs, item.optional
    )


def build(
    kind: str,
    items: Sequence[Item],
    swaps: Sequence[Swap],
    bans: Mapping[str, frozenset[str]],
    finished_weight: Decimal | None = None,
) -> Nutrition | None:
    """Nutrition of the variant, or None when the variant is not offered."""
    banned = bans.get(kind, frozenset())
    chosen = {swap.line_key: swap for swap in swaps if swap.kind == kind and swap.active}
    lines: list[nutrition.Line] = []
    broken = False
    for item in items:
        if not item.tags & banned:
            lines.append(_counted(item, item.grams))
            continue
        broken = True
        swap = chosen.get(item.key)
        if swap is None:
            return None
        if swap.replacement is None:
            continue
        if swap.replacement.tags & banned:
            # Whatever was stored, a replacement that breaks the rules is never used.
            return None
        lines.append(
            _counted(
                Item(
                    swap.replacement.key,
                    swap.replacement.name,
                    swap.grams,
                    swap.replacement.kcal,
                    swap.replacement.protein,
                    swap.replacement.fat,
                    swap.replacement.carbs,
                    swap.replacement.tags,
                    item.optional,
                ),
                swap.grams,
            )
        )
    if not broken:
        return None
    return nutrition.calculate(lines, finished_weight)


@dataclass(frozen=True)
class SportyLimits:
    max_kcal: Decimal
    max_carbs: Decimal
    min_protein: Decimal


def is_sporty(per_100g: Facts | None, missing: Sequence[str], limits: SportyLimits) -> bool:
    """Few calories and carbohydrates, much protein, per 100 g. Unknown values never qualify."""
    if per_100g is None or missing:
        return False
    return (
        per_100g.kcal <= limits.max_kcal
        and per_100g.carbs <= limits.max_carbs
        and per_100g.protein >= limits.min_protein
    )
