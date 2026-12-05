from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class WaypointInput:
    latitude: float
    longitude: float
    label: str | None = None


@dataclass(frozen=True)
class RouteResult:
    total_distance_m: float
    estimated_duration_sec: float
    initial_bearing_deg: float
    coordinates: list[list[float]]


class IRouteProvider(Protocol):
    """Replaceable routing strategy port (DirectLine, OSRM, Valhalla, etc.)."""

    def compute_route(
        self,
        waypoints: list[WaypointInput],
        default_speed_mps: float,
    ) -> RouteResult:
        """Compute a route across ordered waypoints."""


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


class DirectLineRouteProvider:
    """Offline geodesic direct-line routing strategy for MVP."""

    def compute_route(
        self,
        waypoints: list[WaypointInput],
        default_speed_mps: float,
    ) -> RouteResult:
        if len(waypoints) < 2:
            raise ValueError("At least 2 waypoints (origin and destination) are required.")
        speed = max(0.1, default_speed_mps)
        total_m = 0.0
        for i in range(len(waypoints) - 1):
            total_m += _haversine_m(
                waypoints[i].latitude,
                waypoints[i].longitude,
                waypoints[i + 1].latitude,
                waypoints[i + 1].longitude,
            )
        bearing = _bearing_deg(
            waypoints[0].latitude,
            waypoints[0].longitude,
            waypoints[1].latitude,
            waypoints[1].longitude,
        )
        return RouteResult(
            total_distance_m=round(total_m, 2),
            estimated_duration_sec=round(total_m / speed, 2),
            initial_bearing_deg=round(bearing, 1),
            coordinates=[[w.longitude, w.latitude] for w in waypoints],
        )
