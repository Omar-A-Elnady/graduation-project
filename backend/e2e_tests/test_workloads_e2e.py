from __future__ import annotations

import asyncio
import math
import time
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
    recv_ws_event,
    ws_connect,
)


@pytest.mark.tier4
async def test_workload_1_multi_modal_fleet_10hz_concurrent_streaming(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, veh = await create_profile_and_entity(
        api_client,
        entity_type="vehicle",
        entity_name="Fleet Truck 04",
        source_id="src_fleet_veh",
    )
    _, rpi = await create_profile_and_entity(
        api_client,
        entity_type="robot",
        entity_name="Visual-INS Unit 01",
        source_id="src_fleet_rpi",
    )
    _, beacon = await create_profile_and_entity(
        api_client,
        entity_type="asset",
        entity_name="Minimal Beacon 09",
        source_id="src_fleet_min",
    )

    send_times: dict[tuple[str, int], float] = {}
    client1_latencies: list[float] = []
    client2_latencies: list[float] = []
    client1_pos_events: list[EntityPositionUpdatedEvent] = []
    client2_pos_events: list[EntityPositionUpdatedEvent] = []

    async def _consume(
        ws: Any,
        out_events: list[EntityPositionUpdatedEvent],
        out_latencies: list[float],
    ) -> None:
        while len(out_events) < 90:
            ev = await recv_ws_event(ws, timeout=5.0)
            now = time.perf_counter()
            if isinstance(ev, EntityPositionUpdatedEvent):
                out_events.append(ev)
                seq = ev.payload.sequence_number
                if seq is not None and (ev.payload.entity_id, seq) in send_times:
                    out_latencies.append(now - send_times[(ev.payload.entity_id, seq)])

    async with (
        ws_connect(live_server.ws_url) as ws1,
        ws_connect(live_server.ws_url) as ws2,
    ):
        c1_task = asyncio.create_task(_consume(ws1, client1_pos_events, client1_latencies))
        c2_task = asyncio.create_task(_consume(ws2, client2_pos_events, client2_latencies))

        try:
            base_ts = datetime.now(tz=UTC) - timedelta(seconds=3)
            for seq in range(1, 31):
                tick_ts = base_ts + timedelta(milliseconds=seq * 100)
                veh_payload = build_location_update(
                    entity_id=veh.id,
                    source_id=veh.source_id,
                    sequence_number=seq,
                    timestamp=tick_ts,
                    latitude=30.044 + seq * 0.0001,
                    longitude=31.235 + seq * 0.0001,
                    heading_deg=0.0 if seq == 1 else (seq * 10.0) % 360.0,
                    speed_mps=0.0 if seq == 1 else 11.8,
                    telemetry={"battery_pct": 80.0 - seq * 0.1},
                )
                rpi_payload = build_location_update(
                    entity_id=rpi.id,
                    source_id=rpi.source_id,
                    sequence_number=seq,
                    timestamp=tick_ts,
                    latitude=30.045 + seq * 0.0001,
                    longitude=31.236 + seq * 0.0001,
                    altitude=42.5,
                    altitude_reference="AGL",
                    heading_deg=185.0,
                    speed_mps=3.4,
                    velocity={"vx": -0.3, "vy": -3.38, "vz": 0.05},
                    telemetry={"battery_pct": 84.0, "signal_dbm": -62, "board_temp_c": 48.2},
                    quality={
                        "horizontal_accuracy_m": 0.6,
                        "confidence": 0.96,
                        "fix_type": "visual_ins",
                    },
                )
                min_payload = build_location_update(
                    entity_id=beacon.id,
                    source_id=beacon.source_id,
                    sequence_number=seq,
                    timestamp=tick_ts,
                    latitude=30.046 + seq * 0.0001,
                    longitude=31.234 + seq * 0.0001,
                )
                t_now = time.perf_counter()
                send_times[(veh.id, seq)] = t_now
                send_times[(rpi.id, seq)] = t_now
                send_times[(beacon.id, seq)] = t_now

                resps = await asyncio.gather(
                    api_client.post(
                        "/api/v1/ingest/position",
                        headers=live_server.auth_headers,
                        json=veh_payload,
                    ),
                    api_client.post(
                        "/api/v1/ingest/position",
                        headers=live_server.auth_headers,
                        json=rpi_payload,
                    ),
                    api_client.post(
                        "/api/v1/ingest/position",
                        headers=live_server.auth_headers,
                        json=min_payload,
                    ),
                )
                for r in resps:
                    assert r.status_code == 200
                    assert IngestPositionResponse.model_validate(r.json()).status == "accepted"

                await asyncio.sleep(0.05)

            await asyncio.gather(c1_task, c2_task)
        finally:
            for t in (c1_task, c2_task):
                if not t.done():
                    t.cancel()

    assert len(client1_pos_events) == 90
    assert len(client2_pos_events) == 90

    for lat_list in (client1_latencies, client2_latencies):
        sorted_lat = sorted(lat_list)
        p95_idx = min(len(sorted_lat) - 1, math.ceil(0.95 * len(sorted_lat)) - 1)
        assert sorted_lat[p95_idx] < 0.150, (
            f"WS fan-out p95 {sorted_lat[p95_idx] * 1000:.1f}ms >= 150ms"
        )

    veh_detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{veh.id}")).json()
    )
    rpi_detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{rpi.id}")).json()
    )
    min_detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{beacon.id}")).json()
    )

    assert veh_detail.latest_position is not None
    assert veh_detail.latest_position.sequence_number == 30
    assert rpi_detail.latest_position is not None
    assert rpi_detail.latest_position.sequence_number == 30
    assert rpi_detail.latest_position.kinematics is not None
    assert rpi_detail.latest_position.kinematics.velocity is not None
    assert rpi_detail.latest_position.kinematics.velocity.vx == pytest.approx(-0.3)
    assert min_detail.latest_position is not None
    assert min_detail.latest_position.sequence_number == 30
    assert min_detail.latest_position.kinematics is None
    assert min_detail.latest_position.telemetry is None


