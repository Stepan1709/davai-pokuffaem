from decimal import Decimal

from davai_pokuffaem.recipes import variants
from davai_pokuffaem.recipes.variants import Item, Swap

BANS = {
    "nut_free": frozenset({"nuts", "peanut"}),
    "vegan": frozenset({"milk", "eggs", "meat"}),
}


def item(key: str, name: str, grams: str, kcal: str, *tags: str, optional: bool = False) -> Item:
    return Item(
        key,
        name,
        Decimal(grams),
        Decimal(kcal),
        Decimal(5),
        Decimal(5),
        Decimal(5),
        frozenset(tags),
        optional,
    )


FLOUR = item("a", "Мука", "200", "360")
WALNUT = item("b", "Грецкий орех", "100", "650", "nuts")
SEEDS = item("c", "Семечки", "100", "550")
PEANUT_BUTTER = item("d", "Арахисовая паста", "100", "600", "peanut")


def test_a_kind_is_not_offered_when_nothing_in_the_recipe_conflicts() -> None:
    assert variants.build("nut_free", [FLOUR], [], BANS) is None


def test_a_kind_is_not_offered_while_a_conflicting_line_has_no_replacement() -> None:
    assert variants.build("nut_free", [FLOUR, WALNUT], [], BANS) is None


def test_replacement_makes_the_kind_available_and_nutrition_follows_the_replacement() -> None:
    swap = Swap("b", "nut_free", SEEDS, Decimal(100), active=True)

    result = variants.build("nut_free", [FLOUR, WALNUT], [swap], BANS)

    assert result is not None
    assert result.total.kcal == Decimal("1270.00"), "200 g of flour at 360 and 100 g of seeds"


def test_removing_a_line_counts_nothing_for_it() -> None:
    swap = Swap("b", "nut_free", None, None, active=True)

    result = variants.build("nut_free", [FLOUR, WALNUT], [swap], BANS)

    assert result is not None and result.total.kcal == Decimal("720.00")


def test_replacement_that_is_banned_for_the_kind_is_never_used() -> None:
    swap = Swap("b", "nut_free", PEANUT_BUTTER, Decimal(100), active=True)

    assert variants.build("nut_free", [FLOUR, WALNUT], [swap], BANS) is None


def test_inactive_replacement_does_not_count() -> None:
    swap = Swap("b", "nut_free", SEEDS, Decimal(100), active=False)

    assert variants.build("nut_free", [FLOUR, WALNUT], [swap], BANS) is None


def test_optional_lines_decide_availability_but_not_nutrition() -> None:
    garnish = item("e", "Орех для посыпки", "10", "650", "nuts", optional=True)

    assert variants.build("nut_free", [FLOUR, garnish], [], BANS) is None
    swap = Swap("e", "nut_free", None, None, active=True)
    result = variants.build("nut_free", [FLOUR, garnish], [swap], BANS)
    assert result is not None and result.total.kcal == Decimal("720.00")


def test_swap_for_another_kind_does_not_help() -> None:
    swap = Swap("b", "vegan", SEEDS, Decimal(100), active=True)

    assert variants.build("nut_free", [FLOUR, WALNUT], [swap], BANS) is None


def test_unknown_values_of_a_replacement_are_reported_as_missing() -> None:
    unknown = Item("c", "Загадка", Decimal(100), None, None, None, None, frozenset(), False)
    swap = Swap("b", "nut_free", unknown, Decimal(100), active=True)

    result = variants.build("nut_free", [FLOUR, WALNUT], [swap], BANS)

    assert result is not None and result.missing == ("Загадка",)


def test_conflicts_names_the_kinds_a_product_breaks() -> None:
    assert variants.conflicts(frozenset({"nuts", "milk"}), BANS) == ["nut_free", "vegan"]
    assert variants.conflicts(frozenset(), BANS) == []


LIMITS = variants.SportyLimits(
    max_kcal=Decimal(200), max_carbs=Decimal(15), min_protein=Decimal(10)
)


def facts(kcal: str, protein: str, carbs: str) -> variants.Facts:
    return variants.Facts(Decimal(kcal), Decimal(protein), Decimal(0), Decimal(carbs))


def test_low_calorie_low_carb_high_protein_dish_is_sporty() -> None:
    assert variants.is_sporty(facts("150", "20", "5"), (), LIMITS)


def test_each_threshold_can_break_it() -> None:
    assert not variants.is_sporty(facts("250", "20", "5"), (), LIMITS)
    assert not variants.is_sporty(facts("150", "20", "30"), (), LIMITS)
    assert not variants.is_sporty(facts("150", "5", "5"), (), LIMITS)


def test_thresholds_are_inclusive() -> None:
    assert variants.is_sporty(facts("200", "10", "15"), (), LIMITS)


def test_unknown_nutrition_is_never_sporty() -> None:
    assert not variants.is_sporty(None, (), LIMITS)
    assert not variants.is_sporty(facts("150", "20", "5"), ("Загадка",), LIMITS)
