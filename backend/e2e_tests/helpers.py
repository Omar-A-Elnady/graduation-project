from __future__ import annotations

import asyncio
import contextlib
import json
import sqlite3
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from app.contracts import (
    EntityProfile,
    EntityProfileCreate,
    EntityType,
    LiveWebSocketEvent,
    LiveWebSocketEventAdapter,
    TrackedEntity,
    TrackedEntityCreate,
)

_UNSET = object()

EXPECTED_CORE_TABLES = frozenset(
    {
        "position_sources",
        "entity_profiles",
        "tracked_entities",
        "latest_positions",
        "tracking_sessions",
        "position_records",
        "telemetry_records",
        "navigation_profiles",
        "routes",
        "waypoints",
        "map_packages",
        "app_settings",
    }
)

EXPECTED_POSITION_INDEXES = frozenset(
    {
        "ix_pos_session_ts",
        "ix_pos_entity_ts",
        "ux_pos_dedup",
    }
)


@dataclass(frozen=True)
class SQLiteSchemaSnapshot:
    journal_mode: str
    foreign_keys_connection_default: int
    tables: set[str]
    indexes: set[str]
    tracked_entities_fk_tables: set[str]


@contextlib.asynccontextmanager
async def ws_connect(ws_url: str) -> AsyncIterator[Any]:
    import websockets  # lazy for collect-only safety

    async with websockets.connect(ws_url, open_timeout=3.0, close_timeout=2.0) as ws:
        yield ws


async def recv_ws_event(ws: Any, timeout: float = 2.0) -> LiveWebSocketEvent:
    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
    payload = json.loads(raw)
    return LiveWebSocketEventAdapter.validate_python(payload)


async def collect_ws_events(
    ws: Any,
    count: int,
    timeout: float = 3.0,
) -> list[LiveWebSocketEvent]:
    events: list[LiveWebSocketEvent] = []
    deadline = asyncio.get_running_loop().time() + timeout
    for _ in range(count):
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError(
                f"Timed out waiting for {count} WebSocket events (received {len(events)})"
            )
        try:
            events.append(await recv_ws_event(ws, timeout=remaining))
        except TimeoutError as exc:
            raise TimeoutError(
                f"Timed out waiting for {count} WebSocket events (received {len(events)})"
            ) from exc
    return events


async def assert_no_ws_event(ws: Any, timeout: float = 0.4) -> None:
    try:
        unexpected = await recv_ws_event(ws, timeout=timeout)
    except TimeoutError:
        return
    raise AssertionError(f"Expected no WebSocket event, but received: {unexpected!r}")


def inspect_sqlite_schema(db_path: Path) -> SQLiteSchemaSnapshot:
    ro_uri = f"{db_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True)
    try:
        journal_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        fk_default = int(conn.execute("PRAGMA foreign_keys").fetchone()[0])
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        indexes = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        fk_tables = {
            row[2] for row in conn.execute("PRAGMA foreign_key_list('tracked_entities')").fetchall()
        }
        return SQLiteSchemaSnapshot(
            journal_mode=journal_mode,
            foreign_keys_connection_default=fk_default,
            tables=tables,
            indexes=indexes,
            tracked_entities_fk_tables=fk_tables,
        )
    finally:
        conn.close()


def default_capabilities_for_type(entity_type: EntityType) -> list[dict[str, Any]]:
    if entity_type == "robot":
        return [
            {
                "field_id": "battery_pct",
                "display_name": "Battery",
                "data_type": "number",
                "unit": "%",
                "availability": "required",
                "display_config": {
                    "widget": "gauge",
                    "min": 0.0,
                    "max": 100.0,
                    "warn_below": 20.0,
                    "decimals": 1,
                },
            },
            {
                "field_id": "signal_dbm",
                "display_name": "Signal Strength",
                "data_type": "number",
                "unit": "dBm",
                "availability": "optional",
                "display_config": {
                    "widget": "numeric",
                    "min": -120.0,
                    "max": 0.0,
                    "decimals": 0,
                },
            },
            {
                "field_id": "board_temp_c",
                "display_name": "Board Temp",
                "data_type": "number",
                "unit": "C",
                "availability": "optional",
            },
        ]
    return [
        {
            "field_id": "battery_pct",
            "display_name": "Battery",
            "data_type": "number",
            "unit": "%",
            "availability": "optional",
            "display_config": {
                "widget": "gauge",
                "min": 0.0,
                "max": 100.0,
                "decimals": 1,
            },
        }
    ]


