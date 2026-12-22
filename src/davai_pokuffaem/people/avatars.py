"""Avatars: a square picture cut from a photo, in two sizes, in the bucket of avatars."""

import asyncio
import io
import logging
import secrets

from PIL import Image, ImageOps, UnidentifiedImageError

from davai_pokuffaem.core.storage import Storage, StorageError
from davai_pokuffaem.recipes.photos import ALLOWED, MAX_PIXELS, PhotoError, _flat

MAX_BYTES = 5 * 1024 * 1024
SIZES = (256, 64)
QUALITY = 84
CONTENT_TYPE = "image/webp"

logger = logging.getLogger(__name__)


def process(data: bytes) -> dict[int, bytes]:
    """Pure and CPU-bound: run it in a thread."""
    if len(data) > MAX_BYTES:
        raise PhotoError(f"Файл больше {MAX_BYTES // (1024 * 1024)} МБ.")
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED:
            raise PhotoError("Нужна картинка в формате JPEG, PNG или WebP.")
        if image.width * image.height > MAX_PIXELS:
            raise PhotoError("Слишком большое разрешение.")
        if getattr(image, "n_frames", 1) > 1:
            raise PhotoError("Анимация не поддерживается.")
        image.load()
    except PhotoError:
        raise
    except UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError:
        raise PhotoError("Файл не похож на картинку или повреждён.") from None
    flat = _flat(ImageOps.exif_transpose(image))
    variants = {}
    for side in SIZES:
        square = ImageOps.fit(flat, (side, side), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        square.save(buffer, "WEBP", quality=QUALITY, method=4)
        variants[side] = buffer.getvalue()
    return variants


def object_key(key: str, side: int) -> str:
    return f"avatars/{key}-{side}.webp"


def url(storage: Storage, key: str, side: int = 256) -> str:
    return storage.url(object_key(key, side))


async def store(storage: Storage, data: bytes) -> str:
    """Process and store both sizes; returns the new key. Nothing stays behind on a failure."""
    variants = await asyncio.to_thread(process, data)
    key = secrets.token_urlsafe(16)
    done: list[int] = []
    try:
        for side, body in variants.items():
            await storage.put(object_key(key, side), body, CONTENT_TYPE)
            done.append(side)
    except StorageError:
        for side in done:
            await remove_one(storage, key, side)
        raise
    return key


async def remove_one(storage: Storage, key: str, side: int) -> None:
    try:
        await storage.delete(object_key(key, side))
    except StorageError:
        logger.warning("avatar file left behind")


async def remove(storage: Storage, key: str) -> None:
    for side in SIZES:
        await remove_one(storage, key, side)
