from decimal import Decimal

from davai_pokuffaem.recipes.nutrition import Line, calculate


def line(name: str, grams: str | None, kcal: str | None = "100", *, optional: bool = False) -> Line:
    value = Decimal(kcal) if kcal is not None else None
    return Line(
        name=name,
        grams=Decimal(grams) if grams is not None else None,
        kcal=value,
        protein=value and value / 10,
        fat=value and value / 20,
        carbs=value and value / 5,
        optional=optional,
    )


def test_totals_are_weighed_by_grams() -> None:
    result = calculate([line("мука", "200"), line("вода", "100", "0")], None)

    assert result.total.kcal == 200
    assert (result.total.protein, result.total.fat, result.total.carbs) == (20, 10, 40)
    assert result.weight == 300
    assert result.missing == ()


def test_optional_and_to_taste_lines_are_left_out() -> None:
    lines = [line("мука", "100"), line("орехи", "50", optional=True), line("соль", None, "0")]

    result = calculate(lines, None)

    assert result.total.kcal == 100
    assert result.weight == 100


def test_finished_weight_replaces_the_raw_one_for_100_grams() -> None:
    result = calculate([line("мука", "200")], Decimal(150))

    assert result.weight == 150
    assert result.per_100g().kcal == Decimal("133.33")
    assert result.total.kcal == 200


def test_per_serving_and_per_100_grams() -> None:
    result = calculate([line("мука", "200")], None)

    assert result.per_serving(4).kcal == 50
    assert result.per_100g().kcal == 100


def test_unknown_values_are_named_and_not_counted_as_zero() -> None:
    result = calculate([line("мука", "100"), line("загадка", "100", None)], None)

    assert result.missing == ("загадка",)
    assert result.total.kcal == 100
    assert result.weight == 200


def test_no_counted_weight_gives_no_per_100_grams() -> None:
    result = calculate([line("соль", None)], None)

    assert result.per_100g() is None
