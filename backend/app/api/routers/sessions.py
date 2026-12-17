from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel

from app.contracts.common import BoundedId, BoundedStr, safe_json_loads
from app.core.security import require_local_auth
from app.modules.sessions.exporters import export_geojson, export_gpx
from app.persistence.models import TrackingSessionORM
from app.persistence.repositories.session_repo import SessionRepository

router = APIRouter(
    prefix="/api/v1/sessions",
    tags=["sessions"],
    dependencies=[Depends(require_local_auth)],
)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_.-]")


def get_session_repo() -> SessionRepository:
    raise RuntimeError("SessionRepository dependency must be overridden in app lifespan.")


class SessionCreateRequest(BaseModel):
    id: BoundedId
    entity_id: BoundedId
    name: BoundedStr


@router.get("")
async def list_sessions(
    entity_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> list[dict[str, Any]]:
    sessions = await repo.list_sessions(entity_id=entity_id, limit=limit, offset=offset)
    return [
        {
            "id": s.id,
            "entity_id": s.entity_id,
            "name": s.name,
            "status": s.status,
            "started_at": s.started_at.isoformat(),
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            "point_count": s.point_count,
        }
        for s in sessions
    ]


@router.post("", status_code=201)
async def start_session(
    payload: SessionCreateRequest,
    repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> dict[str, Any]:
    created = await repo.create_session(
        TrackingSessionORM(
            id=payload.id,
            entity_id=payload.entity_id,
            name=payload.name,
            status="ACTIVE",
            started_at=datetime.now(UTC),
        )
    )
    return {"id": created.id, "status": created.status}


@router.post("/{session_id}/stop")
async def stop_session(
    session_id: str,
    repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> dict[str, Any]:
    sess = await repo.get_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")
    sess.status = "COMPLETED"
    sess.ended_at = datetime.now(UTC)
    await repo._session.commit()
    return {"id": sess.id, "status": sess.status}


@router.get("/{session_id}/positions")
async def get_session_positions(
    session_id: str,
    limit: int = Query(default=1000, ge=1, le=10000),
    offset: int = Query(default=0, ge=0),
    repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> list[dict[str, Any]]:
    records = await repo.get_session_positions(session_id, limit=limit, offset=offset)
    return [
        {
            "timestamp": r.timestamp.isoformat(),
            "latitude": r.latitude,
            "longitude": r.longitude,
            "altitude": r.altitude,
            "heading_deg": r.heading_deg,
            "speed_mps": r.speed_mps,
            "telemetry": safe_json_loads(r.telemetry_json, {}),
        }
        for r in records
    ]


@router.get("/{session_id}/export")
async def export_session(
    session_id: str,
    format: Literal["gpx", "geojson"] = Query(default="geojson"),
    repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> Response:
    sess = await repo.get_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")
    records = await repo.get_session_positions(session_id, limit=50_000, offset=0)

    safe_filename = _SAFE_FILENAME_RE.sub("_", session_id)
    if format == "gpx":
        content = export_gpx(sess.name, records)
        return Response(
            content=content,
            media_type="application/gpx+xml",
            headers={"Content-Disposition": f'attachment; filename="{safe_filename}.gpx"'},
        )

    content = export_geojson(session_id, records)
    return Response(
        content=content,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}.geojson"'},
    )