@pytest.mark.tier4
async def test_workload_2_full_entity_lifecycle_live_stale_ooo_recovery_deactivate(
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
                entity_type="vehicle",
                entity_name="Lifecycle Patrol",
                source_id="src_lifecycle",
            )
            t_base = datetime.now(tz=UTC)

            async with ws_connect(srv.ws_url) as ws:
                # 1. Initial fix -> LIVE.
                r1 = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=1,
                        timestamp=t_base,
                        latitude=30.01,
                        longitude=31.01,
                    ),
                )
                assert r1.status_code == 200
                await collect_ws_events(ws, 2, timeout=2.0)

                # 2. Burst updates seq=2..4.
                for seq in (2, 3, 4):
                    r = await client.post(
                        "/api/v1/ingest/position",
                        headers=srv.auth_headers,
                        json=build_location_update(
                            entity_id=entity.id,
                            source_id=entity.source_id,
                            sequence_number=seq,
                            timestamp=t_base + timedelta(milliseconds=seq * 100),
                            latitude=30.01 + seq * 0.01,
                            longitude=31.01,
                        ),
                    )
                    assert r.status_code == 200
                    ev = await recv_ws_event(ws, timeout=1.5)
                    assert isinstance(ev, EntityPositionUpdatedEvent)

                # 3. Wait for watchdog -> STALE.
                stale_ev = await recv_ws_event(ws, timeout=2.5)
                assert isinstance(stale_ev, EntityStatusChangedEvent)
                assert stale_ev.payload.previous_status == "LIVE"
                assert stale_ev.payload.status == "STALE"

                # 4. Out-of-order historical packet (seq=0) stays STALE and emits no WS.
                r_ooo = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=0,
                        timestamp=t_base - timedelta(seconds=30),
                        latitude=29.99,
                        longitude=30.99,
                    ),
                )
                assert r_ooo.status_code == 200
                assert IngestPositionResponse.model_validate(r_ooo.json()).status == "accepted"
                await assert_no_ws_event(ws, timeout=0.4)

                # 5. Fresh packet recovers STALE -> LIVE.
                r_rec = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=5,
                        timestamp=datetime.now(tz=UTC),
                        latitude=30.50,
                        longitude=31.50,
                    ),
                )
                assert r_rec.status_code == 200
                rec_evs = await collect_ws_events(ws, 2, timeout=2.0)
                assert any(
                    isinstance(e, EntityStatusChangedEvent) and e.payload.status == "LIVE"
                    for e in rec_evs
                )

            # 6. PATCH rename + DELETE soft-deactivate -> subsequent ingest returns 422.
            patch_resp = await client.patch(
                f"/api/v1/entities/{entity.id}",
                json={"name": "Lifecycle Patrol Retired"},
            )
            assert patch_resp.status_code == 200
            assert patch_resp.json()["name"] == "Lifecycle Patrol Retired"

            del_resp = await client.delete(f"/api/v1/entities/{entity.id}")
            assert del_resp.status_code == 200
            assert del_resp.json()["is_active"] is False

            blocked = await client.post(
                "/api/v1/ingest/position",
                headers=srv.auth_headers,
                json=build_location_update(
                    entity_id=entity.id,
                    source_id=entity.source_id,
                    sequence_number=6,
                ),
            )
            assert blocked.status_code == 422
            ErrorResponse.model_validate(blocked.json())


