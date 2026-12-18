import asyncio
import io

import pytest
from PIL import Image

from davai_pokuffaem.core import storage as storage_module
from davai_pokuffaem.recipes import photos
from davai_pokuffaem.settings import Settings


def picture(
    fmt: str = "JPEG", size: tuple[int, int] = (800, 600), mode: str = "RGB", **save: object
) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, "tomato").save(buffer, fmt, **save)
    return buffer.getvalue()


def exif_with_gps_and_rotation() -> Image.Exif:
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees when shown
    exif[0x010F] = "SecretPhone"  # make
    exif.get_ifd(0x8825)[1] = "N"  # a GPS tag
    return exif


def test_a_photo_becomes_webp_variants_without_metadata() -> None:
    data = picture(size=(3000, 2000), exif=exif_with_gps_and_rotation())

    result = photos.process(data)

    assert set(result.variants) == {"s", "m", "l"}
    for size, limit in photos.SIZES.items():
        image = Image.open(io.BytesIO(result.variants[size]))
        assert image.format == "WEBP" and max(image.size) <= limit
        assert not image.getexif() and "exif" not in image.info
        assert b"SecretPhone" not in result.variants[size]


def test_orientation_from_exif_is_applied_before_it_is_dropped() -> None:
    data = picture(size=(1000, 500), exif=exif_with_gps_and_rotation())

    result = photos.process(data)

    # Turned by 90 degrees: it was wide, now it is tall.
    assert (result.width, result.height) == (500, 1000)


def test_small_photo_is_not_enlarged() -> None:
    result = photos.process(picture(size=(300, 200)))

    assert Image.open(io.BytesIO(result.variants["l"])).size == (300, 200)


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_png_and_webp_are_accepted_and_transparency_goes_onto_white(fmt: str) -> None:
    result = photos.process(picture(fmt, mode="RGBA"))

    pixel = Image.open(io.BytesIO(result.variants["s"])).convert("RGB").getpixel((1, 1))
    assert isinstance(pixel, tuple) and pixel[0] > 200


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"just text, not a picture",
        b"%PDF-1.7 ...",
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        picture("GIF"),
        picture("BMP"),
        picture("JPEG")[:200],
    ],
)
def test_only_pictures_of_the_allowed_kinds_are_taken(data: bytes) -> None:
    with pytest.raises(photos.PhotoError):
        photos.process(data)


def test_too_big_a_file_is_refused() -> None:
    with pytest.raises(photos.PhotoError, match="МБ"):
        photos.process(b"0" * (photos.MAX_BYTES + 1))


def test_too_many_pixels_are_refused_before_decoding() -> None:
    side = int(photos.MAX_PIXELS**0.5) + 100
    data = picture("PNG", size=(side, side), mode="1")

    with pytest.raises(photos.PhotoError, match=r"пикселей|разрешение"):
        photos.process(data)


def test_animated_webp_is_refused() -> None:
    frames = [Image.new("RGB", (50, 50), color) for color in ("red", "blue")]
    buffer = io.BytesIO()
    frames[0].save(buffer, "WEBP", save_all=True, append_images=frames[1:], duration=100)

    with pytest.raises(photos.PhotoError):
        photos.process(buffer.getvalue())


def test_store_writes_every_variant_under_a_random_key_and_remove_deletes_them() -> None:
    files = storage_module.MemoryStorage(Settings())

    async def scenario() -> tuple[photos.Stored, photos.Stored]:
        first = await photos.store(files, picture())
        second = await photos.store(files, picture())
        return first, second

    first, second = asyncio.run(scenario())

    assert first.key != second.key and photos.KEY.fullmatch(first.key)
    assert len(files.files) == 6
    assert all(content_type == "image/webp" for _, content_type in files.files.values())
    asyncio.run(photos.remove(files, first.key))
    assert len(files.files) == 3


def test_store_leaves_nothing_behind_when_the_storage_fails_halfway() -> None:
    files = storage_module.MemoryStorage(Settings())
    original = files.put
    calls = 0

    async def flaky(key: str, data: bytes, content_type: str) -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise storage_module.StorageError
        await original(key, data, content_type)

    files.put = flaky  # type: ignore[method-assign]

    with pytest.raises(storage_module.StorageError):
        asyncio.run(photos.store(files, picture()))

    assert files.files == {}


def test_url_of_a_variant() -> None:
    files = storage_module.MemoryStorage(Settings(s3_public_url="https://img.example.com/bucket/"))

    assert photos.url(files, "abc", "m") == "https://img.example.com/bucket/photos/abc-m.webp"
