import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import type {
  EntityPositionUpdatedEvent,
  EntityStatusChangedEvent,
  HealthResponse,
  LiveWebSocketEvent,
  LocationUpdate,
  ProviderConnectionChangedEvent,
  SessionUpdatedEvent,
  TelemetryCapability,
} from "./index";

const FIXTURES_DIR = resolve(__dirname, "../../../backend/tests/contracts/fixtures");

function loadFixture(name: string): unknown {
  return JSON.parse(readFileSync(resolve(FIXTURES_DIR, name), "utf-8")) as unknown;
}

describe("Frozen LocationUpdate v1.0 Fixtures & TypeScript Contracts", () => {
  it("validates Example A (vehicle.json) without coercing missing fields to 0", () => {
    const vehicle = loadFixture("vehicle.json") as LocationUpdate;

    expect(vehicle.schema_version).toBe("1.0");
    expect(vehicle.crs).toBe("EPSG:4326");
    expect(vehicle.entity_id).toBe("ent_truck_04");
    expect(vehicle.position.latitude).toBeCloseTo(30.04442, 6);
    expect(vehicle.position.longitude).toBeCloseTo(31.235712, 6);
    expect(vehicle.position.altitude).toBeUndefined();
    expect(vehicle.kinematics?.heading_deg).toBe(92.4);
    expect(vehicle.kinematics?.speed_mps).toBe(11.8);
    expect(vehicle.kinematics?.velocity).toBeUndefined();
    expect(vehicle.telemetry?.battery_pct).toBe(76.5);
    expect(vehicle.quality).toBeUndefined();
  });

  it("validates Example B (rpi_visual_ins.json) with full kinematics, telemetry, and quality", () => {
    const rpi = loadFixture("rpi_visual_ins.json") as LocationUpdate;

    expect(rpi.entity_id).toBe("ent_unit_01");
    expect(rpi.position.altitude).toBe(42.5);
    expect(rpi.position.altitude_reference).toBe("AGL");
    expect(rpi.kinematics?.velocity).toEqual({ vx: -0.3, vy: -3.38, vz: 0.05 });
    expect(rpi.telemetry).toEqual({
      battery_pct: 84.0,
      signal_dbm: -62,
      board_temp_c: 48.2,
    });
    expect(rpi.quality).toEqual({
      horizontal_accuracy_m: 0.6,
      confidence: 0.96,
      fix_type: "visual_ins",
    });
  });

  it("validates Example C (minimal_lat_lon.json) with only required fields", () => {
    const minimal = loadFixture("minimal_lat_lon.json") as LocationUpdate;

    expect(minimal.entity_id).toBe("ent_beacon_09");
    expect(minimal.source_id).toBe("src_lora_09");
    expect(minimal.position.latitude).toBeCloseTo(30.04601, 6);
    expect(minimal.position.longitude).toBeCloseTo(31.2341, 6);
    expect(minimal.position.altitude).toBeUndefined();
    expect(minimal.kinematics).toBeUndefined();
    expect(minimal.telemetry).toBeUndefined();
    expect(minimal.quality).toBeUndefined();
    expect(minimal.metadata).toBeUndefined();
  });

  it("supports TelemetryCapability, HealthResponse, and WebSocket discriminated unions", () => {
    const capability: TelemetryCapability = {
      field_id: "board_temp_c",
      display_name: "Board Temperature",
      data_type: "number",
      unit: "°C",
      availability: "optional",
      display_config: {
        widget: "gauge",
        min: 0,
        max: 100,
        warn_below: null,
        decimals: 1,
      },
    };
    expect(capability.display_config?.widget).toBe("gauge");

    const health: HealthResponse = {
      status: "ok",
      version: "0.1.0",
      timestamp: "2026-12-03T00:00:00.000Z",
      database: { status: "not_initialized", db_size_bytes: null },
      providers: [],
      disk: null,
      metrics: null,
    };
    expect(health.database.status).toBe("not_initialized");

    const posEvt: EntityPositionUpdatedEvent = {
      event_type: "entity.position_updated",
      timestamp: "2026-12-02T21:30:05.100Z",
      payload: {
        entity_id: "ent_truck_04",
        source_id: "src_gnss_veh_04",
        timestamp: "2026-12-02T21:30:05.100Z",
        position: { latitude: 30.04442, longitude: 31.235712 },
        status: "LIVE",
      },
    };
    const statusEvt: EntityStatusChangedEvent = {
      event_type: "entity.status_changed",
      timestamp: "2026-12-02T21:30:20.000Z",
      payload: { entity_id: "ent_truck_04", status: "STALE", previous_status: "LIVE" },
    };
    const providerEvt: ProviderConnectionChangedEvent = {
      event_type: "provider.connection_changed",
      timestamp: "2026-12-02T21:30:25.000Z",
      payload: {
        provider_id: "prov_rest_01",
        provider_type: "rest_push",
        status: "CONNECTED",
      },
    };
    const sessionEvt: SessionUpdatedEvent = {
      event_type: "session.updated",
      timestamp: "2026-12-02T21:31:00.000Z",
      payload: {
        session_id: "ses_20261202_01",
        entity_id: "ent_truck_04",
        status: "ACTIVE",
        started_at: "2026-12-02T21:00:00.000Z",
        ended_at: null,
        point_count: 1,
        total_distance_m: 0,
      },
    };

    const events: LiveWebSocketEvent[] = [posEvt, statusEvt, providerEvt, sessionEvt];
    expect(events.map((e) => e.event_type)).toEqual([
      "entity.position_updated",
      "entity.status_changed",
      "provider.connection_changed",
      "session.updated",
    ]);
  });
});
