"""The arithmetic of «Подойдёт вам»: no database."""

from davai_pokuffaem.match import scoring
from davai_pokuffaem.match.scoring import (
    Choices,
    Dish,
    Site,
    Taste,
    learn,
    percent,
    sides,
)

ITALIAN, RUSSIAN, THAI = 1, 2, 3
LUNCH, DESSERT = 1, 2
SALT, PASTA, CHEESE, BEET, PEANUT, RICE = range(1, 7)
SITE = Site(
    total=200,
    cuisines={ITALIAN: 40, RUSSIAN: 100, THAI: 20},
    kinds={LUNCH: 120, DESSERT: 80},
    products={SALT: 190, PASTA: 20, CHEESE: 40, BEET: 25, PEANUT: 10, RICE: 40},
)


def dish(id_: int, cuisine: int, *products: int, kind: int = LUNCH, minutes: int = 30) -> Dish:
    return Dish(id_, cuisine, kind, None, minutes, (SALT, *products))


def lover(*opinions: tuple[int, int], choices: Choices | None = None) -> Taste:
    """One who cooked six Italian dishes with pasta."""
    cooked = [(dish(n, ITALIAN, PASTA, CHEESE), 5.0) for n in range(6)]
    return learn(cooked, dict(opinions), choices or Choices(), SITE, 6)


def test_what_is_like_the_chosen_suits_more_than_the_rest() -> None:
    taste = lover()
    same, near, far = (
        percent(d, taste, SITE)
        for d in (
            dish(50, ITALIAN, PASTA, CHEESE),
            dish(51, RUSSIAN, PASTA),
            dish(52, THAI, PEANUT, kind=DESSERT),
        )
    )
    assert same > 80 > near > far
    assert 1 <= far < 50


def test_a_big_cuisine_is_not_loved_for_being_big() -> None:
    # Half of the site is Russian, and so is half of what was chosen: nothing special.
    chosen = [(dish(n, RUSSIAN if n % 2 else ITALIAN), 5.0) for n in range(20)]
    taste = learn(chosen, {}, Choices(), SITE, 20)
    assert abs(taste.cuisines[RUSSIAN]) < 0.1
    assert taste.cuisines[ITALIAN] > 0.9


def test_a_dish_that_was_not_liked_speaks_against_its_kind() -> None:
    good = [(dish(n, ITALIAN, PASTA), 5.0) for n in range(4)]
    bad = [(dish(n, THAI, PEANUT), -7.0) for n in range(10, 13)]
    without = learn(good, {}, Choices(), SITE, 7)
    taste = learn(good + bad, {}, Choices(), SITE, 7)
    other = dish(60, THAI, PEANUT)
    assert percent(other, taste, SITE) < percent(other, without, SITE) - 5
    assert sides(other, taste, SITE).cuisine < 0


def test_the_very_dish_goes_by_what_was_said_of_it() -> None:
    disliked = lover((50, -1))
    liked = lover((52, 1))
    assert percent(dish(50, ITALIAN, PASTA, CHEESE), disliked, SITE) <= 10
    assert percent(dish(52, THAI, PEANUT), liked, SITE) >= 90
    # So-so leaves it to the rest.
    assert percent(dish(50, ITALIAN, PASTA), lover((50, 0)), SITE) == percent(
        dish(50, ITALIAN, PASTA), lover(), SITE
    )


def test_marks_by_hand_are_stronger_than_what_was_noticed() -> None:
    thai = Choices(cuisines={THAI: 1, ITALIAN: -1})
    taste = lover(choices=thai)
    assert taste.cuisines[THAI] == 1 and taste.cuisines[ITALIAN] == -1
    # And are enough without any dish.
    new = learn([], {}, Choices(cuisines={THAI: 1}, products={PEANUT: 1}), SITE, 2)
    assert percent(dish(70, THAI, PEANUT), new, SITE) > 70 > percent(dish(71, RUSSIAN), new, SITE)


def test_a_product_one_does_not_like_spoils_a_good_dish() -> None:
    hates = lover(choices=Choices(products={CHEESE: -1}))
    with_cheese, without = dish(50, ITALIAN, PASTA, CHEESE), dish(51, ITALIAN, PASTA)
    assert sides(with_cheese, hates, SITE).product <= -0.8
    assert percent(with_cheese, hates, SITE) < percent(without, hates, SITE) - 25


def test_longer_than_usual_is_worse_and_quicker_is_not() -> None:
    taste = lover()
    quick, usual, long, unknown = (
        sides(Dish(1, None, None, None, m, ()), taste, SITE).time for m in (10, 30, 240, None)
    )
    assert quick == usual == 0.5 and long == -1 and unknown == 0


def test_there_is_always_an_answer() -> None:
    nothing = learn([], {}, Choices(), Site(0, {}, {}, {}), 0)
    assert percent(Dish(1, None, None, None, None, ()), nothing, Site(0, {}, {}, {})) == 50
    assert percent(dish(1, ITALIAN, PASTA), nothing, SITE) == 50


def test_the_first_of_the_top_says_more_than_the_last() -> None:
    assert scoring.worth(0, 10) == 10 and scoring.worth(9, 10) == 5
    # The second of two is no stranger.
    assert scoring.worth(1, 2) > 8


def test_tastes_are_alike_by_what_is_clear_in_both() -> None:
    one = Taste(cuisines={1: 1.0, 2: -0.2}, products={1: 0.8, 2: 0.5})
    assert scoring.alike(one, one) == 99
    stranger = Taste(cuisines={3: 1.0}, products={4: 0.9})
    assert scoring.alike(one, stranger) == 1
    opposite = Taste(cuisines={1: -1.0}, products={1: -1.0})
    assert scoring.alike(one, opposite) == 1
    near = Taste(cuisines={1: 0.9}, products={1: 0.2, 4: 0.9})
    assert 1 < (scoring.alike(one, near) or 0) < 99
    # Nothing clear is not «nothing in common».
    assert scoring.alike(one, Taste(cuisines={2: 0.05})) is None
