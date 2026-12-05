import type { EntityStatus, EntityType, PaginationMeta, TelemetryValue } from "./common";
import type { GeoPosition, Kinematics, PositionQuality } from "./location";

export type TelemetryDataType = "number" | "string" | "boolean";
export type TelemetryAvailability = "required" | "optional";
export type TelemetryWidgetType = "numeric" | "gauge" | "compass" | "badge";

export interface TelemetryDisplayConfig {
  widget: TelemetryWidgetType;
  min?: number | null;
  max?: number | null;
  warn_below?: number | null;
  decimals?: number | null;
}

export interface TelemetryCapability {
  field_id: string;
  display_name: string;
  data_type: TelemetryDataType;
  unit?: string | null;
  availability: TelemetryAvailability;
  display_config?: TelemetryDisplayConfig | null;
}

export interface EntityProfile {
  id: string;
  name: string;
  entity_type: EntityType;
  icon_key: string;
  capabilities: TelemetryCapability[];
  default_nav_profile_id?: string | null;
}

export interface EntityProfileCreate {
  name: string;
  entity_type: EntityType;
  icon_key: string;
  capabilities: TelemetryCapability[];
  default_nav_profile_id?: string | null;
}

export interface EntityProfileListResponse {
  items: EntityProfile[];
}

export interface TrackedEntity {
  id: string;
  name: string;
  profile_id: string;
  source_id: string;
  is_active: boolean;
  created_at: string;
}

export interface TrackedEntityCreate {
  name: string;
  profile_id: string;
  source_id: string;
  is_active?: boolean;
}

export interface TrackedEntityUpdate {
  name?: string | null;
  profile_id?: string | null;
  source_id?: string | null;
  is_active?: boolean | null;
}

export interface LatestPositionSummary {
  entity_id: string;
  source_id: string;
  timestamp: string;
  position: GeoPosition;
  kinematics?: Kinematics | null;
  telemetry?: Record<string, TelemetryValue> | null;
  quality?: PositionQuality | null;
  status: EntityStatus;
  sequence_number?: number | null;
}

export interface TrackedEntityDetail {
  entity: TrackedEntity;
  profile: EntityProfile;
  capabilities: TelemetryCapability[];
  latest_position?: LatestPositionSummary | null;
}

export interface EntityListQuery {
  is_active?: boolean | null;
  limit?: number;
  offset?: number;
}

export interface TrackedEntityListResponse {
  items: TrackedEntity[];
  pagination?: PaginationMeta | null;
}
