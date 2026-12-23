"""What readers see of the sets, what suits one of them, and what an editor changes."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.collections import build
from davai_pokuffaem.collections.models import Collection, CollectionItem
from davai_pokuffaem.content.completeness import COLLECTABLE
from davai_pokuffaem.core import audit
from davai_pokuffaem.people.visibility import visible_sql
from davai_pokuffaem.profiles.service import Exclusions
from davai_pokuffaem.recipes.models import Recipe

SPECIAL = "special"
BIRTHDAY = "birthday"
KINDS = {build.DAILY: "на день", SPECIAL: "праздничная или тематическая", BIRTHDAY: "день рождения"}
BIRTHDAY_DISHES = ("dinner", "dessert", "drink")
MAX_RECIPES = 20
_SLUG = re.compile(r"(?:.*/recipe/)?([a-z0-9-]{1,64})/?")


@dataclass
class Dish:
    recipe_id: int
    slot: str
    dish_type: str
    title: str
    slug: str
    minutes: int | None
    kcal: Decimal
    tags: list[str]
    ingredient_ids: list[int]
    # Put instead of a dish that does not suit this user.
    replaced: bool = False


@dataclass
class View:
    id: int
    kind: str
    title: str
    day: date | None
    dishes: list[Dish] = field(default_factory=list)
    # Slots whose dish does not suit the user and nothing else was found.
    missing: list[str] = field(default_factory=list)


# Only published recipes that are not hidden are ever shown.
_DISHES = """
    SELECT {columns} FROM recipe_search rs
    JOIN recipe r ON r.id = rs.recipe_id AND r.published_revision_id = rs.revision_id
    JOIN recipe_revision rr ON rr.id = rs.revision_id
    LEFT JOIN dish_type dt ON dt.id = rs.dish_type_id
    {join}
    WHERE NOT r.hidden AND {complete} AND {visible} AND {where}
""".replace("{complete}", COLLECTABLE)
# Shared sets show only what everyone may see.
_PUBLIC = "r.visibility = 'public'"
_COLUMNS = (
    "rs.recipe_id, coalesce(dt.code, '') AS dish_type, rs.title, r.slug,"
    " rs.total_minutes AS minutes, rs.kcal,"
    # What may suit a reader: optional lines can be left out.
    " rs.required_tags AS tags, rs.required_ingredient_ids AS ingredient_ids"
)


async def _views(db: AsyncSession, collections: list[Collection]) -> list[View]:
    views = {
        c.id: View(c.id, c.kind, c.title, c.day) for c in collections
    }  # keeps the order of the query
    if not views:
        return []
    order = list(build.SLOTS)
    rows = await db.execute(
        text(
            _DISHES.format(
                visible=_PUBLIC,
                columns=f"ci.collection_id, ci.slot, ci.position, {_COLUMNS}",
                join="JOIN collection_item ci ON ci.recipe_id = rs.recipe_id",
                where="ci.collection_id = ANY(:ids)",
            )
        ),
        {"ids": list(views)},
    )
    for row in sorted(
        rows.mappings(),
        key=lambda r: (order.index(r["slot"]) if r["slot"] in order else 0, r["position"]),
    ):
        values = {k: v for k, v in row.items() if k not in ("collection_id", "position")}
        views[row["collection_id"]].dishes.append(Dish(**values))
    return list(views.values())


async def home(db: AsyncSession, today: date) -> list[View]:
    """The set of the day and whatever an editor planned for this date."""
    rows = await db.scalars(
        select(Collection).where(Collection.day == today).order_by(Collection.kind, Collection.id)
    )
    return await _views(db, list(rows))


async def week(db: AsyncSession, today: date) -> list[View]:
    rows = await db.scalars(
        select(Collection)
        .where(
            Collection.kind == build.DAILY,
            Collection.day >= today,
            Collection.day < today + timedelta(days=build.DAYS_AHEAD),
        )
        .order_by(Collection.day)
    )
    return await _views(db, list(rows))


def is_public(collection: Collection, today: date) -> bool:
    """What is planned further than a week ahead is not shown yet."""
    last = today + timedelta(days=build.DAYS_AHEAD - 1)
    return collection.day is None or collection.day <= last


async def specials(db: AsyncSession, today: date) -> list[Collection]:
    rows = await db.scalars(
        select(Collection)
        .where(Collection.kind == SPECIAL)
        .order_by(Collection.day.desc().nulls_last(), Collection.id.desc())
        .limit(100)
    )
    return [c for c in rows if is_public(c, today)]


async def one(db: AsyncSession, collection_id: int, today: date | None) -> View | None:
    """One set; with `today` only if readers may see it."""
    collection = await db.get(Collection, collection_id)
    if collection is None or (today is not None and not is_public(collection, today)):
        return None
    return (await _views(db, [collection]))[0]


async def birthday(db: AsyncSession, today: date) -> View:
    """The editor's birthday set; without one, a festive meal picked for the year."""
    chosen = await db.scalar(select(Collection).where(Collection.kind == BIRTHDAY))
    if chosen is not None:
        view = (await _views(db, [chosen]))[0]
        if view.dishes:
            return view
    taken: list[int] = []
    for dish in BIRTHDAY_DISHES:
        found = await build.pick(db, dish, date(today.year, 1, 1), taken)
        if found is not None:
            taken.append(found)
    view = View(0, BIRTHDAY, "", None)
    if taken:
        rows = await db.execute(
            text(
                _DISHES.format(
                    visible=_PUBLIC,
                    columns=f"'' AS slot, {_COLUMNS}",
                    join="",
                    where="rs.recipe_id = ANY(:ids)",
                )
            ),
            {"ids": taken},
        )
        view.dishes = sorted(
            (Dish(**row) for row in rows.mappings()), key=lambda d: taken.index(d.recipe_id)
        )
    return view


