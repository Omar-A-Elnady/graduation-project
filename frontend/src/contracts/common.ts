export type EntityType = "vehicle" | "robot" | "person" | "asset" | "generic" | "drone";
export type EntityStatus = "LIVE" | "STALE" | "OFFLINE";
export type ProviderConnectionStatus = "CONNECTED" | "RECONNECTING" | "DISCONNECTED";
export type SessionStatus = "ACTIVE" | "COMPLETED";
export type AltitudeReference = "WGS84_ELLIPSOID" | "MSL" | "AGL";
export type NavigationMode = "aerial_direct" | "road_vehicle" | "pedestrian" | "ground_robot";
export type ExportFormat = "gpx" | "geojson";
export type MapFormat = "pmtiles" | "mbtiles";
export type SpeedUnit = "mps" | "kmh";
export type SystemHealthStatus = "ok" | "degraded";
export type SubsystemHealthStatus = "ok" | "degraded" | "not_initialized";

export type TelemetryValue = boolean | number | string | null;

export interface LatLon {
  latitude: number;
  longitude: number;
}

export interface GeoBounds {
  min_lon: number;
  min_lat: number;
  max_lon: number;
  max_lat: number;
}

export interface GeoJsonLineString {
  type: "LineString";
  coordinates: [number, number][];
}

export interface ErrorResponse {
  code: string;
  message: string;
  details?: Record<string, unknown> | unknown[] | null;
}

export interface PaginationMeta {
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface SubsystemHealth {
  status: SubsystemHealthStatus;
  db_size_bytes?: number | null;
  message?: string | null;
}

export interface ProviderHealthStatus {
  provider_id: string;
  provider_type: string;
  status: ProviderConnectionStatus;
  last_heartbeat_at?: string | null;
  message?: string | null;
}

export interface DiskHealth {
  path: string;
  total_bytes: number;
  free_bytes: number;
}

export interface HealthMetrics {
  ingestion_rate_hz?: number | null;
  dropped_packets?: number | null;
}

export interface HealthResponse {
  status: SystemHealthStatus;
  version: string;
  timestamp: string;
  database: SubsystemHealth;
  providers: ProviderHealthStatus[];
  disk?: DiskHealth | null;
  metrics?: HealthMetrics | null;
}

export interface TrackingSession {
  id: string;
  entity_id: string;
  name?: string | null;
  status: SessionStatus;
  started_at: string;
  ended_at?: string | null;
  point_count: number;
  total_distance_m: number;
}

export interface TrackingSessionCreate {
  entity_id: string;
  name?: string | null;
}

export interface TrackingSessionListResponse {
  items: TrackingSession[];
  pagination?: PaginationMeta | null;
}

export interface SessionListQuery {
  entity_id?: string | null;
  status?: SessionStatus | null;
  limit?: number;
  offset?: number;
}

export interface SessionExportQuery {
  format: ExportFormat;
}

export interface MapPackage {
  id: string;
  name: string;
  format: MapFormat;
  bounds?: GeoBounds | null;
  min_zoom?: number | null;
  max_zoom?: number | null;
  attribution?: string | null;
  size_bytes: number;
  is_active: boolean;
  imported_at: string;
}

export interface MapPackageUploadMeta {
  name?: string | null;
  attribution?: string | null;
  is_active?: boolean;
}

export interface MapPackageListResponse {
  items: MapPackage[];
  pagination?: PaginationMeta | null;
}

export interface NavigationProfile {
  id: string;
  name: string;
  mode: NavigationMode;
  default_speed_mps: number;
  constraints?: Record<string, unknown> | null;
}

export interface NavigationProfileCreate {
  name: string;
  mode: NavigationMode;
  default_speed_mps: number;
  constraints?: Record<string, unknown> | null;
}

export interface NavigationProfileListResponse {
  items: NavigationProfile[];
}

export interface RouteCalculationRequest {
  origin: LatLon;
  waypoints?: LatLon[];
  destination: LatLon;
  profile_id: string;
}

export interface RouteLeg {
  from_point: LatLon;
  to_point: LatLon;
  distance_m: number;
  bearing_deg: number;
  duration_sec: number;
}

export interface RouteResult {
  profile_id: string;
  total_distance_m: number;
  estimated_duration_sec: number;
  legs: RouteLeg[];
  geometry_geojson: GeoJsonLineString;
  waypoints: LatLon[];
}

export interface AppSettings {
  stale_threshold_sec: number;
  speed_unit: SpeedUnit;
  trail_length_limit: number;
  max_session_age_days?: number | null;
}

export interface AppSettingsUpdate {
  stale_threshold_sec?: number | null;
  speed_unit?: SpeedUnit | null;
  trail_length_limit?: number | null;
  max_session_age_days?: number | null;
}
