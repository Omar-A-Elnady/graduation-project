from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import StreamingResponse

from app.contracts.common import safe_json_loads
from app.core.security import require_local_auth
from app.persistence.models import MapPackageORM
from app.persistence.repositories.entity_repo import EntityRepository

router = APIRouter(tags=["maps"], dependencies=[Depends(require_local_auth)])


def get_maps_dir() -> Path:
    raise RuntimeError("Maps directory dependency must be overridden.")


def get_map_repo() -> EntityRepository:
    raise RuntimeError("Map repository dependency must be overridden.")


@router.get("/api/v1/maps")
async def list_maps(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    repo: EntityRepository = Depends(get_map_repo),  # noqa: B008
) -> list[dict[str, Any]]:
    from sqlalchemy import select

    result = await repo._session.execute(select(MapPackageORM).limit(limit).offset(offset))
    packages = result.scalars().all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "format": p.format,
            "bounds": safe_json_loads(p.bounds_json, []),
            "min_zoom": p.min_zoom,
            "max_zoom": p.max_zoom,
            "attribution": p.attribution,
            "size_bytes": p.size_bytes,
            "is_active": p.is_active,
        }
        for p in packages
    ]


_SAFE_PACKAGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


@router.get("/maps/tiles/{package_id}")
async def serve_pmtiles_range(
    package_id: str,
    range_header: str | None = Header(default=None, alias="Range"),
    maps_dir: Path = Depends(get_maps_dir),  # noqa: B008
) -> Response:
    if not _SAFE_PACKAGE_ID_RE.fullmatch(package_id):
        raise HTTPException(status_code=404, detail="Map package not found")

    resolved_maps_dir = maps_dir.resolve()
    file_path = (resolved_maps_dir / f"{package_id}.pmtiles").resolve()
    if not file_path.is_relative_to(resolved_maps_dir) or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Map package not found")

    file_size = file_path.stat().st_size
    if not range_header:
        return StreamingResponse(
            file_path.open("rb"),
            media_type="application/octet-stream",
            headers={"Accept-Ranges": "bytes", "Content-Length": str(file_size)},
        )

    if not range_header.startswith("bytes="):
        raise HTTPException(status_code=416, detail="Invalid Range header")

    start_str, _, end_str = range_header.removeprefix("bytes=").partition("-")
    try:
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
    except ValueError as exc:
        raise HTTPException(status_code=416, detail="Invalid Range header") from exc
    if start < 0 or end >= file_size or start > end:
        raise HTTPException(status_code=416, detail="Requested Range Not Satisfiable")

    length = end - start + 1
    with file_path.open("rb") as f:
        f.seek(start)
        data = f.read(length)

    return Response(
        content=data,
        status_code=206,
        media_type="application/octet-stream",
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(length),
        },
    )