def _suits(dish: Dish, own: Exclusions) -> bool:
    return not set(dish.tags) & set(own.tags) and not set(dish.ingredient_ids) & set(own.products)


async def personalise(
    db: AsyncSession, view: View, own: Exclusions, today: date, viewer: int | None = None
) -> View:
    """Replace what does not suit the user with a dish of the same kind that does.

    The replacement may be a recipe its author shows only to followers, the viewer among them.
    """
    result = View(view.id, view.kind, view.title, view.day)
    taken = [d.recipe_id for d in view.dishes]
    for dish in view.dishes:
        if _suits(dish, own):
            result.dishes.append(dish)
            continue
        kind = dish.slot or dish.dish_type
        found = await build.pick(db, kind, view.day or today, taken, own.tags, own.products, viewer)
        if found is None:
            result.missing.append(build.SLOTS.get(dish.slot, dish.title))
            continue
        taken.append(found)
        row = (
            (
                await db.execute(
                    text(
                        _DISHES.format(
                            columns=_COLUMNS,
                            join="",
                            where="rs.recipe_id = :id",
                            visible=visible_sql("r", ":viewer"),
                        )
                    ),
                    {"id": found, "viewer": viewer},
                )
            )
            .mappings()
            .one()
        )
        result.dishes.append(Dish(slot=dish.slot, replaced=True, **row))
    return result


class CollectionError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class Draft:
    kind: str = build.DAILY
    day: str = ""
    title: str = ""
    # For a set of a day, by slot.
    breakfast: str = ""
    lunch: str = ""
    dinner: str = ""
    snack: str = ""
    # For the others, one recipe per line.
    recipes: str = ""
    id: int | None = None


async def _recipe(db: AsyncSession, reference: str) -> int:
    match = _SLUG.fullmatch(reference.strip())
    found = None
    if match:
        found = await db.scalar(
            select(Recipe.id).where(
                Recipe.slug == match[1],
                Recipe.hidden.is_(False),
                Recipe.published_revision_id.is_not(None),
            )
        )
    if found is not None:
        found = await db.scalar(
            text(
                _DISHES.format(
                    columns="rs.recipe_id", join="", where="rs.recipe_id = :id", visible=_PUBLIC
                )
            ),
            {"id": found},
        )
    if found is None:
        raise CollectionError(
            f"Нет опубликованного рецепта с заполненной карточкой «{reference.strip()[:80]}»."
        )
    return int(found)


