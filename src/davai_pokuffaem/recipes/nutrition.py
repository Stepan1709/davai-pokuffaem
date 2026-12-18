"""Calories, protein, fat and carbohydrates of a dish, from its ingredients."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

CENT = Decimal("0.01")


@dataclass(frozen=True)
class Facts:
    kcal: Decimal
    protein: Decimal
    fat: Decimal
    carbs: Decimal

    def times(self, factor: Decimal) -> Facts:
        return Facts(*(value * factor for value in self._values()))

    def rounded(self) -> Facts:
        return Facts(*(value.quantize(CENT) for value in self._values()))

    def _values(self) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        return self.kcal, self.protein, self.fat, self.carbs


@dataclass(frozen=True)
class Line:
    """An ingredient. Values are per 100 g; None means the directory does not know."""

    name: str
    grams: Decimal | None
    kcal: Decimal | None
    protein: Decimal | None
    fat: Decimal | None
    carbs: Decimal | None
    optional: bool = False


@dataclass(frozen=True)
class Nutrition:
    total: Facts
    # Grams that 100 g is measured against: the finished dish or else the raw products.
    weight: Decimal
    # Ingredients with an unknown value: the totals are then lower than the truth.
    missing: tuple[str, ...]

    def per_serving(self, servings: int) -> Facts:
        return self.total.times(Decimal(1) / servings).rounded()

    def per_100g(self) -> Facts | None:
        if self.weight <= 0:
            return None
        return self.total.times(Decimal(100) / self.weight).rounded()


def calculate(lines: Sequence[Line], finished_weight: Decimal | None) -> Nutrition:
    """Optional and "to taste" ingredients do not take part."""
    totals = [Decimal(0)] * 4
    raw_weight = Decimal(0)
    missing: list[str] = []
    for line in lines:
        if line.optional or line.grams is None:
            continue
        raw_weight += line.grams
        values = (line.kcal, line.protein, line.fat, line.carbs)
        if None in values:
            missing.append(line.name)
            # What is known still counts: a partial answer, flagged as such.
        for index, value in enumerate(values):
            if value is not None:
                totals[index] += line.grams * value / 100
    weight = finished_weight if finished_weight else raw_weight
    return Nutrition(Facts(*totals).rounded(), weight, tuple(dict.fromkeys(missing)))
