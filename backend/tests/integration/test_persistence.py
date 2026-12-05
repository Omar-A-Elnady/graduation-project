from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from app.persistence.database import create_engine_and_sessionmaker, init_db
from app.persistence.models import (
    EntityProfileORM,
    LatestPositionORM,
    PositionRecordORM,
    PositionSourceORM,
    TrackedEntityORM,
    TrackingSessionORM,
)
from app.persistence.repositories import (
    EntityRepository,
    SessionRepository,
    TrackingRepository,
)


@pytest.mark.asyncio
async def test_sqlite_wal_mode_and_repositories(tmp_path: Path) -> None:
    db_path = tmp_path / "test_app.db"
    engine, session_factory = create_engine_and_sessionmaker(db_path)
    await init_db(engine)

    try:
        async with session_factory() as session:
            journal_mode = (await session.execute(text("PRAGMA journal_mode;"))).scalar_one()
            assert str(journal_mode).lower() == "wal"

            ent_repo = EntityRepository(session)
            await ent_repo.upsert_source(
                PositionSourceORM(id="src_sim_1", name="Sim 1", provider_type="simulator")
            )
            await ent_repo.upsert_profile(
                EntityProfileORM(id="prof_veh", name="Vehicle", entity_type="vehicle")
            )
            await ent_repo.upsert_entity(
                TrackedEntityORM(
                    id="ent_1", name="Rover-01", profile_id="prof_veh", source_id="src_sim_1"
                )
            )
            entities = await ent_repo.list_entities()
            assert len(entities) == 1
            assert entities[0].name == "Rover-01"

            t0 = datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC)
            sess_repo = SessionRepository(session)
            await sess_repo.create_session(
                TrackingSessionORM(id="ses_1", entity_id="ent_1", name="Test Run", started_at=t0)
            )

            trk_repo = TrackingRepository(session)
            await trk_repo.upsert_latest_position(
                LatestPositionORM(
                    entity_id="ent_1",
                    source_id="src_sim_1",
                    sequence_number=2,
                    timestamp=t0 + timedelta(seconds=1),
                    latitude=30.0444,
                    longitude=31.2357,
                )
            )
            await trk_repo.add_position_records_batch(
                [
                    PositionRecordORM(
                        session_id="ses_1",
                        entity_id="ent_1",
                        source_id="src_sim_1",
                        sequence_number=1,
                        timestamp=t0,
                        latitude=30.0440,
                        longitude=31.2350,
                    ),
                    PositionRecordORM(
                        session_id="ses_1",
                        entity_id="ent_1",
                        source_id="src_sim_1",
                        sequence_number=2,
                        timestamp=t0 + timedelta(seconds=1),
                        latitude=30.0444,
                        longitude=31.2357,
                    ),
                ]
            )

            latest = await trk_repo.get_latest_position("ent_1")
            assert latest is not None
            assert latest.sequence_number == 2

            history = await sess_repo.get_session_positions("ses_1")
            assert [p.sequence_number for p in history] == [1, 2]
    finally:
        await engine.dispose()
