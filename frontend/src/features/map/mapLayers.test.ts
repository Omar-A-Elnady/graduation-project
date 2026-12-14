import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import {
  MAP_LAYERS,
  buildArcGisStyleUrl,
  buildStandardStyle,
  resolveMapStyle,
} from "./mapLayers";

describe("mapLayers", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("exposes exactly the 5 required map styles in order", () => {
    expect(MAP_LAYERS.map((l) => l.label)).toEqual([
      "Standard",
      "Satellite",
      "Satellite Hybrid",
      "Topographic",
      "Navigation",
    ]);
    expect(MAP_LAYERS.map((l) => l.styleId)).toEqual([
      undefined,
      "arcgis/imagery/standard",
      "arcgis/imagery",
      "arcgis/topographic",
      "arcgis/navigation",
    ]);
  });

  it("builds the official Esri ArcGIS Basemap Styles v2 URL", () => {
    expect(buildArcGisStyleUrl("arcgis/imagery/standard", "test-key")).toBe(
      "https://basemapstyles-api.arcgis.com/arcgis/rest/services/styles/v2/styles/arcgis/imagery/standard?token=test-key",
    );
  });

  it("returns the existing OSM raster style for Standard", async () => {
    const style = await resolveMapStyle("standard");
    expect(style).toEqual(buildStandardStyle());
    expect(style.sources).toHaveProperty("osm_raster");
  });

  it("throws a clear configuration error if ArcGIS API key is missing", async () => {
    await expect(resolveMapStyle("satellite", { apiKey: "" })).rejects.toThrow(
      /VITE_ARCGIS_API_KEY/i,
    );
  });

  it("fetches and returns valid Esri style JSON for all 4 ArcGIS styles", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        version: 8,
        sources: { esri: { type: "raster", attribution: "Powered by Esri" } },
        layers: [{ id: "esri-layer", type: "raster", source: "esri" }],
      }),
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    for (const id of [
      "satellite",
      "satellite_hybrid",
      "topographic",
      "navigation",
    ] as const) {
      const style = await resolveMapStyle(id, { apiKey: "abc123" });
      expect(style.layers.length).toBeGreaterThan(0);
    }

    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(fetchMock.mock.calls[0]?.[0]).toContain("arcgis/imagery/standard?token=abc123");
    expect(fetchMock.mock.calls[1]?.[0]).toContain("arcgis/imagery?token=abc123");
    expect(fetchMock.mock.calls[2]?.[0]).toContain("arcgis/topographic?token=abc123");
    expect(fetchMock.mock.calls[3]?.[0]).toContain("arcgis/navigation?token=abc123");
  });

  it("throws an error when Esri returns 401 unauthorized", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
    }) as unknown as typeof fetch;

    await expect(
      resolveMapStyle("navigation", { apiKey: "bad-key" }),
    ).rejects.toThrow(/invalid or unauthorized/i);
  });
});
