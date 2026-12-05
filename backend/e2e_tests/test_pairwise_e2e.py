from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.contracts import (
    AppSettings,
    EntityPositionUpdatedEvent,
    EntityStatusChangedEvent,
    ErrorResponse,
    HealthResponse,
    IngestPositionResponse,
    TrackedEntityDetail,
)
from e2e_tests.conftest import E2EPaths
from e2e_tests.helpers import (
    assert_no_ws_event,
    build_location_update,
    collect_ws_events,
    create_profile_and_entity,
    inspect_sqlite_schema,
    recv_ws_event,
    ws_connect,
)


@pytest.mark.tier3
async def test_pairwise_settings_patch_dynamically_updates_running_watchdog(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    async with server_factory(
        migrated_paths,
        e2e_api_key,
        stale_threshold_sec=10,
        stale_watchdog_interval_sec=0.2,
    ) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(
                client,
                entity_name="Dynamic Threshold Unit",
                source_id="src_dyn_thresh",
            )
            async with ws_connect(srv.ws_url) as ws:
                fix_resp = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=1,
                        timestamp=datetime.now(tz=UTC),
                    ),
                )
                assert fix_resp.status_code == 200
                await collect_ws_events(ws, 2, timeout=2.0)

                # Under initial 10s threshold, entity stays LIVE after 1.3s.
                await assert_no_ws_event(ws, timeout=1.3)

                patch_resp = await client.patch(
                    "/api/v1/settings",
                    json={"stale_threshold_sec": 1},
                )
                assert patch_resp.status_code == 200
                assert AppSettings.model_validate(patch_resp.json()).stale_threshold_sec == 1

                stale_ev = await recv_ws_event(ws, timeout=2.0)
                assert isinstance(stale_ev, EntityStatusChangedEvent)
                assert stale_ev.payload.entity_id == entity.id
                assert stale_ev.payload.previous_status == "LIVE"
                assert stale_ev.payload.status == "STALE"

            detail = TrackedEntityDetail.model_validate(
                (await client.get(f"/api/v1/entities/{entity.id}")).json()
            )
            assert detail.latest_position is not None
            assert detail.latest_position.status == "STALE"


@pytest.mark.tier3
async def test_pairwise_entity_deactivation_blocks_ingest_and_silences_ws(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Deactivate Stream Unit",
        source_id="src_deact_stream",
    )
    async with ws_connect(live_server.ws_url) as ws:
        r1 = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=1,
            ),
        )
        assert r1.status_code == 200
        await collect_ws_events(ws, 2, timeout=2.0)

        del_resp = await api_client.delete(f"/api/v1/entities/{entity.id}")
        assert del_resp.status_code == 200

        blocked = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=2,
            ),
        )
        assert blocked.status_code == 422
        ErrorResponse.model_validate(blocked.json())
        await assert_no_ws_event(ws, timeout=0.4)


@pytest.mark.tier3
async def test_pairwise_profile_reassignment_updates_detail_preserving_latest_position(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    profile_a, entity = await create_profile_and_entity(
        api_client,
        entity_type="vehicle",
        entity_name="Reassigned Unit",
        source_id="src_reassign",
    )
    ingest_resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=build_location_update(
            entity_id=entity.id,
            source_id=entity.source_id,
            sequence_number=1,
            latitude=30.50,
            longitude=31.50,
            telemetry={"battery_pct": 90.0},
        ),
    )
    assert ingest_resp.status_code == 200

    profile_b_resp = await api_client.post(
        "/api/v1/profiles",
        json={
            "name": "Environmental Sensor Profile",
            "entity_type": "robot",
            "icon_key": "sensor_bot",
            "capabilities": [
                {
                    "field_id": "humidity_pct",
                    "display_name": "Humidity",
                    "data_type": "number",
                    "unit": "%",
                    "availability": "required",
                    "display_config": {"widget": "gauge", "min": 0.0, "max": 100.0},
                }
            ],
        },
    )
    assert profile_b_resp.status_code == 201
    profile_b = profile_b_resp.json()
    assert profile_b["id"] != profile_a.id

    patch_resp = await api_client.patch(
        f"/api/v1/entities/{entity.id}",
        json={"profile_id": profile_b["id"]},
    )
    assert patch_resp.status_code == 200

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail.profile.id == profile_b["id"]
    assert [c.field_id for c in detail.capabilities] == ["humidity_pct"]
    assert detail.latest_position is not None
    assert detail.latest_position.position.latitude == pytest.approx(30.50)
    assert detail.latest_position.telemetry == {"battery_pct": 90.0}


