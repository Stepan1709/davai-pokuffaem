"""The form of an administrator: planning, correcting and deleting challenges."""

import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.challenges import service
from davai_pokuffaem.challenges.models import Challenge, ChallengeResult
from davai_pokuffaem.core import audit
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.models import Ingredient, Tag
from davai_pokuffaem.recipes.models import Cuisine, DishType

GOALS = {"personal": "У каждого своя", "shared": "Общая на всех"}
MODES = {
    "": "Продукты не важны",
    service.WITH: "Есть хотя бы один из списка",
    service.WITHOUT: "Нет ни одного из списка",
    service.ONLY: "Только из списка",
}
# The fruits of the site, drawn on the badges.
BADGES = {
    "apple": "яблоко", "pear": "груша", "peach": "персик", "banana": "банан", "lemon": "лимон",
    "carrot": "морковь", "corn": "кукуруза", "pod": "горох", "cauliflower": "цветная капуста",
    "blueberries": "черника", "eggplant": "баклажан", "pomegranate": "гранат", "plum": "слива",
    "grapes": "виноград", "beet": "свёкла", "cherries": "вишня",
}  # fmt: skip
MAX_TITLE, MAX_DESCRIPTION, MAX_WORD = 100, 1000, 50
MAX_TARGET = 100_000
MAX_DAYS = 366
MAX_LISTED = 50


class ChallengeError(Exception):
    """Says what is wrong with the form."""


@dataclass
class Draft:
    """The form as it was filled in."""

    id: int | None = None
    title: str = ""
    description: str = ""
    badge: str = "apple"
    goal: str = "personal"
    target: str = "5"
    starts: str = ""
    ends: str = ""
    mode: str = ""
    # Names, one on a line.
    products: str = ""
    words: str = ""
    # Codes.
    tags: list[str] = field(default_factory=list)
    cuisines: list[str] = field(default_factory=list)
    dish_types: list[str] = field(default_factory=list)


