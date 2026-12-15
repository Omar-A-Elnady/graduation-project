from __future__ import annotations

import json
import math
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

MAX_METADATA_DEPTH = 8
MAX_TELEMETRY_KEY_LENGTH = 64


def _reject_bool(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("Boolean value is not valid for a numeric field")
    return value


def _check_finite_float(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("Numeric value must be finite (NaN and Inf are not allowed)")
    return value


def _validate_metadata_node(node: Any, depth: int) -> Any:
    if depth > MAX_METADATA_DEPTH:
        raise ValueError(f"Metadata nesting depth exceeds maximum of {MAX_METADATA_DEPTH}")
    if node is None or isinstance(node, (bool, int, str)):
        return node
    if isinstance(node, float):
        if not math.isfinite(node):
            raise ValueError("Metadata numeric values must be finite")
        return node
    if isinstance(node, list):
        return [_validate_metadata_node(item, depth + 1) for item in node]
    if isinstance(node, dict):
        validated: dict[str, Any] = {}
        for key, item in node.items():
            if not isinstance(key, str) or not key:
                raise ValueError("Metadata object keys must be non-empty strings")
            validated[key] = _validate_metadata_node(item, depth + 1)
        return validated
    raise ValueError(f"Unsupported metadata value type: {type(node).__name__}")


def validate_metadata_dict(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("metadata must be an object or null")
    return _validate_metadata_node(value, 1)


def validate_telemetry_dict(
    value: dict[str, Any] | None,
) -> dict[str, bool | int | float | str | None] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("telemetry must be an object or null")
    validated: dict[str, bool | int | float | str | None] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not (1 <= len(key) <= MAX_TELEMETRY_KEY_LENGTH):
            raise ValueError(
                f"Telemetry key must be a string between 1 and {MAX_TELEMETRY_KEY_LENGTH} chars"
            )
        if item is None:
            validated[key] = None
        elif isinstance(item, bool):
            validated[key] = item
        elif isinstance(item, int):
            validated[key] = item
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ValueError(f"Telemetry float for '{key}' must be finite")
            validated[key] = item
        elif isinstance(item, str):
            validated[key] = item
        else:
            raise ValueError(f"Unsupported telemetry value type for '{key}': {type(item).__name__}")
    return validated


FiniteFloat = Annotated[float, BeforeValidator(_reject_bool), AfterValidator(_check_finite_float)]
NonNegativeFloat = Annotated[
    float,
    BeforeValidator(_reject_bool),
    AfterValidator(_check_finite_float),
    Field(ge=0.0),
]
PositiveFloat = Annotated[
    float,
    BeforeValidator(_reject_bool),
    AfterValidator(_check_finite_float),
    Field(gt=0.0),
]
StrictIntNoBool = Annotated[int, BeforeValidator(_reject_bool)]
NonNegativeInt = Annotated[int, BeforeValidator(_reject_bool), Field(ge=0)]
PositiveInt = Annotated[int, BeforeValidator(_reject_bool), Field(ge=1)]

BoundedId = Annotated[str, Field(min_length=1, max_length=128)]
BoundedStr = Annotated[str, Field(min_length=1, max_length=256)]

Latitude = Annotated[
    float,
    BeforeValidator(_reject_bool),
    AfterValidator(_check_finite_float),
    Field(ge=-90.0, le=90.0),
]
Longitude = Annotated[
    float,
    BeforeValidator(_reject_bool),
    AfterValidator(_check_finite_float),
    Field(ge=-180.0, le=180.0),
]
HeadingDeg = Annotated[
    float,
    BeforeValidator(_reject_bool),
    AfterValidator(_check_finite_float),
    Field(ge=0.0, lt=360.0),
]
Confidence = Annotated[
    float,
    BeforeValidator(_reject_bool),
    AfterValidator(_check_finite_float),
    Field(ge=0.0, le=1.0),
]

TelemetryValue = bool | StrictIntNoBool | FiniteFloat | str | None
TelemetryMap = Annotated[
    dict[str, TelemetryValue] | None,
    BeforeValidator(validate_telemetry_dict),
]
MetadataMap = Annotated[
    dict[str, Any] | None,
    BeforeValidator(validate_metadata_dict),
]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


EntityType = Literal["vehicle", "robot", "person", "asset", "generic", "drone"]
EntityStatus = Literal["LIVE", "STALE", "OFFLINE"]
ProviderConnectionStatus = Literal["CONNECTED", "RECONNECTING", "DISCONNECTED"]
SessionStatus = Literal["ACTIVE", "COMPLETED"]
AltitudeReference = Literal["WGS84_ELLIPSOID", "MSL", "AGL"]
NavigationMode = Literal["aerial_direct", "road_vehicle", "pedestrian", "ground_robot"]
ExportFormat = Literal["gpx", "geojson"]
MapFormat = Literal["pmtiles", "mbtiles"]
SpeedUnit = Literal["mps", "kmh"]
SystemHealthStatus = Literal["ok", "degraded"]
SubsystemHealthStatus = Literal["ok", "degraded", "not_initialized"]


class LatLon(ContractModel):
    latitude: Latitude
    longitude: Longitude


class GeoBounds(ContractModel):
    min_lon: Longitude
    min_lat: Latitude
    max_lon: Longitude
    max_lat: Latitude

    @model_validator(mode="after")
    def _validate_bounds_order(self) -> GeoBounds:
        if self.min_lon > self.max_lon:
            raise ValueError("min_lon must be <= max_lon")
        if self.min_lat > self.max_lat:
            raise ValueError("min_lat must be <= max_lat")
        return self


class GeoJsonLineString(ContractModel):
    type: Literal["LineString"]
    coordinates: list[tuple[Longitude, Latitude]] = Field(min_length=2)


class ErrorResponse(ContractModel):
    code: BoundedStr
    message: Annotated[str, Field(min_length=1)]
    details: dict[str, Any] | list[Any] | None = None


class PaginationMeta(ContractModel):
    total: NonNegativeInt
    limit: PositiveInt
    offset: NonNegativeInt
    has_more: bool


class SubsystemHealth(ContractModel):
    status: SubsystemHealthStatus
    db_size_bytes: NonNegativeInt | None = None
    message: str | None = None


class ProviderHealthStatus(ContractModel):
    provider_id: BoundedId
    provider_type: BoundedStr
    status: ProviderConnectionStatus
    last_heartbeat_at: AwareDatetime | None = None
    message: str | None = None


class DiskHealth(ContractModel):
    path: BoundedStr
    total_bytes: NonNegativeInt
    free_bytes: NonNegativeInt


class HealthMetrics(ContractModel):
    ingestion_rate_hz: NonNegativeFloat | None = None
    dropped_packets: NonNegativeInt | None = None


class HealthResponse(ContractModel):
    status: SystemHealthStatus
    version: BoundedStr
    timestamp: AwareDatetime
    database: SubsystemHealth
    providers: list[ProviderHealthStatus]
    disk: DiskHealth | None = None
    metrics: HealthMetrics | None = None


class TrackingSession(ContractModel):
    id: BoundedId
    entity_id: BoundedId
    name: str | None = None
    status: SessionStatus
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    point_count: NonNegativeInt
    total_distance_m: NonNegativeFloat


class TrackingSessionCreate(ContractModel):
    entity_id: BoundedId
    name: BoundedStr | None = None


class TrackingSessionListResponse(ContractModel):
    items: list[TrackingSession]
    pagination: PaginationMeta | None = None


class SessionListQuery(ContractModel):
    entity_id: BoundedId | None = None
    status: SessionStatus | None = None
    limit: Annotated[int, BeforeValidator(_reject_bool), Field(ge=1, le=1000)] = 50
    offset: NonNegativeInt = 0


class SessionExportQuery(ContractModel):
    format: ExportFormat


class MapPackage(ContractModel):
    id: BoundedId
    name: BoundedStr
    format: MapFormat
    bounds: GeoBounds | None = None
    min_zoom: NonNegativeInt | None = None
    max_zoom: NonNegativeInt | None = None
    attribution: str | None = None
    size_bytes: NonNegativeInt
    is_active: bool
    imported_at: AwareDatetime

    @model_validator(mode="after")
    def _validate_zoom_range(self) -> MapPackage:
        if (
            self.min_zoom is not None
            and self.max_zoom is not None
            and self.min_zoom > self.max_zoom
        ):
            raise ValueError("min_zoom must be <= max_zoom")
        return self


class MapPackageUploadMeta(ContractModel):
    name: BoundedStr | None = None
    attribution: str | None = None
    is_active: bool = False


class MapPackageListResponse(ContractModel):
    items: list[MapPackage]
    pagination: PaginationMeta | None = None


class NavigationProfile(ContractModel):
    id: BoundedId
    name: BoundedStr
    mode: NavigationMode
    default_speed_mps: PositiveFloat
    constraints: MetadataMap = None


class NavigationProfileCreate(ContractModel):
    name: BoundedStr
    mode: NavigationMode
    default_speed_mps: PositiveFloat
    constraints: MetadataMap = None


class NavigationProfileListResponse(ContractModel):
    items: list[NavigationProfile]


class RouteCalculationRequest(ContractModel):
    origin: LatLon
    waypoints: list[LatLon] = Field(default_factory=list)
    destination: LatLon
    profile_id: BoundedId


class RouteLeg(ContractModel):
    from_point: LatLon
    to_point: LatLon
    distance_m: NonNegativeFloat
    bearing_deg: HeadingDeg
    duration_sec: NonNegativeFloat


class RouteResult(ContractModel):
    profile_id: BoundedId
    total_distance_m: NonNegativeFloat
    estimated_duration_sec: NonNegativeFloat
    legs: list[RouteLeg]
    geometry_geojson: GeoJsonLineString
    waypoints: list[LatLon]


def safe_json_loads(raw: str | None, fallback: Any) -> Any:
    """Parse JSON safely, returning fallback on null or malformed JSON."""
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return fallback


class AppSettings(ContractModel):
    stale_threshold_sec: PositiveInt
    speed_unit: SpeedUnit
    trail_length_limit: PositiveInt
    max_session_age_days: PositiveInt | None = None


class AppSettingsUpdate(ContractModel):
    stale_threshold_sec: PositiveInt | None = None
    speed_unit: SpeedUnit | None = None
    trail_length_limit: PositiveInt | None = None
    max_session_age_days: PositiveInt | None = None
