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
    # Address of the site as users see it, for links in letters.
    public_url: str = "http://localhost:8000"
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 51025
    smtp_starttls: bool = False
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    mail_from: str = "noreply@davai.localhost"
    # Language model for moderation: "disabled" sends every recipe to a person.
    ai_provider: Literal["disabled", "fake"] = "disabled"
