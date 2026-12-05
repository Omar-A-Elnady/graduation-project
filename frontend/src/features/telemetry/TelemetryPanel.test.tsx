import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TelemetryPanel } from "./TelemetryPanel";

describe("TelemetryPanel", () => {
  it("renders only declared capabilities and shows N/A for missing values", () => {
    render(
      <TelemetryPanel
        entity={{
          entityId: "ent_veh_1",
          latitude: 30.04442,
          longitude: 31.23571,
          altitude: null,
          headingDeg: 90,
          speedMps: 5.2,
          status: "LIVE",
          timestamp: "2026-12-03T12:00:00Z",
          telemetry: { battery_pct: 82 },
        }}
        capabilities={[
          { field_id: "battery_pct", display_name: "Battery", unit: "%" },
          { field_id: "board_temp_c", display_name: "Temp", unit: "°C" },
        ]}
      />,
    );

    expect(screen.getByText("82 %")).toBeTruthy();
    expect(screen.getByText("N/A")).toBeTruthy();
  });
});