@pytest.mark.tier4
async def test_workload_3_server_restart_durability_and_wal_recovery(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    entity_ids: list[str] = []
    source_ids: list[str] = []
    t_initial = datetime.now(tz=UTC) - timedelta(seconds=5)

    # Boot Server #1 and write settings, profiles, entities, and rich telemetry.
    async with server_factory(migrated_paths, e2e_api_key) as srv1:
        async with httpx.AsyncClient(base_url=srv1.base_url, timeout=5.0) as client1:
            patch_settings = await client1.patch(
                "/api/v1/settings",
                json={"speed_unit": "kmh", "stale_threshold_sec": 15},
            )
            assert patch_settings.status_code == 200

            _, ent1 = await create_profile_and_entity(
                client1,
                entity_type="robot",
                entity_name="Durable Robot 1",
                source_id="src_dur_1",
            )
            _, ent2 = await create_profile_and_entity(
                client1,
                entity_type="vehicle",
                entity_name="Durable Vehicle 2",
                source_id="src_dur_2",
            )
            entity_ids = [ent1.id, ent2.id]
            source_ids = [ent1.source_id, ent2.source_id]

            r1 = await client1.post(
                "/api/v1/ingest/position",
                headers=srv1.auth_headers,
                json=build_location_update(
                    entity_id=ent1.id,
                    source_id=ent1.source_id,
                    sequence_number=1,
                    timestamp=t_initial,
                    latitude=30.123,
                    longitude=31.456,
                    altitude=18.5,
                    altitude_reference="MSL",
                    heading_deg=45.0,
                    speed_mps=2.5,
                    velocity={"vx": 1.2, "vy": 2.1, "vz": 0.0},
                    telemetry={"battery_pct": 79.5, "board_temp_c": 41.0},
                ),
            )
            assert r1.status_code == 200

    # Boot Server #2 against the SAME migrated_paths without re-migrating.
    async with server_factory(migrated_paths, e2e_api_key) as srv2:
        async with httpx.AsyncClient(base_url=srv2.base_url, timeout=5.0) as client2:
            persisted_settings = AppSettings.model_validate(
                (await client2.get("/api/v1/settings")).json()
            )
            assert persisted_settings.speed_unit == "kmh"
            assert persisted_settings.stale_threshold_sec == 15

            detail1 = TrackedEntityDetail.model_validate(
                (await client2.get(f"/api/v1/entities/{entity_ids[0]}")).json()
            )
            assert detail1.latest_position is not None
            assert detail1.latest_position.position.latitude == pytest.approx(30.123)
            assert detail1.latest_position.position.altitude == pytest.approx(18.5)
            assert detail1.latest_position.kinematics is not None
            assert detail1.latest_position.kinematics.velocity is not None
            assert detail1.latest_position.kinematics.velocity.vx == pytest.approx(1.2)
            assert detail1.latest_position.telemetry == {"battery_pct": 79.5, "board_temp_c": 41.0}

            detail2 = TrackedEntityDetail.model_validate(
                (await client2.get(f"/api/v1/entities/{entity_ids[1]}")).json()
            )
            assert detail2.entity.id == entity_ids[1]

            # Continue monotonic ingestion after restart.
            r2 = await client2.post(
                "/api/v1/ingest/position",
                headers=srv2.auth_headers,
                json=build_location_update(
                    entity_id=entity_ids[0],
                    source_id=source_ids[0],
                    sequence_number=2,
                    timestamp=datetime.now(tz=UTC),
                    latitude=30.200,
                    longitude=31.500,
                ),
            )
            assert r2.status_code == 200
            assert IngestPositionResponse.model_validate(r2.json()).status == "accepted"

            updated_detail = TrackedEntityDetail.model_validate(
                (await client2.get(f"/api/v1/entities/{entity_ids[0]}")).json()
            )
            assert updated_detail.latest_position is not None
            assert updated_detail.latest_position.sequence_number == 2
            assert updated_detail.latest_position.position.latitude == pytest.approx(30.200)


@pytest.mark.tier4
async def test_workload_4_gateway_reconnect_replay_and_duplicate_storm(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Gateway Replay Unit",
        source_id="src_gw_replay",
    )
    t_base = datetime.now(tz=UTC) - timedelta(seconds=20)

    async with ws_connect(live_server.ws_url) as ws:
        # Initial burst skips seq=4 (dropped in transit): 1,2,3,5,6,7,8,9,10.
        initial_seqs = [1, 2, 3, 5, 6, 7, 8, 9, 10]
        for seq in initial_seqs:
            resp = await api_client.post(
                "/api/v1/ingest/position",
                headers=live_server.auth_headers,
                json=build_location_update(
                    entity_id=entity.id,
                    source_id=entity.source_id,
                    sequence_number=seq,
                    timestamp=t_base + timedelta(seconds=seq),
                    latitude=30.0 + seq * 0.001,
                    longitude=31.0,
                ),
            )
            assert resp.status_code == 200
            assert IngestPositionResponse.model_validate(resp.json()).status == "accepted"

        # 1 status_changed (first fix LIVE) + 9 position_updated = 10 events.
        initial_ws = await collect_ws_events(ws, 10, timeout=3.0)
        initial_pos_seqs = [
            e.payload.sequence_number
            for e in initial_ws
            if isinstance(e, EntityPositionUpdatedEvent)
        ]
        assert initial_pos_seqs == initial_seqs

        # Reconnect replay storm: duplicates 6..10, delayed unseen seq=4, and new 11..12.
        replay_plan = [
            (6, "duplicate_ignored"),
            (7, "duplicate_ignored"),
            (4, "accepted"),
            (8, "duplicate_ignored"),
            (9, "duplicate_ignored"),
            (10, "duplicate_ignored"),
            (11, "accepted"),
            (12, "accepted"),
        ]
        for seq, expected_status in replay_plan:
            resp = await api_client.post(
                "/api/v1/ingest/position",
                headers=live_server.auth_headers,
                json=build_location_update(
                    entity_id=entity.id,
                    source_id=entity.source_id,
                    sequence_number=seq,
                    timestamp=t_base + timedelta(seconds=seq),
                    latitude=30.0 + seq * 0.001,
                    longitude=31.0,
                ),
            )
            assert resp.status_code == 200
            actual = IngestPositionResponse.model_validate(resp.json()).status
            assert actual == expected_status, f"seq={seq}: expected {expected_status}, got {actual}"

        # Only seq=11 and seq=12 should emit WS position_updated events.
        replay_ws = await collect_ws_events(ws, 2, timeout=2.0)
        replay_seqs = [
            e.payload.sequence_number
            for e in replay_ws
            if isinstance(e, EntityPositionUpdatedEvent)
        ]
        assert replay_seqs == [11, 12]
        await assert_no_ws_event(ws, timeout=0.3)

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail.latest_position is not None
    assert detail.latest_position.sequence_number == 12
    assert detail.latest_position.position.latitude == pytest.approx(30.012)


@pytest.mark.tier4
async def test_workload_5_rogue_lan_client_and_malformed_telemetry_isolation(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Protected Live Unit",
        source_id="src_protected",
    )
    t_base = datetime.now(tz=UTC) - timedelta(seconds=5)

    async with ws_connect(live_server.ws_url) as ws:

        async def _legit_stream() -> list[httpx.Response]:
            results = []
            for seq in range(1, 11):
                r = await api_client.post(
                    "/api/v1/ingest/position",
                    headers=live_server.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=seq,
                        timestamp=t_base + timedelta(milliseconds=seq * 50),
                        latitude=30.5 + seq * 0.001,
                        longitude=31.5,
                    ),
                )
                results.append(r)
            return results

        async def _rogue_storm() -> list[tuple[int, httpx.Response]]:
            rogue_calls = [
                (
                    401,
                    api_client.post(
                        "/api/v1/ingest/position",
                        json=build_location_update(entity_id=entity.id, source_id=entity.source_id),
                    ),
                ),
                (
                    401,
                    api_client.post(
                        "/api/v1/ingest/position",
                        headers={"X-API-Key": "rogue-bad-key"},
                        json=build_location_update(entity_id=entity.id, source_id=entity.source_id),
                    ),
                ),
                (
                    404,
                    api_client.post(
                        "/api/v1/ingest/position",
                        headers=live_server.auth_headers,
                        json=build_location_update(
                            entity_id="ent_ghost_rogue",
                            source_id="src_ghost_rogue",
                        ),
                    ),
                ),
                (
                    422,
                    api_client.post(
                        "/api/v1/ingest/position",
                        headers=live_server.auth_headers,
                        json=build_location_update(
                            entity_id=entity.id,
                            source_id=entity.source_id,
                            latitude=99.9,
                        ),
                    ),
                ),
                (
                    422,
                    api_client.post(
                        "/api/v1/ingest/position",
                        headers={**live_server.auth_headers, "Content-Type": "application/json"},
                        content=b'{"broken": ',
                    ),
                ),
            ]
            resps = await asyncio.gather(*(coro for _, coro in rogue_calls))
            return [
                (expected, resp) for (expected, _), resp in zip(rogue_calls, resps, strict=True)
            ]

        legit_resps, rogue_resps = await asyncio.gather(_legit_stream(), _rogue_storm())

        for r in legit_resps:
            assert r.status_code == 200
            assert IngestPositionResponse.model_validate(r.json()).status == "accepted"

        for expected_code, r in rogue_resps:
            assert r.status_code == expected_code
            ErrorResponse.model_validate(r.json())
            assert "Traceback (most recent call last)" not in r.text
            assert live_server.api_key not in r.text

        # Expect 1 status_changed + 10 position_updated = 11 WS frames for the healthy stream.
        ws_events = await collect_ws_events(ws, 11, timeout=3.0)
        pos_seqs = [
            e.payload.sequence_number
            for e in ws_events
            if isinstance(e, EntityPositionUpdatedEvent)
        ]
        assert pos_seqs == list(range(1, 11))

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail.latest_position is not None
    assert detail.latest_position.sequence_number == 10

    health = HealthResponse.model_validate((await api_client.get("/api/v1/health")).json())
    assert health.status == "ok"

    for log_file in live_server.paths.logs_dir.iterdir():
        if log_file.is_file():
            text = log_file.read_text(encoding="utf-8", errors="replace")
            assert live_server.api_key not in text
