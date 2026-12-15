from __future__ import annotations

import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def _isolate_integration_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TNP_LOCAL_AUTH_ENABLED", "false")
    get_settings.cache_clear()
