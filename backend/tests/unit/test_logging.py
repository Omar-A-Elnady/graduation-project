from __future__ import annotations

import io
import json
import logging
import logging.handlers
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
import structlog

from app.config import Settings
from app.core.logging import configure_logging, get_logger, shutdown_logging


@pytest.fixture(autouse=True)
def _cleanup_logging() -> Generator[None, None, None]:
    structlog.contextvars.clear_contextvars()
    shutdown_logging()
    yield
    structlog.contextvars.clear_contextvars()
    shutdown_logging()


def test_configure_logging_creates_json_log_file_with_utc_timestamp(
    tmp_path: Path,
) -> None:
    logs_dir = tmp_path / "custom_logs"
    settings = Settings(_env_file=None, data_dir=tmp_path, logs_dir=logs_dir)

    log_file = configure_logging(settings)

    assert log_file == logs_dir.resolve() / "backend.log"
    assert logs_dir.is_dir()

    structlog.contextvars.bind_contextvars(request_id="req_001")
    logger = get_logger("tests.unit.logging")
    logger.info("position_accepted", entity_id="ent_unit_01", altitude_m=0.0)
    shutdown_logging()

    assert log_file.exists()
    lines = [line for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) >= 1

    record = json.loads(lines[-1])
    assert record["event"] == "position_accepted"
    assert record["level"] == "info"
    assert record["logger"] == "tests.unit.logging"
    assert record["entity_id"] == "ent_unit_01"
    assert record["altitude_m"] == 0.0
    assert record["request_id"] == "req_001"
    assert record["timestamp"].endswith("Z")


def test_stdlib_logger_is_bridged_through_structlog(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path)
    log_file = configure_logging(settings)
    assert log_file is not None

    stdlib_logger = logging.getLogger("external.test.component")
    stdlib_logger.warning("bridge check %s", "ready")
    shutdown_logging()

    lines = [line for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) >= 1
    record = json.loads(lines[-1])
    assert record["event"] == "bridge check ready"
    assert record["level"] == "warning"
    assert record["logger"] == "external.test.component"
    assert record["timestamp"].endswith("Z")


def test_log_rotation_creates_backup_files(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path,
        log_max_bytes=256,
        log_backup_count=2,
    )
    log_file = configure_logging(settings)
    assert log_file is not None

    logger = get_logger("tests.unit.rotation")
    for idx in range(15):
        logger.info("rotation_probe", iteration=idx, payload="x" * 64)
    shutdown_logging()

    backup_file = log_file.with_name("backend.log.1")
    assert log_file.exists()
    assert backup_file.exists()


def test_unwritable_logs_dir_degrades_gracefully(tmp_path: Path) -> None:
    blocking_file = tmp_path / "not_a_directory"
    blocking_file.write_text("occupied", encoding="utf-8")

    settings = Settings(_env_file=None, data_dir=tmp_path, logs_dir=blocking_file)
    log_file = configure_logging(settings)

    assert log_file is None


def test_repeated_configure_logging_does_not_duplicate_handlers_and_preserves_external(
    tmp_path: Path,
) -> None:
    root_logger = logging.getLogger()
    external_handler = logging.NullHandler()
    root_logger.addHandler(external_handler)
    try:
        settings = Settings(_env_file=None, data_dir=tmp_path)
        configure_logging(settings)
        configure_logging(settings)

        managed_handlers = [
            handler for handler in root_logger.handlers if getattr(handler, "_tnp_managed", False)
        ]
        assert len(managed_handlers) == 2
        assert any(
            isinstance(handler, logging.handlers.RotatingFileHandler)
            for handler in managed_handlers
        )
        assert external_handler in root_logger.handlers

        shutdown_logging()
        remaining_managed = [
            handler for handler in root_logger.handlers if getattr(handler, "_tnp_managed", False)
        ]
        assert remaining_managed == []
        assert external_handler in root_logger.handlers
    finally:
        root_logger.removeHandler(external_handler)


def test_backend_log_existing_as_directory_degrades_gracefully(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True)
    (logs_dir / "backend.log").mkdir()

    settings = Settings(_env_file=None, data_dir=tmp_path, logs_dir=logs_dir)
    log_file = configure_logging(settings)

    assert log_file is None
    get_logger("tests.unit.dir_conflict").info("still_logs_to_console", value=42)
    captured = capsys.readouterr()
    assert "PermissionError" not in captured.err
    assert "--- Logging error ---" not in captured.err
    assert "log_file_setup_failed" in captured.out
    assert "still_logs_to_console" in captured.out


def test_cp1252_stdout_handles_non_ascii_and_emoji_without_logging_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    raw_buffer = io.BytesIO()
    cp1252_stdout = io.TextIOWrapper(raw_buffer, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", cp1252_stdout)

    settings = Settings(_env_file=None, data_dir=tmp_path)
    log_file = configure_logging(settings)
    assert log_file is not None

    get_logger("tests.unit.cp1252").info("arabic_and_emoji", text="القاهرة 🚀")
    shutdown_logging()

    captured = capsys.readouterr()
    assert "--- Logging error ---" not in captured.err
    assert "UnicodeEncodeError" not in captured.err

    console_text = raw_buffer.getvalue().decode("cp1252")
    assert "arabic_and_emoji" in console_text

    log_lines = [line for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    record = json.loads(log_lines[-1])
    assert record["text"] == "القاهرة 🚀"
