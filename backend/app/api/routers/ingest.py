from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.ws import ws_manager
from app.contracts.location import LocationUpdate
from app.core.security import require_ingest_api_key
from app.modules.tracking.service import TrackingService

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


def get_tracking_service() -> TrackingService:
    raise RuntimeError("TrackingService dependency must be overridden in app lifespan.")


@router.post("/position", dependencies=[Depends(require_ingest_api_key)])
async def ingest_position(
    payload: LocationUpdate,
    service: TrackingService = Depends(get_tracking_service),  # noqa: B008
) -> dict[str, str]:
    status = await service.ingest(payload)
    if status != "duplicate_ignored":
        await ws_manager.broadcast_json(
            {
                "event": "entity.position_updated",
                "timestamp": payload.timestamp.isoformat(),
                "payload": {
                    "entity_id": payload.entity_id,
                    "status": "LIVE",
                    "location": {
                        "latitude": payload.position.latitude,
                        "longitude": payload.position.longitude,
                        "altitude": payload.position.altitude,
                    },
                    "kinematics": {
                        "heading_deg": (
                            payload.kinematics.heading_deg if payload.kinematics else None
                        ),
                        "speed_mps": payload.kinematics.speed_mps if payload.kinematics else None,
                    },
                    "telemetry": payload.telemetry or {},
                },
            }
        )
    return {"status": status, "entity_id": payload.entity_id}
