"""Application settings read from environment variables."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    # Defaults match the local docker compose services only.
    database_url: SecretStr = SecretStr("postgresql+asyncpg://davai:davai@127.0.0.1:55432/davai")
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:16379/0")
    # Pages kept for a while. A Redis of their own may drop them when its memory runs out, which
    # must not happen to sessions. Empty means the same Redis.
    cache_redis_url: SecretStr = SecretStr("")
    # Address of the site as users see it, for links in letters.
    public_url: str = "http://localhost:8000"
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 51025
    smtp_starttls: bool = False
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    mail_from: str = "noreply@davai.localhost"
    # Sign-in through other services; a service without its keys is switched off.
    yandex_client_id: str = ""
    yandex_client_secret: SecretStr = SecretStr("")
    vk_client_id: str = ""
    vk_service_token: SecretStr = SecretStr("")
    telegram_bot_username: str = ""
    telegram_bot_token: SecretStr = SecretStr("")
    # Language model for moderation: "disabled" sends every recipe to a person.
    ai_provider: Literal["disabled", "fake"] = "disabled"
    # Photos: an S3 bucket ("s3") or process memory for tests ("memory"). Defaults point at the
    # S3 container of the local docker compose stack; for an external S3 change them in .env.
    storage: Literal["s3", "memory"] = "s3"
    # Empty means Amazon S3 itself.
    s3_endpoint: str = "http://127.0.0.1:58333"
    s3_region: str = "us-east-1"
    s3_bucket: str = "davai-photos"
    s3_access_key: SecretStr = SecretStr("davai-dev-key")
    s3_secret_key: SecretStr = SecretStr("davai-dev-secret")
    # Where browsers read the photos: the bucket address or a CDN in front of it.
    s3_public_url: str = "http://127.0.0.1:58333/davai-photos"
    # Path style (host/bucket/key) suits local servers; many hosted services want virtual style.
    s3_path_style: bool = True
    # Create the bucket when it is missing: for the local container only.
    s3_create_bucket: bool = False
    # Avatars live in a bucket of their own on the same service, open for reading too.
    s3_avatar_bucket: str = "davai-avatars"
    s3_avatar_public_url: str = "http://127.0.0.1:58333/davai-avatars"
