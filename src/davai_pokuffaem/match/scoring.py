"""How well a dish suits a person, from 0 to 100. Pure arithmetic: no database, no texts.

A taste is a set of leanings from -1 to 1: to cuisines, kinds of dish, products and authors. What
counts is not how often something was chosen but how much more often than it occurs on the site.
What the person marked by hand is stronger than what is guessed. 50 is "nothing speaks for or
against"; more marks make the number surer, not bigger.
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

# Below so many marks nothing is told: it would be a guess.
ENOUGH = 5
# Average choices added to those of the person, in the weight of the signals.
PRIOR = 15.0
# From this leaning on a taste is clear; a weaker one is not made to look as strong.
CLEAR = 0.3
# What each side of a dish weighs; together 1.
PRODUCT, CUISINE, KIND, TIME, AUTHOR = 0.35, 0.30, 0.15, 0.10, 0.10
# A product the person does not like spoils the rest of the products.
SPOILT = -0.8
# Longer than usual by so many times is as bad as it gets.
MUCH_LONGER = 4.0
LIKED, DISLIKED = 90, 10


@dataclass(frozen=True)
class Dish:
    id: int
    cuisine: int | None
    kind: int | None
    author: int | None
    minutes: int | None
    products: tuple[int, ...]


@dataclass
class Site:
    """How often everything occurs: in how many dishes of `total`."""

    total: int
    cuisines: dict[int, int]
    kinds: dict[int, int]
    products: dict[int, int]


@dataclass
class Choices:
    """Marked by hand: 1 for liked, -1 for not."""

    cuisines: dict[int, int] = field(default_factory=dict)
    kinds: dict[int, int] = field(default_factory=dict)
    products: dict[int, int] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.cuisines) + len(self.kinds) + len(self.products)


@dataclass
class Taste:
    # Different dishes marked in any way, and choices made by hand.
    marks: int = 0
    cuisines: dict[int, float] = field(default_factory=dict)
    kinds: dict[int, float] = field(default_factory=dict)
    products: dict[int, float] = field(default_factory=dict)
    authors: dict[int, float] = field(default_factory=dict)
    # Products marked by hand as not liked.
    spoilers: list[int] = field(default_factory=list)
    # How long the dishes they choose usually take.
    minutes: float | None = None
    # What the products of the dishes they liked come to: the measure for others.
    usual: float = 0.0
    # What they said of dishes they cooked: recipe -> 1, 0 or -1.
    opinions: dict[int, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Side:
    """One side of a dish: how well it suits, from -1 to 1."""

    product: float
    cuisine: float
    kind: float
    time: float
    author: float

    @property
    def sum(self) -> float:
        return (
            PRODUCT * self.product
            + CUISINE * self.cuisine
            + KIND * self.kind
            + TIME * self.time
            + AUTHOR * self.author
        )


def _lift(weight: float, all_weight: float, count: int, total: int) -> float:
    """How much more often this is chosen than it occurs: 0 is no more, up to 1, down to -1."""
    usual = count / max(total, 1)
    chosen = (weight + PRIOR * usual) / (all_weight + PRIOR)
    lift = (chosen + 0.01) / (usual + 0.01)
    return (lift - 1) / (lift + 1)


def _leanings(
    good: Mapping[int, float],
    bad: Mapping[int, float],
    all_good: float,
    all_bad: float,
    counts: Mapping[int, int],
    total: int,
    by_hand: Mapping[int, int],
) -> dict[int, float]:
    found: dict[int, float] = {}
    for key, count in counts.items():
        liked = _lift(good.get(key, 0.0), all_good, count, total)
        # Not chosen is not disliked: it may be just unknown.
        value = liked if liked > 0 else liked / 2
        if bad.get(key):
            value -= max(0.0, _lift(bad[key], all_bad, count, total))
        found[key] = value
    strongest = max([CLEAR, *found.values()])
    found = {
        key: max(-1.0, value / strongest if value > 0 else value) for key, value in found.items()
    }
    return found | {key: float(value) for key, value in by_hand.items()}


def _rarity(product: int, site: Site) -> float:
    """A rare product says more than salt, which is in every dish."""
    return math.log((site.total + 1) / site.products.get(product, 1))


def _products(dish: Dish, taste: Taste, site: Site) -> float:
    weights = {product: _rarity(product, site) for product in dish.products}
    whole = sum(weights.values())
    if not whole:
        return 0.0
    return sum(taste.products.get(p, 0.0) * weight for p, weight in weights.items()) / whole


def learn(
    signals: Iterable[tuple[Dish, float]],
    opinions: Mapping[int, int],
    choices: Choices,
    site: Site,
    marks: int,
) -> Taste:
    """The taste behind these dishes: the weight says how strong a sign is, below 0 against."""
    signals = list(signals)
    sums: dict[str, tuple[defaultdict[int, float], defaultdict[int, float]]] = {
        name: (defaultdict(float), defaultdict(float)) for name in ("cuisine", "kind", "product")
    }
    authors: defaultdict[int, float] = defaultdict(float)
    whole = [0.0, 0.0]
    logs = 0.0
    timed = 0.0
    for dish, weight in signals:
        side, size = (0, weight) if weight > 0 else (1, -weight)
        whole[side] += size
        if dish.cuisine is not None:
            sums["cuisine"][side][dish.cuisine] += size
        if dish.kind is not None:
            sums["kind"][side][dish.kind] += size
        for product in dish.products:
            sums["product"][side][product] += size
        if dish.author is not None:
            authors[dish.author] += weight
        if weight > 0 and dish.minutes:
            logs += weight * math.log(dish.minutes)
            timed += weight

    known = set(sums["product"][0]) | set(sums["product"][1]) | set(choices.products)
    most = max([PRIOR, *authors.values()])
    taste = Taste(
        marks=marks,
        cuisines=_leanings(
            *sums["cuisine"], whole[0], whole[1], site.cuisines, site.total, choices.cuisines
        ),
        kinds=_leanings(*sums["kind"], whole[0], whole[1], site.kinds, site.total, choices.kinds),
        products=_leanings(
            *sums["product"],
            whole[0],
            whole[1],
            {p: site.products.get(p, 1) for p in known},
            site.total,
            choices.products,
        ),
        authors={a: max(-1.0, w / most) for a, w in authors.items()},
        spoilers=sorted(p for p, likes in choices.products.items() if likes < 0),
        minutes=math.exp(logs / timed) if timed else None,
        opinions=dict(opinions),
    )
    good = [(_products(dish, taste, site), weight) for dish, weight in signals if weight > 0]
    if good:
        taste.usual = sum(v * w for v, w in good) / sum(w for _, w in good)
    return taste


def worth(index: int, count: int) -> float:
    """What a liked dish at this place of the top says: the first one twice as much as the last."""
    return 10.0 - 5.0 * index / max(count - 1, 4)


# Weaker leanings are noise: not chosen is not disliked.
FOR, AGAINST = 0.1, -0.4


def _alike(one: Mapping[int, float], other: Mapping[int, float]) -> float | None:
    """The cosine of two sets of clear leanings; None when one of them has none."""
    a, b = (
        {key: value for key, value in side.items() if value >= FOR or value <= AGAINST}
        for side in (one, other)
    )
    if not a or not b:
        return None
    sizes = math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))
    return sum(value * b.get(key, 0.0) for key, value in a.items()) / sizes


def alike(one: Taste, other: Taste) -> int | None:
    """How much two tastes are alike, in percent, by cuisines, products and kinds of dishes."""
    found = [
        (weight, value)
        for weight, value in (
            (PRODUCT, _alike(one.products, other.products)),
            (CUISINE, _alike(one.cuisines, other.cuisines)),
            (KIND, _alike(one.kinds, other.kinds)),
        )
        if value is not None
    ]
    if not found:
        return None
    value = sum(w * v for w, v in found) / sum(w for w, _ in found)
    # Nothing in common is near zero; the lower part is stretched, for most people stand there.
    return max(1, min(99, round(100 * max(0.0, value) ** 0.6)))


def _time(minutes: int | None, usual: float | None) -> float:
    if not minutes or not usual:
        return 0.0
    longer = minutes / (usual * 1.25)
    if longer <= 1:
        return 0.5
    return max(-1.0, 0.5 - 1.5 * math.log(longer) / math.log(MUCH_LONGER))


def sides(dish: Dish, taste: Taste, site: Site) -> Side:
    product = _products(dish, taste, site) / max(taste.usual, 0.1)
    if any(p in dish.products for p in taste.spoilers):
        product = min(product, SPOILT)
    return Side(
        product=max(-1.0, min(1.0, product)),
        cuisine=taste.cuisines.get(dish.cuisine, 0.0) if dish.cuisine is not None else 0.0,
        kind=taste.kinds.get(dish.kind, 0.0) if dish.kind is not None else 0.0,
        time=_time(dish.minutes, taste.minutes),
        author=taste.authors.get(dish.author, 0.0) if dish.author is not None else 0.0,
    )


def percent(dish: Dish, taste: Taste, site: Site) -> int:
    value = sides(dish, taste, site).sum
    # The middle is stretched: all sides at once are rarely at their best.
    found = round(50 + math.copysign(50 * abs(value) ** 0.8, value))
    opinion = taste.opinions.get(dish.id)
    if opinion == 1:
        found = max(found, LIKED)
    elif opinion == -1:
        found = min(found, DISLIKED)
    return max(1, min(99, found))
