"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the CMPA data pipeline."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    storage: Literal["local", "r2"] = Field(default="local", validation_alias="CMPA_STORAGE")
    data_dir: Path = Field(default=Path("data"), validation_alias="CMPA_DATA_DIR")
    http_cache: bool = Field(default=True, validation_alias="CMPA_HTTP_CACHE")
    rate_limit_rps: float = Field(default=1.0, validation_alias="CMPA_RATE_LIMIT_RPS")
    http_timeout: float = Field(default=30.0, validation_alias="CMPA_HTTP_TIMEOUT")
    user_agent: str = Field(
        default="camara-poa-dados/0.1 (+https://github.com/concretesis/poa-legal)",
        validation_alias="CMPA_USER_AGENT",
    )
    log_level: str = Field(default="INFO", validation_alias="CMPA_LOG_LEVEL")

    r2_account_id: str = Field(default="", validation_alias="R2_ACCOUNT_ID")
    r2_access_key_id: str = Field(default="", validation_alias="R2_ACCESS_KEY_ID")
    r2_secret_access_key: str = Field(default="", validation_alias="R2_SECRET_ACCESS_KEY")
    r2_bucket: str = Field(default="cmpa-dados", validation_alias="R2_BUCKET")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
