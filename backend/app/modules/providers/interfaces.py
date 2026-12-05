from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from app.contracts.location import LocationUpdate
from app.contracts.telemetry import TelemetryCapability

LocationCallback = Callable[[LocationUpdate], Awaitable[None]]


class IPositionProvider(Protocol):
    """Port for all external positioning adapters (Simulator, RPi Gateway, NMEA, etc.)."""

    source_id: str

    async def start(self, on_location: LocationCallback) -> None:
        """Start listening/producing location updates."""

    async def stop(self) -> None:
        """Gracefully stop the provider."""

    def get_status(self) -> str:
        """Return current connection status (CONNECTED, RECONNECTING, DISCONNECTED)."""

    def get_capabilities(self) -> list[TelemetryCapability]:
        """Declare supported telemetry capabilities for this provider."""
