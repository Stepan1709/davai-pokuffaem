"""Fill the directory from a CSV file. Repeating an import adds no duplicates.

python -m davai_pokuffaem.ingredients.import_csv --starter
python -m davai_pokuffaem.ingredients.import_csv products.csv
"""

import argparse
import asyncio
import csv
import io
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from davai_pokuffaem.core import audit
from davai_pokuffaem.ingredients import service
from davai_pokuffaem.ingredients.models import (
    Ingredient,
    IngredientAlternative,
    IngredientTag,
    Tag,
    Unit,
)
from davai_pokuffaem.settings import Settings

STARTER = Path(__file__).parent / "data" / "starter_products.csv"
NUTRIENT_COLUMNS = tuple(key for key, _, _ in service.NUTRIENTS)
COLUMNS = (
    "name",
    "source",
    "source_ref",
    *NUTRIENT_COLUMNS,
    "density",
    "parent",
    "synonyms",
    "tags",
    "units",
    "alternatives",
)
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
# Excel with the byte order mark reads the Russian text correctly.
TEMPLATE = "\ufeff" + (
    ";".join(COLUMNS)
    + "\r\nПример: творог 5%;label;;121;17,2;5;1,8;;;"
    + "творожок|зернёный творог;milk|lactose;tbsp=20;соевый творог\r\n"
)


class FileError(Exception):
    """The file cannot be read at all, so nothing was changed."""


@dataclass
class Report:
    created: int = 0
    tagged: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


def _decode(content: bytes) -> str:
    if len(content) > MAX_BYTES:
        raise FileError("Файл больше 2 МБ, разделите его на части.")
    # Excel in a Russian Windows saves a plain "CSV" in cp1251.
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise FileError("Не удалось прочитать файл: сохраните его как «CSV UTF-8».")


