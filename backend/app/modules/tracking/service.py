from __future__ import annotations

import json
from collections import OrderedDict
from datetime import UTC, datetime

from app.contracts.location import LocationUpdate
from app.persistence.models import LatestPositionORM, PositionRecordORM
from app.persistence.repositories.tracking_repo import TrackingRepository


class TrackingService:
    """Handles location ingestion, deduplication, ordering, and stale detection."""

    def __init__(
        self,
        tracking_repo: TrackingRepository,
        dedup_cache_size: int = 10_000,
        stale_threshold_sec: int = 10,
    ) -> None:
        self._repo = tracking_repo
        self._dedup_cache_size = max(1, dedup_cache_size)
        self._stale_threshold_sec = max(1, stale_threshold_sec)
        self._seen: OrderedDict[tuple[str, str], None] = OrderedDict()

    def _is_duplicate(self, update: LocationUpdate) -> bool:
        keys: list[tuple[str, str]] = [("ts", f"{update.entity_id}:{update.timestamp.isoformat()}")]
        if update.sequence_number is not None:
            keys.append(("seq", f"{update.source_id}:{update.sequence_number}"))

        for key in keys:
            if key in self._seen:
                self._seen.move_to_end(key)
                return True

        for key in keys:
            self._seen[key] = None
            if len(self._seen) > self._dedup_cache_size:
                self._seen.popitem(last=False)
        return False

    @staticmethod
    def _as_utc(dt: datetime) -> datetime:
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt

    async def ingest(self, update: LocationUpdate) -> str:
        """Ingest a validated LocationUpdate."""
        if self._is_duplicate(update):
            return "duplicate_ignored"

        if update.session_id is not None:
            record = PositionRecordORM(
                session_id=update.session_id,
                entity_id=update.entity_id,
                source_id=update.source_id,
                sequence_number=update.sequence_number,
                timestamp=update.timestamp,
                latitude=update.position.latitude,
                longitude=update.position.longitude,
                altitude=update.position.altitude,
                heading_deg=update.kinematics.heading_deg if update.kinematics else None,
                speed_mps=update.kinematics.speed_mps if update.kinematics else None,
                telemetry_json=json.dumps(update.telemetry or {}),
                quality_json=update.quality.model_dump_json() if update.quality else None,
            )
            await self._repo.add_position_records_batch([record])

        current = await self._repo.get_latest_position(update.entity_id)
        if current is not None and update.timestamp < self._as_utc(current.timestamp):
            return "out_of_order"

        latest = LatestPositionORM(
            entity_id=update.entity_id,
            source_id=update.source_id,
            sequence_number=update.sequence_number,
            timestamp=update.timestamp,
            latitude=update.position.latitude,
            longitude=update.position.longitude,
            altitude=update.position.altitude,
            altitude_ref=update.position.altitude_reference,
            heading_deg=update.kinematics.heading_deg if update.kinematics else None,
            speed_mps=update.kinematics.speed_mps if update.kinematics else None,
            telemetry_json=json.dumps(update.telemetry or {}),
            quality_json=update.quality.model_dump_json() if update.quality else None,
            status="LIVE",
        )
        await self._repo.upsert_latest_position(latest)
        return "accepted"

    async def check_stale_entities(self, now: datetime | None = None) -> list[str]:
        """Mark LIVE entities as STALE if no update arrived within stale_threshold_sec."""
        ref_now = now or datetime.now(UTC)
        stale_ids: list[str] = []
        for latest in await self._repo.list_latest_positions():
            if latest.status != "LIVE":
                continue
            ts = self._as_utc(latest.timestamp)
            if (ref_now - ts).total_seconds() > self._stale_threshold_sec:
                latest.status = "STALE"
                await self._repo.upsert_latest_position(latest)
                stale_ids.append(latest.entity_id)
        return stale_ids
