"""Load recipes from a CSV file, one recipe per row. Repeating an import adds no duplicates.

The `code` of a row, if there is one, names the recipe for good; without it the title does.
A row that is already loaded is skipped. Inside the
cells of ingredients and steps, items are separated by "|" or by new lines:
    ingredients  Рис=100 г|Соль|Семечки=1 ст. л.?     no amount: to taste; "?": optional
    steps        Промойте рис.|Варите. {20}           {20}: a timer of 20 minutes
"""

import csv
import io
import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core import audit
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.models import Unit
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.recipes.models import DRAFT, Recipe, RecipeRevision
from davai_pokuffaem.recipes.slug import make_slug

COLUMNS = (
    "code",
    "title",
    "description",
    "cuisine",
    "dish_type",
    "difficulty",
    "servings",
    "active_minutes",
    "total_minutes",
    "finished_weight",
    "ingredients",
    "steps",
)
REQUIRED = ("title", "ingredients", "steps")
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 500
_CODE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
_AMOUNT = re.compile(r"([0-9]+(?:[.,/][0-9]+)?)\s*(.*)")
_TIMER = re.compile(r"(.*?)\s*\{\s*([0-9]{1,4})\s*\}", re.DOTALL)
TEMPLATE = "\ufeff" + (
    ";".join(COLUMNS)
    + "\r\n;Пример: рисовая каша;Простая каша.;russian;breakfast;easy;2;10;30;;"
    + "Рис=100 г|Молоко=200 мл|Соль;Промойте рис.|Варите в молоке. {20}\r\n"
)


class FileError(Exception):
    """The file cannot be read at all, so nothing was changed."""


@dataclass
class Report:
    created: int = 0
    skipped: int = 0
    drafts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _rows(content: bytes) -> list[tuple[int, dict[str, str]]]:
    if len(content) > MAX_BYTES:
        raise FileError("Файл больше 2 МБ, разделите его на части.")
    # Excel in a Russian Windows saves a plain "CSV" in cp1251.
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            decoded = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileError("Не удалось прочитать файл: сохраните его как «CSV UTF-8».")
    delimiter = max(";\t,", key=decoded.split("\n", 1)[0].count)
    reader = csv.reader(io.StringIO(decoded), delimiter=delimiter)
    try:
        columns = [name.strip().lower() for name in next(reader, [])]
        unknown = [name for name in columns if name and name not in COLUMNS]
        if unknown:
            raise FileError(f"Неизвестные колонки: {', '.join(unknown)}.")
        missing = [name for name in REQUIRED if name not in columns]
        if missing:
            raise FileError(f"Не хватает колонок: {', '.join(missing)}.")
        found = []
        for values in reader:
            if not any(value.strip() for value in values):
                continue
            row = {name: value.strip() for name, value in zip(columns, values, strict=False)}
            found.append((reader.line_num, row))
            if len(found) > MAX_ROWS:
                raise FileError(f"В файле больше {MAX_ROWS} строк, разделите его на части.")
    except csv.Error as error:
        raise FileError("Файл не похож на таблицу CSV.") from error
    return found


def _items(cell: str) -> list[str]:
    return [part.strip() for part in re.split(r"[|\n]", cell) if part.strip()]


class _Directory:
    def __init__(self, units: list[Unit], choices: recipes.Choices) -> None:
        self.units = {key.lower(): unit.id for unit in units for key in (unit.code, unit.name)}
        self.gram = self.units["g"]
        self.choices = {
            "cuisine": choices.names("cuisine"),
            "dish_type": choices.names("dish_type"),
            "difficulty": recipes.DIFFICULTIES,
        }

    def code(self, kind: str, value: str) -> str:
        """A code as it is, or the code of this name."""
        if not value:
            return ""
        for code, name in self.choices[kind].items():
            if value.lower() in (code, name.lower()):
                return code
        raise recipes.RecipeError({kind: f"Неизвестное значение {kind}: «{value[:40]}»."})

    async def line(self, db: AsyncSession, item: str) -> recipes.LineData:
        optional = item.endswith("?")
        name, _, amount = item.rstrip("?").partition("=")
        name, amount = name.strip(), amount.strip()
        # The form of the editor finds only known products; say which one is not.
        if await products.find(db, name) is None:
            raise recipes.RecipeError({"ingredients": f"Нет проверенного продукта «{name[:60]}»."})
        quantity, unit_id = "", self.gram
        if amount:
            match = _AMOUNT.fullmatch(amount)
            unit = match[2].strip().lower() if match else ""
            if match is None or (unit and unit not in self.units):
                raise recipes.RecipeError({"ingredients": f"Непонятное количество: {item[:60]}"})
            quantity, unit_id = match[1], self.units[unit] if unit else self.gram
        return recipes.LineData(name=name, quantity=quantity, unit_id=unit_id, optional=optional)


