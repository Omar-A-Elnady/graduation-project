from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.contracts import ErrorResponse, IngestPositionResponse, TrackedEntityDetail
from e2e_tests.conftest import E2EPaths
from e2e_tests.helpers import build_location_update, create_profile_and_entity


@pytest.mark.tier1
async def test_ingest_full_rpi_visual_ins_payload_persists_velocity_and_telemetry(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_type="robot",
        entity_name="RPi Visual-INS Unit",
        source_id="src_rpi_vins_01",
    )
    fix_ts = datetime(2026, 12, 2, 21, 31, 10, 250000, tzinfo=UTC)
    payload = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        message_id="msg_rpi_1042",
        session_id="ses_20261202_02",
        sequence_number=1042,
        timestamp=fix_ts,
        latitude=30.045100,
        longitude=31.236200,
        altitude=42.5,
        altitude_reference="AGL",
        heading_deg=185.0,
        speed_mps=3.4,
        velocity={"vx": -0.3, "vy": -3.38, "vz": 0.05},
        telemetry={"battery_pct": 84.0, "signal_dbm": -62, "board_temp_c": 48.2},
        quality={"horizontal_accuracy_m": 0.6, "confidence": 0.96, "fix_type": "visual_ins"},
    )

    resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=payload,
    )
    assert resp.status_code == 200
    ingest = IngestPositionResponse.model_validate(resp.json())
    assert ingest.status == "accepted"
    assert ingest.entity_id == entity.id
    assert ingest.message_id == "msg_rpi_1042"

    detail_resp = await api_client.get(f"/api/v1/entities/{entity.id}")
    assert detail_resp.status_code == 200
    detail = TrackedEntityDetail.model_validate(detail_resp.json())
    latest = detail.latest_position
    assert latest is not None
    assert latest.status == "LIVE"
    assert latest.sequence_number == 1042
    assert latest.position.latitude == pytest.approx(30.045100)
    assert latest.position.longitude == pytest.approx(31.236200)
    assert latest.position.altitude == pytest.approx(42.5)
    assert latest.position.altitude_reference == "AGL"
    assert latest.kinematics is not None
    assert latest.kinematics.heading_deg == pytest.approx(185.0)
    assert latest.kinematics.speed_mps == pytest.approx(3.4)
    assert latest.kinematics.velocity is not None
    assert latest.kinematics.velocity.vx == pytest.approx(-0.3)
    assert latest.kinematics.velocity.vy == pytest.approx(-3.38)
    assert latest.kinematics.velocity.vz == pytest.approx(0.05)
    assert latest.telemetry == {"battery_pct": 84.0, "signal_dbm": -62, "board_temp_c": 48.2}
    assert latest.quality is not None
    assert latest.quality.horizontal_accuracy_m == pytest.approx(0.6)
    assert latest.quality.confidence == pytest.approx(0.96)
    assert latest.quality.fix_type == "visual_ins"


@pytest.mark.tier1
async def test_ingest_minimal_lat_lon_preserves_null_optionals(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_type="asset",
        entity_name="Minimal LoRa Beacon",
        source_id="src_lora_09",
    )
    payload = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        latitude=30.046010,
        longitude=31.234100,
    )

    resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=payload,
    )
    assert resp.status_code == 200
    assert IngestPositionResponse.model_validate(resp.json()).status == "accepted"

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    latest = detail.latest_position
    assert latest is not None
    assert latest.position.altitude is None
    assert latest.position.altitude_reference is None
    assert latest.kinematics is None
    assert latest.telemetry is None
    assert latest.quality is None
    assert latest.sequence_number is None


@pytest.mark.tier1
async def test_ingest_preserves_zero_values_distinct_from_null(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_type="generic",
        entity_name="Zero Boundary Unit",
        source_id="src_zero_00",
    )
    payload = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        sequence_number=0,
        latitude=0.0,
        longitude=0.0,
        altitude=0.0,
        altitude_reference="MSL",
        heading_deg=0.0,
        speed_mps=0.0,
        velocity={"vx": 0.0, "vy": 0.0, "vz": 0.0},
        telemetry={"temp_c": 0, "battery_pct": 0.0, "ok": False},
        quality={"horizontal_accuracy_m": 0.0, "confidence": 0.0},
    )

    resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=payload,
    )
    assert resp.status_code == 200
    assert IngestPositionResponse.model_validate(resp.json()).status == "accepted"

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    latest = detail.latest_position
    assert latest is not None
    assert latest.sequence_number == 0
    assert latest.position.latitude == 0.0
    assert latest.position.longitude == 0.0
    assert latest.position.altitude == 0.0
    assert latest.kinematics is not None
    assert latest.kinematics.heading_deg == 0.0
    assert latest.kinematics.speed_mps == 0.0
    assert latest.kinematics.velocity is not None
    assert latest.kinematics.velocity.vx == 0.0
    assert latest.telemetry == {"temp_c": 0, "battery_pct": 0.0, "ok": False}
    assert latest.telemetry["ok"] is False
    assert latest.quality is not None
    assert latest.quality.horizontal_accuracy_m == 0.0
    assert latest.quality.confidence == 0.0


