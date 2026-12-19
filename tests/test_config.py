"""Tests for configuration loading and structured logging."""

from pathlib import Path

from pytest import MonkeyPatch

from cmpa.config import Settings
from cmpa.logging import configure_logging, get_logger


def test_settings_defaults(monkeypatch: MonkeyPatch) -> None:
    """Settings exposes expected default values when env vars are unset."""
    for key in (
        "CMPA_STORAGE",
        "CMPA_DATA_DIR",
        "CMPA_HTTP_CACHE",
        "CMPA_RATE_LIMIT_RPS",
        "CMPA_HTTP_TIMEOUT",
        "CMPA_USER_AGENT",
        "CMPA_LOG_LEVEL",
        "R2_BUCKET",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)
    assert settings.storage == "local"
    assert settings.data_dir == Path("data")
    assert settings.http_cache is True
    assert settings.rate_limit_rps == 1.0
    assert settings.http_timeout == 30.0
    assert settings.log_level == "INFO"
    assert settings.r2_bucket == "cmpa-dados"


def test_settings_env_override(monkeypatch: MonkeyPatch) -> None:
    """Settings picks up environment variable overrides."""
    monkeypatch.setenv("CMPA_STORAGE", "r2")
    monkeypatch.setenv("CMPA_DATA_DIR", "/tmp/cmpa-data")
    monkeypatch.setenv("CMPA_HTTP_CACHE", "false")
    monkeypatch.setenv("CMPA_RATE_LIMIT_RPS", "0.5")
    monkeypatch.setenv("CMPA_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("R2_BUCKET", "custom-bucket")

    settings = Settings(_env_file=None)
    assert settings.storage == "r2"
    assert settings.data_dir == Path("/tmp/cmpa-data")
    assert settings.http_cache is False
    assert settings.rate_limit_rps == 0.5
    assert settings.log_level == "DEBUG"
    assert settings.r2_bucket == "custom-bucket"


def test_logging_configuration() -> None:
    """Structured logging configures cleanly and binds module logger."""
    configure_logging("INFO")
    logger = get_logger("cmpa.test")
    assert logger is not None
