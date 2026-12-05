from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, BeforeValidator, Field

from app.contracts.common import (
    AltitudeReference,
    BoundedId,
    Confidence,
    ContractModel,
    FiniteFloat,
    HeadingDeg,
    Latitude,
    Longitude,
    MetadataMap,
    NonNegativeFloat,
    NonNegativeInt,
    PaginationMeta,
    PositiveInt,
    TelemetryMap,
    _reject_bool,
)

IngestStatus = Literal["accepted", "duplicate_ignored"]


class GeoPosition(ContractModel):
    latitude: Latitude
    longitude: Longitude
    altitude: FiniteFloat | None = None
    altitude_reference: AltitudeReference | None = None


class VelocityVector(ContractModel):
    vx: FiniteFloat | None = None
    vy: FiniteFloat | None = None
    vz: FiniteFloat | None = None


class Kinematics(ContractModel):
    heading_deg: HeadingDeg | None = None
    speed_mps: NonNegativeFloat | None = None
    velocity: VelocityVector | None = None


class PositionQuality(ContractModel):
    horizontal_accuracy_m: NonNegativeFloat | None = None
    confidence: Confidence | None = None
    fix_type: Annotated[str, Field(min_length=1, max_length=64)] | None = None


class LocationUpdate(ContractModel):
    schema_version: Literal["1.0"]
    message_id: BoundedId | None = None
    entity_id: BoundedId
    source_id: BoundedId
    session_id: BoundedId | None = None
    sequence_number: NonNegativeInt | None = None
    timestamp: AwareDatetime
    crs: Literal["EPSG:4326"]
    position: GeoPosition
    kinematics: Kinematics | None = None
    telemetry: TelemetryMap = None
    quality: PositionQuality | None = None
    metadata: MetadataMap = None


class IngestPositionResponse(ContractModel):
    status: IngestStatus
    entity_id: BoundedId
    message_id: BoundedId | None = None
    received_at: AwareDatetime


class PositionRecord(ContractModel):
    id: BoundedId
    session_id: BoundedId | None = None
    entity_id: BoundedId
    sequence_number: NonNegativeInt | None = None
    timestamp: AwareDatetime
    latitude: Latitude
    longitude: Longitude
    altitude: FiniteFloat | None = None
    altitude_reference: AltitudeReference | None = None
    heading_deg: HeadingDeg | None = None
    speed_mps: NonNegativeFloat | None = None
    telemetry: TelemetryMap = None
    quality: PositionQuality | None = None


class SessionPositionsQuery(ContractModel):
    limit: Annotated[int, BeforeValidator(_reject_bool), Field(ge=1, le=10000)] = 500
    offset: NonNegativeInt = 0
    stride: PositiveInt = 1


class SessionPositionsResponse(ContractModel):
    session_id: BoundedId
    items: list[PositionRecord]
    pagination: PaginationMeta
