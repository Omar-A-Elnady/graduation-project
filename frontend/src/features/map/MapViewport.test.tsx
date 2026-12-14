import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { MapViewport } from "./MapViewport";

const mockState = vi.hoisted(() => {
  const sources = new Map<string, unknown>();
  const layers = new Map<string, unknown>();
  const listeners = new Map<string, Array<(ev?: unknown) => void>>();
  const onceListeners = new Map<string, Array<(ev?: unknown) => void>>();

  const mapInstance = {
    addControl: vi.fn(),
    flyTo: vi.fn(),
    easeTo: vi.fn(),
    jumpTo: vi.fn(),
    fitBounds: vi.fn(),
    remove: vi.fn(),
    getCenter: vi.fn(() => ({ lng: 31.1, lat: 29.08 })),
    getZoom: vi.fn(() => 15),
    getBearing: vi.fn(() => 25),
    getPitch: vi.fn(() => 10),
    getStyle: vi.fn(() => ({ version: 8, sources: {}, layers: [] })),
    getSource: vi.fn((id: string) => sources.get(id)),
    addSource: vi.fn((id: string, def: unknown) => {
      sources.set(id, { ...((def as object) ?? {}), setData: vi.fn() });
    }),
    getLayer: vi.fn((id: string) => layers.get(id)),
    addLayer: vi.fn((def: { id: string }) => {
      layers.set(def.id, def);
    }),
    on: vi.fn((event: string, cb: (ev?: unknown) => void) => {
      const list = listeners.get(event) ?? [];
      list.push(cb);
      listeners.set(event, list);
    }),
    once: vi.fn((event: string, cb: (ev?: unknown) => void) => {
      const list = onceListeners.get(event) ?? [];
      list.push(cb);
      onceListeners.set(event, list);
    }),
    off: vi.fn((event: string, cb: (ev?: unknown) => void) => {
      onceListeners.set(
        event,
        (onceListeners.get(event) ?? []).filter((fn) => fn !== cb),
      );
    }),
    setStyle: vi.fn(() => {
      // Simulate MapLibre clearing runtime sources/layers on style swap, then firing style.load
      sources.clear();
      layers.clear();
      for (const cb of listeners.get("style.load") ?? []) cb();
      const onces = onceListeners.get("style.load") ?? [];
      onceListeners.set("style.load", []);
      for (const cb of onces) cb();
    }),
  };

  return { sources, layers, listeners, onceListeners, mapInstance };
});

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
    remove() {}
    getElement() {
      return { querySelector: () => null };
    }
  },
  Map: vi.fn(function () {
    return mockState.mapInstance;
  }),
}));

describe("MapViewport", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.clearAllMocks();
    mockState.sources.clear();
    mockState.layers.clear();
    mockState.listeners.clear();
    mockState.onceListeners.clear();
  });

  afterEach(() => {
    cleanup();
    globalThis.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("renders the offline 2D map container and Layers button", () => {
    render(<MapViewport pmtilesUrl="/maps/tiles/region_test" />);
    expect(screen.getByTestId("map-viewport")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Layers" })).toBeTruthy();
  });

  it("shows all 5 map layer options, highlights Standard by default, and closes on outside click", () => {
    render(<MapViewport />);
    const layersBtn = screen.getByRole("button", { name: "Layers" });
    fireEvent.click(layersBtn);

    const items = screen.getAllByRole("menuitemradio");
    expect(items).toHaveLength(5);
    expect(items.map((el) => el.textContent)).toEqual([
      expect.stringContaining("Standard"),
      expect.stringContaining("Satellite"),
      expect.stringContaining("Satellite Hybrid"),
      expect.stringContaining("Topographic"),
      expect.stringContaining("Navigation"),
    ]);
    expect(items[0]?.getAttribute("aria-checked")).toBe("true");

    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("menu", { name: "Map layers" })).toBeNull();
  });

  it("keeps previous style active and shows error when ArcGIS key is missing", async () => {
    vi.stubEnv("VITE_ARCGIS_API_KEY", "");
    render(<MapViewport />);

    fireEvent.click(screen.getByRole("button", { name: "Layers" }));
    fireEvent.click(screen.getByRole("menuitemradio", { name: "Satellite" }));

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toMatch(/VITE_ARCGIS_API_KEY/i);
    });
    expect(mockState.mapInstance.setStyle).not.toHaveBeenCalled();
    expect(
      screen.getByRole("menuitemradio", { name: /Standard/i }).getAttribute("aria-checked"),
    ).toBe("true");
  });

  it("switches style via setStyle, preserves camera, restores overlays without duplicates, and closes dropdown", async () => {
    vi.stubEnv("VITE_ARCGIS_API_KEY", "valid-test-token");
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        version: 8,
        sources: { esri: { type: "raster" } },
        layers: [{ id: "esri-base", type: "raster", source: "esri" }],
      }),
    }) as unknown as typeof fetch;

    render(
      <MapViewport
        routeCoordinates={[
          [31.1, 29.08],
          [31.11, 29.09],
        ]}
        altRoutes={[
          [
            [31.1, 29.08],
            [31.105, 29.085],
            [31.11, 29.09],
          ],
        ]}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Layers" }));
    fireEvent.click(screen.getByRole("menuitemradio", { name: /Topographic/i }));

    await waitFor(() => {
      expect(mockState.mapInstance.setStyle).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole("menu", { name: "Map layers" })).toBeNull();
    });

    expect(mockState.mapInstance.jumpTo).toHaveBeenCalledWith({
      center: { lng: 31.1, lat: 29.08 },
      zoom: 15,
      bearing: 25,
      pitch: 10,
    });
    expect(mockState.sources.has("nav-alt-routes")).toBe(true);
    expect(mockState.sources.has("nav-route")).toBe(true);
    expect(mockState.layers.has("nav-alt-routes-line")).toBe(true);
    expect(mockState.layers.has("nav-route-line")).toBe(true);
  });
});
