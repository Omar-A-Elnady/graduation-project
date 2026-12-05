from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, TypeAdapter

from app.contracts.common import (
    BoundedId,
    ContractModel,
    EntityStatus,
    NonNegativeFloat,
    NonNegativeInt,
    ProviderConnectionStatus,
    SessionStatus,
    TelemetryMap,
)
from app.contracts.location import GeoPosition, Kinematics, PositionQuality

WebSocketEventType = Literal[
    "entity.position_updated",
    "entity.status_changed",
    "provider.connection_changed",
    "session.updated",
]


class EntityPositionUpdatedPayload(ContractModel):
    entity_id: BoundedId
    source_id: BoundedId
    timestamp: AwareDatetime
    position: GeoPosition
    kinematics: Kinematics | None = None
    telemetry: TelemetryMap = None
    quality: PositionQuality | None = None
    status: Literal["LIVE"]
    sequence_number: NonNegativeInt | None = None


class EntityPositionUpdatedEvent(ContractModel):
    event_type: Literal["entity.position_updated"]
    timestamp: AwareDatetime
    payload: EntityPositionUpdatedPayload


class EntityStatusChangedPayload(ContractModel):
    entity_id: BoundedId
    status: EntityStatus
    previous_status: EntityStatus | None = None
    last_seen_at: AwareDatetime | None = None


class EntityStatusChangedEvent(ContractModel):
    event_type: Literal["entity.status_changed"]
    timestamp: AwareDatetime
    payload: EntityStatusChangedPayload


class ProviderConnectionChangedPayload(ContractModel):
    provider_id: BoundedId
    provider_type: str = Field(min_length=1, max_length=128)
    status: ProviderConnectionStatus
    message: str | None = None


class ProviderConnectionChangedEvent(ContractModel):
    event_type: Literal["provider.connection_changed"]
    timestamp: AwareDatetime
    payload: ProviderConnectionChangedPayload


class SessionUpdatedPayload(ContractModel):
    session_id: BoundedId
    entity_id: BoundedId
    name: str | None = None
    status: SessionStatus
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    point_count: NonNegativeInt
    total_distance_m: NonNegativeFloat


class SessionUpdatedEvent(ContractModel):
    event_type: Literal["session.updated"]
    timestamp: AwareDatetime
    payload: SessionUpdatedPayload


LiveWebSocketEvent = Annotated[
    EntityPositionUpdatedEvent
    | EntityStatusChangedEvent
    | ProviderConnectionChangedEvent
    | SessionUpdatedEvent,
    Field(discriminator="event_type"),
]

LiveWebSocketEventAdapter: TypeAdapter[LiveWebSocketEvent] = TypeAdapter(LiveWebSocketEvent)
