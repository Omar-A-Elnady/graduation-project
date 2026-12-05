import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MapViewport } from "./MapViewport";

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

describe("MapViewport", () => {
  it("renders the offline 2D map container", () => {
    render(<MapViewport pmtilesUrl="/maps/tiles/region_test" />);
    expect(screen.getByTestId("map-viewport")).toBeTruthy();
  });
});
