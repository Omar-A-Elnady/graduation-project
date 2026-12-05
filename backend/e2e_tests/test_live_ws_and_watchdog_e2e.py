from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.contracts import (
    EntityPositionUpdatedEvent,
    EntityStatusChangedEvent,
    IngestPositionResponse,
    LiveWebSocketEventAdapter,
    TrackedEntityDetail,
)
from e2e_tests.conftest import E2EPaths
from e2e_tests.helpers import (
    assert_no_ws_event,
    build_location_update,
    collect_ws_events,
    create_profile_and_entity,
    recv_ws_event,
    ws_connect,
)


@pytest.mark.tier1
async def test_ws_receives_position_updated_within_150ms(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Latency Target",
        source_id="src_ws_latency",
    )

    async with ws_connect(live_server.ws_url) as ws:
        # Warm up first fix (status_changed + position_updated).
        t_warm = datetime.now(tz=UTC) - timedelta(seconds=1)
        warm_resp = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=1,
                timestamp=t_warm,
                latitude=30.01,
                longitude=31.01,
            ),
        )
        assert warm_resp.status_code == 200
        await collect_ws_events(ws, 2, timeout=2.0)

        # Steady-state fan-out measurement (NFR-03: < 150ms).
        t_send = time.perf_counter()
        post_resp = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=2,
                timestamp=datetime.now(tz=UTC),
                latitude=30.025,
                longitude=31.035,
                telemetry={"battery_pct": 88.5},
            ),
        )
        assert post_resp.status_code == 200
        event = await recv_ws_event(ws, timeout=1.0)
        elapsed_sec = time.perf_counter() - t_send

    assert isinstance(event, EntityPositionUpdatedEvent)
    assert event.payload.entity_id == entity.id
    assert event.payload.status == "LIVE"
    assert event.payload.position.latitude == pytest.approx(30.025)
    assert event.payload.telemetry == {"battery_pct": 88.5}
    assert elapsed_sec < 0.150, f"WS fan-out took {elapsed_sec * 1000:.1f}ms (>= 150ms)"


@pytest.mark.tier1
async def test_first_fix_emits_entity_status_changed_and_position_updated(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="First Fix WS Unit",
        source_id="src_first_fix",
    )

    async with ws_connect(live_server.ws_url) as ws:
        resp = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=1,
                latitude=30.05,
                longitude=31.25,
            ),
        )
        assert resp.status_code == 200
        events = await collect_ws_events(ws, 2, timeout=2.0)

    status_events = [e for e in events if isinstance(e, EntityStatusChangedEvent)]
    pos_events = [e for e in events if isinstance(e, EntityPositionUpdatedEvent)]
    assert len(status_events) == 1
    assert len(pos_events) == 1
    assert status_events[0].payload.entity_id == entity.id
    assert status_events[0].payload.status == "LIVE"
    assert pos_events[0].payload.entity_id == entity.id
    assert pos_events[0].payload.status == "LIVE"


@pytest.mark.tier1
async def test_stale_watchdog_marks_entity_stale_and_emits_ws_event(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    async with server_factory(
        migrated_paths,
        e2e_api_key,
        stale_threshold_sec=1,
        stale_watchdog_interval_sec=0.2,
    ) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(
                client,
                entity_name="Watchdog Stale Unit",
                source_id="src_wd_stale",
            )
            fix_ts = datetime.now(tz=UTC)
            async with ws_connect(srv.ws_url) as ws:
                resp = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=1,
                        timestamp=fix_ts,
                    ),
                )
                assert resp.status_code == 200
                await collect_ws_events(ws, 2, timeout=2.0)

                stale_event = await recv_ws_event(ws, timeout=3.0)
                assert isinstance(stale_event, EntityStatusChangedEvent)
                assert stale_event.payload.entity_id == entity.id
                assert stale_event.payload.previous_status == "LIVE"
                assert stale_event.payload.status == "STALE"
                assert stale_event.payload.last_seen_at is not None

            detail = TrackedEntityDetail.model_validate(
                (await client.get(f"/api/v1/entities/{entity.id}")).json()
            )
            assert detail.latest_position is not None
            assert detail.latest_position.status == "STALE"


