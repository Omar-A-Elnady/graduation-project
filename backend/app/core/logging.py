from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Any

import structlog

from app.config import Settings

_MANAGED_ATTR = "_tnp_managed"
_NOISY_LOGGERS: tuple[str, ...] = (
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
    "sqlalchemy.engine",
    "alembic",
)


def _build_shared_processors() -> list[structlog.types.Processor]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]


class _SafeStreamHandler(logging.StreamHandler):
    """StreamHandler that degrades non-encodable characters on strict encodings."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            stream = self.stream
            if stream is None:
                return
            text = msg + self.terminator
            try:
                stream.write(text)
            except UnicodeEncodeError as exc:
                encoding = getattr(stream, "encoding", None) or exc.encoding or "ascii"
                safe_text = text.encode(encoding, errors="replace").decode(
                    encoding, errors="replace"
                )
                stream.write(safe_text)
            self.flush()
        except RecursionError:
            raise
        except Exception:
            self.handleError(record)


def shutdown_logging() -> None:
    """Flush, close, and detach handlers created by configure_logging."""
    root_logger = logging.getLogger()
    for handler in list(root_logger.handlers):
        if getattr(handler, _MANAGED_ATTR, False):
            root_logger.removeHandler(handler)
            try:
                handler.flush()
            except Exception:
                pass
            try:
                handler.close()
            except Exception:
                pass


def configure_logging(settings: Settings) -> Path | None:
    """Configure structlog + stdlib logging with console and rotating file output."""
    shutdown_logging()

    shared_processors = _build_shared_processors()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,
    )

    console_renderer: Any = (
        structlog.processors.JSONRenderer()
        if settings.log_json
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    console_formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            console_renderer,
        ],
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, settings.log_level))

    console_handler = _SafeStreamHandler(sys.stdout)
    console_handler.setFormatter(console_formatter)
    setattr(console_handler, _MANAGED_ATTR, True)
    root_logger.addHandler(console_handler)

    for logger_name in _NOISY_LOGGERS:
        third_party = logging.getLogger(logger_name)
        third_party.handlers.clear()
        third_party.propagate = True

    assert settings.logs_dir is not None
    log_file = settings.logs_dir / "backend.log"

    try:
        settings.logs_dir.mkdir(parents=True, exist_ok=True)
        file_formatter = structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.JSONRenderer(),
            ],
        )
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=settings.log_max_bytes,
            backupCount=settings.log_backup_count,
            encoding="utf-8",
            delay=False,
        )
        file_handler.setFormatter(file_formatter)
        setattr(file_handler, _MANAGED_ATTR, True)
        root_logger.addHandler(file_handler)
    except OSError as exc:
        get_logger(__name__).warning(
            "log_file_setup_failed",
            log_file=str(log_file),
            error=str(exc),
        )
        return None

    return log_file


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger."""
    return structlog.get_logger(name)
