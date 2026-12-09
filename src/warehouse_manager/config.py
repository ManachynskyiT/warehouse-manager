"""Application configuration.

- `Settings` — runtime settings of the service from environment variables / `.env` (Lab 10);
- `AppConfig` — configuration of the stock importer from `config.yaml` (Lab 05).
"""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from warehouse_manager.exceptions import ConfigurationError

Environment = Literal["development", "test", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """12-factor configuration: every value can be overridden by an environment variable.

    Secrets (API_KEY) are SecretStr: they are never printed in repr() or logs.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Warehouse Manager"
    environment: Environment = Field(
        default="development", validation_alias=AliasChoices("ENVIRONMENT", "APP_ENV")
    )
    database_url: str = "sqlite:///warehouse.db"
    log_level: LogLevel = "INFO"
    stock_api_url: str = "http://127.0.0.1:8000"
    api_key: SecretStr | None = None

    @field_validator("log_level", mode="before")
    @classmethod
    def upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("api_key", mode="before")
    @classmethod
    def empty_key_is_none(cls, value: object) -> object:
        return None if value == "" else value


@lru_cache
def get_settings() -> Settings:
    return Settings()


SUPPORTED_SCHEMA_VERSION = 1
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
ENV_THRESHOLD = "WAREHOUSE_LOW_STOCK_THRESHOLD"


@dataclass(frozen=True)
class ProcessingConfig:
    skip_invalid: bool = True
    low_stock_threshold: int = 5
    allowed_categories: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class LoggingConfig:
    level: str = "INFO"
    file: Path | None = None


@dataclass(frozen=True)
class AppConfig:
    input_path: Path
    output_path: Path
    low_stock_path: Path | None
    errors_path: Path | None
    processing: ProcessingConfig
    logging: LoggingConfig


def load_config(path: Path) -> AppConfig:
    """Read YAML, build AppConfig and validate it. Every failure -> ConfigurationError."""
    try:
        with path.open(encoding="utf-8") as file:
            raw = yaml.safe_load(file)
    except FileNotFoundError as error:
        raise ConfigurationError(f"Configuration file not found: {path}") from error
    except yaml.YAMLError as error:
        raise ConfigurationError(f"Invalid YAML in {path}: {error}") from error

    if not isinstance(raw, dict):
        raise ConfigurationError("Configuration root must be a mapping")
    try:
        config = _build(raw, base_dir=path.parent)
    except (KeyError, TypeError, ValueError) as error:
        raise ConfigurationError(f"Invalid configuration: {error!r}") from error
    config = _apply_env_overrides(config)
    validate_config(config)
    return config


def _build(raw: dict[str, Any], base_dir: Path) -> AppConfig:
    version = raw.get("version", SUPPORTED_SCHEMA_VERSION)
    if version != SUPPORTED_SCHEMA_VERSION:
        raise ValueError(f"unsupported configuration version {version}")
    output = raw["output"]
    processing = raw.get("processing", {})
    logging_section = raw.get("logging", {})

    def resolve(value: str | None) -> Path | None:
        return None if value is None else base_dir / value

    return AppConfig(
        input_path=base_dir / raw["input"]["path"],
        output_path=base_dir / output["path"],
        low_stock_path=resolve(output.get("low_stock_path")),
        errors_path=resolve(output.get("errors_path")),
        processing=ProcessingConfig(
            skip_invalid=bool(processing.get("skip_invalid", True)),
            low_stock_threshold=int(processing.get("low_stock_threshold", 5)),
            allowed_categories=frozenset(processing.get("allowed_categories", [])),
        ),
        logging=LoggingConfig(
            level=str(logging_section.get("level", "INFO")).upper(),
            file=resolve(logging_section.get("file")),
        ),
    )


def _apply_env_overrides(config: AppConfig) -> AppConfig:
    """Environment variable overrides the YAML value (without editing the file)."""
    raw_threshold = os.environ.get(ENV_THRESHOLD)
    if raw_threshold is None:
        return config
    try:
        threshold = int(raw_threshold)
    except ValueError as error:
        raise ConfigurationError(f"{ENV_THRESHOLD} must be an integer") from error
    processing = ProcessingConfig(
        skip_invalid=config.processing.skip_invalid,
        low_stock_threshold=threshold,
        allowed_categories=config.processing.allowed_categories,
    )
    return AppConfig(
        input_path=config.input_path,
        output_path=config.output_path,
        low_stock_path=config.low_stock_path,
        errors_path=config.errors_path,
        processing=processing,
        logging=config.logging,
    )


def validate_config(config: AppConfig) -> None:
    """Fail fast on values that make no sense."""
    if config.processing.low_stock_threshold < 0:
        raise ConfigurationError("low_stock_threshold must be >= 0")
    if config.processing.low_stock_threshold > 1_000_000:
        raise ConfigurationError("low_stock_threshold is unrealistically large")
    if config.logging.level not in LOG_LEVELS:
        raise ConfigurationError(f"Unknown log level {config.logging.level!r}")
    if config.input_path.suffix.lower() not in {".csv", ".json", ".jsonl"}:
        raise ConfigurationError(f"Unsupported input format: {config.input_path.suffix}")
    if config.output_path.suffix.lower() != ".json":
        raise ConfigurationError("Output file must have the .json extension")
