"""Application settings read from environment variables."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    # Defaults match the local docker compose services only.
    database_url: SecretStr = SecretStr("postgresql+asyncpg://davai:davai@127.0.0.1:55432/davai")
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:56379/0")