def _step(item: str) -> recipes.StepData:
    match = _TIMER.fullmatch(item)
    return recipes.StepData(match[1], match[2]) if match else recipes.StepData(item)


async def _data(db: AsyncSession, row: dict[str, str], known: _Directory) -> recipes.RecipeData:
    return recipes.RecipeData(
        title=row.get("title", ""),
        description=row.get("description", ""),
        cuisine=known.code("cuisine", row.get("cuisine", "")),
        dish_type=known.code("dish_type", row.get("dish_type", "")),
        difficulty=known.code("difficulty", row.get("difficulty", "")),
        servings=row.get("servings") or "4",
        active_minutes=row.get("active_minutes", ""),
        total_minutes=row.get("total_minutes", ""),
        finished_weight=row.get("finished_weight", ""),
        lines=[await known.line(db, item) for item in _items(row.get("ingredients", ""))],
        steps=[_step(item) for item in _items(row.get("steps", ""))],
    )


async def _load(
    db: AsyncSession, author_id: int, code: str, data: recipes.RecipeData, publish: bool
) -> str | None:
    """Add one recipe; the reason when it stays a draft that was meant to be published."""
    recipe = Recipe(author_id=author_id, import_key=code)
    db.add(recipe)
    await db.flush()
    revision = RecipeRevision(recipe_id=recipe.id, number=1, status=DRAFT)
    db.add(revision)
    await db.flush()
    loaded = await recipes.load_revision(db, revision.id)
    assert loaded is not None  # noqa: S101 - just added
    if not publish:
        await recipes.save(db, author_id, loaded, data)
        return None
    try:
        await recipes.submit(db, author_id, loaded, data)
    except recipes.RecipeError as error:
        # Saved but incomplete stays a draft; a row that could not be saved is an error.
        if not db.in_transaction() or await db.scalar(
            select(Recipe.id).where(Recipe.import_key == code)
        ):
            return " ".join(error.errors.values())
        raise
    saved = await recipes.load_revision(db, loaded.id)
    owner = await db.scalar(select(Recipe).where(Recipe.import_key == code))
    assert saved is not None and owner is not None  # noqa: S101 - just saved
    await recipes.publish(db, owner, saved)
    return None


async def run(db: AsyncSession, actor_id: int, content: bytes, *, publish: bool) -> Report:
    rows = _rows(content)
    units = list(await db.scalars(select(Unit)))
    known = _Directory(units, await recipes.choices(db))
    report = Report()
    seen: set[str] = set()
    for number, row in rows:
        code = row.get("code", "")
        problem = None
        if not row.get("title"):
            problem = "Нет названия."
        elif code and not _CODE.fullmatch(code):
            problem = "code: латинские буквы, цифры, точка, дефис, до 64 знаков, или пусто."
        else:
            # Without a code the title names the recipe.
            code = code or f"title:{make_slug(row['title'])[:58]}"
            if code in seen:
                problem = "Такая строка уже есть выше (повторяется code или название)."
        if problem:
            report.errors.append(f"Строка {number}: {problem}")
            continue
        seen.add(code)
        if await db.scalar(select(Recipe.id).where(Recipe.import_key == code)):
            report.skipped += 1
            continue
        try:
            draft = await _load(db, actor_id, code, await _data(db, row, known), publish)
        except recipes.RecipeError as error:
            await db.rollback()
            report.errors.append(f"Строка {number}: {' '.join(error.errors.values())}")
            continue
        report.created += 1
        if draft:
            report.drafts.append(f"Строка {number}: сохранён как черновик. {draft}")
    audit.record(
        db,
        actor_id,
        "recipes.imported",
        "recipes",
        {"created": report.created, "skipped": report.skipped, "errors": len(report.errors)},
    )
    await db.commit()
    return report
