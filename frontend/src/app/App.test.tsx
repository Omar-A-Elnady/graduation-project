import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";

vi.mock("../shared/ws/liveClient", () => ({
  createLiveWsClient: () => ({ close: vi.fn() }),
}));

vi.mock("maplibre-gl", () => ({
  addProtocol: vi.fn(),
  setWorkerUrl: vi.fn(),
  LngLatBounds: class {
    extend = vi.fn();
  },
  NavigationControl: class {},
  Marker: class {
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
  },
  Map: class {
    addControl = vi.fn();
    flyTo = vi.fn();
    remove = vi.fn();
  },
}));

describe("App shell", () => {
  it("renders Google Maps-style search bar, bottom nav, and status without drone assumptions", () => {
    render(<App />);

    expect(screen.getByLabelText(/search locations or entities/i)).toBeTruthy();
    expect(screen.getByRole("navigation", { name: "Primary" })).toBeTruthy();
    expect(screen.getByTestId("shell-status").textContent).toMatch(/Connected|Disconnected/);
    expect(document.body.textContent?.toLowerCase()).not.toContain("drone");
    expect(document.body.textContent?.toLowerCase()).not.toContain("offline location");
  });
});