def _rows(content: bytes) -> list[tuple[int, dict[str, str], bool]]:
    """Line number, values by column and whether the line has more values than columns."""
    text = _decode(content)
    header = text.split("\n", 1)[0]
    delimiter = max(";\t,", key=header.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        columns = [name.strip().lower() for name in next(reader, [])]
        if "name" not in columns:
            raise FileError("В первой строке должны быть названия колонок, среди них name.")
        # A misspelt column must not silently lose, for example, allergens.
        unknown = [name for name in columns if name and name not in COLUMNS]
        if unknown:
            raise FileError(f"Неизвестные колонки: {', '.join(unknown)}.")
        rows = []
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue
            values = dict(zip(columns, (cell.strip() for cell in cells), strict=False))
            extra = any(cell.strip() for cell in cells[len(columns) :])
            rows.append((reader.line_num, values, extra))
            if len(rows) > MAX_ROWS:
                raise FileError(f"В файле больше {MAX_ROWS} строк, разделите его на части.")
    except csv.Error as error:
        raise FileError("Файл не похож на таблицу CSV.") from error
    return rows


def _split(text: str) -> list[str]:
    return [part.strip() for part in text.split("|") if part.strip()]


class _Dictionary:
    """Tags and units, findable by code or by Russian name."""

    def __init__(self, tags: list[Tag], units: list[Unit]) -> None:
        self.tags = {service.normalize(key): tag.id for tag in tags for key in (tag.code, tag.name)}
        self.units = {
            service.normalize(key): unit.id for unit in units for key in (unit.code, unit.name)
        }

    def tag_ids(self, text: str) -> list[int]:
        ids = []
        for part in _split(text):
            tag_id = self.tags.get(service.normalize(part))
            if tag_id is None:
                raise service.ProductError({"tags": f"Неизвестный тег: {part}"})
            ids.append(tag_id)
        return ids

    def unit_grams(self, text: str) -> dict[int, str]:
        weights = {}
        for part in _split(text):
            unit, _, grams = part.partition("=")
            unit_id = self.units.get(service.normalize(unit))
            if unit_id is None or not grams.strip():
                raise service.ProductError({"units": f"Непонятный вес единицы: {part}"})
            weights[unit_id] = grams
        return weights


async def _find(db: AsyncSession, row: dict[str, str]) -> int | None:
    name = service.normalize(row.get("name", ""))
    source, ref = row.get("source", ""), row.get("source_ref", "")
    if ref.isprintable() and ref and source in service.SOURCES:
        found = await db.scalar(
            select(Ingredient.id).where(Ingredient.source == source, Ingredient.source_ref == ref)
        )
        if found is not None:
            return found
    if not name.isprintable():
        return None
    return await db.scalar(select(Ingredient.id).where(Ingredient.name_normalized == name))


async def _add_tags(
    db: AsyncSession, actor_id: int | None, ingredient_id: int, tag_ids: list[int]
) -> bool:
    """Only add: a file must never make a product look free of an allergen."""
    known = set(
        await db.scalars(
            select(IngredientTag.tag_id).where(IngredientTag.ingredient_id == ingredient_id)
        )
    )
    new = sorted(set(tag_ids) - known)
    if not new:
        return False
    db.add_all(IngredientTag(ingredient_id=ingredient_id, tag_id=tag_id) for tag_id in new)
    audit.record(
        db,
        actor_id,
        "ingredient.tagged",
        f"ingredient:{ingredient_id}",
        {"old": sorted(known), "new": sorted(known | set(new))},
    )
    await db.commit()
    return True


async def run(
    db: AsyncSession, actor_id: int | None, content: bytes, *, verified: bool = False
) -> Report:
    """Each row is saved on its own: a bad one is reported and does not stop the rest."""
    rows = _rows(content)
    words = _Dictionary(list(await db.scalars(select(Tag))), list(await db.scalars(select(Unit))))
    report = Report()
    for line, row, extra in rows:
        try:
            if extra:
                raise service.ProductError({"row": "Значений больше, чем колонок."})
            tag_ids = words.tag_ids(row.get("tags", ""))
            existing = await _find(db, row)
            if existing is not None:
                if await _add_tags(db, actor_id, existing, tag_ids):
                    report.tagged += 1
                else:
                    report.skipped += 1
                continue
            data = service.ProductData(
                name=row.get("name", ""),
                source=row.get("source", ""),
                source_ref=row.get("source_ref", ""),
                nutrients={key: row.get(key, "") for key in NUTRIENT_COLUMNS},
                density=row.get("density", ""),
                parent=row.get("parent", ""),
                synonyms="\n".join(_split(row.get("synonyms", ""))),
                tag_ids=tag_ids,
                unit_grams=words.unit_grams(row.get("units", "")),
                verified=verified,
            )
            await service.create(db, actor_id, data)
            report.created += 1
        except service.ProductError as error:
            await db.rollback()
            report.errors.append(f"Строка {line}: {' '.join(error.errors.values())}")
    # Alternatives last: one may be further down in the same file.
    for line, row, extra in rows:
        names = _split(row.get("alternatives", ""))
        if extra or not names:
            continue
        ingredient_id = await _find(db, row)
        if ingredient_id is not None:
            unknown = await _add_alternatives(db, ingredient_id, names)
            if unknown:
                report.errors.append(
                    f"Строка {line}: нет в справочнике аналога {', '.join(unknown)}."
                )
    return report


async def _add_alternatives(db: AsyncSession, ingredient_id: int, names: list[str]) -> list[str]:
    """Only add, like tags; returns the names that are not in the directory."""
    have = list(
        await db.scalars(
            select(IngredientAlternative.alternative_id)
            .where(IngredientAlternative.ingredient_id == ingredient_id)
            .order_by(IngredientAlternative.position)
        )
    )
    unknown: list[str] = []
    for name in names:
        key = service.normalize(name)
        found = (
            await db.scalar(select(Ingredient.id).where(Ingredient.name_normalized == key))
            if key.isprintable()
            else None
        )
        if found is None:
            unknown.append(name)
        elif found != ingredient_id and found not in have:
            have.append(found)
    await service.set_alternatives(db, ingredient_id, have[: service.MAX_ALTERNATIVES])
    await db.commit()
    return unknown


async def _run(settings: Settings, content: bytes, verified: bool) -> Report:
    engine = create_async_engine(settings.database_url.get_secret_value(), hide_parameters=True)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            return await run(db, None, content, verified=verified)
    finally:
        await engine.dispose()


def summary(report: Report) -> str:
    return (
        f"Добавлено: {report.created}. Дополнены тегами: {report.tagged}. "
        f"Уже были: {report.skipped}. Ошибок: {len(report.errors)}."
    )


def main(arguments: list[str], settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description="Загрузить продукты из CSV.")
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--starter", action="store_true", help="стартовый набор из USDA")
    parser.add_argument("--verified", action="store_true", help="данные уже проверены")
    try:
        options = parser.parse_args(arguments)
        if options.starter == (options.file is not None):
            parser.error("укажите либо файл, либо --starter")
    except SystemExit as error:
        return int(error.code or 0)
    try:
        content = (STARTER if options.starter else options.file).read_bytes()
        report = asyncio.run(_run(settings or Settings(), content, options.verified))
    except (OSError, FileError) as error:
        print(error, file=sys.stderr)
        return 1
    for message in report.errors:
        print(message, file=sys.stderr)
    print(summary(report))
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
