from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.contracts import (
    AppSettings,
    AppSettingsUpdate,
    EntityPositionUpdatedEvent,
    EntityProfile,
    EntityProfileCreate,
    EntityStatusChangedEvent,
    ErrorResponse,
    GeoBounds,
    HealthResponse,
    IngestPositionResponse,
    LiveWebSocketEventAdapter,
    MapPackage,
    NavigationProfile,
    PaginationMeta,
    PositionRecord,
    ProviderConnectionChangedEvent,
    RouteCalculationRequest,
    RouteResult,
    SessionExportQuery,
    SessionPositionsQuery,
    SessionPositionsResponse,
    SessionUpdatedEvent,
    TelemetryCapability,
    TelemetryDisplayConfig,
    TrackedEntity,
    TrackedEntityCreate,
    TrackedEntityDetail,
    TrackedEntityUpdate,
    TrackingSession,
    TrackingSessionCreate,
)


def test_telemetry_capability_and_entity_profile_contracts() -> None:
    cap = TelemetryCapability.model_validate(
        {
            "field_id": "board_temp_c",
            "display_name": "Board Temperature",
            "data_type": "number",
            "unit": "°C",
            "availability": "optional",
            "display_config": {
                "widget": "gauge",
                "min": 0,
                "max": 100,
                "warn_below": None,
                "decimals": 1,
            },
        }
    )
    assert cap.field_id == "board_temp_c"
    assert cap.display_config is not None
    assert cap.display_config.warn_below is None
    assert cap.display_config.decimals == 1

    profile_req = EntityProfileCreate(
        name="Field Rover",
        entity_type="robot",
        icon_key="rover",
        capabilities=[cap],
    )
    assert profile_req.default_nav_profile_id is None

    profile = EntityProfile(
        id="prof_rover_01",
        name="Field Rover",
        entity_type="robot",
        icon_key="rover",
        capabilities=[cap],
    )
    entity = TrackedEntity(
        id="ent_unit_01",
        name="Rover 01",
        profile_id=profile.id,
        source_id="src_rpi_vins_01",
        is_active=True,
        created_at="2026-12-02T21:00:00Z",
    )
    detail = TrackedEntityDetail(
        entity=entity,
        profile=profile,
        capabilities=[cap],
        latest_position=None,
    )
    assert detail.latest_position is None

    create_entity = TrackedEntityCreate(
        name="Rover 02",
        profile_id=profile.id,
        source_id="src_02",
    )
    assert create_entity.is_active is True

    patch_entity = TrackedEntityUpdate(name="Rover 01 Renamed")
    assert patch_entity.is_active is None


def test_rest_api_contracts_cover_section_16_2() -> None:
    health = HealthResponse.model_validate(
        {
            "status": "ok",
            "version": "0.1.0",
            "timestamp": "2026-12-02T21:30:00Z",
            "database": {"status": "ok", "db_size_bytes": 1024},
            "providers": [
                {
                    "provider_id": "prov_sim_01",
                    "provider_type": "simulated",
                    "status": "CONNECTED",
                    "last_heartbeat_at": "2026-12-02T21:29:59Z",
                }
            ],
            "disk": {"path": "./data", "total_bytes": 1000000, "free_bytes": 500000},
            "metrics": {"ingestion_rate_hz": 10.0, "dropped_packets": 0},
        }
    )
    assert health.database.db_size_bytes == 1024

    ingest_resp = IngestPositionResponse(
        status="duplicate_ignored",
        entity_id="ent_truck_04",
        message_id="msg_veh_8821",
        received_at="2026-12-02T21:30:05.200Z",
    )
    assert ingest_resp.status == "duplicate_ignored"

    session_create = TrackingSessionCreate(entity_id="ent_truck_04", name="Run 01")
    assert session_create.entity_id == "ent_truck_04"

    session = TrackingSession(
        id="ses_20261202_01",
        entity_id="ent_truck_04",
        name="Run 01",
        status="ACTIVE",
        started_at="2026-12-02T21:00:00Z",
        ended_at=None,
        point_count=12,
        total_distance_m=154.2,
    )
    assert session.ended_at is None

    pos_query = SessionPositionsQuery(limit=100, offset=0, stride=2)
    assert pos_query.stride == 2

    pos_record = PositionRecord(
        id="pos_01",
        session_id=session.id,
        entity_id="ent_truck_04",
        sequence_number=412,
        timestamp="2026-12-02T21:30:05.100Z",
        latitude=30.04442,
        longitude=31.235712,
    )
    assert pos_record.altitude is None

    pos_resp = SessionPositionsResponse(
        session_id=session.id,
        items=[pos_record],
        pagination=PaginationMeta(total=1, limit=100, offset=0, has_more=False),
    )
    assert len(pos_resp.items) == 1

    export_q = SessionExportQuery(format="gpx")
    assert export_q.format == "gpx"

    map_pkg = MapPackage(
        id="map_cairo_01",
        name="Cairo Region",
        format="pmtiles",
        bounds=GeoBounds(min_lon=31.0, min_lat=29.8, max_lon=31.5, max_lat=30.2),
        min_zoom=0,
        max_zoom=14,
        attribution="© OpenStreetMap contributors",
        size_bytes=42000000,
        is_active=True,
        imported_at="2026-12-02T20:00:00Z",
    )
    assert map_pkg.format == "pmtiles"

    nav_profile = NavigationProfile(
        id="nav_ground_01",
        name="Ground Robot",
        mode="ground_robot",
        default_speed_mps=2.5,
    )
    route_req = RouteCalculationRequest(
        origin={"latitude": 30.04442, "longitude": 31.235712},
        waypoints=[],
        destination={"latitude": 30.04601, "longitude": 31.2341},
        profile_id=nav_profile.id,
    )
    route_res = RouteResult(
        profile_id=nav_profile.id,
        total_distance_m=235.4,
        estimated_duration_sec=94.16,
        legs=[
            {
                "from_point": route_req.origin,
                "to_point": route_req.destination,
                "distance_m": 235.4,
                "bearing_deg": 318.2,
                "duration_sec": 94.16,
            }
        ],
        geometry_geojson={
            "type": "LineString",
            "coordinates": [[31.235712, 30.04442], [31.2341, 30.04601]],
        },
        waypoints=[route_req.origin, route_req.destination],
    )
    assert route_res.geometry_geojson.type == "LineString"

    settings = AppSettings(
        stale_threshold_sec=10,
        speed_unit="mps",
        trail_length_limit=500,
        max_session_age_days=None,
    )
    settings_patch = AppSettingsUpdate(speed_unit="kmh")
    assert settings.stale_threshold_sec == 10
    assert settings_patch.stale_threshold_sec is None

    err = ErrorResponse(code="VALIDATION_ERROR", message="Invalid coordinates")
    assert err.details is None