@pytest.mark.tier3
async def test_pairwise_custom_telemetry_capability_flows_through_profile_ingest_rest_ws(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_type="generic",
        entity_name="Humidity Carrier",
        source_id="src_humidity",
        capabilities=[
            {
                "field_id": "humidity_pct",
                "display_name": "Relative Humidity",
                "data_type": "number",
                "unit": "%",
                "availability": "required",
                "display_config": {
                    "widget": "gauge",
                    "min": 0.0,
                    "max": 100.0,
                    "decimals": 1,
                },
            }
        ],
    )

    async with ws_connect(live_server.ws_url) as ws:
        resp = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=1,
                telemetry={"humidity_pct": 55.2},
            ),
        )
        assert resp.status_code == 200
        events = await collect_ws_events(ws, 2, timeout=2.0)

    pos_evs = [e for e in events if isinstance(e, EntityPositionUpdatedEvent)]
    assert len(pos_evs) == 1
    assert pos_evs[0].payload.telemetry == {"humidity_pct": 55.2}

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail.latest_position is not None
    assert detail.latest_position.telemetry == {"humidity_pct": 55.2}


@pytest.mark.tier3
async def test_pairwise_alembic_ingest_wal_health_db_size_growth(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    initial_health = HealthResponse.model_validate((await api_client.get("/api/v1/health")).json())
    assert initial_health.database.db_size_bytes is not None
    initial_disk_bytes = sum(
        p.stat().st_size
        for p in live_server.paths.db_path.parent.glob(f"{live_server.paths.db_path.name}*")
        if p.is_file()
    )

    entities = [
        (await create_profile_and_entity(api_client, entity_name=f"Bulk {idx}"))[1]
        for idx in range(3)
    ]
    t0 = datetime.now(tz=UTC) - timedelta(seconds=20)
    tasks = []
    for ent in entities:
        for seq in range(1, 11):
            tasks.append(
                api_client.post(
                    "/api/v1/ingest/position",
                    headers=live_server.auth_headers,
                    json=build_location_update(
                        entity_id=ent.id,
                        source_id=ent.source_id,
                        sequence_number=seq,
                        timestamp=t0 + timedelta(seconds=seq),
                        latitude=30.0 + seq * 0.001,
                        longitude=31.0 + seq * 0.001,
                    ),
                )
            )
    responses = await asyncio.gather(*tasks)
    assert all(r.status_code == 200 for r in responses)

    after_health = HealthResponse.model_validate((await api_client.get("/api/v1/health")).json())
    assert after_health.status == "ok"
    assert after_health.database.status == "ok"
    assert after_health.database.db_size_bytes is not None
    assert after_health.database.db_size_bytes >= initial_health.database.db_size_bytes

    after_disk_bytes = sum(
        p.stat().st_size
        for p in live_server.paths.db_path.parent.glob(f"{live_server.paths.db_path.name}*")
        if p.is_file()
    )
    assert after_disk_bytes > initial_disk_bytes
    assert inspect_sqlite_schema(live_server.paths.db_path).journal_mode == "wal"


@pytest.mark.tier3
async def test_pairwise_ingest_accepted_and_rejected_reflect_in_health_metrics(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Metrics Unit",
        source_id="src_metrics_01",
    )
    t0 = datetime.now(tz=UTC) - timedelta(seconds=15)

    for seq in range(1, 11):
        resp = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=seq,
                timestamp=t0 + timedelta(seconds=seq),
            ),
        )
        assert resp.status_code == 200
        assert IngestPositionResponse.model_validate(resp.json()).status == "accepted"

    # Send 1 duplicate and 1 invalid payload.
    dup = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=build_location_update(
            entity_id=entity.id,
            source_id=entity.source_id,
            sequence_number=10,
            timestamp=t0 + timedelta(seconds=10),
        ),
    )
    assert dup.status_code == 200
    assert IngestPositionResponse.model_validate(dup.json()).status == "duplicate_ignored"

    bad = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=build_location_update(
            entity_id=entity.id,
            source_id=entity.source_id,
            latitude=120.0,
        ),
    )
    assert bad.status_code == 422

    health = HealthResponse.model_validate((await api_client.get("/api/v1/health")).json())
    assert health.status == "ok"
    assert health.metrics is not None
    assert health.metrics.ingestion_rate_hz is not None and health.metrics.ingestion_rate_hz > 0.0
    assert health.metrics.dropped_packets is not None and health.metrics.dropped_packets >= 1
