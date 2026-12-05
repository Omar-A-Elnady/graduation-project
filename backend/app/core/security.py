from __future__ import annotations

import hmac
from typing import Annotated

import structlog
from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

from app.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError

logger = structlog.get_logger(__name__)

api_key_header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key_value(provided_key: str | None, expected_key: str) -> None:
    """Verify an API key in constant time, failing closed on unconfigured/missing keys."""
    if not expected_key or not expected_key.strip():
        logger.warning("ingest_auth_rejected", reason="api_key_unconfigured")
        raise UnauthorizedError("Invalid or missing API key.")
    if not provided_key:
        logger.warning("ingest_auth_rejected", reason="missing_api_key")
        raise UnauthorizedError("Invalid or missing API key.")
    if not hmac.compare_digest(
        provided_key.encode("utf-8"),
        expected_key.encode("utf-8"),
    ):
        logger.warning("ingest_auth_rejected", reason="invalid_api_key")
        raise UnauthorizedError("Invalid or missing API key.")


def get_security_settings(request: Request) -> Settings:
    """Resolve runtime Settings from AppContainer, app.state, or default cache."""
    container = getattr(request.app.state, "container", None)
    container_settings = getattr(container, "settings", None)
    if isinstance(container_settings, Settings):
        return container_settings

    state_settings = getattr(request.app.state, "settings", None)
    if isinstance(state_settings, Settings):
        return state_settings

    return get_settings()


def require_ingest_api_key(
    api_key: Annotated[str | None, Depends(api_key_header_scheme)],
    settings: Annotated[Settings, Depends(get_security_settings)],
) -> str:
    """Enforce X-API-Key authentication on ingestion endpoints."""
    verify_api_key_value(api_key, settings.ingest_api_key)
    assert api_key is not None
    return api_key


def require_local_auth(
    api_key: Annotated[str | None, Depends(api_key_header_scheme)],
    settings: Annotated[Settings, Depends(get_security_settings)],
) -> str | None:
    """Enforce X-API-Key authentication only when local_auth_enabled is True."""
    if not settings.local_auth_enabled:
        return None
    verify_api_key_value(api_key, settings.ingest_api_key)
    return api_key
