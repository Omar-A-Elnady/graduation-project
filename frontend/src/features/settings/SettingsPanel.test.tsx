import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SettingsPanel } from "./SettingsPanel";
import { useSettingsStore } from "./settingsStore";

describe("SettingsPanel", () => {
  it("updates theme and speed unit", () => {
    render(<SettingsPanel />);

    fireEvent.change(screen.getByLabelText("Appearance"), { target: { value: "dark" } });
    expect(useSettingsStore.getState().theme).toBe("dark");

    fireEvent.change(screen.getByLabelText("Speed Unit"), { target: { value: "kmh" } });
    expect(useSettingsStore.getState().speedUnit).toBe("kmh");
  });
});
