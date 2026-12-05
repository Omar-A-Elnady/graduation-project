from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter

from app.contracts import HealthMetrics, HealthResponse, SubsystemHealth

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version="0.1.0",
        timestamp=datetime.now(tz=UTC),
        database=SubsystemHealth(
            status="not_initialized",
            db_size_bytes=None,
            message="Persistence engine deferred to Phase 3",
        ),
        providers=[],
        disk=None,
        metrics=HealthMetrics(
            ingestion_rate_hz=None,
            dropped_packets=None,
        ),
    )
