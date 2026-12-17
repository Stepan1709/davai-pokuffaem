"""Conversion of a recipe quantity to grams."""

from decimal import Decimal

MASS = "mass"
VOLUME = "volume"
PIECE = "piece"


class UnknownConversionError(Exception):
    """There is no way to turn this unit of this product into grams."""


def to_grams(
    quantity: Decimal,
    unit_kind: str,
    factor: Decimal | None,
    *,
    density: Decimal | None = None,
    unit_grams: Decimal | None = None,
) -> Decimal:
    """`factor` is grams in a mass unit or millilitres in a volume unit."""
    # What was measured for this very product is better than a general rule.
    if unit_grams is not None:
        return quantity * unit_grams
    if unit_kind == MASS and factor is not None:
        return quantity * factor
    if unit_kind == VOLUME and factor is not None and density is not None:
        return quantity * factor * density
    raise UnknownConversionError
