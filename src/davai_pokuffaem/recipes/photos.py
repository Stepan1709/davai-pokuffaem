"""Photos of recipes: check, turn, strip metadata, cut to sizes, store."""

import asyncio
import io
import logging
import re
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core.storage import Storage, StorageError
from davai_pokuffaem.recipes.models import RecipePhoto, RecipeRevision, RecipeStep

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 25_000_000
ALLOWED = ("JPEG", "PNG", "WEBP")
# The longest side of each variant: small for lists, medium for the page, large for a click.
SIZES = {"s": 400, "m": 900, "l": 1600}
QUALITY = 82
CONTENT_TYPE = "image/webp"
# What a key looks like: random, url-safe, made by us.
KEY = re.compile(r"[A-Za-z0-9_-]{22}")

# One large photo takes a core and hundreds of megabytes: the rest of a crowd waits its turn.
AT_ONCE = 2
_workers = ThreadPoolExecutor(AT_ONCE, "photo")

logger = logging.getLogger(__name__)


class PhotoError(Exception):
    """The file is not a photo we accept; the message is for the author."""


@dataclass(frozen=True)
class Processed:
    variants: dict[str, bytes]
    width: int
    height: int


@dataclass(frozen=True)
class Stored:
    key: str
    width: int
    height: int


def _flat(image: Image.Image) -> Image.Image:
    """Transparency goes onto white: WebP photos are shown on any background."""
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        base = Image.new("RGB", rgba.size, "white")
        base.paste(rgba, mask=rgba.getchannel("A"))
        return base
    return image.convert("RGB")


def process(data: bytes) -> Processed:
    """Pure and CPU-bound: run it in a thread."""
    if len(data) > MAX_BYTES:
        raise PhotoError(f"Файл больше {MAX_BYTES // (1024 * 1024)} МБ.")
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED:
            raise PhotoError("Нужна фотография в формате JPEG, PNG или WebP.")
        if image.width * image.height > MAX_PIXELS:
            raise PhotoError(
                f"Слишком большое разрешение: не больше {MAX_PIXELS // 1_000_000} Мпикселей."
            )
        if getattr(image, "n_frames", 1) > 1:
            raise PhotoError("Анимация не поддерживается, загрузите обычное фото.")
        image.load()
    except PhotoError:
        raise
    except UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError:
        raise PhotoError("Файл не похож на фотографию или повреждён.") from None
    # The turn from EXIF is applied; the metadata itself is not written to the result.
    turned = ImageOps.exif_transpose(image)
    flat = _flat(turned)
    variants = {}
    for name, longest in SIZES.items():
        copy = flat.copy()
        copy.thumbnail((longest, longest), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        copy.save(buffer, "WEBP", quality=QUALITY, method=4)
        variants[name] = buffer.getvalue()
    return Processed(variants, flat.width, flat.height)


def object_key(key: str, size: str) -> str:
    return f"photos/{key}-{size}.webp"


def url(storage: Storage, key: str, size: str) -> str:
    return storage.url(object_key(key, size))


async def apart[T](work: Callable[[bytes], T], data: bytes) -> T:
    """Run the work on a picture in its own few threads, away from everything else."""
    return await asyncio.get_running_loop().run_in_executor(_workers, work, data)


async def store(storage: Storage, data: bytes) -> Stored:
    """Process and store every variant; nothing stays behind if one of them fails."""
    try:
        processed = await apart(process, data)
    except RecursionError:
        raise PhotoError("Файл не похож на фотографию или повреждён.") from None
    key = secrets.token_urlsafe(16)
    done: list[str] = []
    try:
        for name, content in processed.variants.items():
            await storage.put(object_key(key, name), content, CONTENT_TYPE)
            done.append(name)
    except StorageError:
        for name in done:
            await _quietly_delete(storage, object_key(key, name))
        raise
    return Stored(key, processed.width, processed.height)


async def _quietly_delete(storage: Storage, name: str) -> None:
    try:
        await storage.delete(name)
    except StorageError:
        # An object nobody refers to: costs space, harms nobody.
        logger.warning("could not delete %s", name)


async def remove(storage: Storage, key: str) -> None:
    for name in SIZES:
        await _quietly_delete(storage, object_key(key, name))


async def known(db: AsyncSession, recipe_id: int) -> dict[str, tuple[int, int]]:
    """Photos of any revision of the recipe, with their sizes; step photos have size 0."""
    found = {
        key: (width, height)
        for key, width, height in (
            await db.execute(
                select(RecipePhoto.key, RecipePhoto.width, RecipePhoto.height)
                .join(RecipeRevision, RecipeRevision.id == RecipePhoto.revision_id)
                .where(RecipeRevision.recipe_id == recipe_id)
            )
        ).all()
    }
    steps = await db.scalars(
        select(RecipeStep.photo_key)
        .join(RecipeRevision, RecipeRevision.id == RecipeStep.revision_id)
        .where(RecipeRevision.recipe_id == recipe_id, RecipeStep.photo_key.is_not(None))
    )
    for key in steps:
        if key:
            found.setdefault(key, (0, 0))
    return found


async def keys_of(db: AsyncSession, revision_id: int | None) -> set[str]:
    """Every photo a revision shows."""
    if revision_id is None:
        return set()
    dish = await db.scalars(select(RecipePhoto.key).where(RecipePhoto.revision_id == revision_id))
    steps = await db.scalars(
        select(RecipeStep.photo_key).where(
            RecipeStep.revision_id == revision_id, RecipeStep.photo_key.is_not(None)
        )
    )
    return {*dish, *(key for key in steps if key)}


async def unused(db: AsyncSession, keys: set[str]) -> list[str]:
    """Of these keys, those no revision refers to any more."""
    if not keys:
        return []
    in_dish = set(await db.scalars(select(RecipePhoto.key).where(RecipePhoto.key.in_(keys))))
    in_steps = set(
        await db.scalars(select(RecipeStep.photo_key).where(RecipeStep.photo_key.in_(keys)))
    )
    return sorted(keys - in_dish - in_steps)
