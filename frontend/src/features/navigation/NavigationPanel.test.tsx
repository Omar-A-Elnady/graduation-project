import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NavigationPanel } from "./NavigationPanel";

describe("NavigationPanel", () => {
  it("displays formatted distance/ETA and allows switching travel modes", () => {
    const onProfileChange = vi.fn();
    render(
      <NavigationPanel
        profile="road_vehicle"
        distanceM={1500}
        etaSec={720}
        bearingDeg={45.5}
        onProfileChange={onProfileChange}
        onClear={vi.fn()}
      />,
    );

    expect(screen.getByText("1.5 km")).toBeTruthy();
    expect(screen.getByText("12 min")).toBeTruthy();
    expect(screen.getByText("45.5°")).toBeTruthy();

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "pedestrian" } });
    expect(onProfileChange).toHaveBeenCalledWith("pedestrian");
  });
});