@pytest.mark.tier1
async def test_duplicate_source_sequence_including_seq_zero_is_ignored(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Seq Dedup Unit",
        source_id="src_seq_dedup",
    )
    t0 = datetime.now(tz=UTC) - timedelta(seconds=5)

    first_zero = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        sequence_number=0,
        timestamp=t0,
        latitude=30.01,
        longitude=31.01,
    )
    r1 = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=first_zero,
    )
    assert r1.status_code == 200
    assert IngestPositionResponse.model_validate(r1.json()).status == "accepted"

    dup_zero = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        sequence_number=0,
        timestamp=t0 + timedelta(seconds=1),
        latitude=30.99,
        longitude=31.99,
    )
    r2 = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=dup_zero,
    )
    assert r2.status_code == 200
    assert IngestPositionResponse.model_validate(r2.json()).status == "duplicate_ignored"

    detail_after_zero = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail_after_zero.latest_position is not None
    assert detail_after_zero.latest_position.position.latitude == pytest.approx(30.01)

    first_412 = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        sequence_number=412,
        timestamp=t0 + timedelta(seconds=2),
        latitude=30.02,
        longitude=31.02,
    )
    r3 = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=first_412,
    )
    assert r3.status_code == 200
    assert IngestPositionResponse.model_validate(r3.json()).status == "accepted"

    dup_412 = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        sequence_number=412,
        timestamp=t0 + timedelta(seconds=3),
        latitude=30.88,
        longitude=31.88,
    )
    r4 = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=dup_412,
    )
    assert r4.status_code == 200
    assert IngestPositionResponse.model_validate(r4.json()).status == "duplicate_ignored"

    detail_after_412 = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail_after_412.latest_position is not None
    assert detail_after_412.latest_position.position.latitude == pytest.approx(30.02)


@pytest.mark.tier1
async def test_duplicate_entity_timestamp_without_sequence_is_ignored(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Ts Dedup Unit",
        source_id="src_ts_dedup",
    )
    fixed_ts = datetime(2026, 12, 2, 22, 0, 0, tzinfo=UTC)

    p1 = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        sequence_number=None,
        timestamp=fixed_ts,
        latitude=30.10,
        longitude=31.10,
    )
    r1 = await api_client.post("/api/v1/ingest/position", headers=live_server.auth_headers, json=p1)
    assert r1.status_code == 200
    assert IngestPositionResponse.model_validate(r1.json()).status == "accepted"

    p2 = build_location_update(
        entity_id=entity.id,
        source_id=entity.source_id,
        sequence_number=None,
        timestamp=fixed_ts,
        latitude=30.55,
        longitude=31.55,
    )
    r2 = await api_client.post("/api/v1/ingest/position", headers=live_server.auth_headers, json=p2)
    assert r2.status_code == 200
    assert IngestPositionResponse.model_validate(r2.json()).status == "duplicate_ignored"

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail.latest_position is not None
    assert detail.latest_position.position.latitude == pytest.approx(30.10)


@pytest.mark.tier1
async def test_out_of_order_timestamp_accepted_without_overwriting_latest_position(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="OOO Guard Unit",
        source_id="src_ooo_01",
    )
    t_newer = datetime.now(tz=UTC)
    t_older = t_newer - timedelta(seconds=30)

    newer_resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=build_location_update(
            entity_id=entity.id,
            source_id=entity.source_id,
            sequence_number=2,
            timestamp=t_newer,
            latitude=30.10,
            longitude=31.10,
        ),
    )
    assert newer_resp.status_code == 200
    assert IngestPositionResponse.model_validate(newer_resp.json()).status == "accepted"

    older_resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=build_location_update(
            entity_id=entity.id,
            source_id=entity.source_id,
            sequence_number=1,
            timestamp=t_older,
            latitude=30.00,
            longitude=31.00,
        ),
    )
    assert older_resp.status_code == 200
    assert IngestPositionResponse.model_validate(older_resp.json()).status == "accepted"

    detail = TrackedEntityDetail.model_validate(
        (await api_client.get(f"/api/v1/entities/{entity.id}")).json()
    )
    assert detail.latest_position is not None
    assert detail.latest_position.position.latitude == pytest.approx(30.10)
    assert detail.latest_position.sequence_number == 2


