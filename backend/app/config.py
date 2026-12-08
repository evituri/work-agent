"""Application settings, read from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    # Everything that differs between environments has no default: each environment's
    # Compose file must set it, so nothing falls back to development values by accident.
    app_env: Literal["dev", "prod"]
    database_url: str
    frontend_url: str
    session_secret: str = Field(min_length=16)

    smtp_host: str
    smtp_port: int
    mail_from: str

    llm_provider: Literal["claude"] = "claude"
    llm_model: str = "claude-opus-5-5"

    turnstile_secret_key: str
    turnstile_verify_url: str = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

    login_links_per_email: int = Field(default=3, ge=1)

    photo_dir: str = "/data/photos"
    # Optional knowledge files for the agent: every *.md in it is added to its instructions.
    knowledge_dir: str = "/app/knowledge"

    @field_validator("frontend_url")
    @classmethod
    def _strip_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
