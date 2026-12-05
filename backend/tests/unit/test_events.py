from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pytest

from app.contracts.location import GeoPosition, LocationUpdate
from app.core.events import (
    EntityStatusChanged,
    EntityUpdated,
    EventBus,
    PositionUpdated,
    ProviderStatusChanged,
    RawLocationReceived,
    SessionUpdated,
)


def _now() -> datetime:
    return datetime(2026, 12, 3, 3, 45, 0, tzinfo=UTC)


def test_internal_events_are_frozen_and_preserve_nullable_and_zero_values() -> None:
    ts = _now()
    pos = GeoPosition(latitude=30.04442, longitude=31.235712, altitude=0.0)
    update = LocationUpdate(
        schema_version="1.0",
        entity_id="ent_unit_01",
        source_id="src_gnss_01",
        timestamp=ts,
        crs="EPSG:4326",
        position=pos,
    )

    raw_evt = RawLocationReceived(update=update)
    provider_evt = ProviderStatusChanged(
        provider_id="prov_rest_01",
        provider_type="rest_push",
        status="CONNECTED",
        message=None,
        timestamp=ts,
    )
    entity_evt = EntityUpdated(entity_id="ent_unit_01", action="created", timestamp=ts)
    pos_evt = PositionUpdated(
        entity_id="ent_unit_01",
        entity_type="vehicle",
        position=pos,
        kinematics=None,
        quality=None,
        telemetry=None,
        status="LIVE",
        timestamp=ts,
    )
    status_evt = EntityStatusChanged(
        entity_id="ent_unit_01",
        previous_status=None,
        current_status="LIVE",
        last_seen_at=ts,
        timestamp=ts,
    )
    session_evt = SessionUpdated(
        session_id="ses_01",
        status="ACTIVE",
        total_distance_m=0.0,
        duration_sec=0.0,
        timestamp=ts,
    )

    assert raw_evt.update.entity_id == "ent_unit_01"
    assert provider_evt.status == "CONNECTED"
    assert entity_evt.action == "created"
    assert pos_evt.position.altitude == 0.0
    assert pos_evt.kinematics is None
    assert pos_evt.quality is None
    assert pos_evt.telemetry is None
    assert pos_evt.source_id is None
    assert pos_evt.sequence_number is None
    assert status_evt.previous_status is None
    assert session_evt.point_count == 0
    assert session_evt.total_distance_m == 0.0

    with pytest.raises(FrozenInstanceError):
        pos_evt.status = "STALE"  # type: ignore[misc]


async def test_event_bus_routes_by_type_in_deterministic_order() -> None:
    bus = EventBus()
    observed: list[str] = []

    def sync_handler(event: EntityUpdated) -> None:
        observed.append(f"sync:{event.entity_id}:{event.action}")

    async def async_handler(event: EntityUpdated) -> None:
        observed.append(f"async:{event.entity_id}:{event.action}")

    async def other_handler(event: SessionUpdated) -> None:
        observed.append(f"session:{event.session_id}")

    bus.subscribe(EntityUpdated, sync_handler)
    bus.subscribe(EntityUpdated, sync_handler)  # duplicate ignored
    bus.subscribe(EntityUpdated, async_handler)
    bus.subscribe(SessionUpdated, other_handler)

    assert bus.subscriber_count(EntityUpdated) == 2
    assert bus.subscriber_count() == 3

    await bus.publish(EntityUpdated(entity_id="ent_unit_01", action="updated", timestamp=_now()))
    assert observed == ["sync:ent_unit_01:updated", "async:ent_unit_01:updated"]


async def test_event_bus_unsubscribe_and_snapshot_safety() -> None:
    bus = EventBus()
    calls: list[str] = []
    unsub_holder: list[object] = []

    def self_unsubscribing_handler(event: EntityUpdated) -> None:
        calls.append("first")
        unsub = unsub_holder[0]
        assert callable(unsub)
        unsub()

    def second_handler(event: EntityUpdated) -> None:
        calls.append("second")

    unsub = bus.subscribe(EntityUpdated, self_unsubscribing_handler)
    unsub_holder.append(unsub)
    bus.subscribe(EntityUpdated, second_handler)

    await bus.publish(EntityUpdated(entity_id="ent_unit_02", action="created", timestamp=_now()))
    assert calls == ["first", "second"]
    assert bus.subscriber_count(EntityUpdated) == 1

    # Idempotent unsubscribe
    unsub()
    bus.unsubscribe(EntityUpdated, self_unsubscribing_handler)

    await bus.publish(EntityUpdated(entity_id="ent_unit_02", action="updated", timestamp=_now()))
    assert calls == ["first", "second", "second"]

    bus.clear()
    assert bus.subscriber_count() == 0


async def test_event_bus_isolates_subscriber_exceptions_and_handles_zero_subscribers() -> None:
    bus = EventBus()
    received: list[str] = []

    # Publishing with zero subscribers must be a safe no-op.
    await bus.publish(
        EntityStatusChanged(
            entity_id="ent_unit_03",
            previous_status="LIVE",
            current_status="STALE",
            last_seen_at=_now(),
            timestamp=_now(),
        )
    )

    async def failing_handler(event: EntityStatusChanged) -> None:
        raise RuntimeError("downstream failure")

    async def healthy_handler(event: EntityStatusChanged) -> None:
        received.append(f"{event.entity_id}:{event.current_status}")

    bus.subscribe(EntityStatusChanged, failing_handler)
    bus.subscribe(EntityStatusChanged, healthy_handler)

    await bus.publish(
        EntityStatusChanged(
            entity_id="ent_unit_03",
            previous_status="LIVE",
            current_status="STALE",
            last_seen_at=_now(),
            timestamp=_now(),
        )
    )

    assert received == ["ent_unit_03:STALE"]