@pytest.mark.tier2
async def test_ingest_rejects_missing_empty_wrong_and_nearmiss_api_key(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(api_client, entity_name="Auth Guard Unit")
    payload = build_location_update(entity_id=entity.id, source_id=entity.source_id)

    bad_header_sets: list[dict[str, str]] = [
        {},
        {"X-API-Key": ""},
        {"X-API-Key": "completely-wrong-key"},
        {"X-API-Key": f"{live_server.api_key[:-1]}X"},
    ]
    for headers in bad_header_sets:
        resp = await api_client.post("/api/v1/ingest/position", headers=headers, json=payload)
        assert resp.status_code == 401, (
            f"Expected 401 for headers={headers}, got {resp.status_code}"
        )
        ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_ingest_fails_closed_when_server_api_key_unconfigured(
    migrated_paths: E2EPaths,
    server_factory: Any,
) -> None:
    async with server_factory(migrated_paths, "") as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(client, entity_name="Fail Closed Unit")
            payload = build_location_update(entity_id=entity.id, source_id=entity.source_id)

            for headers in [{}, {"X-API-Key": ""}, {"X-API-Key": "any-key"}]:
                resp = await client.post("/api/v1/ingest/position", headers=headers, json=payload)
                assert resp.status_code == 401
                ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_ingest_for_unknown_entity_returns_404(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    payload = build_location_update(
        entity_id="ent_unregistered_404",
        source_id="src_unregistered_404",
    )
    resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=payload,
    )
    assert resp.status_code == 404
    ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_ingest_for_deactivated_entity_returns_422(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(api_client, entity_name="To Be Deactivated")
    del_resp = await api_client.delete(f"/api/v1/entities/{entity.id}")
    assert del_resp.status_code == 200

    payload = build_location_update(entity_id=entity.id, source_id=entity.source_id)
    resp = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json=payload,
    )
    assert resp.status_code == 422
    ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_ingest_rejects_invalid_location_update_variants(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(api_client, entity_name="Validation Matrix Unit")
    base = build_location_update(entity_id=entity.id, source_id=entity.source_id)

    # Raw JSON with NaN / Infinity (non-standard JSON tokens rejected).
    for raw_token in ["NaN", "Infinity", "-Infinity"]:
        raw_body = json.dumps(base).replace("30.04442", raw_token)
        resp = await api_client.post(
            "/api/v1/ingest/position",
            headers={**live_server.auth_headers, "Content-Type": "application/json"},
            content=raw_body,
        )
        assert resp.status_code == 422, f"Expected 422 for raw token {raw_token}"

    # Depth 9 nested metadata (> MAX_METADATA_DEPTH=8).
    deep_meta: dict[str, Any] = {"leaf": 1}
    for _ in range(8):
        deep_meta = {"nested": deep_meta}

    mutations: list[tuple[str, dict[str, Any]]] = [
        ("lat_gt_90", {**base, "position": {"latitude": 90.1, "longitude": 31.0}}),
        ("lon_lt_neg180", {**base, "position": {"latitude": 30.0, "longitude": -180.1}}),
        (
            "heading_360",
            {**base, "kinematics": {"heading_deg": 360.0}},
        ),
        (
            "negative_speed",
            {**base, "kinematics": {"speed_mps": -0.01}},
        ),
        ("naive_timestamp", {**base, "timestamp": "2026-12-02T21:30:00"}),
        ("bad_schema_version", {**base, "schema_version": "2.0"}),
        ("bad_crs", {**base, "crs": "EPSG:3857"}),
        ("bool_latitude", {**base, "position": {"latitude": True, "longitude": 31.0}}),
        ("bool_sequence", {**base, "sequence_number": True}),
        ("nested_telemetry", {**base, "telemetry": {"bad": {"nested": 1}}}),
        ("metadata_depth_9", {**base, "metadata": deep_meta}),
        ("extra_unknown_field", {**base, "unexpected_key": "nope"}),
    ]
    for label, mutated in mutations:
        resp = await api_client.post(
            "/api/v1/ingest/position",
            headers=live_server.auth_headers,
            json=mutated,
        )
        assert resp.status_code == 422, (
            f"Mutation {label!r} returned {resp.status_code}: {resp.text}"
        )
        ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_dedup_lru_cache_eviction_boundary(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    async with server_factory(migrated_paths, e2e_api_key, dedup_cache_size=3) as srv:
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            _, entity = await create_profile_and_entity(
                client,
                entity_name="LRU Cache Unit",
                source_id="src_lru_01",
            )
            t0 = datetime.now(tz=UTC) - timedelta(seconds=10)

            for seq in (1, 2, 3, 4):
                resp = await client.post(
                    "/api/v1/ingest/position",
                    headers=srv.auth_headers,
                    json=build_location_update(
                        entity_id=entity.id,
                        source_id=entity.source_id,
                        sequence_number=seq,
                        timestamp=t0 + timedelta(seconds=seq),
                        latitude=30.0 + seq * 0.01,
                        longitude=31.0,
                    ),
                )
                assert resp.status_code == 200
                assert IngestPositionResponse.model_validate(resp.json()).status == "accepted"

            # With dedup_cache_size=3, (src_lru_01, seq=1) was evicted after seq=4 arrived.
            replayed = await client.post(
                "/api/v1/ingest/position",
                headers=srv.auth_headers,
                json=build_location_update(
                    entity_id=entity.id,
                    source_id=entity.source_id,
                    sequence_number=1,
                    timestamp=t0 + timedelta(seconds=5),
                    latitude=30.50,
                    longitude=31.50,
                ),
            )
            assert replayed.status_code == 200
            assert IngestPositionResponse.model_validate(replayed.json()).status == "accepted"
