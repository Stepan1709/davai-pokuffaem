"""Writing recipes: drafts, checks, publication. Knows nothing about HTTP."""

import uuid
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from davai_pokuffaem.catalog import index as catalog_index
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.grams import UnknownConversionError
from davai_pokuffaem.ingredients.models import Ingredient, Unit
from davai_pokuffaem.recipes import nutrition, photos, substitutions, variants, words
from davai_pokuffaem.recipes.models import (
    DRAFT,
    EDITABLE,
    OPEN,
    PUBLISHED,
    SUPERSEDED,
    Cuisine,
    DishType,
    Recipe,
    RecipeIngredient,
    RecipePhoto,
    RecipeRevision,
    RecipeStep,
    Substitution,
)
from davai_pokuffaem.recipes.slug import make_slug

DIFFICULTIES = {"easy": "легко", "medium": "средне", "hard": "сложно"}
MAX_TITLE = 100
MAX_PHOTOS = 6
MAX_TEXT = 2000
MAX_GROUP = 50
MAX_LINES = 60
MAX_STEPS = 50
MAX_SERVINGS = 100
MAX_MINUTES = 7 * 24 * 60
MAX_QUANTITY = Decimal(100_000)
MAX_WEIGHT = Decimal(1_000_000)


@dataclass
class Choices:
    """Cuisines and dish types as the tables hold them."""

    cuisines: dict[str, tuple[int, str]]
    dish_types: dict[str, tuple[int, str]]

    def names(self, kind: str) -> dict[str, str]:
        rows = self.cuisines if kind == "cuisine" else self.dish_types
        return {code: name for code, (_, name) in rows.items()}

    def code_of(self, kind: str, row_id: int | None) -> str:
        rows = self.cuisines if kind == "cuisine" else self.dish_types
        return next((code for code, (i, _) in rows.items() if i == row_id), "")

    def name_of(self, kind: str, row_id: int | None) -> str:
        rows = self.cuisines if kind == "cuisine" else self.dish_types
        return next((name for i, name in rows.values() if i == row_id), "")


async def choices(db: AsyncSession) -> Choices:
    cuisines = await db.scalars(select(Cuisine).order_by(Cuisine.position, Cuisine.id))
    dish_types = await db.scalars(select(DishType).order_by(DishType.position, DishType.id))
    return Choices(
        {row.code: (row.id, row.name) for row in cuisines},
        {row.code: (row.id, row.name) for row in dish_types},
    )


class RecipeError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass
class LineData:
    name: str = ""
    quantity: str = ""
    unit_id: int | None = None
    group: str = ""
    optional: bool = False
    key: str = ""
    # Replacements typed for this line, by kind of variant.
    subs: dict[str, substitutions.SubData] = field(default_factory=dict)
    # Kinds of variant that the product of this line breaks: the editor offers replacements.
    conflicts: list[str] = field(default_factory=list)
    # Safe products from the directory for each of those kinds.
    alternatives: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class StepData:
    text: str = ""
    # The timer: minutes and the seconds over them.
    minutes: str = ""
    photo_key: str = ""
    seconds: str = ""


@dataclass
class RecipeData:
    """A recipe as it was entered, not yet checked."""

    title: str = ""
    description: str = ""
    cuisine: str = ""
    dish_type: str = ""
    difficulty: str = ""
    servings: str = "4"
    active_minutes: str = ""
    total_minutes: str = ""
    finished_weight: str = ""
    lines: list[LineData] = field(default_factory=list)
    steps: list[StepData] = field(default_factory=list)
    # Keys of the dish photos to keep, in order.
    photos: list[str] = field(default_factory=list)
    # Photos uploaded with this request and not saved yet: key and size.
    fresh: dict[str, tuple[int, int]] = field(default_factory=dict)


def _text(value: str, limit: int, *, lines: bool = False) -> str | None:
    """Trimmed text, or None when it is too long or holds control characters."""
    value = value.replace("\r\n", "\n").strip()
    if len(value) > limit:
        return None
    allowed = all(char.isprintable() or (lines and char == "\n") for char in value)
    return value if allowed else None


