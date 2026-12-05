from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, model_validator

from app.contracts.common import ErrorResponse
from app.core.exceptions import (
    AppError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PersistenceError,
    UnauthorizedError,
    ValidationDomainError,
    register_exception_handlers,
)


class _SlotsOnly:
    __slots__ = ()


class _BrokenStr:
    __slots__ = ()

    def __str__(self) -> str:
        raise RuntimeError("cannot stringify")


class _RangeBody(BaseModel):
    min_value: float
    max_value: float

    @model_validator(mode="after")
    def _check_order(self) -> _RangeBody:
        if self.min_value > self.max_value:
            raise ValueError("min_value must be <= max_value")
        return self


def _build_test_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/app-not-found")
    async def raise_not_found() -> dict[str, str]:
        raise NotFoundError(
            "Entity ent_unit_01 not found",
            details={"entity_id": "ent_unit_01"},
        )

    @app.get("/app-custom")
    async def raise_custom() -> dict[str, str]:
        raise AppError(
            "Storage unavailable",
            code="STORAGE_OFFLINE",
            status_code=503,
            details={"retry_after_sec": 5},
        )

    @app.post("/validate-range")
    async def validate_range(payload: _RangeBody) -> dict[str, float]:
        return {"min": payload.min_value, "max": payload.max_value}

    @app.get("/http-conflict")
    async def raise_http_conflict() -> dict[str, str]:
        raise HTTPException(
            status_code=409,
            detail="Entity already exists",
            headers={"X-Test-Header": "preserved"},
        )

    @app.get("/unhandled-boom")
    async def raise_unhandled() -> dict[str, str]:
        raise RuntimeError("secret_internal_token_123")

    @app.get("/app-unserializable")
    async def raise_app_unserializable() -> dict[str, str]:
        raise BadRequestError(
            "Unserializable details",
            details={
                "slots_obj": _SlotsOnly(),
                "broken_str": _BrokenStr(),
                "plain_obj": object(),
            },
        )

    @app.get("/validation-unserializable")
    async def raise_validation_unserializable() -> dict[str, str]:
        raise RequestValidationError(
            errors=[
                {
                    "type": "value_error",
                    "loc": ("body", "payload"),
                    "msg": "Invalid payload object",
                    "input": _SlotsOnly(),
                    "ctx": {"obj": _SlotsOnly(), "error": ValueError("bad_ctx")},
                }
            ]
        )

    @app.get("/app-cyclic")
    async def raise_app_cyclic() -> dict[str, str]:
        cyclic: dict[str, object] = {"label": "root"}
        cyclic["self"] = cyclic
        raise BadRequestError("Cyclic details", details=cyclic)

    @app.get("/app-deep")
    async def raise_app_deep() -> dict[str, str]:
        root: dict[str, object] = {}
        cursor = root
        for idx in range(1500):
            nxt: dict[str, object] = {"depth": idx}
            cursor["child"] = nxt
            cursor = nxt
        raise BadRequestError("Deep details", details=root)

    @app.get("/app-shared")
    async def raise_app_shared() -> dict[str, str]:
        shared = {"k": 1}
        raise BadRequestError("Shared details", details={"a": shared, "b": shared})

    return app


@pytest.mark.parametrize(
    ("exc_cls", "expected_status", "expected_code"),
    [
        (BadRequestError, 400, "BAD_REQUEST"),
        (UnauthorizedError, 401, "UNAUTHORIZED"),
        (ForbiddenError, 403, "FORBIDDEN"),
        (NotFoundError, 404, "NOT_FOUND"),
        (ConflictError, 409, "CONFLICT"),
        (ValidationDomainError, 422, "VALIDATION_ERROR"),
        (PersistenceError, 503, "PERSISTENCE_ERROR"),
    ],
)
def test_app_error_subclasses_map_to_error_response(
    exc_cls: type[AppError],
    expected_status: int,
    expected_code: str,
) -> None:
    err = exc_cls("Operation failed", details={"reason": ValueError("bad_value"), "raw": b"abc"})
    assert err.status_code == expected_status
    assert err.code == expected_code

    response = err.to_error_response()
    assert isinstance(response, ErrorResponse)
    assert response.code == expected_code
    assert response.message == "Operation failed"
    assert response.details == {"reason": "bad_value", "raw": "abc"}


def test_app_error_sanitizes_non_finite_floats_and_scalar_details() -> None:
    nan_err = AppError(
        "Bad numeric", code="NUMERIC_ERR", status_code=400, details={"x": float("nan")}
    )
    assert nan_err.to_error_response().details == {"x": "nan"}

    scalar_err = AppError("Scalar detail", code="SCALAR_ERR", status_code=400, details="raw_text")  # type: ignore[arg-type]
    assert scalar_err.to_error_response().details == {"detail": "raw_text"}


