from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers.auth import router as auth_router
from app.api.routers.entities import get_entity_repo
from app.api.routers.entities import router as entities_router
from app.api.routers.health import router as health_router
from app.api.routers.ingest import get_tracking_service
from app.api.routers.ingest import router as ingest_router
from app.api.routers.maps import get_map_repo, get_maps_dir
from app.api.routers.maps import router as maps_router
from app.api.routers.navigation import router as navigation_router
from app.api.routers.sessions import get_session_repo
from app.api.routers.sessions import router as sessions_router
from app.api.ws import router as ws_router
from app.api.ws import ws_manager
from app.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.modules.tracking.service import TrackingService
from app.persistence.database import create_engine_and_sessionmaker, init_db
from app.persistence.repositories import EntityRepository, SessionRepository, TrackingRepository

logger = structlog.get_logger(__name__)


def create_app(
    db_path: Path | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    resolved_db = db_path or settings.db_path or (settings.data_dir / "db" / "app.db")
    engine, session_factory = create_engine_and_sessionmaker(resolved_db)

    async def _stale_watchdog() -> None:
        while True:
            await asyncio.sleep(settings.stale_watchdog_interval_sec)
            try:
                async with session_factory() as session:
                    service = TrackingService(
                        TrackingRepository(session),
                        dedup_cache_size=settings.dedup_cache_size,
                        stale_threshold_sec=settings.stale_threshold_sec,
                    )
                    stale_ids = await service.check_stale_entities()
                for entity_id in stale_ids:
                    await ws_manager.broadcast_json(
                        {
                            "event": "entity.status_changed",
                            "timestamp": datetime.now(UTC).isoformat(),
                            "payload": {
                                "entity_id": entity_id,
                                "status": "STALE",
                            },
                        }
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("stale_watchdog_error", error=str(exc))

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await init_db(engine)
        watchdog_task = asyncio.create_task(_stale_watchdog())
        try:
            yield
        finally:
            watchdog_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watchdog_task
            await engine.dispose()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Device-agnostic, offline-first location tracking and navigation backend.",
        lifespan=lifespan,
    )
    application.state.settings = settings
    register_exception_handlers(application)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.local_auth_enabled,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key"],
    )

    async def _override_entity_repo() -> AsyncIterator[EntityRepository]:
        async with session_factory() as session:
            yield EntityRepository(session)

    async def _override_tracking_service() -> AsyncIterator[TrackingService]:
        async with session_factory() as session:
            yield TrackingService(
                TrackingRepository(session),
                dedup_cache_size=settings.dedup_cache_size,
                stale_threshold_sec=settings.stale_threshold_sec,
            )

    async def _override_session_repo() -> AsyncIterator[SessionRepository]:
        async with session_factory() as session:
            yield SessionRepository(session)

    application.dependency_overrides[get_entity_repo] = _override_entity_repo
    application.dependency_overrides[get_map_repo] = _override_entity_repo
    application.dependency_overrides[get_session_repo] = _override_session_repo
    application.dependency_overrides[get_maps_dir] = lambda: settings.data_dir / "maps"
    application.dependency_overrides[get_tracking_service] = _override_tracking_service

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(ingest_router)
    application.include_router(entities_router)
    application.include_router(maps_router)
    application.include_router(navigation_router)
    application.include_router(sessions_router)
    application.include_router(ws_router)
    return application


app = create_app()