def _whole(text: str, low: int, high: int) -> int | None:
    text = text.strip()
    if not text:
        return None
    if not text.isascii() or not text.isdecimal() or not low <= int(text) <= high:
        raise ValueError
    return int(text)


def _timer(step: StepData) -> int | None:
    """In seconds; nothing when neither part is given or both are zero."""
    minutes = _whole(step.minutes, 0, MAX_MINUTES) or 0
    seconds = _whole(step.seconds, 0, 59) or 0
    return minutes * 60 + seconds or None


def _amount(text: str, high: Decimal) -> Decimal | None:
    """A number above zero; empty means not given. A comma may separate the decimals."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError from None
    if not value.is_finite() or not 0 < value <= high:
        raise ValueError
    return value


def _choice(
    value: str, allowed: dict[str, tuple[int, str]], errors: dict[str, str], key: str
) -> int | None:
    if value and value not in allowed:
        errors[key] = "Выберите вариант из списка."
        return None
    return allowed[value][0] if value else None


def _parse_key(text: str, used: set[uuid.UUID]) -> uuid.UUID:
    try:
        key = uuid.UUID(text)
    except ValueError:
        key = uuid.uuid4()
    while key in used:
        key = uuid.uuid4()
    used.add(key)
    return key


async def load_revision(db: AsyncSession, revision_id: int) -> RecipeRevision | None:
    return await db.scalar(
        select(RecipeRevision)
        .where(RecipeRevision.id == revision_id)
        .options(
            selectinload(RecipeRevision.ingredients),
            selectinload(RecipeRevision.steps),
            selectinload(RecipeRevision.photos),
        )
        .execution_options(populate_existing=True)
    )


async def open_draft(db: AsyncSession, recipe_id: int) -> RecipeRevision | None:
    draft_id = await db.scalar(
        select(RecipeRevision.id).where(
            RecipeRevision.recipe_id == recipe_id, RecipeRevision.status.in_(EDITABLE)
        )
    )
    return await load_revision(db, draft_id) if draft_id is not None else None


async def owned(db: AsyncSession, recipe_id: int, user_id: int) -> Recipe | None:
    """The author's own recipe; others get nothing, as if it did not exist."""
    return await db.scalar(
        select(Recipe).where(Recipe.id == recipe_id, Recipe.author_id == user_id)
    )


async def blank_drafts(db: AsyncSession, author_id: int) -> list[int]:
    """Recipes started and left before anything was written: never sent, no text, no lines."""
    revision = RecipeRevision
    return list(
        await db.scalars(
            select(Recipe.id)
            .join(revision, revision.recipe_id == Recipe.id)
            .where(
                Recipe.author_id == author_id,
                Recipe.published_revision_id.is_(None),
                revision.number == 1,
                revision.status == DRAFT,
                revision.title == "",
                revision.description == "",
                ~exists().where(RecipeIngredient.revision_id == revision.id),
                ~exists().where(RecipeStep.revision_id == revision.id),
                ~exists().where(RecipePhoto.revision_id == revision.id),
            )
            .order_by(Recipe.id)
        )
    )


async def create(db: AsyncSession, author_id: int) -> int:
    """A new draft; a blank one left earlier is opened again instead of piling up."""
    if blank := await blank_drafts(db, author_id):
        return blank[0]
    recipe = Recipe(author_id=author_id)
    db.add(recipe)
    await db.flush()
    db.add(RecipeRevision(recipe_id=recipe.id, number=1, status=DRAFT))
    await db.commit()
    return recipe.id


