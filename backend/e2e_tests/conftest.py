from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import os
import socket
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
import pytest
import uvicorn

if TYPE_CHECKING:
    from fastapi import FastAPI
    from starlette.testclient import TestClient

    from app.config import Settings

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "tier1: Tier 1 happy-path opaque-box E2E tests",
    )
    config.addinivalue_line(
        "markers",
        "tier2: Tier 2 boundary, negative, and error-handling opaque-box E2E tests",
    )
    config.addinivalue_line(
        "markers",
        "tier3: Tier 3 pairwise cross-feature interaction E2E tests",
    )
    config.addinivalue_line(
        "markers",
        "tier4: Tier 4 realistic multi-step operational workload E2E tests",
    )


@dataclass(frozen=True)
class E2EPaths:
    data_dir: Path
    db_path: Path
    logs_dir: Path
    maps_dir: Path
    backups_dir: Path


@dataclass
class LiveServer:
    base_url: str
    ws_url: str
    paths: E2EPaths
    api_key: str
    settings: Any

    @property
    def auth_headers(self) -> dict[str, str]:
        return {"X-API-Key": self.api_key}


def build_tnp_env(
    paths: E2EPaths,
    api_key: str,
    overrides: dict[str, str] | None = None,
) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "TNP_DATA_DIR": str(paths.data_dir),
            "TNP_DB_PATH": str(paths.db_path),
            "TNP_LOGS_DIR": str(paths.logs_dir),
            "TNP_MAPS_DIR": str(paths.maps_dir),
            "TNP_BACKUPS_DIR": str(paths.backups_dir),
            "TNP_INGEST_API_KEY": api_key,
            "TNP_LOCAL_AUTH_ENABLED": "false",
        }
    )
    if overrides:
        env.update(overrides)
    return env


def run_alembic_cli(
    args: list[str],
    paths: E2EPaths,
    api_key: str,
    overrides: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    paths.db_path.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=str(BACKEND_ROOT),
        env=build_tnp_env(paths, api_key, overrides=overrides),
        capture_output=True,
        text=True,
        check=True,
    )


@pytest.fixture
def e2e_paths(tmp_path: Path) -> E2EPaths:
    data_dir = tmp_path / "data"
    return E2EPaths(
        data_dir=data_dir,
        db_path=data_dir / "db" / "tracking_e2e.db",
        logs_dir=data_dir / "logs",
        maps_dir=data_dir / "maps",
        backups_dir=data_dir / "backups",
    )


@pytest.fixture
def e2e_api_key() -> str:
    return f"tnp-e2e-{uuid.uuid4().hex}"


@pytest.fixture
def migrated_paths(e2e_paths: E2EPaths, e2e_api_key: str) -> E2EPaths:
    run_alembic_cli(["upgrade", "head"], e2e_paths, e2e_api_key)
    return e2e_paths


def _build_settings(
    mp: pytest.MonkeyPatch,
    paths: E2EPaths,
    api_key: str,
    **overrides: Any,
) -> Settings:
    from app.config import Settings  # lazy for collect-only safety

    for key, value in build_tnp_env(paths, api_key).items():
        if key.startswith("TNP_"):
            mp.setenv(key, value)
    for key, value in overrides.items():
        env_value = json.dumps(value) if isinstance(value, (list, dict)) else str(value)
        mp.setenv(f"TNP_{key.upper()}", env_value)

    kwargs: dict[str, Any] = {
        "host": "127.0.0.1",
        "port": 8000,
        "data_dir": paths.data_dir,
        "db_path": paths.db_path,
        "logs_dir": paths.logs_dir,
        "maps_dir": paths.maps_dir,
        "backups_dir": paths.backups_dir,
        "ingest_api_key": api_key,
        **overrides,
    }
    return Settings(**kwargs)


@pytest.fixture
def settings_factory(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Settings]:
    baseline_tnp_env: dict[str, str] = {
        key: value for key, value in os.environ.items() if key.startswith("TNP_")
    }
    prior_override_keys: set[str] = set()

    def _build(
        paths: E2EPaths,
        api_key: str,
        **overrides: Any,
    ) -> Settings:
        for env_key in prior_override_keys:
            if env_key in baseline_tnp_env:
                monkeypatch.setenv(env_key, baseline_tnp_env[env_key])
            else:
                monkeypatch.delenv(env_key, raising=False)
        prior_override_keys.clear()
        prior_override_keys.update(f"TNP_{key.upper()}" for key in overrides)
        return _build_settings(monkeypatch, paths, api_key, **overrides)

    return _build


@pytest.fixture
def app_factory() -> Callable[[Any], FastAPI]:
    def _create(settings: Any) -> FastAPI:
        from app.main import create_app  # lazy for collect-only safety

        sig = inspect.signature(create_app)
        if "settings" in sig.parameters:
            return create_app(settings=settings)
        return create_app()

    return _create


@pytest.fixture
def sync_client_factory(
    app_factory: Callable[[Any], FastAPI],
) -> Callable[..., contextlib.AbstractContextManager[TestClient]]:
    @contextlib.contextmanager
    def _open(
        paths: E2EPaths,
        api_key: str,
        **setting_overrides: Any,
    ) -> Iterator[TestClient]:
        from starlette.testclient import TestClient

        with pytest.MonkeyPatch.context() as mp:
            settings = _build_settings(mp, paths, api_key, **setting_overrides)
            app = app_factory(settings)
            with TestClient(app) as client:
                yield client

    return _open


@pytest.fixture
def server_factory(
    app_factory: Callable[[Any], FastAPI],
) -> Callable[..., contextlib.AbstractAsyncContextManager[LiveServer]]:
    @contextlib.asynccontextmanager
    async def _start(
        paths: E2EPaths,
        api_key: str,
        **setting_overrides: Any,
    ) -> AsyncIterator[LiveServer]:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        port = sock.getsockname()[1]

        with pytest.MonkeyPatch.context() as mp:
            settings = _build_settings(mp, paths, api_key, port=port, **setting_overrides)
            app = app_factory(settings)
            config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
            server = uvicorn.Server(config)
            serve_task = asyncio.create_task(server.serve(sockets=[sock]))

            try:
                deadline = asyncio.get_running_loop().time() + 5.0
                while not server.started:
                    if serve_task.done():
                        await serve_task
                        raise RuntimeError("Uvicorn server exited before starting")
                    if asyncio.get_running_loop().time() > deadline:
                        raise TimeoutError("Timed out waiting for E2E uvicorn server startup")
                    await asyncio.sleep(0.02)

                yield LiveServer(
                    base_url=f"http://127.0.0.1:{port}",
                    ws_url=f"ws://127.0.0.1:{port}/ws/v1/live",
                    paths=paths,
                    api_key=api_key,
                    settings=settings,
                )
            finally:
                server.should_exit = True
                try:
                    await asyncio.wait_for(serve_task, timeout=5.0)
                except TimeoutError:
                    serve_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await serve_task
                sock.close()

    return _start


@pytest.fixture
async def live_server(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> AsyncIterator[LiveServer]:
    async with server_factory(migrated_paths, e2e_api_key) as srv:
        yield srv


@pytest.fixture
async def api_client(live_server: LiveServer) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(base_url=live_server.base_url, timeout=5.0) as client:
        yield client
