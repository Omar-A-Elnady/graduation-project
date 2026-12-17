from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models import EntityProfileORM, PositionSourceORM, TrackedEntityORM


class EntityRepository:
    """Async repository for EntityProfile, PositionSource, and TrackedEntity."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_source(self, source: PositionSourceORM) -> PositionSourceORM:
        merged = await self._session.merge(source)
        await self._session.commit()
        return merged

    async def upsert_profile(self, profile: EntityProfileORM) -> EntityProfileORM:
        merged = await self._session.merge(profile)
        await self._session.commit()
        return merged

    async def get_profile(self, profile_id: str) -> EntityProfileORM | None:
        return await self._session.get(EntityProfileORM, profile_id)

    async def upsert_entity(self, entity: TrackedEntityORM) -> TrackedEntityORM:
        merged = await self._session.merge(entity)
        await self._session.commit()
        return merged

    async def get_entity(self, entity_id: str) -> TrackedEntityORM | None:
        return await self._session.get(TrackedEntityORM, entity_id)

    async def list_entities(
        self,
        active_only: bool = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TrackedEntityORM]:
        stmt = select(TrackedEntityORM)
        if active_only:
            stmt = stmt.where(TrackedEntityORM.is_active.is_(True))
        result = await self._session.execute(
            stmt.order_by(TrackedEntityORM.created_at).limit(limit).offset(offset)
        )
        return list(result.scalars().all())
