from __future__ import annotations

import inspect
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, TypeVar

import structlog
from pydantic import AwareDatetime

from app.contracts.common import (
    EntityStatus,
    EntityType,
    ProviderConnectionStatus,
    SessionStatus,
    TelemetryValue,
)
from app.contracts.location import GeoPosition, Kinematics, LocationUpdate, PositionQuality

logger = structlog.get_logger(__name__)

EventT = TypeVar("EventT")
EventHandler = Callable[[EventT], Awaitable[None] | None]


@dataclass(frozen=True, slots=True)
class RawLocationReceived:
    update: LocationUpdate


@dataclass(frozen=True, slots=True)
class ProviderStatusChanged:
    provider_id: str
    provider_type: str
    status: ProviderConnectionStatus
    message: str | None
    timestamp: AwareDatetime


@dataclass(frozen=True, slots=True)
class EntityUpdated:
    entity_id: str
    action: Literal["created", "updated", "deactivated"]
    timestamp: AwareDatetime


@dataclass(frozen=True, slots=True)
class PositionUpdated:
    entity_id: str
    entity_type: EntityType
    position: GeoPosition
    kinematics: Kinematics | None
    quality: PositionQuality | None
    telemetry: dict[str, TelemetryValue] | None
    status: EntityStatus
    timestamp: AwareDatetime
    source_id: str | None = None
    sequence_number: int | None = None


@dataclass(frozen=True, slots=True)
class EntityStatusChanged:
    entity_id: str
    previous_status: EntityStatus | None
    current_status: EntityStatus
    last_seen_at: AwareDatetime | None
    timestamp: AwareDatetime


@dataclass(frozen=True, slots=True)
class SessionUpdated:
    session_id: str
    status: SessionStatus
    total_distance_m: float
    duration_sec: float
    timestamp: AwareDatetime
    entity_id: str | None = None
    name: str | None = None
    started_at: AwareDatetime | None = None
    ended_at: AwareDatetime | None = None
    point_count: int = 0


DomainEvent = (
    RawLocationReceived
    | ProviderStatusChanged
    | EntityUpdated
    | PositionUpdated
    | EntityStatusChanged
    | SessionUpdated
)


class EventBus:
    """In-process typed async pub/sub bus with isolated sequential dispatch."""

    def __init__(self) -> None:
        self._subscribers: dict[type[Any], list[EventHandler[Any]]] = defaultdict(list)

    def subscribe(
        self,
        event_type: type[EventT],
        handler: EventHandler[EventT],
    ) -> Callable[[], None]:
        handlers = self._subscribers[event_type]
        if handler not in handlers:
            handlers.append(handler)

        def _unsubscribe() -> None:
            self.unsubscribe(event_type, handler)

        return _unsubscribe

    def unsubscribe(
        self,
        event_type: type[EventT],
        handler: EventHandler[EventT],
    ) -> None:
        handlers = self._subscribers.get(event_type)
        if not handlers:
            return
        try:
            handlers.remove(handler)
        except ValueError:
            return
        if not handlers:
            self._subscribers.pop(event_type, None)

    async def publish(self, event: object) -> None:
        handlers = tuple(self._subscribers.get(type(event), ()))
        for handler in handlers:
            try:
                result = handler(event)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                logger.exception(
                    "event_handler_failed",
                    event_type=type(event).__name__,
                    handler=getattr(handler, "__qualname__", repr(handler)),
                )

    def subscriber_count(self, event_type: type[Any] | None = None) -> int:
        if event_type is not None:
            return len(self._subscribers.get(event_type, ()))
        return sum(len(handlers) for handlers in self._subscribers.values())

    def clear(self) -> None:
        self._subscribers.clear()