@pytest.mark.tier1
async def test_fresh_packet_recovers_stale_entity_back_to_live(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    async with server_factory(
        migrated_paths,
        e2e_api_key,
        stale_threshold_sec=1,
        stale_watchdog_interval_sec=0.2,
    ) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(
                client,
                entity_name="Recovery Unit",
                source_id="src_wd_recover",
            )
            async with ws_connect(srv.ws_url) as ws:
                r1 = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=1,
                        timestamp=datetime.now(tz=UTC),
                    ),
                )
                assert r1.status_code == 200
                await collect_ws_events(ws, 2, timeout=2.0)

                stale_ev = await recv_ws_event(ws, timeout=2.5)
                assert isinstance(stale_ev, EntityStatusChangedEvent)
                assert stale_ev.payload.status == "STALE"

                r2 = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=2,
                        timestamp=datetime.now(tz=UTC),
                        latitude=30.22,
                        longitude=31.22,
                    ),
                )
                assert r2.status_code == 200
                recovery_events = await collect_ws_events(ws, 2, timeout=2.0)

            status_evs = [e for e in recovery_events if isinstance(e, EntityStatusChangedEvent)]
            pos_evs = [e for e in recovery_events if isinstance(e, EntityPositionUpdatedEvent)]
            assert len(status_evs) == 1
            assert status_evs[0].payload.previous_status == "STALE"
            assert status_evs[0].payload.status == "LIVE"
            assert len(pos_evs) == 1
            assert pos_evs[0].payload.position.latitude == pytest.approx(30.22)

            detail = TrackedEntityDetail.model_validate(
                (await client.get(f"/api/v1/entities/{entity.id}")).json()
            )
            assert detail.latest_position is not None
            assert detail.latest_position.status == "LIVE"


@pytest.mark.tier1
async def test_multiple_concurrent_ws_clients_receive_broadcasts(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    sync_client_factory: Any,
    server_factory: Any,
) -> None:
    async with server_factory(migrated_paths, e2e_api_key) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(
                client,
                entity_name="Fanout Fleet Unit",
                source_id="src_fanout_3",
            )
            async with (
                ws_connect(srv.ws_url) as ws1,
                ws_connect(srv.ws_url) as ws2,
                ws_connect(srv.ws_url) as ws3,
            ):
                resp = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=1,
                        latitude=30.33,
                        longitude=31.44,
                    ),
                )
                assert resp.status_code == 200

                batches = await asyncio.gather(
                    collect_ws_events(ws1, 2, timeout=2.0),
                    collect_ws_events(ws2, 2, timeout=2.0),
                    collect_ws_events(ws3, 2, timeout=2.0),
                )
                for batch in batches:
                    pos_evs = [e for e in batch if isinstance(e, EntityPositionUpdatedEvent)]
                    assert len(pos_evs) == 1
                    assert pos_evs[0].payload.position.latitude == pytest.approx(30.33)

    # Also verify Starlette TestClient.websocket_connect interoperability on a clean instance.
    with sync_client_factory(migrated_paths, e2e_api_key) as sync_client:
        with sync_client.websocket_connect("/ws/v1/live") as sync_ws:
            prof = sync_client.post(
                "/api/v1/profiles",
                json={
                    "name": "Sync WS Profile",
                    "entity_type": "generic",
                    "icon_key": "pin",
                    "capabilities": [],
                },
            ).json()
            ent = sync_client.post(
                "/api/v1/entities",
                json={
                    "name": "Sync WS Entity",
                    "profile_id": prof["id"],
                    "source_id": "src_sync_ws",
                    "is_active": True,
                },
            ).json()
            ingest_resp = sync_client.post(
                "/api/v1/ingest/position",
                headers={"X-API-Key": e2e_api_key},
                json=build_location_update(
                    entity_id=ent["id"],
                    source_id="src_sync_ws",
                    sequence_number=1,
                ),
            )
            assert ingest_resp.status_code == 200
            ev1 = LiveWebSocketEventAdapter.validate_python(sync_ws.receive_json())
            ev2 = LiveWebSocketEventAdapter.validate_python(sync_ws.receive_json())
            assert {ev1.event_type, ev2.event_type} == {
                "entity.status_changed",
                "entity.position_updated",
            }


@pytest.mark.tier2
async def test_duplicate_ingest_emits_no_ws_events(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Duplicate Silence Unit",
        source_id="src_ws_dup_silence",
    )
    async with ws_connect(live_server.ws_url) as ws:
        payload = build_location_update(
            entity_id=entity.id,
            source_id=entity.source_id,
            sequence_number=7,
            latitude=30.05,
            longitude=31.05,
        )
        r1 = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=payload,
        )
        assert r1.status_code == 200
        await collect_ws_events(ws, 2, timeout=2.0)

        r2 = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=payload,
        )
        assert r2.status_code == 200
        assert IngestPositionResponse.model_validate(r2.json()).status == "duplicate_ignored"
        await assert_no_ws_event(ws, timeout=0.4)


