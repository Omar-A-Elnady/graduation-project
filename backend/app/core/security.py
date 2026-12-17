from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import time
from typing import Annotated

import structlog
from fastapi import Cookie, Depends, Request, WebSocket
from fastapi.security import APIKeyHeader
from starlette.requests import HTTPConnection

from app.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError

logger = structlog.get_logger(__name__)

SESSION_COOKIE_NAME = "tnp_session"
_EPHEMERAL_SESSION_SECRET = secrets.token_urlsafe(32)

api_key_header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_session_secret(settings: Settings) -> str:
    """Return configured session signing secret or process-ephemeral fallback."""
    configured = settings.session_secret.strip()
    return configured if configured else _EPHEMERAL_SESSION_SECRET


def create_session_token(secret: str, ttl_sec: int) -> str:
    """Create an HMAC-SHA256 signed session token with expiration timestamp."""
    exp = int(time.time()) + max(60, ttl_sec)
    nonce = secrets.token_urlsafe(16)
    payload = f"{exp}:{nonce}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_session_token(token: str | None, secret: str) -> bool:
    """Verify session token signature and expiration in constant time."""
    if not token or not secret or "." not in token:
        return False
    payload, _, provided_sig = token.rpartition(".")
    if ":" not in payload or not provided_sig:
        return False
    exp_str, _, nonce = payload.partition(":")
    if not nonce:
        return False
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if exp <= int(time.time()):
        return False
    expected_sig = hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(provided_sig.encode("utf-8"), expected_sig.encode("utf-8"))


def verify_passcode(provided: str | None, expected: str) -> bool:
    """Verify UI passcode in constant time, failing closed if unconfigured."""
    if not expected or not expected.strip() or not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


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


def get_security_settings(request: HTTPConnection) -> Settings:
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


def _is_loopback_ip(raw_ip: str | None) -> bool:
    """Return True if raw_ip parses as a loopback IPv4/IPv6 address."""
    if not raw_ip:
        return False
    cleaned = raw_ip.strip().strip("[]")
    if cleaned.lower().startswith("::ffff:"):
        cleaned = cleaned[7:]
    if "%" in cleaned:
        cleaned = cleaned.split("%", 1)[0]
    try:
        return ipaddress.ip_address(cleaned).is_loopback
    except ValueError:
        return False


def _extract_hostname(host_header: str | None) -> str:
    if not host_header:
        return ""
    value = host_header.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[1:end] if end != -1 else value
    return value.split(":", 1)[0]


def is_trusted_loopback_request(conn: HTTPConnection, settings: Settings) -> bool:
    """Distinguish true local PC loopback access from LAN/Vite-proxied requests.

    Never trusts headers from a non-loopback TCP peer. When the TCP peer is
    loopback (direct PC or Vite dev proxy), any proxy-set X-Forwarded-For /
    X-Forwarded-Host must also indicate a loopback client and loopback host.
    """
    if not settings.allow_loopback_without_auth:
        return False

    peer_host = conn.client.host if conn.client else None
    if not _is_loopback_ip(peer_host):
        return False

    xff = conn.headers.get("x-forwarded-for")
    if xff is not None:
        rightmost_ip = xff.split(",")[-1].strip()
        if not _is_loopback_ip(rightmost_ip):
            return False

    forwarded = conn.headers.get("forwarded")
    if forwarded is not None:
        return False

    xfh = conn.headers.get("x-forwarded-host")
    if xfh is not None:
        xfh_host = _extract_hostname(xfh)
        if xfh_host not in {"localhost", "127.0.0.1", "::1"}:
            return False

    host_name = _extract_hostname(conn.headers.get("host"))
    if host_name and host_name not in {"localhost", "127.0.0.1", "::1"}:
        return False

    return True


def require_local_auth(
    request: Request,
    api_key: Annotated[str | None, Depends(api_key_header_scheme)],
    settings: Annotated[Settings, Depends(get_security_settings)],
    session_cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> str | None:
    """Enforce session cookie or X-API-Key authentication when local_auth_enabled is True."""
    if not settings.local_auth_enabled:
        return None
    if is_trusted_loopback_request(request, settings):
        return "loopback"
    if verify_session_token(session_cookie, get_session_secret(settings)):
        return "session"
    verify_api_key_value(api_key, settings.ingest_api_key)
    return api_key


def verify_ws_auth(websocket: WebSocket, settings: Settings) -> bool:
    """Authorize a WebSocket handshake via loopback bypass, session cookie, or X-API-Key."""
    if not settings.local_auth_enabled:
        return True
    if is_trusted_loopback_request(websocket, settings):
        return True
    session_cookie = websocket.cookies.get(SESSION_COOKIE_NAME)
    if verify_session_token(session_cookie, get_session_secret(settings)):
        return True
    provided_key = websocket.headers.get("x-api-key")
    try:
        verify_api_key_value(provided_key, settings.ingest_api_key)
        return True
    except UnauthorizedError:
        return False
