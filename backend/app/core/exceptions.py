from __future__ import annotations

import math
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.contracts.common import ErrorResponse

logger = structlog.get_logger(__name__)

_HTTP_STATUS_CODE_MAP: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


_MAX_DETAIL_DEPTH = 32


def _decode_bytes(value: bytes) -> str:
    return value.decode("utf-8", errors="replace")


def _safe_str(value: Any) -> str:
    try:
        return str(value)
    except Exception:
        return f"<{type(value).__name__}>"


def _sanitize_json_details(
    value: Any,
    *,
    _depth: int = 0,
    _seen: set[int] | None = None,
) -> Any:
    if _depth > _MAX_DETAIL_DEPTH:
        return "[max depth exceeded]"
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, Exception):
        return _safe_str(value)
    if isinstance(value, bytes):
        return _decode_bytes(value)

    if _seen is None:
        _seen = set()

    if isinstance(value, dict):
        obj_id = id(value)
        if obj_id in _seen:
            return "[circular reference]"
        _seen.add(obj_id)
        try:
            return {
                _safe_str(key): _sanitize_json_details(item, _depth=_depth + 1, _seen=_seen)
                for key, item in value.items()
            }
        finally:
            _seen.remove(obj_id)

    if isinstance(value, (list, tuple, set, frozenset)):
        obj_id = id(value)
        if obj_id in _seen:
            return "[circular reference]"
        _seen.add(obj_id)
        try:
            return [_sanitize_json_details(item, _depth=_depth + 1, _seen=_seen) for item in value]
        finally:
            _seen.remove(obj_id)

    obj_id = id(value)
    if obj_id in _seen:
        return "[circular reference]"
    _seen.add(obj_id)
    try:
        try:
            encoded = jsonable_encoder(
                value,
                custom_encoder={
                    Exception: _safe_str,
                    bytes: _decode_bytes,
                },
            )
        except Exception:
            return _safe_str(value)

        if encoded is value:
            return _safe_str(encoded)
        if isinstance(encoded, (dict, list, tuple, set, frozenset, float, bytes, Exception)):
            return _sanitize_json_details(encoded, _depth=_depth + 1, _seen=_seen)
        if encoded is None or isinstance(encoded, (bool, int, str)):
            return encoded
        return _safe_str(encoded)
    finally:
        _seen.remove(obj_id)


def _coerce_error_details(value: Any) -> dict[str, Any] | list[Any] | None:
    sanitized = _sanitize_json_details(value)
    if sanitized is None or isinstance(sanitized, (dict, list)):
        return sanitized
    return {"detail": sanitized}


class AppError(Exception):
    """Base application/domain error rendered as a frozen ErrorResponse."""

    default_status_code: int = 500
    default_code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | list[Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message or "An error occurred"
        self.code = code if code is not None else self.default_code
        self.status_code = status_code if status_code is not None else self.default_status_code
        self.details = details

    def to_error_response(self) -> ErrorResponse:
        safe_code = self.code[:256] if self.code else self.default_code
        safe_message = self.message if self.message else "An error occurred"
        return ErrorResponse(
            code=safe_code,
            message=safe_message,
            details=_coerce_error_details(self.details),
        )


class BadRequestError(AppError):
    default_status_code = 400
    default_code = "BAD_REQUEST"


class UnauthorizedError(AppError):
    default_status_code = 401
    default_code = "UNAUTHORIZED"


class ForbiddenError(AppError):
    default_status_code = 403
    default_code = "FORBIDDEN"


class NotFoundError(AppError):
    default_status_code = 404
    default_code = "NOT_FOUND"


class ConflictError(AppError):
    default_status_code = 409
    default_code = "CONFLICT"


class ValidationDomainError(AppError):
    default_status_code = 422
    default_code = "VALIDATION_ERROR"


class PersistenceError(AppError):
    default_status_code = 503
    default_code = "PERSISTENCE_ERROR"


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    log_method = logger.error if exc.status_code >= 500 else logger.warning
    log_method(
        "app_error",
        code=exc.code,
        status_code=exc.status_code,
        path=request.url.path,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.to_error_response().model_dump(mode="json"),
    )


async def request_validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    errors = list(exc.errors())
    logger.warning(
        "request_validation_failed",
        path=request.url.path,
        error_count=len(errors),
    )
    payload = ErrorResponse(
        code="VALIDATION_ERROR",
        message="Request validation failed",
        details=_coerce_error_details(errors),
    )
    return JSONResponse(
        status_code=422,
        content=payload.model_dump(mode="json"),
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    code = _HTTP_STATUS_CODE_MAP.get(exc.status_code, f"HTTP_{exc.status_code}")
    detail = exc.detail
    details: dict[str, Any] | list[Any] | None = None

    if isinstance(detail, str) and detail:
        message = detail
    elif isinstance(detail, dict):
        raw_message = detail.get("message") or detail.get("detail")
        message = str(raw_message) if raw_message else f"HTTP {exc.status_code} error"
        details = _coerce_error_details(detail)
    elif isinstance(detail, list):
        message = f"HTTP {exc.status_code} error"
        details = _coerce_error_details(detail)
    else:
        message = f"HTTP {exc.status_code} error"

    logger.warning(
        "http_exception",
        code=code,
        status_code=exc.status_code,
        path=request.url.path,
    )
    payload = ErrorResponse(code=code, message=message, details=details)
    return JSONResponse(
        status_code=exc.status_code,
        content=payload.model_dump(mode="json"),
        headers=exc.headers,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_exception",
        path=request.url.path,
        exc_type=type(exc).__name__,
    )
    payload = ErrorResponse(
        code="INTERNAL_ERROR",
        message="An unexpected internal error occurred.",
        details=None,
    )
    return JSONResponse(
        status_code=500,
        content=payload.model_dump(mode="json"),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register canonical ErrorResponse exception handlers on a FastAPI app."""
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(
        RequestValidationError,
        request_validation_error_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(Exception, unhandled_exception_handler)
