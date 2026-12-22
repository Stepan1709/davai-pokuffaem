"""Where photos live: an S3 bucket, or memory in tests. One code path for any S3 service."""

import asyncio
import logging
from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from davai_pokuffaem.settings import Settings

logger = logging.getLogger(__name__)
# A key never changes its content, so browsers may keep it for good.
CACHE_CONTROL = "public, max-age=31536000, immutable"


class StorageError(Exception):
    """The storage did not take or give the file; nothing is half-written on our side."""


class Storage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def delete(self, key: str) -> None: ...

    def url(self, key: str) -> str: ...


class S3Storage:
    def __init__(
        self, settings: Settings, bucket: str | None = None, public_url: str | None = None
    ) -> None:
        self._bucket = bucket or settings.s3_bucket
        self._public_url = (public_url or settings.s3_public_url).rstrip("/")
        self._create_bucket = settings.s3_create_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint or None,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key.get_secret_value(),
            aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path" if settings.s3_path_style else "virtual"},
                # Newer clients add checksums that many S3-compatible services do not know.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=20,
            ),
        )

    def _put(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            CacheControl=CACHE_CONTROL,
        )

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            try:
                await asyncio.to_thread(self._put, key, data, content_type)
            except ClientError as error:
                if not self._create_bucket or error.response.get("Error", {}).get("Code") != (
                    "NoSuchBucket"
                ):
                    raise
                await asyncio.to_thread(self._client.create_bucket, Bucket=self._bucket)
                await asyncio.to_thread(self._put, key, data, content_type)
        except (BotoCoreError, ClientError) as error:
            logger.error("storage put failed: %s", type(error).__name__)
            raise StorageError from error

    async def delete(self, key: str) -> None:
        try:
            await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError) as error:
            logger.error("storage delete failed: %s", type(error).__name__)
            raise StorageError from error

    def url(self, key: str) -> str:
        return f"{self._public_url}/{key}"


class MemoryStorage:
    """Files in a dict: for tests and for running without S3."""

    def __init__(self, settings: Settings, public_url: str | None = None) -> None:
        self._public_url = (public_url or settings.s3_public_url).rstrip("/")
        self.files: dict[str, tuple[bytes, str]] = {}
        self.broken = False

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        if self.broken:
            raise StorageError
        self.files[key] = (data, content_type)

    async def delete(self, key: str) -> None:
        if self.broken:
            raise StorageError
        self.files.pop(key, None)

    def url(self, key: str) -> str:
        return f"{self._public_url}/{key}"


def build(settings: Settings) -> Storage:
    return S3Storage(settings) if settings.storage == "s3" else MemoryStorage(settings)


def build_avatars(settings: Settings) -> Storage:
    """The bucket of avatars: the same service and keys, another bucket and address."""
    if settings.storage == "s3":
        return S3Storage(settings, settings.s3_avatar_bucket, settings.s3_avatar_public_url)
    return MemoryStorage(settings, settings.s3_avatar_public_url)
