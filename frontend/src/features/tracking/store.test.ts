import { describe, expect, it } from "vitest";
import { useTrackingStore } from "./store";

describe("useTrackingStore", () => {
  it("updates live entity state and wsStatus", () => {
    const store = useTrackingStore.getState();
    store.setWsStatus("CONNECTED");
    store.upsertPosition({
      entityId: "ent_1",
      latitude: 30.0444,
      longitude: 31.2357,
      altitude: null,
      headingDeg: 90,
      speedMps: 5.2,
      status: "LIVE",
      timestamp: "2026-12-03T12:00:00Z",
      telemetry: { battery_pct: 80 },
    });

    const next = useTrackingStore.getState();
    expect(next.wsStatus).toBe("CONNECTED");
    expect(next.entities.ent_1?.altitude).toBeNull();
    expect(next.entities.ent_1?.telemetry.battery_pct).toBe(80);
  });
});