async def test_app_error_handlers_return_frozen_error_response() -> None:
    app = _build_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        not_found = await client.get("/app-not-found")
        assert not_found.status_code == 404
        parsed = ErrorResponse.model_validate(not_found.json())
        assert parsed.code == "NOT_FOUND"
        assert parsed.details == {"entity_id": "ent_unit_01"}

        custom = await client.get("/app-custom")
        assert custom.status_code == 503
        parsed_custom = ErrorResponse.model_validate(custom.json())
        assert parsed_custom.code == "STORAGE_OFFLINE"
        assert parsed_custom.details == {"retry_after_sec": 5}


async def test_request_validation_error_handler_sanitizes_value_error_ctx_and_malformed_json() -> (
    None
):
    app = _build_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        inverted = await client.post("/validate-range", json={"min_value": 10, "max_value": 2})
        assert inverted.status_code == 422
        parsed = ErrorResponse.model_validate(inverted.json())
        assert parsed.code == "VALIDATION_ERROR"
        assert isinstance(parsed.details, list)
        assert "min_value must be <= max_value" in str(parsed.details)

        malformed = await client.post(
            "/validate-range",
            content=b"{bad json",
            headers={"Content-Type": "application/json"},
        )
        assert malformed.status_code == 422
        parsed_malformed = ErrorResponse.model_validate(malformed.json())
        assert parsed_malformed.code == "VALIDATION_ERROR"
        assert isinstance(parsed_malformed.details, list)


async def test_http_exception_and_unhandled_exception_handlers_never_leak_secrets() -> None:
    app = _build_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        missing_route = await client.get("/does-not-exist")
        assert missing_route.status_code == 404
        assert ErrorResponse.model_validate(missing_route.json()).code == "NOT_FOUND"

        wrong_method = await client.delete("/app-not-found")
        assert wrong_method.status_code == 405
        assert ErrorResponse.model_validate(wrong_method.json()).code == "METHOD_NOT_ALLOWED"

        conflict = await client.get("/http-conflict")
        assert conflict.status_code == 409
        assert conflict.headers.get("X-Test-Header") == "preserved"
        parsed_conflict = ErrorResponse.model_validate(conflict.json())
        assert parsed_conflict.code == "CONFLICT"
        assert parsed_conflict.message == "Entity already exists"

        unhandled = await client.get("/unhandled-boom")
        assert unhandled.status_code == 500
        parsed_unhandled = ErrorResponse.model_validate(unhandled.json())
        assert parsed_unhandled.code == "INTERNAL_ERROR"
        assert parsed_unhandled.details is None
        body_text = unhandled.text
        assert "secret_internal_token_123" not in body_text
        assert "RuntimeError" not in body_text
        assert "Traceback" not in body_text


async def test_unserializable_slots_objects_return_400_and_422_instead_of_500() -> None:
    app = _build_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        app_resp = await client.get("/app-unserializable")
        assert app_resp.status_code == 400
        parsed_app = ErrorResponse.model_validate(app_resp.json())
        assert parsed_app.code == "BAD_REQUEST"
        assert isinstance(parsed_app.details, dict)
        assert isinstance(parsed_app.details["slots_obj"], str)
        assert parsed_app.details["broken_str"] == "<_BrokenStr>"
        assert isinstance(parsed_app.details["plain_obj"], str)

        val_resp = await client.get("/validation-unserializable")
        assert val_resp.status_code == 422
        parsed_val = ErrorResponse.model_validate(val_resp.json())
        assert parsed_val.code == "VALIDATION_ERROR"
        assert isinstance(parsed_val.details, list)
        first_err = parsed_val.details[0]
        assert isinstance(first_err["input"], str)
        assert isinstance(first_err["ctx"]["obj"], str)
        assert first_err["ctx"]["error"] == "bad_ctx"


async def test_cyclic_deep_and_shared_details_serialize_without_recursion_error() -> None:
    app = _build_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        cyclic_resp = await client.get("/app-cyclic")
        assert cyclic_resp.status_code == 400
        parsed_cyclic = ErrorResponse.model_validate(cyclic_resp.json())
        assert parsed_cyclic.code == "BAD_REQUEST"
        assert parsed_cyclic.details == {"label": "root", "self": "[circular reference]"}

        deep_resp = await client.get("/app-deep")
        assert deep_resp.status_code == 400
        parsed_deep = ErrorResponse.model_validate(deep_resp.json())
        assert parsed_deep.code == "BAD_REQUEST"
        assert "[max depth exceeded]" in str(parsed_deep.details)

        shared_resp = await client.get("/app-shared")
        assert shared_resp.status_code == 400
        parsed_shared = ErrorResponse.model_validate(shared_resp.json())
        assert parsed_shared.code == "BAD_REQUEST"
        assert parsed_shared.details == {"a": {"k": 1}, "b": {"k": 1}}
