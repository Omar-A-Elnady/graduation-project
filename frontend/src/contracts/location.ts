import type { AltitudeReference, PaginationMeta, TelemetryValue } from "./common";

export type IngestStatus = "accepted" | "duplicate_ignored";

export interface GeoPosition {
  latitude: number;
  longitude: number;
  altitude?: number | null;
  altitude_reference?: AltitudeReference | null;
}

export interface VelocityVector {
  vx?: number | null;
  vy?: number | null;
  vz?: number | null;
}

export interface Kinematics {
  heading_deg?: number | null;
  speed_mps?: number | null;
  velocity?: VelocityVector | null;
}

export interface PositionQuality {
  horizontal_accuracy_m?: number | null;
  confidence?: number | null;
  fix_type?: string | null;
}

export interface LocationUpdate {
  schema_version: "1.0";
  message_id?: string | null;
  entity_id: string;
  source_id: string;
  session_id?: string | null;
  sequence_number?: number | null;
  timestamp: string;
  crs: "EPSG:4326";
  position: GeoPosition;
  kinematics?: Kinematics | null;
  telemetry?: Record<string, TelemetryValue> | null;
  quality?: PositionQuality | null;
  metadata?: Record<string, unknown> | null;
}

export interface IngestPositionResponse {
  status: IngestStatus;
  entity_id: string;
  message_id?: string | null;
  received_at: string;
}

export interface PositionRecord {
  id: string;
  session_id?: string | null;
  entity_id: string;
  sequence_number?: number | null;
  timestamp: string;
  latitude: number;
  longitude: number;
  altitude?: number | null;
  altitude_reference?: AltitudeReference | null;
  heading_deg?: number | null;
  speed_mps?: number | null;
  telemetry?: Record<string, TelemetryValue> | null;
  quality?: PositionQuality | null;
}

export interface SessionPositionsQuery {
  limit?: number;
  offset?: number;
  stride?: number;
}

export interface SessionPositionsResponse {
  session_id: string;
  items: PositionRecord[];
  pagination: PaginationMeta;
}
