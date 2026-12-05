from __future__ import annotations

import hmac
from types import SimpleNamespace
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.contracts.common import ErrorResponse
from app.core.exceptions import UnauthorizedError, register_exception_handlers
from app.core.security import (
    get_security_settings,
    require_ingest_api_key,
    require_local_auth,
    verify_api_key_value,
)


@pytest.mark.parametrize(
    ("provided", "expected"),
    [
        (None, ""),
        ("", ""),
        ("anything", ""),
        ("anything", "   "),
        (None, "valid-key"),
        ("", "valid-key"),
        ("wrong-key", "valid-key"),
    ],
)
def test_verify_api_key_value_fails_closed(provided: str | None, expected: str) -> None:
    with pytest.raises(UnauthorizedError) as exc_info:
        verify_api_key_value(provided, expected)
    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "UNAUTHORIZED"


def test_verify_api_key_value_uses_constant_time_digest_and_supports_utf8(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[bytes, bytes]] = []
    real_compare = hmac.compare_digest

    def spy_compare(left: bytes, right: bytes) -> bool:
        calls.append((left, right))
        return real_compare(left, right)

    monkeypatch.setattr(hmac, "compare_digest", spy_compare)

    key = "clé-secrète-01"
    verify_api_key_value(key, key)
    assert calls == [(key.encode("utf-8"), key.encode("utf-8"))]


def _build_secured_app(
    *,
    ingest_api_key: str = "secret-ingest-key",
    local_auth_enabled: bool = False,
    use_container: bool = False,
) -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)
    test_settings = Settings(
        _env_file=None,
        ingest_api_key=ingest_api_key,
        local_auth_enabled=local_auth_enabled,
    )
    if use_container:
        app.state.container = SimpleNamespace(settings=test_settings)
    else:
        app.state.settings = test_settings

    @app.post("/ingest")
    async def ingest_endpoint(
        api_key: Annotated[str, Depends(require_ingest_api_key)],
    ) -> dict[str, str]:
        return {"status": "ok", "key_len": str(len(api_key))}

    @app.get("/local-ui")
    async def local_ui_endpoint(
        api_key: Annotated[str | None, Depends(require_local_auth)],
    ) -> dict[str, bool]:
        return {"authenticated": api_key is not None}

    return app


async def test_require_ingest_api_key_returns_401_error_response_on_invalid_or_missing() -> None:
    app = _build_secured_app(ingest_api_key="top-secret-key")
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        missing = await client.post("/ingest")
        assert missing.status_code == 401
        assert ErrorResponse.model_validate(missing.json()).code == "UNAUTHORIZED"

        empty = await client.post("/ingest", headers={"X-API-Key": ""})
        assert empty.status_code == 401
        assert ErrorResponse.model_validate(empty.json()).code == "UNAUTHORIZED"

        wrong = await client.post("/ingest", headers={"X-API-Key": "wrong"})
        assert wrong.status_code == 401
        assert ErrorResponse.model_validate(wrong.json()).code == "UNAUTHORIZED"

        valid = await client.post("/ingest", headers={"X-API-Key": "top-secret-key"})
        assert valid.status_code == 200
        assert valid.json()["status"] == "ok"

        case_insensitive = await client.post("/ingest", headers={"x-api-key": "top-secret-key"})
        assert case_insensitive.status_code == 200


async def test_require_ingest_api_key_fails_closed_when_unconfigured() -> None:
    app = _build_secured_app(ingest_api_key="", use_container=True)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        resp = await client.post("/ingest", headers={"X-API-Key": "anything"})
        assert resp.status_code == 401
        assert ErrorResponse.model_validate(resp.json()).code == "UNAUTHORIZED"


async def test_dependency_override_and_require_local_auth() -> None:
    app = _build_secured_app(ingest_api_key="initial-key", local_auth_enabled=False)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        unprotected = await client.get("/local-ui")
        assert unprotected.status_code == 200
        assert unprotected.json() == {"authenticated": False}

    enforced_app = _build_secured_app(ingest_api_key="old-key", local_auth_enabled=True)
    enforced_app.dependency_overrides[get_security_settings] = lambda: Settings(
        _env_file=None,
        ingest_api_key="overridden-key",
        local_auth_enabled=True,
    )
    async with AsyncClient(
        transport=ASGITransport(app=enforced_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        rejected = await client.get("/local-ui")
        assert rejected.status_code == 401

        accepted = await client.get("/local-ui", headers={"X-API-Key": "overridden-key"})
        assert accepted.status_code == 200
        assert accepted.json() == {"authenticated": True}
