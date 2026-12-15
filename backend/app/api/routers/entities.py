from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.contracts.common import BoundedId, BoundedStr, safe_json_loads
from app.core.security import require_local_auth
from app.persistence.models import EntityProfileORM, TrackedEntityORM
from app.persistence.repositories.entity_repo import EntityRepository

router = APIRouter(
    prefix="/api/v1/entities",
    tags=["entities"],
    dependencies=[Depends(require_local_auth)],
)


def get_entity_repo() -> EntityRepository:
    raise RuntimeError("EntityRepository dependency must be overridden in app lifespan.")


class EntityCreateRequest(BaseModel):
    id: BoundedId
    name: BoundedStr
    profile_id: BoundedId
    entity_type: BoundedStr = "generic"
    source_id: BoundedId | None = None
    capabilities: list[dict[str, Any]] = []


@router.get("")
async def list_entities(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    repo: EntityRepository = Depends(get_entity_repo),  # noqa: B008
) -> list[dict[str, Any]]:
    entities = await repo.list_entities(active_only=True, limit=limit, offset=offset)
    return [
        {
            "id": e.id,
            "name": e.name,
            "profile_id": e.profile_id,
            "source_id": e.source_id,
            "is_active": e.is_active,
        }
        for e in entities
    ]


@router.post("", status_code=201)
async def create_entity(
    payload: EntityCreateRequest,
    repo: EntityRepository = Depends(get_entity_repo),  # noqa: B008
) -> dict[str, Any]:
    existing_profile = await repo.get_profile(payload.profile_id)
    if existing_profile is None:
        await repo.upsert_profile(
            EntityProfileORM(
                id=payload.profile_id,
                name=payload.profile_id,
                entity_type=payload.entity_type,
                capabilities_json=json.dumps(payload.capabilities),
            )
        )
    entity = await repo.upsert_entity(
        TrackedEntityORM(
            id=payload.id,
            name=payload.name,
            profile_id=payload.profile_id,
            source_id=payload.source_id,
        )
    )
    return {
        "id": entity.id,
        "name": entity.name,
        "profile_id": entity.profile_id,
        "source_id": entity.source_id,
        "is_active": entity.is_active,
    }


@router.get("/{entity_id}")
async def get_entity(
    entity_id: str,
    repo: EntityRepository = Depends(get_entity_repo),  # noqa: B008
) -> dict[str, Any]:
    entity = await repo.get_entity(entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    profile = await repo.get_profile(entity.profile_id)
    return {
        "id": entity.id,
        "name": entity.name,
        "profile_id": entity.profile_id,
        "source_id": entity.source_id,
        "is_active": entity.is_active,
        "capabilities": safe_json_loads(profile.capabilities_json, []) if profile else [],
    }
