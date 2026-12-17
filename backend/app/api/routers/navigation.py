from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import require_local_auth
from app.modules.navigation.service import DirectLineRouteProvider, WaypointInput

router = APIRouter(
    prefix="/api/v1/navigation",
    tags=["navigation"],
    dependencies=[Depends(require_local_auth)],
)
_provider = DirectLineRouteProvider()


class WaypointDTO(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    label: str | None = None


class RouteRequest(BaseModel):
    profile_mode: str = "aerial_direct"
    default_speed_mps: float = Field(default=5.0, gt=0.0)
    waypoints: list[WaypointDTO] = Field(min_length=2)


@router.post("/route")
async def calculate_route(payload: RouteRequest) -> dict[str, Any]:
    try:
        result = _provider.compute_route(
            [WaypointInput(w.latitude, w.longitude, w.label) for w in payload.waypoints],
            default_speed_mps=payload.default_speed_mps,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "profile_mode": payload.profile_mode,
        "total_distance_m": result.total_distance_m,
        "estimated_duration_sec": result.estimated_duration_sec,
        "initial_bearing_deg": result.initial_bearing_deg,
        "geometry": {"type": "LineString", "coordinates": result.coordinates},
    }
