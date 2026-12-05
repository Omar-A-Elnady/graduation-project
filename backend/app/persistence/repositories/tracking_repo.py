from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models import LatestPositionORM, PositionRecordORM


class TrackingRepository:
    """Async repository for O(1) latest_positions and batched position_records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_latest_position(self, latest: LatestPositionORM) -> LatestPositionORM:
        merged = await self._session.merge(latest)
        await self._session.commit()
        return merged

    async def get_latest_position(self, entity_id: str) -> LatestPositionORM | None:
        return await self._session.get(LatestPositionORM, entity_id)

    async def list_latest_positions(self) -> list[LatestPositionORM]:
        result = await self._session.execute(select(LatestPositionORM))
        return list(result.scalars().all())

    async def add_position_records_batch(self, records: list[PositionRecordORM]) -> None:
        if not records:
            return
        self._session.add_all(records)
        await self._session.commit()