async def revise(db: AsyncSession, recipe: Recipe) -> None:
    """Start a new draft from the published text, unless a text is already open."""
    still_open = await db.scalar(
        select(RecipeRevision.id).where(
            RecipeRevision.recipe_id == recipe.id, RecipeRevision.status.in_(OPEN)
        )
    )
    if still_open is not None or recipe.published_revision_id is None:
        return
    source = await load_revision(db, recipe.published_revision_id)
    assert source is not None  # noqa: S101 - the recipe points at it
    number = await db.scalar(
        select(RecipeRevision.number)
        .where(RecipeRevision.recipe_id == recipe.id)
        .order_by(RecipeRevision.number.desc())
        .limit(1)
    )
    draft = RecipeRevision(
        recipe_id=recipe.id,
        number=(number or 0) + 1,
        status=DRAFT,
        **{
            name: getattr(source, name)
            for name in (
                "title",
                "description",
                "typos",
                "cuisine_id",
                "dish_type_id",
                "difficulty",
                "servings",
                "active_minutes",
                "total_minutes",
                "finished_weight",
                "kcal_total",
                "protein_total",
                "fat_total",
                "carbs_total",
                "weight_g",
                "nutrition_missing",
                "sporty",
                "variants",
            )
        },
        ingredients=[
            RecipeIngredient(
                line_key=line.line_key,
                position=line.position,
                group_name=line.group_name,
                ingredient_id=line.ingredient_id,
                quantity=line.quantity,
                unit_id=line.unit_id,
                grams=line.grams,
                optional=line.optional,
            )
            for line in source.ingredients
        ],
        steps=[
            RecipeStep(
                position=s.position,
                text=s.text,
                timer_seconds=s.timer_seconds,
                photo_key=s.photo_key,
            )
            for s in source.steps
        ],
        photos=[
            RecipePhoto(position=p.position, key=p.key, width=p.width, height=p.height)
            for p in source.photos
        ],
    )
    db.add(draft)
    await db.flush()
    await substitutions.copy_to(db, source.id, draft.id)
    await db.commit()


