import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ReplayControls } from "./ReplayControls";

describe("ReplayControls", () => {
  it("triggers play/pause, speed, and GPX/GeoJSON export", () => {
    const onTogglePlay = vi.fn();
    const onSpeedChange = vi.fn();
    const onExport = vi.fn();

    render(
      <ReplayControls
        isPlaying={false}
        speed={1}
        progressPct={25}
        onTogglePlay={onTogglePlay}
        onSpeedChange={onSpeedChange}
        onScrub={vi.fn()}
        onExport={onExport}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Play" }));
    expect(onTogglePlay).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "5x" }));
    expect(onSpeedChange).toHaveBeenCalledWith(5);

    fireEvent.click(screen.getByRole("button", { name: "GPX" }));
    expect(onExport).toHaveBeenCalledWith("gpx");
  });
});
