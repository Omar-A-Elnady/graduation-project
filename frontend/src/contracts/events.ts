import type {
  EntityStatus,
  ProviderConnectionStatus,
  SessionStatus,
  TelemetryValue,
} from "./common";
import type { GeoPosition, Kinematics, PositionQuality } from "./location";

export type WebSocketEventType =
  | "entity.position_updated"
  | "entity.status_changed"
  | "provider.connection_changed"
  | "session.updated";

export interface EntityPositionUpdatedPayload {
  entity_id: string;
  source_id: string;
  timestamp: string;
  position: GeoPosition;
  kinematics?: Kinematics | null;
  telemetry?: Record<string, TelemetryValue> | null;
  quality?: PositionQuality | null;
  status: "LIVE";
  sequence_number?: number | null;
}

export interface EntityPositionUpdatedEvent {
  event_type: "entity.position_updated";
  timestamp: string;
  payload: EntityPositionUpdatedPayload;
}

export interface EntityStatusChangedPayload {
  entity_id: string;
  status: EntityStatus;
  previous_status?: EntityStatus | null;
  last_seen_at?: string | null;
}

export interface EntityStatusChangedEvent {
  event_type: "entity.status_changed";
  timestamp: string;
  payload: EntityStatusChangedPayload;
}

export interface ProviderConnectionChangedPayload {
  provider_id: string;
  provider_type: string;
  status: ProviderConnectionStatus;
  message?: string | null;
}

export interface ProviderConnectionChangedEvent {
  event_type: "provider.connection_changed";
  timestamp: string;
  payload: ProviderConnectionChangedPayload;
}

export interface SessionUpdatedPayload {
  session_id: string;
  entity_id: string;
  name?: string | null;
  status: SessionStatus;
  started_at: string;
  ended_at?: string | null;
  point_count: number;
  total_distance_m: number;
}

export interface SessionUpdatedEvent {
  event_type: "session.updated";
  timestamp: string;
  payload: SessionUpdatedPayload;
}

export type LiveWebSocketEvent =
  | EntityPositionUpdatedEvent
  | EntityStatusChangedEvent
  | ProviderConnectionChangedEvent
  | SessionUpdatedEvent;
