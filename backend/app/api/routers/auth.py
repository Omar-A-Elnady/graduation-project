from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response
from pydantic import BaseModel

from app.config import Settings
from app.contracts.common import BoundedStr
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    SESSION_COOKIE_NAME,
    create_session_token,
    get_security_settings,
    get_session_secret,
    is_trusted_loopback_request,
    verify_passcode,
    verify_session_token,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginRequest(BaseModel):
    passcode: BoundedStr


@router.get("/status")
async def auth_status(
    request: Request,
    settings: Annotated[Settings, Depends(get_security_settings)],
    session_cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> dict[str, bool]:
    if not settings.local_auth_enabled:
        return {"auth_enabled": False, "authenticated": True, "local_bypass": True}
    if is_trusted_loopback_request(request, settings):
        return {"auth_enabled": True, "authenticated": True, "local_bypass": True}
    authenticated = verify_session_token(session_cookie, get_session_secret(settings))
    return {"auth_enabled": True, "authenticated": authenticated, "local_bypass": False}


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_security_settings)],
) -> dict[str, bool]:
    if not settings.local_auth_enabled:
        return {"auth_enabled": False, "authenticated": True}

    if not verify_passcode(payload.passcode, settings.ui_passcode):
        raise UnauthorizedError("Invalid passcode.")

    token = create_session_token(get_session_secret(settings), settings.session_ttl_sec)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.session_ttl_sec,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return {"auth_enabled": True, "authenticated": True}


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False}