async def create_profile_and_entity(
    client: httpx.AsyncClient,
    *,
    profile_name: str | None = None,
    entity_type: EntityType = "vehicle",
    icon_key: str = "marker_default",
    capabilities: list[dict[str, Any]] | None = None,
    entity_name: str | None = None,
    source_id: str | None = None,
    is_active: bool = True,
) -> tuple[EntityProfile, TrackedEntity]:
    suffix = uuid.uuid4().hex[:8]
    profile_payload = EntityProfileCreate.model_validate(
        {
            "name": profile_name or f"Profile-{suffix}",
            "entity_type": entity_type,
            "icon_key": icon_key,
            "capabilities": (
                capabilities
                if capabilities is not None
                else default_capabilities_for_type(entity_type)
            ),
        }
    )
    prof_resp = await client.post(
        "/api/v1/profiles",
        json=profile_payload.model_dump(mode="json"),
    )
    assert prof_resp.status_code == 201, (
        f"Profile creation failed: {prof_resp.status_code} {prof_resp.text}"
    )
    profile = EntityProfile.model_validate(prof_resp.json())

    entity_payload = TrackedEntityCreate.model_validate(
        {
            "name": entity_name or f"Entity-{suffix}",
            "profile_id": profile.id,
            "source_id": source_id or f"src_{suffix}",
            "is_active": is_active,
        }
    )
    ent_resp = await client.post(
        "/api/v1/entities",
        json=entity_payload.model_dump(mode="json"),
    )
    assert ent_resp.status_code == 201, (
        f"Entity creation failed: {ent_resp.status_code} {ent_resp.text}"
    )
    entity = TrackedEntity.model_validate(ent_resp.json())
    return profile, entity


def build_location_update(
    *,
    entity_id: str,
    source_id: str,
    timestamp: datetime | str | None = None,
    latitude: float = 30.044420,
    longitude: float = 31.235712,
    altitude: float | None | object = _UNSET,
    altitude_reference: str | None | object = _UNSET,
    heading_deg: float | None | object = _UNSET,
    speed_mps: float | None | object = _UNSET,
    velocity: dict[str, float | None] | None | object = _UNSET,
    telemetry: dict[str, Any] | None | object = _UNSET,
    quality: dict[str, Any] | None | object = _UNSET,
    metadata: dict[str, Any] | None | object = _UNSET,
    sequence_number: int | None | object = _UNSET,
    message_id: str | None | object = _UNSET,
    session_id: str | None | object = _UNSET,
) -> dict[str, Any]:
    if timestamp is None:
        ts_str = datetime.now(tz=UTC).isoformat().replace("+00:00", "Z")
    elif isinstance(timestamp, datetime):
        ts_str = timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z")
    else:
        ts_str = timestamp

    position: dict[str, Any] = {
        "latitude": latitude,
        "longitude": longitude,
    }
    if altitude is not _UNSET:
        position["altitude"] = altitude
    if altitude_reference is not _UNSET:
        position["altitude_reference"] = altitude_reference

    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "entity_id": entity_id,
        "source_id": source_id,
        "timestamp": ts_str,
        "crs": "EPSG:4326",
        "position": position,
    }

    if message_id is not _UNSET:
        payload["message_id"] = message_id
    if session_id is not _UNSET:
        payload["session_id"] = session_id
    if sequence_number is not _UNSET:
        payload["sequence_number"] = sequence_number

    kinematics: dict[str, Any] = {}
    if heading_deg is not _UNSET:
        kinematics["heading_deg"] = heading_deg
    if speed_mps is not _UNSET:
        kinematics["speed_mps"] = speed_mps
    if velocity is not _UNSET:
        kinematics["velocity"] = velocity
    if kinematics:
        payload["kinematics"] = kinematics

    if telemetry is not _UNSET:
        payload["telemetry"] = telemetry
    if quality is not _UNSET:
        payload["quality"] = quality
    if metadata is not _UNSET:
        payload["metadata"] = metadata

    return payload