def _day(value: str, what: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ChallengeError(f"Укажите {what}.") from None


def _parts(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[\n,;]+", value) if part.strip()][:MAX_LISTED]


async def _ids(
    db: AsyncSession, table: type[Tag] | type[Cuisine] | type[DishType], codes: list[str]
) -> list[int]:
    return list(await db.scalars(select(table.id).where(table.code.in_(codes)).order_by(table.id)))


async def _products(db: AsyncSession, names: str) -> list[int]:
    found = []
    for name in _parts(names):
        product = await products.find(db, name, None)
        if product is None:
            raise ChallengeError(f"Продукта «{name[:60]}» нет в справочнике.")
        found.append(product.id)
    return list(dict.fromkeys(found))


async def save(db: AsyncSession, actor_id: int, draft: Draft) -> int:
    title, description = draft.title.strip(), draft.description.strip()
    if not title or len(title) > MAX_TITLE:
        raise ChallengeError(f"Название: от 1 до {MAX_TITLE} символов.")
    if len(description) > MAX_DESCRIPTION:
        raise ChallengeError(f"Описание: не длиннее {MAX_DESCRIPTION} символов.")
    if draft.badge not in BADGES or draft.goal not in GOALS or draft.mode not in MODES:
        raise ChallengeError("Выберите значок, цель и условие из списков.")
    if not re.fullmatch(r"[0-9]{1,6}", draft.target) or not 1 <= int(draft.target) <= MAX_TARGET:
        raise ChallengeError(f"Сколько блюд: число от 1 до {MAX_TARGET}.")
    starts, ends = _day(draft.starts, "первый день"), _day(draft.ends, "последний день")
    if ends < starts:
        raise ChallengeError("Последний день раньше первого.")
    if (ends - starts).days >= MAX_DAYS:
        raise ChallengeError("Челлендж может идти не дольше года.")
    if ends < service.today():
        raise ChallengeError("Последний день уже прошёл.")
    product_ids = await _products(db, draft.products) if draft.mode else []
    tag_ids = await _ids(db, Tag, draft.tags) if draft.mode else []
    if draft.mode and not product_ids and not tag_ids:
        raise ChallengeError("Назовите продукты или отметьте их виды.")
    words = [word.lower().replace("ё", "е") for word in _parts(draft.words)]
    if any(len(word) > MAX_WORD for word in words):
        raise ChallengeError(f"Слово из названия: не длиннее {MAX_WORD} символов.")

    if draft.id is None:
        challenge = Challenge()
        db.add(challenge)
    else:
        known = await db.scalar(select(Challenge).where(Challenge.id == draft.id).with_for_update())
        if known is None:
            raise ChallengeError("Такого челленджа уже нет.")
        if known.settled_at is not None:
            raise ChallengeError("Челлендж закончился, итоги подведены: изменить его нельзя.")
        challenge = known
    challenge.title, challenge.description, challenge.badge = title, description, draft.badge
    challenge.shared, challenge.target = draft.goal == "shared", int(draft.target)
    challenge.starts, challenge.ends = starts, ends
    challenge.mode, challenge.product_ids, challenge.tag_ids = draft.mode, product_ids, tag_ids
    challenge.cuisine_ids = await _ids(db, Cuisine, draft.cuisines)
    challenge.dish_type_ids = await _ids(db, DishType, draft.dish_types)
    challenge.words = words
    await db.flush()
    if starts > service.today():
        # Put off: what was counted so far does not count.
        await db.execute(
            delete(ChallengeResult).where(ChallengeResult.challenge_id == challenge.id)
        )
    audit.record(
        db,
        actor_id,
        "challenge.updated" if draft.id else "challenge.created",
        f"challenge:{challenge.id}",
        {"title": title, "starts": draft.starts, "ends": draft.ends, "target": challenge.target},
    )
    await db.commit()
    # Posts already written may fit, and those that did may not any more.
    await service.recount_all(db)
    return challenge.id


async def remove(db: AsyncSession, actor_id: int, challenge_id: int) -> None:
    challenge = await db.get(Challenge, challenge_id)
    if challenge is None:
        return
    audit.record(
        db, actor_id, "challenge.deleted", f"challenge:{challenge_id}", {"title": challenge.title}
    )
    await db.delete(challenge)
    await db.commit()


async def draft_of(db: AsyncSession, challenge_id: int) -> Draft | None:
    c = await db.get(Challenge, challenge_id)
    if c is None:
        return None
    names = await db.scalars(
        select(Ingredient.name).where(Ingredient.id.in_(c.product_ids)).order_by(Ingredient.name)
    )

    async def codes(table: type[Tag] | type[Cuisine] | type[DishType], ids: list[int]) -> list[str]:
        return list(await db.scalars(select(table.code).where(table.id.in_(ids))))

    return Draft(
        id=c.id,
        title=c.title,
        description=c.description,
        badge=c.badge,
        goal="shared" if c.shared else "personal",
        target=str(c.target),
        starts=c.starts.isoformat(),
        ends=c.ends.isoformat(),
        mode=c.mode,
        products="\n".join(names),
        words=", ".join(c.words),
        tags=await codes(Tag, c.tag_ids),
        cuisines=await codes(Cuisine, c.cuisine_ids),
        dish_types=await codes(DishType, c.dish_type_ids),
    )


@dataclass
class Planned:
    id: int
    title: str
    badge: str
    starts: date
    ends: date
    settled: bool
    people: int
    # How many recipes fit now: none means that nobody can take part.
    recipes: int


async def planned(db: AsyncSession) -> list[Planned]:
    rows = (
        await db.execute(
            select(Challenge, func.count(ChallengeResult.user_id))
            .outerjoin(ChallengeResult, ChallengeResult.challenge_id == Challenge.id)
            .group_by(Challenge.id)
            .order_by(Challenge.starts.desc(), Challenge.id.desc())
        )
    ).all()
    fit = await service.how_many_fit(db, [c.id for c, _ in rows])
    return [
        Planned(
            c.id, c.title, c.badge, c.starts, c.ends, c.settled_at is not None, count,
            fit.get(c.id, 0),
        )
        for c, count in rows
    ]  # fmt: skip


async def choices(db: AsyncSession) -> dict[str, list[tuple[str, str]]]:
    async def pairs(
        table: type[Tag] | type[Cuisine] | type[DishType],
    ) -> list[tuple[str, str]]:
        found = await db.execute(select(table.code, table.name).order_by(table.id))
        return [(code, name) for code, name in found]

    return {
        "tags": await pairs(Tag),
        "cuisines": await pairs(Cuisine),
        "dish_types": await pairs(DishType),
    }