async def save(db: AsyncSession, editor_id: int, draft: Draft) -> int:
    """Store the editor's set; the assembly no longer touches it."""
    if draft.kind not in KINDS:
        raise CollectionError("Выберите вид подборки.")
    day: date | None = None
    if draft.day:
        try:
            day = date.fromisoformat(draft.day)
        except ValueError as error:
            raise CollectionError("Дата в виде ГГГГ-ММ-ДД.") from error
    title = " ".join(draft.title.split())
    if len(title) > 100 or not title.isprintable():
        raise CollectionError("Название до 100 символов.")
    if draft.kind == build.DAILY:
        if day is None:
            raise CollectionError("Для подборки дня нужна дата.")
        lines = [
            (slot, 0, getattr(draft, slot)) for slot in build.SLOTS if getattr(draft, slot).strip()
        ]
    else:
        if draft.kind == SPECIAL and not title:
            raise CollectionError("Нужно название.")
        names = [line for line in draft.recipes.splitlines() if line.strip()]
        lines = [("", position, name) for position, name in enumerate(names)]
    if not lines or len(lines) > MAX_RECIPES:
        raise CollectionError(f"Укажите от 1 до {MAX_RECIPES} рецептов.")
    items = [(slot, position, await _recipe(db, name)) for slot, position, name in lines]

    if draft.kind == build.DAILY:
        collection = await db.scalar(
            select(Collection).where(Collection.kind == build.DAILY, Collection.day == day)
        )
    elif draft.kind == BIRTHDAY:
        collection = await db.scalar(select(Collection).where(Collection.kind == BIRTHDAY))
        day = None
    else:
        collection = await db.get(Collection, draft.id) if draft.id else None
        if collection is not None and collection.kind != SPECIAL:
            collection = None
    if collection is None:
        collection = Collection(kind=draft.kind)
        db.add(collection)
    collection.day, collection.title, collection.manual = day, title, True
    await db.flush()
    await db.execute(delete(CollectionItem).where(CollectionItem.collection_id == collection.id))
    for slot, position, recipe_id in items:
        db.add(
            CollectionItem(
                collection_id=collection.id, slot=slot, position=position, recipe_id=recipe_id
            )
        )
    audit.record(
        db, editor_id, "collection.saved", f"collection:{collection.id}", {"kind": draft.kind}
    )
    await db.commit()
    return collection.id


async def remove(db: AsyncSession, editor_id: int, collection_id: int) -> None:
    """A removed set of a day is assembled again."""
    collection = await db.get(Collection, collection_id)
    if collection is None:
        return
    await db.delete(collection)
    audit.record(db, editor_id, "collection.removed", f"collection:{collection_id}", {})
    await db.commit()


async def draft_of(db: AsyncSession, collection_id: int) -> Draft | None:
    collection = await db.get(Collection, collection_id)
    if collection is None:
        return None
    rows = await db.execute(
        select(CollectionItem.slot, Recipe.slug)
        .join(Recipe, Recipe.id == CollectionItem.recipe_id)
        .where(CollectionItem.collection_id == collection_id)
        .order_by(CollectionItem.position)
    )
    items = [(slot, slug or "") for slot, slug in rows]
    draft = Draft(
        kind=collection.kind,
        day=collection.day.isoformat() if collection.day else "",
        title=collection.title,
        recipes="\n".join(slug for slot, slug in items if not slot),
        id=collection.id,
    )
    for slot, slug in items:
        if slot in build.SLOTS:
            setattr(draft, slot, slug)
    return draft


async def planned(db: AsyncSession, today: date) -> list[Collection]:
    """For the editor: the coming two weeks of days and every other set."""
    rows = await db.scalars(
        select(Collection)
        .where((Collection.kind != build.DAILY) | (Collection.day >= today))
        .order_by(Collection.kind, Collection.day, Collection.id)
        .limit(200)
    )
    return list(rows)


async def titles(db: AsyncSession) -> list[tuple[str, str]]:
    """Recipes to choose from: address and title, newest first."""
    rows = await db.execute(
        text(
            _DISHES.format(columns="r.slug, rs.title", join="", where="true", visible=_PUBLIC)
            + " ORDER BY rs.recipe_id DESC LIMIT 500"
        )
    )
    return [(slug, title) for slug, title in rows]
