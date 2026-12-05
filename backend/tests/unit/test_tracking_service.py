from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.contracts.location import LocationUpdate
from app.modules.tracking.service import TrackingService
from app.persistence.database import create_engine_and_sessionmaker, init_db
from app.persistence.models import EntityProfileORM, TrackedEntityORM
from app.persistence.repositories import EntityRepository, TrackingRepository


def _make_update(seq: int, ts: datetime, lat: float) -> LocationUpdate:
    return LocationUpdate.model_validate(
        {
            "schema_version": "1.0",
            "entity_id": "ent_1",
            "source_id": "src_1",
            "sequence_number": seq,
            "timestamp": ts.isoformat(),
            "crs": "EPSG:4326",
            "position": {"latitude": lat, "longitude": 31.2357},
        }
    )


@pytest.mark.asyncio
async def test_tracking_ingest_dedup_out_of_order_and_stale(tmp_path: Path) -> None:
    engine, session_factory = create_engine_and_sessionmaker(tmp_path / "trk.db")
    await init_db(engine)
    try:
        async with session_factory() as session:
            ent_repo = EntityRepository(session)
            await ent_repo.upsert_profile(
                EntityProfileORM(id="prof_1", name="Generic", entity_type="generic")
            )
            await ent_repo.upsert_entity(
                TrackedEntityORM(id="ent_1", name="Unit-1", profile_id="prof_1")
            )

            trk_repo = TrackingRepository(session)
            service = TrackingService(trk_repo, stale_threshold_sec=10)

            t0 = datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC)
            assert await service.ingest(_make_update(1, t0, 30.01)) == "accepted"
            assert await service.ingest(_make_update(1, t0, 30.01)) == "duplicate_ignored"

            t1 = t0 + timedelta(seconds=5)
            assert await service.ingest(_make_update(2, t1, 30.02)) == "accepted"

            # Out-of-order older timestamp must NOT overwrite latest_positions
            t_old = t0 + timedelta(seconds=2)
            assert await service.ingest(_make_update(3, t_old, 30.005)) == "out_of_order"
            latest = await trk_repo.get_latest_position("ent_1")
            assert latest is not None
            assert latest.latitude == 30.02

            # Stale watchdog marks entity STALE after threshold
            stale = await service.check_stale_entities(now=t1 + timedelta(seconds=11))
            assert stale == ["ent_1"]
            latest_after = await trk_repo.get_latest_position("ent_1")
            assert latest_after is not None
            assert latest_after.status == "STALE"
    finally:
        await engine.dispose()
