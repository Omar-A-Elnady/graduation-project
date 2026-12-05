from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import BACKEND_ROOT, Settings, get_settings


def test_settings_offline_defaults(tmp_path: Path) -> None:
    settings = Settings(_env_file=None)

    assert settings.app_name == "Offline Location Tracking & Navigation Platform"
    assert settings.app_version == "0.1.0"
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.cors_origins == ["http://127.0.0.1:5173", "http://localhost:5173"]
    assert settings.data_dir == (BACKEND_ROOT / "data").resolve()
    assert settings.db_path == settings.data_dir / "db" / "tracking.db"
    assert settings.maps_dir == settings.data_dir / "maps"
    assert settings.backups_dir == settings.data_dir / "backups"
    assert settings.logs_dir == settings.data_dir / "logs"
    assert settings.ingest_api_key == ""
    assert settings.local_auth_enabled is False
    assert settings.stale_threshold_sec == 10
    assert settings.stale_watchdog_interval_sec == 1.0
    assert settings.dedup_cache_size == 10_000
    assert settings.batch_flush_interval_ms == 250
    assert settings.batch_flush_size == 20
    assert settings.log_level == "INFO"
    assert settings.log_json is False
    assert settings.log_max_bytes == 5_242_880
    assert settings.log_backup_count == 5

    # Constructing Settings must not eagerly create arbitrary custom dirs.
    uncreated_dir = tmp_path / "not_created_yet"
    isolated = Settings(_env_file=None, data_dir=uncreated_dir)
    assert isolated.data_dir == uncreated_dir.resolve()
    assert not uncreated_dir.exists()


def test_data_dir_derivation_and_explicit_overrides(tmp_path: Path) -> None:
    custom_data = tmp_path / "platform_data"
    derived = Settings(_env_file=None, data_dir=custom_data)

    assert derived.data_dir == custom_data.resolve()
    assert derived.db_path == custom_data.resolve() / "db" / "tracking.db"
    assert derived.maps_dir == custom_data.resolve() / "maps"
    assert derived.backups_dir == custom_data.resolve() / "backups"
    assert derived.logs_dir == custom_data.resolve() / "logs"
    assert derived.database_url == f"sqlite+aiosqlite:///{derived.db_path.as_posix()}"
    assert "\\" not in derived.database_url

    explicit_db = tmp_path / "override" / "custom.db"
    explicit_logs = tmp_path / "override_logs"
    overridden = Settings(
        _env_file=None,
        data_dir=custom_data,
        db_path=explicit_db,
        logs_dir=explicit_logs,
    )
    assert overridden.db_path == explicit_db.resolve()
    assert overridden.logs_dir == explicit_logs.resolve()
    assert overridden.maps_dir == custom_data.resolve() / "maps"
    assert overridden.backups_dir == custom_data.resolve() / "backups"


def test_ensure_directories_creates_all_expected_paths(tmp_path: Path) -> None:
    data_dir = tmp_path / "offline_root"
    settings = Settings(_env_file=None, data_dir=data_dir)
    assert not data_dir.exists()

    settings.ensure_directories()

    assert settings.data_dir.is_dir()
    assert settings.db_path is not None and settings.db_path.parent.is_dir()
    assert settings.maps_dir is not None and settings.maps_dir.is_dir()
    assert settings.backups_dir is not None and settings.backups_dir.is_dir()
    assert settings.logs_dir is not None and settings.logs_dir.is_dir()


def test_env_var_and_dotenv_overrides(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_data = tmp_path / "env_data"
    monkeypatch.setenv("TNP_HOST", "0.0.0.0")
    monkeypatch.setenv("TNP_PORT", "8123")
    monkeypatch.setenv("TNP_INGEST_API_KEY", "local-secret-token")
    monkeypatch.setenv("TNP_LOCAL_AUTH_ENABLED", "true")
    monkeypatch.setenv("TNP_LOG_LEVEL", "  debug  ")
    monkeypatch.setenv("TNP_DATA_DIR", str(env_data))
    monkeypatch.setenv("TNP_DB_PATH", "")
    monkeypatch.setenv(
        "TNP_CORS_ORIGINS",
        "http://127.0.0.1:4173, http://localhost:4173",
    )

    from_env = Settings(_env_file=None)
    assert from_env.host == "0.0.0.0"
    assert from_env.port == 8123
    assert from_env.ingest_api_key == "local-secret-token"
    assert from_env.local_auth_enabled is True
    assert from_env.log_level == "DEBUG"
    assert from_env.data_dir == env_data.resolve()
    assert from_env.db_path == env_data.resolve() / "db" / "tracking.db"
    assert from_env.cors_origins == [
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ]

    # JSON array format for CORS origins and .env file loading
    monkeypatch.delenv("TNP_PORT")
    monkeypatch.delenv("TNP_INGEST_API_KEY")
    monkeypatch.delenv("TNP_CORS_ORIGINS")
    monkeypatch.delenv("TNP_LOG_LEVEL")
    monkeypatch.delenv("TNP_DATA_DIR")
    monkeypatch.delenv("TNP_DB_PATH")

    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "\n".join(
            [
                "TNP_PORT=9001",
                "TNP_INGEST_API_KEY=dotenv-key-value",
                'TNP_CORS_ORIGINS=["http://127.0.0.1:3000"]',
                "TNP_LOG_LEVEL=warning",
                "TNP_DATA_DIR=",
            ]
        ),
        encoding="utf-8",
    )

    from_dotenv = Settings(_env_file=dotenv_path)
    assert from_dotenv.port == 9001
    assert from_dotenv.ingest_api_key == "dotenv-key-value"
    assert from_dotenv.cors_origins == ["http://127.0.0.1:3000"]
    assert from_dotenv.log_level == "WARNING"
    assert from_dotenv.data_dir == (BACKEND_ROOT / "data").resolve()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"port": 0},
        {"port": 65536},
        {"host": ""},
        {"host": "   "},
        {"host": "\t\n"},
        {"stale_threshold_sec": 0},
        {"stale_watchdog_interval_sec": 0.0},
        {"stale_watchdog_interval_sec": float("inf")},
        {"stale_watchdog_interval_sec": float("-inf")},
        {"stale_watchdog_interval_sec": float("nan")},
        {"dedup_cache_size": 0},
        {"batch_flush_interval_ms": 0},
        {"batch_flush_size": 0},
        {"log_max_bytes": 0},
        {"log_backup_count": -1},
        {"log_level": "TRACE"},
    ],
)
def test_settings_rejects_invalid_bounds(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)


def test_settings_rejects_inf_watchdog_env_and_strips_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trimmed = Settings(_env_file=None, host=" 127.0.0.1 ")
    assert trimmed.host == "127.0.0.1"

    monkeypatch.setenv("TNP_STALE_WATCHDOG_INTERVAL_SEC", "inf")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_get_settings_returns_cached_instance() -> None:
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second
    get_settings.cache_clear()