def test_websocket_discriminated_union_events() -> None:
    pos_event = LiveWebSocketEventAdapter.validate_python(
        {
            "event_type": "entity.position_updated",
            "timestamp": "2026-12-02T21:30:05.100Z",
            "payload": {
                "entity_id": "ent_truck_04",
                "source_id": "src_gnss_veh_04",
                "timestamp": "2026-12-02T21:30:05.100Z",
                "position": {"latitude": 30.04442, "longitude": 31.235712},
                "status": "LIVE",
            },
        }
    )
    assert isinstance(pos_event, EntityPositionUpdatedEvent)

    status_event = LiveWebSocketEventAdapter.validate_python(
        {
            "event_type": "entity.status_changed",
            "timestamp": "2026-12-02T21:30:20.000Z",
            "payload": {
                "entity_id": "ent_truck_04",
                "status": "STALE",
                "previous_status": "LIVE",
                "last_seen_at": "2026-12-02T21:30:05.100Z",
            },
        }
    )
    assert isinstance(status_event, EntityStatusChangedEvent)

    provider_event = LiveWebSocketEventAdapter.validate_python(
        {
            "event_type": "provider.connection_changed",
            "timestamp": "2026-12-02T21:30:25.000Z",
            "payload": {
                "provider_id": "prov_rest_01",
                "provider_type": "rest_push",
                "status": "CONNECTED",
                "message": None,
            },
        }
    )
    assert isinstance(provider_event, ProviderConnectionChangedEvent)

    session_event = LiveWebSocketEventAdapter.validate_python(
        {
            "event_type": "session.updated",
            "timestamp": "2026-12-02T21:31:00.000Z",
            "payload": {
                "session_id": "ses_20261202_01",
                "entity_id": "ent_truck_04",
                "name": "Morning Run",
                "status": "COMPLETED",
                "started_at": "2026-12-02T21:00:00Z",
                "ended_at": "2026-12-02T21:31:00Z",
                "point_count": 420,
                "total_distance_m": 1245.5,
            },
        }
    )
    assert isinstance(session_event, SessionUpdatedEvent)


def test_negative_bounds_and_zoom_order_fail() -> None:
    with pytest.raises(ValidationError):
        GeoBounds(min_lon=32.0, min_lat=30.0, max_lon=31.0, max_lat=31.0)

    with pytest.raises(ValidationError):
        MapPackage(
            id="map_1",
            name="Bad Zoom",
            format="mbtiles",
            min_zoom=12,
            max_zoom=5,
            size_bytes=100,
            is_active=False,
            imported_at="2026-12-02T20:00:00Z",
        )


def test_telemetry_display_config_range_validation() -> None:
    with pytest.raises(ValidationError, match="min must be <= max"):
        TelemetryDisplayConfig(widget="gauge", min=100.0, max=0.0)

    with pytest.raises(ValidationError, match="min must be <= max"):
        TelemetryDisplayConfig(widget="numeric", min=-10.0, max=-50.0)

    with pytest.raises(ValidationError, match="min must be <= max"):
        TelemetryDisplayConfig(widget="gauge", min=0.001, max=0.0)

    with pytest.raises(ValidationError, match="min must be <= max"):
        TelemetryCapability(
            field_id="sensor_level",
            display_name="Sensor Level",
            data_type="number",
            unit="%",
            availability="optional",
            display_config=TelemetryDisplayConfig(widget="gauge", min=50.0, max=10.0),
        )


def test_telemetry_display_config_valid_boundaries() -> None:
    equal_zero = TelemetryDisplayConfig(widget="gauge", min=0.0, max=0.0)
    assert equal_zero.min == 0.0
    assert equal_zero.max == 0.0

    min_only = TelemetryDisplayConfig(widget="numeric", min=0.0, max=None)
    assert min_only.min == 0.0
    assert min_only.max is None

    max_only = TelemetryDisplayConfig(widget="numeric", min=None, max=100.0)
    assert max_only.min is None
    assert max_only.max == 100.0

    neither = TelemetryDisplayConfig(widget="badge")
    assert neither.min is None
    assert neither.max is None

    negative_to_positive = TelemetryDisplayConfig(widget="gauge", min=-40.0, max=85.0)
    assert negative_to_positive.min == -40.0
    assert negative_to_positive.max == 85.0