@pytest.mark.tier2
async def test_out_of_order_packet_emits_no_ws_update_and_does_not_recover_stale(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    async with server_factory(
        migrated_paths,
        e2e_api_key,
        stale_threshold_sec=1,
        stale_watchdog_interval_sec=0.2,
    ) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(
                client,
                entity_name="Stale OOO Guard",
                source_id="src_stale_ooo",
            )
            t_initial = datetime.now(tz=UTC)
            t_older = t_initial - timedelta(seconds=60)

            async with ws_connect(srv.ws_url) as ws:
                r1 = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=10,
                        timestamp=t_initial,
                        latitude=30.10,
                        longitude=31.10,
                    ),
                )
                assert r1.status_code == 200
                await collect_ws_events(ws, 2, timeout=2.0)

                stale_ev = await recv_ws_event(ws, timeout=2.5)
                assert isinstance(stale_ev, EntityStatusChangedEvent)
                assert stale_ev.payload.status == "STALE"

                r_ooo = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=9,
                        timestamp=t_older,
                        latitude=30.00,
                        longitude=31.00,
                    ),
                )
                assert r_ooo.status_code == 200
                assert IngestPositionResponse.model_validate(r_ooo.json()).status == "accepted"
                await assert_no_ws_event(ws, timeout=0.5)

            detail = TrackedEntityDetail.model_validate(
                (await client.get(f"/api/v1/entities/{entity.id}")).json()
            )
            assert detail.latest_position is not None
            assert detail.latest_position.status == "STALE"
            assert detail.latest_position.position.latitude == pytest.approx(30.10)


@pytest.mark.tier2
async def test_future_timestamp_packet_is_not_falsely_marked_stale(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    async with server_factory(
        migrated_paths,
        e2e_api_key,
        stale_threshold_sec=1,
        stale_watchdog_interval_sec=0.2,
    ) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(
                client,
                entity_name="Future Timestamp Unit",
                source_id="src_future_ts",
            )
            async with ws_connect(srv.ws_url) as ws:
                resp = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=1,
                        timestamp=datetime.now(tz=UTC) + timedelta(seconds=10),
                    ),
                )
                assert resp.status_code == 200
                await collect_ws_events(ws, 2, timeout=2.0)

                # Wait > stale_threshold_sec; future fix must stay LIVE with no STALE event.
                await assert_no_ws_event(ws, timeout=1.5)

            detail = TrackedEntityDetail.model_validate(
                (await client.get(f"/api/v1/entities/{entity.id}")).json()
            )
            assert detail.latest_position is not None
            assert detail.latest_position.status == "LIVE"


@pytest.mark.tier2
async def test_abrupt_ws_client_disconnect_does_not_disrupt_other_clients_or_ingest(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="WS Isolation Unit",
        source_id="src_ws_isolation",
    )

    async with ws_connect(live_server.ws_url) as ws_healthy:
        async with ws_connect(live_server.ws_url) as ws_abrupt:
            r1 = await api_client.post(
                "/api/v1/ingest/position",
                headers=live_server.auth_headers,
                json=build_location_update(
                    entity_id=entity.id,
                    source_id=entity.source_id,
                    sequence_number=1,
                    timestamp=datetime.now(tz=UTC) - timedelta(seconds=1),
                ),
            )
            assert r1.status_code == 200
            await asyncio.gather(
                collect_ws_events(ws_healthy, 2, timeout=2.0),
                collect_ws_events(ws_abrupt, 2, timeout=2.0),
            )
            # Abruptly close underlying transport without graceful close handshake.
            ws_abrupt.transport.abort()

        r2 = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=build_location_update(
                entity_id=entity.id,
                source_id=entity.source_id,
                sequence_number=2,
                timestamp=datetime.now(tz=UTC),
                latitude=30.77,
                longitude=31.77,
            ),
        )
        assert r2.status_code == 200
        ev = await recv_ws_event(ws_healthy, timeout=1.5)
        assert isinstance(ev, EntityPositionUpdatedEvent)
        assert ev.payload.position.latitude == pytest.approx(30.77)


@pytest.mark.tier2
async def test_watchdog_with_empty_db_and_clean_shutdown_cancellation(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    t_start = time.perf_counter()
    async with server_factory(
        migrated_paths,
        e2e_api_key,
        stale_threshold_sec=1,
        stale_watchdog_interval_sec=0.2,
    ) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            await asyncio.sleep(0.7)
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

    # Server shutdown (cancelling watchdog + disposing SQLite engine) must exit cleanly < 5s.
    assert (time.perf_counter() - t_start) < 5.0
