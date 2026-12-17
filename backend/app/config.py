from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://127.0.0.1:5173",
    "http://localhost:5173",
)
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Runtime settings for the offline-first tracking & navigation backend."""

    model_config = SettingsConfigDict(
        env_prefix="TNP_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Offline Location Tracking & Navigation Platform"
    app_version: str = "0.1.0"
    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_CORS_ORIGINS)
    )

    data_dir: Path = Field(default_factory=lambda: BACKEND_ROOT / "data")
    db_path: Path | None = None
    maps_dir: Path | None = None
    backups_dir: Path | None = None
    logs_dir: Path | None = None

    ingest_api_key: str = ""
    local_auth_enabled: bool = False
    allow_loopback_without_auth: bool = False
    ui_passcode: str = ""
    session_secret: str = ""
    session_ttl_sec: int = Field(default=60 * 60 * 24 * 7, ge=60)

    stale_threshold_sec: int = Field(default=10, ge=1)
    stale_watchdog_interval_sec: float = Field(default=1.0, gt=0.0, allow_inf_nan=False)
    dedup_cache_size: int = Field(default=10_000, ge=1)
    batch_flush_interval_ms: int = Field(default=250, ge=1)
    batch_flush_size: int = Field(default=20, ge=1)

    log_level: LogLevel = "INFO"
    log_json: bool = False
    log_max_bytes: int = Field(default=5_242_880, ge=1)
    log_backup_count: int = Field(default=5, ge=0)

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("host must not be empty or whitespace-only")
        return stripped

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> Any:
        if value is None:
            return list(DEFAULT_CORS_ORIGINS)
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("data_dir", mode="before")
    @classmethod
    def _empty_data_dir_to_default(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return BACKEND_ROOT / "data"
        return value

    @field_validator("db_path", "maps_dir", "backups_dir", "logs_dir", mode="before")
    @classmethod
    def _empty_optional_path_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _resolve_paths(self) -> Settings:
        self.data_dir = self.data_dir.expanduser().resolve()
        self.db_path = (
            self.db_path.expanduser().resolve()
            if self.db_path is not None
            else self.data_dir / "db" / "tracking.db"
        )
        self.maps_dir = (
            self.maps_dir.expanduser().resolve()
            if self.maps_dir is not None
            else self.data_dir / "maps"
        )
        self.backups_dir = (
            self.backups_dir.expanduser().resolve()
            if self.backups_dir is not None
            else self.data_dir / "backups"
        )
        self.logs_dir = (
            self.logs_dir.expanduser().resolve()
            if self.logs_dir is not None
            else self.data_dir / "logs"
        )
        return self

    @property
    def database_url(self) -> str:
        assert self.db_path is not None
        return f"sqlite+aiosqlite:///{self.db_path.as_posix()}"

    def ensure_directories(self) -> None:
        assert self.db_path is not None
        assert self.maps_dir is not None
        assert self.backups_dir is not None
        assert self.logs_dir is not None
        for directory in (
            self.data_dir,
            self.db_path.parent,
            self.maps_dir,
            self.backups_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached default application settings instance."""
    return Settings()
