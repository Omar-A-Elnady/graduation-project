import type * as maplibregl from "maplibre-gl";

export type MapLayerId =
  | "standard"
  | "satellite"
  | "satellite_hybrid"
  | "topographic"
  | "navigation";

export interface MapLayerOption {
  id: MapLayerId;
  label: string;
  provider: "osm" | "esri";
  styleId?: string;
  description: string;
}

export const MAP_LAYERS: readonly MapLayerOption[] = [
  {
    id: "standard",
    label: "Standard",
    provider: "osm",
    description: "Default OpenStreetMap street map",
  },
  {
    id: "satellite",
    label: "Satellite",
    provider: "esri",
    styleId: "arcgis/imagery/standard",
    description: "Satellite imagery without labels",
  },
  {
    id: "satellite_hybrid",
    label: "Satellite Hybrid",
    provider: "esri",
    styleId: "arcgis/imagery",
    description: "Satellite imagery with geographic labels",
  },
  {
    id: "topographic",
    label: "Topographic",
    provider: "esri",
    styleId: "arcgis/topographic",
    description: "Terrain, contours, and natural features",
  },
  {
    id: "navigation",
    label: "Navigation",
    provider: "esri",
    styleId: "arcgis/navigation",
    description: "Road-focused style for navigation",
  },
] as const;

export function buildStandardStyle(pmtilesUrl?: string): maplibregl.StyleSpecification {
  if (pmtilesUrl) {
    return {
      version: 8,
      sources: {
        offline_base: {
          type: "vector",
          url: `pmtiles://${pmtilesUrl}`,
          attribution: "© OpenStreetMap contributors",
        },
      },
      layers: [
        { id: "background", type: "background", paint: { "background-color": "#e5e3df" } },
      ],
    };
  }

  return {
    version: 8,
    sources: {
      osm_raster: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "© OpenStreetMap contributors",
      },
    },
    layers: [{ id: "osm-tiles", type: "raster", source: "osm_raster" }],
  };
}

export function buildArcGisStyleUrl(styleId: string, apiKey: string): string {
  return `https://basemapstyles-api.arcgis.com/arcgis/rest/services/styles/v2/styles/${styleId}?token=${encodeURIComponent(apiKey)}`;
}

export async function resolveMapStyle(
  layerId: MapLayerId,
  options: { pmtilesUrl?: string; apiKey?: string; signal?: AbortSignal } = {},
): Promise<maplibregl.StyleSpecification> {
  const layer = MAP_LAYERS.find((item) => item.id === layerId);
  if (!layer) {
    throw new Error(`Unknown map layer: ${layerId}`);
  }

  if (layer.provider === "osm" || !layer.styleId) {
    return buildStandardStyle(options.pmtilesUrl);
  }

  const trimmedKey = options.apiKey?.trim();
  if (!trimmedKey) {
    throw new Error(
      "ArcGIS API key is missing. Set VITE_ARCGIS_API_KEY in frontend/.env to use Esri basemap layers.",
    );
  }

  const url = buildArcGisStyleUrl(layer.styleId, trimmedKey);
  const res = await fetch(url, { signal: options.signal });
  if (!res.ok) {
    if (res.status === 401 || res.status === 403) {
      throw new Error(
        `ArcGIS API key is invalid or unauthorized (HTTP ${res.status}). Check VITE_ARCGIS_API_KEY.`,
      );
    }
    throw new Error(`Failed to load ${layer.label} style (HTTP ${res.status}).`);
  }

  const styleJson = (await res.json()) as maplibregl.StyleSpecification;
  if (!styleJson || typeof styleJson !== "object" || !("layers" in styleJson)) {
    throw new Error(`Received invalid style JSON for ${layer.label}.`);
  }
  return styleJson;
}
