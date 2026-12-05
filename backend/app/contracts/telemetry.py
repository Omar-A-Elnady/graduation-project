from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, BeforeValidator, Field, model_validator

from app.contracts.common import (
    BoundedId,
    BoundedStr,
    ContractModel,
    EntityStatus,
    EntityType,
    FiniteFloat,
    NonNegativeInt,
    PaginationMeta,
    TelemetryMap,
    _reject_bool,
)
from app.contracts.location import GeoPosition, Kinematics, PositionQuality

TelemetryDataType = Literal["number", "string", "boolean"]
TelemetryAvailability = Literal["required", "optional"]
TelemetryWidgetType = Literal["numeric", "gauge", "compass", "badge"]


class TelemetryDisplayConfig(ContractModel):
    widget: TelemetryWidgetType
    min: FiniteFloat | None = None
    max: FiniteFloat | None = None
    warn_below: FiniteFloat | None = None
    decimals: NonNegativeInt | None = None

    @model_validator(mode="after")
    def _validate_range(self) -> TelemetryDisplayConfig:
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min must be <= max")
        return self


class TelemetryCapability(ContractModel):
    field_id: Annotated[str, Field(min_length=1, max_length=64)]
    display_name: Annotated[str, Field(min_length=1, max_length=128)]
    data_type: TelemetryDataType
    unit: str | None = None
    availability: TelemetryAvailability
    display_config: TelemetryDisplayConfig | None = None


class EntityProfile(ContractModel):
    id: BoundedId
    name: BoundedStr
    entity_type: EntityType
    icon_key: Annotated[str, Field(min_length=1, max_length=64)]
    capabilities: list[TelemetryCapability]
    default_nav_profile_id: BoundedId | None = None


class EntityProfileCreate(ContractModel):
    name: BoundedStr
    entity_type: EntityType
    icon_key: Annotated[str, Field(min_length=1, max_length=64)]
    capabilities: list[TelemetryCapability]
    default_nav_profile_id: BoundedId | None = None


class EntityProfileListResponse(ContractModel):
    items: list[EntityProfile]


class TrackedEntity(ContractModel):
    id: BoundedId
    name: BoundedStr
    profile_id: BoundedId
    source_id: BoundedId
    is_active: bool
    created_at: AwareDatetime


class TrackedEntityCreate(ContractModel):
    name: BoundedStr
    profile_id: BoundedId
    source_id: BoundedId
    is_active: bool = True


class TrackedEntityUpdate(ContractModel):
    name: BoundedStr | None = None
    profile_id: BoundedId | None = None
    source_id: BoundedId | None = None
    is_active: bool | None = None


class LatestPositionSummary(ContractModel):
    entity_id: BoundedId
    source_id: BoundedId
    timestamp: AwareDatetime
    position: GeoPosition
    kinematics: Kinematics | None = None
    telemetry: TelemetryMap = None
    quality: PositionQuality | None = None
    status: EntityStatus
    sequence_number: NonNegativeInt | None = None


class TrackedEntityDetail(ContractModel):
    entity: TrackedEntity
    profile: EntityProfile
    capabilities: list[TelemetryCapability]
    latest_position: LatestPositionSummary | None = None


class EntityListQuery(ContractModel):
    is_active: bool | None = None
    limit: Annotated[int, BeforeValidator(_reject_bool), Field(ge=1, le=1000)] = 50
    offset: NonNegativeInt = 0


class TrackedEntityListResponse(ContractModel):
    items: list[TrackedEntity]
    pagination: PaginationMeta | None = None
