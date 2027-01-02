"""«Подойдёт вам»: the taste of a person, the percent for a dish and the words that explain it."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from redis.asyncio import Redis
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.catalog.search import Card
from davai_pokuffaem.core import cache as store
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.models import Ingredient
from davai_pokuffaem.match import scoring
from davai_pokuffaem.match.models import DishOpinion, TasteChoice
from davai_pokuffaem.profiles import service as profiles
from davai_pokuffaem.profiles.models import HealthProfile
from davai_pokuffaem.profiles.warnings import Verdict
from davai_pokuffaem.recipes.models import Cuisine, DishType, Recipe

KEEP_SECONDS = 60 * 60
MAX_PRODUCTS = 50
# Of a kind: so many are named in an explanation and on the page of taste.
NAMED, NOTICED = 3, 5
# From this on a side is worth a word.
TELLS = 0.45
# A portion with no more than this part of the day fits the goal.
FITS = Decimal("0.35")
NO_CUISINE = "other"

_SITE = store.adapter(scoring.Site)
_TASTE = store.adapter(scoring.Taste)
_PERCENTS = store.adapter(dict[int, int])

# The weights of what was done, half as strong after half a year. An opinion takes the place of
# all other signs of the same dish: cooked does not mean liked.
_SIGNALS = text("""
SELECT s.recipe_id, coalesce(max(o.liked), 9) AS opinion, bool_or(s.marked) AS marked,
       sum(s.weight * power(0.5, extract(epoch FROM now() - s.at)::float8 / 86400 / 180)) AS weight
  FROM (
    SELECT recipe_id, 5 AS weight, max(cooked_at) AS at, true AS marked FROM cooked
     WHERE user_id = :user GROUP BY recipe_id
    UNION ALL
    SELECT pr.recipe_id, 5, max(p.created_at), true FROM post p
      JOIN post_recipe pr ON pr.post_id = p.id WHERE p.author_id = :user GROUP BY pr.recipe_id
    UNION ALL
    SELECT recipe_id, 4, created_at, true FROM favorite WHERE user_id = :user
    UNION ALL
    SELECT recipe_id, 3, created_at, true FROM recipe_like WHERE user_id = :user
    UNION ALL
    SELECT recipe_id, 0, created_at, true FROM dish_opinion WHERE user_id = :user
    UNION ALL
    SELECT id, 2, created_at, false FROM recipe WHERE author_id = :user
  ) s LEFT JOIN dish_opinion o ON o.user_id = :user AND o.recipe_id = s.recipe_id
 GROUP BY s.recipe_id""")
_OPINION = {1: 7.0, 0: 1.0, -1: -7.0}
# Changes with everything the taste is made of, so that nobody has to remember to reset it.
_TRACE = text("""
SELECT concat_ws('|',
  (SELECT count(*) || ':' || max(cooked_at) FROM cooked WHERE user_id = :user),
  (SELECT count(*) || ':' || max(created_at) FROM post WHERE author_id = :user),
  (SELECT count(*) || ':' || max(created_at) FROM favorite WHERE user_id = :user),
  (SELECT count(*) || ':' || max(created_at) FROM recipe_like WHERE user_id = :user),
  (SELECT count(*) || ':' || max(created_at) || ':' || sum(liked) || ':'
      || coalesce(string_agg(recipe_id || '.' || place, ',' ORDER BY recipe_id), '')
     FROM dish_opinion WHERE user_id = :user),
  (SELECT string_agg(concat_ws('.', cuisine_id, dish_type_id, ingredient_id, likes), ','
                     ORDER BY id) FROM taste_choice WHERE user_id = :user))""")
_DISHES = """
SELECT rs.recipe_id, nullif(rs.cuisine_id, (SELECT id FROM cuisine WHERE code = 'other')),
       rs.dish_type_id, r.author_id, rs.total_minutes, rs.ingredient_ids, r.slug
  FROM recipe_search rs JOIN recipe r ON r.id = rs.recipe_id"""


def _dish(row: Sequence[object]) -> scoring.Dish:
    id_, cuisine, kind, author, minutes, ingredient_ids = row[:6]
    return scoring.Dish(id_, cuisine, kind, author, minutes, tuple(ingredient_ids))  # type: ignore[arg-type]


async def site(db: AsyncSession, cache: Redis) -> scoring.Site:
    async def load() -> scoring.Site:
        async def counts(sql: str) -> dict[int, int]:
            return {key: count for key, count in await db.execute(text(sql))}

        return scoring.Site(
            total=await db.scalar(text("SELECT count(*) FROM recipe_search")) or 0,
            cuisines=await counts(
                "SELECT cuisine_id, count(*) FROM recipe_search JOIN cuisine c ON c.id = cuisine_id"
                " WHERE c.code <> 'other' GROUP BY 1"
            ),
            kinds=await counts(
                "SELECT dish_type_id, count(*) FROM recipe_search"
                " WHERE dish_type_id IS NOT NULL GROUP BY 1"
            ),
            products=await counts(
                "SELECT unnest(ingredient_ids), count(*) FROM recipe_search GROUP BY 1"
            ),
        )

    # A dish more or less changes little: kept for its time, not reset by every publication.
    return await store.cached(cache, _SITE, "match:site", load)


async def choices(db: AsyncSession, user_id: int) -> scoring.Choices:
    found = scoring.Choices()
    for row in await db.scalars(select(TasteChoice).where(TasteChoice.user_id == user_id)):
        mark = 1 if row.likes else -1
        if row.cuisine_id is not None:
            found.cuisines[row.cuisine_id] = mark
        elif row.dish_type_id is not None:
            found.kinds[row.dish_type_id] = mark
        elif row.ingredient_id is not None:
            found.products[row.ingredient_id] = mark
    return found


async def trace(db: AsyncSession, user_id: int) -> str:
    told = await db.scalar(_TRACE, {"user": user_id})
    return hashlib.sha256(str(told).encode()).hexdigest()[:16]


async def taste_of(
    db: AsyncSession, cache: Redis, user_id: int, known: str | None = None
) -> scoring.Taste:
    async def load() -> scoring.Taste:
        rows = (await db.execute(_SIGNALS, {"user": user_id})).all()
        opinions = {row.recipe_id: row.opinion for row in rows if row.opinion != 9}
        weights = {row.recipe_id: _OPINION.get(row.opinion, float(row.weight or 0)) for row in rows}
        # Compared with others: the favourite of the top says more than the last of the liked.
        placed = (
            await db.scalars(
                select(DishOpinion.recipe_id)
                .where(
                    DishOpinion.user_id == user_id,
                    DishOpinion.liked == 1,
                    DishOpinion.place.is_not(None),
                )
                .order_by(DishOpinion.place)
            )
        ).all()
        weights |= {id_: scoring.worth(n, len(placed)) for n, id_ in enumerate(placed)}
        dishes = (
            await db.execute(text(_DISHES + " WHERE rs.recipe_id = ANY(:ids)"), {"ids": [*weights]})
        ).all()
        by_hand = await choices(db, user_id)
        marks = sum(row.marked for row in rows) + len(by_hand)
        return scoring.learn(
            [(_dish(row), weights[row[0]]) for row in dishes],
            opinions,
            by_hand,
            await site(db, cache),
            marks,
        )

    key = f"match:taste:{user_id}:{known or await trace(db, user_id)}"
    return await store.cached(cache, _TASTE, key, load, KEEP_SECONDS)


def left(taste: scoring.Taste) -> int:
    """How many marks are missing before anything is told."""
    return max(0, scoring.ENOUGH - taste.marks)


async def of_cards(
    db: AsyncSession, cache: Redis, user_id: int | None, slugs: Sequence[str]
) -> dict[str, int]:
    """The percent of each recipe; nothing for a guest and for one with too few marks."""
    if user_id is None or not slugs:
        return {}
    taste = await taste_of(db, cache, user_id)
    if left(taste):
        return {}
    known = await site(db, cache)
    rows = await db.execute(text(_DISHES + " WHERE r.slug = ANY(:slugs)"), {"slugs": list(slugs)})
    # One's own dishes suit by definition: nothing to tell.
    return {
        row.slug: scoring.percent(_dish(row), taste, known)
        for row in rows
        if row.author_id != user_id
    }


async def mark(db: AsyncSession, cache: Redis, user_id: int | None, cards: Sequence[Card]) -> None:
    """Put the percent on the cards; what the questionnaire forbids suits by nothing."""
    found = await of_cards(db, cache, user_id, [card.slug for card in cards])
    for card in cards:
        card.match = 0 if card.problems else found.get(card.slug)


async def missing(db: AsyncSession, cache: Redis, user_id: int | None) -> int:
    return left(await taste_of(db, cache, user_id)) if user_id is not None else 0


async def of_all(db: AsyncSession, cache: Redis, user_id: int) -> dict[int, int] | None:
    """The percent of every recipe, to put them in order. None with too few marks."""
    known = await trace(db, user_id)
    taste = await taste_of(db, cache, user_id, known)
    if left(taste):
        return None

    async def load() -> dict[int, int]:
        whole = await site(db, cache)
        rows = await db.execute(text(_DISHES))
        return {
            row[0]: scoring.percent(_dish(row), taste, whole)
            for row in rows
            if row.author_id != user_id
        }

    version = (await store.versions(db))[store.LISTS]
    return await store.cached(cache, _PERCENTS, f"match:all:{user_id}:{known}:{version}", load)


@dataclass
class Reason:
    good: bool
    text: str


@dataclass
class Match:
    """What the page of a recipe says to this person."""

    # None until there are enough marks; then `left` says how many are missing.
    percent: int | None
    left: int = 0
    reasons: list[Reason] = field(default_factory=list)
    # When something in the dish does not suit: the percent with the replacements.
    instead: int | None = None


async def of_recipe(
    db: AsyncSession, cache: Redis, user_id: int, recipe_id: int, verdict: Verdict | None
) -> Match | None:
    row = (await db.execute(text(_DISHES + " WHERE rs.recipe_id = :id"), {"id": recipe_id})).first()
    if row is None:
        return None
    dish = _dish(row)
    taste = await taste_of(db, cache, user_id)
    known = await site(db, cache)
    missing = left(taste)
    broken = [p for p in verdict.problems if not p.optional] if verdict else []
    if broken:
        # Known without any marks: it does not suit whatever one likes.
        found = Match(0, 0)
        if verdict is not None and verdict.instead is not None and not missing:
            out = set(
                await db.scalars(
                    select(Ingredient.id).where(
                        Ingredient.id.in_(dish.products),
                        Ingredient.name.in_([item.old for item in verdict.instead]),
                    )
                )
            )
            other = scoring.Dish(
                dish.id,
                dish.cuisine,
                dish.kind,
                dish.author,
                dish.minutes,
                tuple(p for p in dish.products if p not in out),
            )
            found.instead = scoring.percent(other, taste, known)
        return found
    if dish.author == user_id:
        return None
    if missing:
        return Match(None, missing)
    return Match(
        scoring.percent(dish, taste, known), reasons=await _reasons(db, dish, taste, known)
    )


async def _reasons(
    db: AsyncSession, dish: scoring.Dish, taste: scoring.Taste, known: scoring.Site
) -> list[Reason]:
    """Why so: the good first."""
    side = scoring.sides(dish, taste, known)
    opinion = taste.opinions.get(dish.id)
    if opinion:
        words = "Вам уже понравилось это блюдо" if opinion > 0 else "В прошлый раз не понравилось"
        return [Reason(opinion > 0, words)]
    liked = sorted(
        (p for p in dish.products if taste.products.get(p, 0) >= TELLS),
        key=lambda p: (-taste.products[p], known.products.get(p, 1)),
    )[:NAMED]
    disliked = [p for p in dish.products if p in taste.spoilers or taste.products.get(p, 0) <= -0.5]
    names = {
        id_: name
        for id_, name in await db.execute(
            select(Ingredient.id, Ingredient.name).where(Ingredient.id.in_([*liked, *disliked]))
        )
    }
    cuisine = await db.scalar(select(Cuisine.name).where(Cuisine.id == dish.cuisine))
    kind = await db.scalar(select(DishType.name).where(DishType.id == dish.kind))

    good: list[str] = []
    bad: list[str] = []
    if side.cuisine >= TELLS:
        good.append(f"вам близка кухня: {cuisine}")
    elif side.cuisine <= -TELLS:
        bad.append(f"не ваша кухня: {cuisine}")
    if liked and side.product > 0:
        good.append("есть то, что вы любите: " + ", ".join(names[p] for p in liked if p in names))
    if disliked:
        bad.append("есть то, что вы не любите: " + ", ".join(names[p] for p in disliked[:NAMED]))
    if side.kind >= TELLS:
        good.append(f"вы часто выбираете такие блюда: {kind}")
    elif side.kind <= -TELLS:
        bad.append(f"вы не любите такие блюда: {kind}")
    if side.author >= TELLS:
        good.append("вам нравятся рецепты этого автора")
    if side.time <= -0.25:
        bad.append("готовится дольше, чем вы обычно готовите")
    return [Reason(True, words) for words in good] + [Reason(False, words) for words in bad]


@dataclass
class Fit:
    """A portion against the daily goals of the questionnaire, in percent of the day."""

    parts: list[tuple[str, int]]
    fits: bool


async def fit(db: AsyncSession, user_id: int, portion: dict[str, Decimal | None]) -> Fit | None:
    """None without the consent, without goals or without the numbers of the dish."""
    if not await profiles.has_consent(db, user_id):
        return None
    profile = await db.get(HealthProfile, user_id)
    if profile is None:
        return None
    parts = []
    fits = True
    for key, name in (
        ("kcal", "калории"),
        ("protein", "белки"),
        ("fat", "жиры"),
        ("carbs", "углеводы"),
    ):
        goal, there = getattr(profile, key), portion.get(key)
        if not goal or there is None:
            continue
        part = Decimal(there) / goal
        parts.append((name, round(part * 100)))
        # Much protein is no reason to refuse.
        if key != "protein" and part > FITS:
            fits = False
    return Fit(parts, fits) if parts else None


# --- the page of taste


class TasteError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass
class Option:
    id: int
    name: str
    # 1 liked, -1 not, 0 nothing marked.
    mark: int


@dataclass
class Page:
    left: int
    marks: int
    cuisines: list[Option]
    kinds: list[Option]
    likes: list[str]
    dislikes: list[str]
    # What was noticed by itself, the strongest first.
    noticed: list[str]


async def page(db: AsyncSession, cache: Redis, user_id: int) -> Page:
    taste = await taste_of(db, cache, user_id)
    by_hand = await choices(db, user_id)
    cuisines = {
        row.id: row.name
        for row in await db.scalars(
            select(Cuisine).where(Cuisine.code != NO_CUISINE).order_by(Cuisine.position)
        )
    }
    kinds = {
        row.id: row.name for row in await db.scalars(select(DishType).order_by(DishType.position))
    }
    wanted = {
        *by_hand.products,
        *(p for p, lean in taste.products.items() if lean >= TELLS),
    }
    names = {
        id_: name
        for id_, name in await db.execute(
            select(Ingredient.id, Ingredient.name).where(Ingredient.id.in_(wanted))
        )
    }

    def noticed(
        leanings: dict[int, float], known: dict[int, str], marked: dict[int, int]
    ) -> list[str]:
        strong = [k for k, v in leanings.items() if v >= TELLS and k in known and k not in marked]
        return [known[k] for k in sorted(strong, key=lambda k: -leanings[k])[:NOTICED]]

    return Page(
        left=left(taste),
        marks=taste.marks,
        cuisines=[Option(i, name, by_hand.cuisines.get(i, 0)) for i, name in cuisines.items()],
        kinds=[Option(i, name, by_hand.kinds.get(i, 0)) for i, name in kinds.items()],
        likes=sorted(names[i] for i, mark in by_hand.products.items() if mark > 0),
        dislikes=sorted(names[i] for i, mark in by_hand.products.items() if mark < 0),
        noticed=noticed(taste.cuisines, cuisines, by_hand.cuisines)
        + noticed(taste.products, names, by_hand.products)
        if taste.marks > len(by_hand)
        else [],
    )


async def save(
    db: AsyncSession,
    user_id: int,
    cuisines: dict[int, int],
    kinds: dict[int, int],
    likes: Sequence[str],
    dislikes: Sequence[str],
) -> None:
    """All the choices at once, in place of the former ones."""
    errors: dict[str, str] = {}
    found: dict[int, bool] = {}
    for key, names, liked in (("likes", likes, True), ("dislikes", dislikes, False)):
        if len(names) > MAX_PRODUCTS:
            errors[key] = f"Не больше {MAX_PRODUCTS} продуктов."
            continue
        unknown = []
        for name in names:
            product = await products.find(db, name, user_id)
            if product is None:
                unknown.append(name[:60])
            elif found.get(product.id, liked) != liked:
                errors[key] = f"«{product.name}» и любимое, и нелюбимое. Оставьте что-то одно."
            else:
                found[product.id] = liked
        if unknown:
            errors[key] = "Нет в справочнике: " + ", ".join(unknown) + "."
    if errors:
        raise TasteError(errors)
    known_cuisines = set(await db.scalars(select(Cuisine.id).where(Cuisine.id.in_(cuisines))))
    known_kinds = set(await db.scalars(select(DishType.id).where(DishType.id.in_(kinds))))
    # Two saves at once: the second waits for the first.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("taste"), user_id)))
    await db.execute(delete(TasteChoice).where(TasteChoice.user_id == user_id))
    db.add_all(
        [
            *(
                TasteChoice(user_id=user_id, cuisine_id=i, likes=mark > 0)
                for i, mark in cuisines.items()
                if mark and i in known_cuisines
            ),
            *(
                TasteChoice(user_id=user_id, dish_type_id=i, likes=mark > 0)
                for i, mark in kinds.items()
                if mark and i in known_kinds
            ),
            *(
                TasteChoice(user_id=user_id, ingredient_id=i, likes=liked)
                for i, liked in found.items()
            ),
        ]
    )
    await db.commit()


async def exported(db: AsyncSession, user_id: int) -> dict[str, object]:
    said = {1: "yes", 0: "so-so", -1: "no"}
    opinions = await db.execute(
        select(Recipe.slug, DishOpinion.liked, DishOpinion.place)
        .join(Recipe, Recipe.id == DishOpinion.recipe_id)
        .where(DishOpinion.user_id == user_id)
        .order_by(DishOpinion.created_at, Recipe.id)
    )
    chosen = await db.execute(
        select(func.coalesce(Cuisine.name, DishType.name, Ingredient.name), TasteChoice.likes)
        .select_from(TasteChoice)
        .outerjoin(Cuisine, Cuisine.id == TasteChoice.cuisine_id)
        .outerjoin(DishType, DishType.id == TasteChoice.dish_type_id)
        .outerjoin(Ingredient, Ingredient.id == TasteChoice.ingredient_id)
        .where(TasteChoice.user_id == user_id)
        .order_by(TasteChoice.id)
    )
    return {
        "opinions": [
            {"recipe": slug or "", "liked": said[liked], "place": place}
            for slug, liked, place in opinions
        ],
        "choices": [{"name": name, "likes": likes} for name, likes in chosen],
    }
