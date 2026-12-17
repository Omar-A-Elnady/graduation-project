from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models import PositionRecordORM, TrackingSessionORM


class SessionRepository:
    """Async repository for TrackingSession lifecycle and historical trajectory queries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_session(self, tracking_session: TrackingSessionORM) -> TrackingSessionORM:
        self._session.add(tracking_session)
        await self._session.commit()
        return tracking_session

    async def get_session(self, session_id: str) -> TrackingSessionORM | None:
        return await self._session.get(TrackingSessionORM, session_id)

    async def list_sessions(
        self,
        entity_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TrackingSessionORM]:
        stmt = select(TrackingSessionORM)
        if entity_id is not None:
            stmt = stmt.where(TrackingSessionORM.entity_id == entity_id)
        result = await self._session.execute(
            stmt.order_by(TrackingSessionORM.started_at.desc()).limit(limit).offset(offset)
        )
        return list(result.scalars().all())

    async def get_session_positions(
        self,
        session_id: str,
        limit: int = 1000,
        offset: int = 0,
    ) -> list[PositionRecordORM]:
        stmt = (
            select(PositionRecordORM)
            .where(PositionRecordORM.session_id == session_id)
            .order_by(PositionRecordORM.timestamp.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