async def as_data(db: AsyncSession, revision: RecipeRevision) -> RecipeData:
    """The revision as a form shows it."""
    names = {
        ingredient_id: name
        for ingredient_id, name in await db.execute(
            select(Ingredient.id, Ingredient.name).where(
                Ingredient.id.in_([line.ingredient_id for line in revision.ingredients])
            )
        )
    }
    options = await choices(db)
    typed = await _typed_subs(db, revision)
    return RecipeData(
        title=revision.title,
        description=revision.description,
        cuisine=options.code_of("cuisine", revision.cuisine_id),
        dish_type=options.code_of("dish_type", revision.dish_type_id),
        difficulty=revision.difficulty or "",
        servings=str(revision.servings),
        active_minutes=str(revision.active_minutes or ""),
        total_minutes=str(revision.total_minutes or ""),
        finished_weight=products.show(revision.finished_weight),
        lines=[
            LineData(
                name=names[line.ingredient_id],
                quantity=products.show(line.quantity),
                unit_id=line.unit_id,
                group=line.group_name,
                optional=line.optional,
                key=str(line.line_key),
                subs=typed.get(line.line_key, {}),
            )
            for line in revision.ingredients
        ],
        steps=[
            StepData(
                text=step.text,
                minutes=str((step.timer_seconds or 0) // 60 or ""),
                seconds=str((step.timer_seconds or 0) % 60 or ""),
                photo_key=step.photo_key or "",
            )
            for step in revision.steps
        ],
        photos=[photo.key for photo in revision.photos],
    )


async def _typed_subs(
    db: AsyncSession, revision: RecipeRevision
) -> dict[uuid.UUID, dict[str, substitutions.SubData]]:
    """The author's replacements as the form shows them."""
    stored = list(
        await db.scalars(
            select(Substitution).where(
                Substitution.revision_id == revision.id, Substitution.origin == variants.AUTHOR
            )
        )
    )
    names = {
        i: name
        for i, name in await db.execute(
            select(Ingredient.id, Ingredient.name).where(
                Ingredient.id.in_([x.ingredient_id for x in stored if x.ingredient_id])
            )
        )
    }
    by_key = {line.line_key: line for line in revision.ingredients}
    found: dict[uuid.UUID, dict[str, substitutions.SubData]] = {}
    for sub in stored:
        line = by_key.get(sub.line_key)
        if line is None:
            continue
        own_amount = sub.ingredient_id is not None and sub.grams != line.grams
        found.setdefault(sub.line_key, {})[sub.kind] = substitutions.SubData(
            name=names.get(sub.ingredient_id, "") if sub.ingredient_id else "",
            quantity=products.show(sub.quantity) if own_amount else "",
            unit_id=sub.unit_id if own_amount else None,
            remove=sub.ingredient_id is None,
            awaiting=sub.status == variants.AWAITING_AUTHOR,
            pending=sub.status == variants.PENDING,
        )
    return found


async def mark_conflicts(db: AsyncSession, data: RecipeData, user_id: int) -> None:
    """Note on each line which kinds of variant its product breaks, and what can replace it."""
    for line in data.lines:
        if line.name.strip():
            found = await substitutions.conflict_kinds(db, line.name, user_id)
            line.conflicts, line.alternatives = found.kinds, found.alternatives
        else:
            line.conflicts, line.alternatives = [], {}


def with_blank_rows(data: RecipeData, lines: int = 3, steps: int = 2) -> RecipeData:
    """Empty rows to fill in; rows left empty are ignored on saving."""
    return replace(
        data,
        lines=[*data.lines, *(LineData() for _ in range(lines))],
        steps=[*data.steps, *(StepData() for _ in range(steps))],
    )


async def save(
    db: AsyncSession, author_id: int, revision: RecipeRevision, data: RecipeData
) -> None:
    """Store a draft. It may be incomplete, but whatever is there must be correct."""
    errors: dict[str, str] = {}
    fields: dict[str, object] = {}

    title = _text(data.title, MAX_TITLE)
    if title is None:
        errors["title"] = f"Название не длиннее {MAX_TITLE} символов, без служебных знаков."
    description = _text(data.description, MAX_TEXT, lines=True)
    if description is None:
        errors["description"] = f"Описание не длиннее {MAX_TEXT} символов."
    options = await choices(db)
    fields["cuisine_id"] = _choice(data.cuisine, options.cuisines, errors, "cuisine")
    fields["dish_type_id"] = _choice(data.dish_type, options.dish_types, errors, "dish_type")
    if data.difficulty and data.difficulty not in DIFFICULTIES:
        errors["difficulty"] = "Выберите вариант из списка."
    fields["difficulty"] = data.difficulty or None
    for key, label, high in (
        ("servings", "Число порций: целое от 1 до", MAX_SERVINGS),
        ("active_minutes", "Время: целое число минут не больше", MAX_MINUTES),
        ("total_minutes", "Время: целое число минут не больше", MAX_MINUTES),
    ):
        try:
            fields[key] = _whole(getattr(data, key), 0 if key != "servings" else 1, high)
            if key == "servings" and fields[key] is None:
                raise ValueError
        except ValueError:
            errors[key] = f"{label} {high}."
    try:
        fields["finished_weight"] = _amount(data.finished_weight, MAX_WEIGHT)
    except ValueError:
        errors["finished_weight"] = "Вес готового блюда: число граммов больше нуля или пусто."

    # Only photos of this recipe or just uploaded; a key from a form is not trusted.
    allowed = await photos.known(db, revision.recipe_id) | data.fresh
    units = {unit.id: unit for unit in await db.scalars(select(Unit))}
    lines: list[RecipeIngredient] = []
    counted: list[nutrition.Line] = []
    used: set[uuid.UUID] = set()
    built: list[substitutions.Built] = []
    for row, line in enumerate(data.lines):
        if not line.name.strip() and not line.quantity.strip():
            continue
        if len(lines) >= MAX_LINES:
            errors["ingredients"] = f"Ингредиентов не больше {MAX_LINES}."
            break
        group = _text(line.group, MAX_GROUP)
        if group is None:
            errors[f"ing_{row}"] = f"Группа не длиннее {MAX_GROUP} символов."
            continue
        product = await products.find(db, line.name, author_id)
        if product is None:
            errors[f"ing_{row}"] = (
                f"Продукт «{line.name.strip()[:60]}» не найден. Выберите из подсказок "
                "или предложите новый продукт."
            )
            continue
        try:
            quantity = _amount(line.quantity, MAX_QUANTITY)
        except ValueError:
            errors[f"ing_{row}"] = "Количество: число больше нуля или пусто, если «по вкусу»."
            continue
        grams: Decimal | None = None
        unit = units.get(line.unit_id) if line.unit_id is not None else None
        if quantity is not None:
            if unit is None:
                errors[f"ing_{row}"] = "Выберите единицу."
                continue
            try:
                grams = (await products.grams_of(db, product.id, quantity, unit.id)).quantize(
                    nutrition.CENT
                )
            except UnknownConversionError:
                errors[f"ing_{row}"] = (
                    f"Для «{product.name}» нет веса единицы «{unit.name}»: "
                    "выберите граммы, миллилитры или другую единицу."
                )
                continue
        made = RecipeIngredient(
            line_key=_parse_key(line.key, used),
            position=len(lines),
            group_name=group,
            ingredient_id=product.id,
            quantity=quantity,
            unit_id=unit.id if quantity is not None and unit else None,
            grams=grams,
            optional=line.optional,
        )
        lines.append(made)
        built.append(substitutions.Built(row, made, product))
        counted.append(
            nutrition.Line(
                product.name,
                grams,
                product.kcal,
                product.protein,
                product.fat,
                product.carbs,
                line.optional,
            )
        )

    steps: list[RecipeStep] = []
    for row, step in enumerate(data.steps):
        text = _text(step.text, MAX_TEXT, lines=True)
        if text is None:
            errors[f"step_{row}"] = f"Шаг не длиннее {MAX_TEXT} символов."
            continue
        try:
            timer = _timer(step)
        except ValueError:
            errors[f"step_{row}"] = "Таймер: целое число минут и до 59 секунд."
            continue
        if not text:
            if timer is not None:
                errors[f"step_{row}"] = "У шага с таймером должен быть текст."
            continue
        if len(steps) >= MAX_STEPS:
            errors["steps"] = f"Шагов не больше {MAX_STEPS}."
            break
        steps.append(
            RecipeStep(
                position=len(steps),
                text=text,
                timer_seconds=timer,
                photo_key=step.photo_key if step.photo_key in allowed else None,
            )
        )

    chosen = list(dict.fromkeys(key for key in data.photos if allowed.get(key, (0, 0))[0] > 0))
    if len(chosen) > MAX_PHOTOS:
        errors["photos"] = f"Фото блюда: не больше {MAX_PHOTOS}."

    swaps = await substitutions.prepare(
        db,
        revision.id,
        built,
        {row: line.subs for row, line in enumerate(data.lines)},
        author_id,
        units,
        _amount,
        MAX_QUANTITY,
        errors,
    )
    if errors:
        raise RecipeError(errors)

    weight = fields["finished_weight"]
    assert weight is None or isinstance(weight, Decimal)  # noqa: S101 - checked above
    result = nutrition.calculate(counted, weight)
    revision.title = title or ""
    revision.description = description or ""
    for name, value in fields.items():
        setattr(revision, name, value)
    revision.kcal_total = result.total.kcal
    revision.protein_total = result.total.protein
    revision.fat_total = result.total.fat
    revision.carbs_total = result.total.carbs
    revision.weight_g = result.weight if result.weight > 0 else None
    revision.nutrition_missing = list(result.missing)
    revision.sporty = variants.is_sporty(
        result.per_100g(), result.missing, await substitutions.sporty_limits(db)
    )
    revision.variants = await substitutions.summarize(db, built, swaps, weight)
    await substitutions.replace_all(db, revision.id, swaps)
    revision.ingredients = lines
    revision.steps = steps
    revision.photos = [
        RecipePhoto(position=i, key=key, width=allowed[key][0], height=allowed[key][1])
        for i, key in enumerate(chosen)
    ]
    # A hint stays only while the word it points at is still in the text.
    revision.typos = words.trusted(words.texts(revision), revision.typos)
    await db.commit()


async def _free_slug(db: AsyncSession, title: str) -> str:
    base = make_slug(title)
    slug, number = base, 1
    while await db.scalar(select(Recipe.id).where(Recipe.slug == slug)) is not None:
        number += 1
        slug = f"{base[: 60 - len(str(number))]}-{number}".strip("-")
    return slug


async def submit(
    db: AsyncSession, author_id: int, revision: RecipeRevision, data: RecipeData
) -> None:
    """Save and check that the recipe is complete; moderation decides what follows."""
    await save(db, author_id, revision, data)
    errors: dict[str, str] = {}
    if not revision.title:
        errors["title"] = "Название не заполнено."
    if not revision.ingredients:
        errors["ingredients"] = "Нет ни одного ингредиента."
    if not revision.steps:
        errors["steps"] = "Нет ни одного шага."
    unchecked = await products.unverified(db, [line.ingredient_id for line in revision.ingredients])
    if unchecked:
        names = ", ".join(product.name for product in unchecked)
        errors["products"] = (
            f"Продукты ещё не проверены администратором: {names}. Пока рецепт остаётся черновиком."
        )
    if errors:
        raise RecipeError(errors)


async def publish(db: AsyncSession, recipe: Recipe, revision: RecipeRevision) -> str:
    """Make the revision the public one, the old one is superseded; returns the address."""
    if recipe.slug is None:
        recipe.slug = await _free_slug(db, revision.title)
    if recipe.published_revision_id is not None:
        previous = await db.get(RecipeRevision, recipe.published_revision_id)
        if previous is not None:
            previous.status = SUPERSEDED
    revision.status = PUBLISHED
    recipe.published_revision_id = revision.id
    try:
        await db.flush()
        await catalog_index.reindex(db, [recipe.id])
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise RecipeError(
            {"title": "Не удалось занять адрес рецепта, попробуйте ещё раз."}
        ) from error
    return recipe.slug


@dataclass
class Row:
    """A line of the author's list."""

    recipe_id: int
    title: str
    slug: str | None
    # The text that is not public yet: draft, returned or submitted.
    open_state: str | None
    note: str | None
    published: bool
    hidden: bool
    visibility: str = "public"
    # How the published recipe is read.
    views: int = 0
    likes: int = 0
    comments: int = 0


async def list_own(db: AsyncSession, author_id: int) -> list[Row]:
    recipes = list(
        await db.scalars(
            select(Recipe).where(Recipe.author_id == author_id).order_by(Recipe.id.desc())
        )
    )
    revisions = list(
        await db.scalars(
            select(RecipeRevision)
            .where(
                RecipeRevision.recipe_id.in_([r.id for r in recipes]),
                RecipeRevision.status.in_([*OPEN, PUBLISHED]),
            )
            .order_by(RecipeRevision.number)
        )
    )
    blank = set(await blank_drafts(db, author_id))
    rows = []
    for recipe in recipes:
        if recipe.id in blank:
            continue
        mine = [r for r in revisions if r.recipe_id == recipe.id]
        newest = mine[-1] if mine else None
        unfinished = next((r for r in mine if r.status in OPEN), None)
        rows.append(
            Row(
                recipe_id=recipe.id,
                title=newest.title if newest else "",
                slug=recipe.slug,
                open_state=unfinished.status if unfinished else None,
                note=unfinished.note if unfinished else None,
                published=recipe.published_revision_id is not None,
                hidden=recipe.hidden,
                visibility=recipe.visibility,
                views=recipe.view_count,
                likes=recipe.like_count,
                comments=recipe.comment_count,
            )
        )
    return rows
