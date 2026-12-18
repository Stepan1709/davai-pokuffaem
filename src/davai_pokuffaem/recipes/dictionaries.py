"""The lists of cuisines and dish types that the administrator maintains."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core import audit
from davai_pokuffaem.ingredients.service import clean_name, normalize
from davai_pokuffaem.recipes.models import Cuisine, DishType
from davai_pokuffaem.recipes.slug import make_slug

KINDS: dict[str, type[Cuisine] | type[DishType]] = {"cuisines": Cuisine, "dish-types": DishType}
TITLES = {"cuisines": "Кухни", "dish-types": "Типы блюд"}
MAX_NAME = 40


class NameError_(Exception):  # noqa: N818 - reads better than a clash with the builtin
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


async def rows(db: AsyncSession, kind: str) -> list[Cuisine | DishType]:
    model = KINDS[kind]
    found = await db.scalars(select(model).order_by(model.position, model.id))
    return [row for row in found if isinstance(row, Cuisine | DishType)]


async def _checked(db: AsyncSession, kind: str, name: str, own_id: int | None) -> str:
    name = clean_name(name)
    if not name or len(name) > MAX_NAME or not name.isprintable():
        raise NameError_(f"Название от 1 до {MAX_NAME} символов.")
    for row in await rows(db, kind):
        if row.id != own_id and normalize(row.name) == normalize(name):
            raise NameError_("Такое название уже есть.")
    return name


async def add(db: AsyncSession, actor_id: int, kind: str, name: str) -> None:
    name = await _checked(db, kind, name, None)
    existing = await rows(db, kind)
    codes = {row.code for row in existing}
    base, number = make_slug(name), 1
    code = base
    while code in codes:
        number += 1
        code = f"{base}-{number}"
    model = KINDS[kind]
    row = model(code=code, name=name, position=max((r.position for r in existing), default=0) + 1)
    db.add(row)
    await db.flush()
    audit.record(db, actor_id, "dictionary.added", f"{kind}:{row.id}", {"old": None, "new": name})
    await db.commit()


async def rename(db: AsyncSession, actor_id: int, kind: str, row_id: int, name: str) -> bool:
    row = await db.get(KINDS[kind], row_id)
    if not isinstance(row, Cuisine | DishType):
        return False
    name = await _checked(db, kind, name, row_id)
    old, row.name = row.name, name
    if old != name:
        audit.record(
            db, actor_id, "dictionary.renamed", f"{kind}:{row_id}", {"old": old, "new": name}
        )
    await db.commit()
    return True
