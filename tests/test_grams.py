from decimal import Decimal

import pytest

from davai_pokuffaem.ingredients.grams import UnknownConversionError, to_grams


def grams(quantity: str, kind: str, factor: str | None = None, **data: str) -> Decimal:
    return to_grams(
        Decimal(quantity),
        kind,
        Decimal(factor) if factor else None,
        density=Decimal(data["density"]) if "density" in data else None,
        unit_grams=Decimal(data["unit_grams"]) if "unit_grams" in data else None,
    )


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (grams("2", "mass", "1000"), "2000"),
        (grams("2", "volume", "15", density="0.9"), "27"),
        (grams("3", "piece", unit_grams="55"), "165"),
        # The weight measured for this product wins over the general rule.
        (grams("1", "volume", "250", density="1", unit_grams="160"), "160"),
    ],
)
def test_quantity_is_converted_to_grams(result: Decimal, expected: str) -> None:
    assert result == Decimal(expected)


@pytest.mark.parametrize(("kind", "factor"), [("volume", "15"), ("piece", None), ("odd", "1")])
def test_unknown_pair_is_an_error_not_zero(kind: str, factor: str | None) -> None:
    with pytest.raises(UnknownConversionError):
        grams("1", kind, factor)
