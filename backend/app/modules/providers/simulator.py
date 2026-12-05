from __future__ import annotations

import asyncio
import contextlib
import math
from datetime import UTC, datetime

from app.contracts.location import (
    GeoPosition,
    Kinematics,
    LocationUpdate,
)
from app.contracts.telemetry import TelemetryCapability, TelemetryDisplayConfig
from app.modules.providers.interfaces import LocationCallback


class SimulatedPositionProvider:
    """Synthetic PositionProvider for hardware-free MVP testing."""

    def __init__(
        self,
        source_id: str = "src_sim_01",
        entity_id: str = "ent_sim_01",
        profile_kind: str = "vehicle",
        rate_hz: float = 2.0,
        center_lat: float = 30.04442,
        center_lon: float = 31.23571,
    ) -> None:
        self.source_id = source_id
        self._entity_id = entity_id
        self._profile_kind = profile_kind
        self._rate_hz = max(0.2, rate_hz)
        self._center_lat = center_lat
        self._center_lon = center_lon
        self._status = "DISCONNECTED"
        self._task: asyncio.Task[None] | None = None
        self._seq = 0

    def get_status(self) -> str:
        return self._status

    def get_capabilities(self) -> list[TelemetryCapability]:
        if self._profile_kind == "minimal_lat_lon":
            return []
        caps = [
            TelemetryCapability(
                field_id="battery_pct",
                display_name="Battery",
                data_type="number",
                unit="%",
                availability="optional",
                display_config=TelemetryDisplayConfig(
                    widget="gauge", min=0, max=100, warn_below=20, decimals=0
                ),
            )
        ]
        if self._profile_kind == "rpi_visual_ins":
            caps.append(
                TelemetryCapability(
                    field_id="signal_dbm",
                    display_name="Signal",
                    data_type="number",
                    unit="dBm",
                    availability="optional",
                    display_config=TelemetryDisplayConfig(widget="numeric", decimals=0),
                )
            )
        return caps

    def build_next_update(self) -> LocationUpdate:
        self._seq += 1
        angle = self._seq * 0.1
        lat = self._center_lat + 0.0005 * math.sin(angle)
        lon = self._center_lon + 0.0005 * math.cos(angle)
        heading = (360.0 - math.degrees(angle)) % 360.0

        alt = 42.0 if self._profile_kind == "rpi_visual_ins" else None
        kinematics = (
            None
            if self._profile_kind == "minimal_lat_lon"
            else Kinematics(heading_deg=round(heading, 1), speed_mps=4.5)
        )
        telemetry: dict[str, float | int] = {}
        if self._profile_kind != "minimal_lat_lon":
            telemetry["battery_pct"] = max(10.0, 95.0 - (self._seq % 80))
        if self._profile_kind == "rpi_visual_ins":
            telemetry["signal_dbm"] = -62

        return LocationUpdate(
            schema_version="1.0",
            entity_id=self._entity_id,
            source_id=self.source_id,
            sequence_number=self._seq,
            timestamp=datetime.now(UTC),
            crs="EPSG:4326",
            position=GeoPosition(latitude=lat, longitude=lon, altitude=alt),
            kinematics=kinematics,
            telemetry=telemetry,
        )

    async def start(self, on_location: LocationCallback) -> None:
        if self._task is not None:
            return
        self._status = "CONNECTED"
        interval = 1.0 / self._rate_hz

        async def _loop() -> None:
            while self._status == "CONNECTED":
                await on_location(self.build_next_update())
                await asyncio.sleep(interval)

        self._task = asyncio.create_task(_loop())

    async def stop(self) -> None:
        self._status = "DISCONNECTED"
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
