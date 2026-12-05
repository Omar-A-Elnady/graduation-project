import { LocateFixed } from "lucide-react";
import { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { Protocol } from "pmtiles";

let pmtilesRegistered = false;

export interface MapViewportProps {
  pmtilesUrl?: string;
  center?: [number, number];
  zoom?: number;
  entityPosition?: [number, number];
  entityHeading?: number | null;
  selectedPin?: [number, number];
  routeCoordinates?: [number, number][];
  onMapClick?: (lngLat: [number, number]) => void;
  onLocateClick?: () => void;
}

function createEntityMarkerElement(): HTMLDivElement {
  const el = document.createElement("div");
  el.style.width = "52px";
  el.style.height = "52px";
  el.style.display = "flex";
  el.style.alignItems = "center";
  el.style.justifyContent = "center";
  el.innerHTML = `<svg width="52" height="52" viewBox="0 0 52 52" style="filter:drop-shadow(0 2px 4px rgba(0,0,0,0.35));transition:transform 0.25s linear">
    <path d="M16 17 L26 5 L36 17 L26 13 Z" fill="#0f9d58" stroke="#ffffff" stroke-width="1.4" stroke-linejoin="round"/>
    <circle cx="26" cy="29" r="11.5" fill="rgba(15,157,88,0.22)"/>
    <circle cx="26" cy="29" r="7.5" fill="#0f9d58" stroke="#ffffff" stroke-width="2.5"/>
  </svg>`;
  el.title = "Tracked Entity";
  return el;
}

export function MapViewport({
  pmtilesUrl,
  center = [31.23571, 30.04442],
  zoom = 13,
  entityPosition,
  entityHeading,
  selectedPin,
  routeCoordinates,
  onMapClick,
  onLocateClick,
}: MapViewportProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const mapLoadedRef = useRef(false);
  const pendingRouteRef = useRef<[number, number][] | undefined>(routeCoordinates);
  const lastFittedDestRef = useRef<string | null>(null);
  const cumulativeHeadingRef = useRef<number>(entityHeading ?? 0);
  const entityMarkerRef = useRef<maplibregl.Marker | null>(null);
  const destMarkerRef = useRef<maplibregl.Marker | null>(null);
  const onMapClickRef = useRef(onMapClick);

  useEffect(() => {
    onMapClickRef.current = onMapClick;
  }, [onMapClick]);

  useEffect(() => {
    pendingRouteRef.current = routeCoordinates;
  }, [routeCoordinates]);

  useEffect(() => {
    if (!containerRef.current) return;

    if (!pmtilesRegistered) {
      if (typeof maplibregl.setWorkerUrl === "function") {
        maplibregl.setWorkerUrl(workerUrl);
      }
      const protocol = new Protocol();
      maplibregl.addProtocol("pmtiles", protocol.tile);
      pmtilesRegistered = true;
    }

    const style: maplibregl.StyleSpecification = pmtilesUrl
      ? {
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
        }
      : {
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

    const map = new maplibregl.Map({
      container: containerRef.current,
      style,
      center,
      zoom,
      attributionControl: false,
    });
    mapRef.current = map;

    if (typeof maplibregl.NavigationControl === "function") {
      map.addControl(new maplibregl.NavigationControl(), "top-right");
    }
    if (typeof maplibregl.Marker === "function") {
      const initialPos = entityPosition ?? center;
      entityMarkerRef.current = new maplibregl.Marker({ element: createEntityMarkerElement() })
        .setLngLat(initialPos)
        .addTo(map);
    }

    if (typeof map.on === "function") {
      const initRouteLayer = () => {
        mapLoadedRef.current = true;
        if (typeof map.addSource === "function" && !map.getSource("nav-route")) {
          map.addSource("nav-route", {
            type: "geojson",
            data:
              pendingRouteRef.current && pendingRouteRef.current.length >= 2
                ? {
                    type: "Feature",
                    properties: {},
                    geometry: { type: "LineString", coordinates: pendingRouteRef.current },
                  }
                : { type: "FeatureCollection", features: [] },
          });
          map.addLayer({
            id: "nav-route-line",
            type: "line",
            source: "nav-route",
            layout: { "line-join": "round", "line-cap": "round" },
            paint: { "line-color": "#0f9d58", "line-width": 5 },
          });
        }
      };

      map.on("style.load", initRouteLayer);
      map.on("load", initRouteLayer);

      map.on("click", (e) => {
        onMapClickRef.current?.([e.lngLat.lng, e.lngLat.lat]);
      });
    }

    return () => {
      mapLoadedRef.current = false;
      map.remove();
      mapRef.current = null;
      entityMarkerRef.current = null;
      destMarkerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pmtilesUrl]);

  useEffect(() => {
    const map = mapRef.current;
    if (map && typeof map.easeTo === "function" && typeof map.getZoom === "function") {
      map.easeTo({ center, zoom: Math.max(map.getZoom(), 14), duration: 300 });
    } else if (map && typeof map.flyTo === "function") {
      map.flyTo({ center, zoom });
    }
  }, [center, zoom]);

  useEffect(() => {
    if (entityPosition && entityMarkerRef.current && typeof entityMarkerRef.current.setLngLat === "function") {
      entityMarkerRef.current.setLngLat(entityPosition);
    }
    if (entityMarkerRef.current && typeof entityMarkerRef.current.getElement === "function") {
      const svg = entityMarkerRef.current.getElement().querySelector("svg");
      if (svg && entityHeading !== null && entityHeading !== undefined) {
        const prev = cumulativeHeadingRef.current;
        const prevMod = ((prev % 360) + 360) % 360;
        const nextMod = ((entityHeading % 360) + 360) % 360;
        const delta = ((nextMod - prevMod + 540) % 360) - 180;
        cumulativeHeadingRef.current = prev + delta;
        svg.style.transform = `rotate(${cumulativeHeadingRef.current}deg)`;
      }
    }
  }, [entityPosition, entityHeading]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const hasStyle =
      mapLoadedRef.current || (typeof map.getStyle === "function" && Boolean(map.getStyle()));
    if (hasStyle && typeof map.getSource === "function") {
      try {
        if (!map.getSource("nav-route") && typeof map.addSource === "function") {
          map.addSource("nav-route", {
            type: "geojson",
            data: { type: "FeatureCollection", features: [] },
          });
          map.addLayer({
            id: "nav-route-line",
            type: "line",
            source: "nav-route",
            layout: { "line-join": "round", "line-cap": "round" },
            paint: { "line-color": "#0f9d58", "line-width": 5 },
          });
        }
        const src = map.getSource("nav-route") as maplibregl.GeoJSONSource | undefined;
        if (src) {
          if (routeCoordinates && routeCoordinates.length >= 2) {
            src.setData({
              type: "Feature",
              properties: {},
              geometry: { type: "LineString", coordinates: routeCoordinates },
            });
            if (typeof maplibregl.LngLatBounds === "function" && typeof map.fitBounds === "function") {
              const destPt = routeCoordinates[routeCoordinates.length - 1];
              const destKey = destPt ? `${destPt[0].toFixed(5)},${destPt[1].toFixed(5)}` : null;
              if (destKey && destKey !== lastFittedDestRef.current) {
                lastFittedDestRef.current = destKey;
                const bounds = new maplibregl.LngLatBounds();
                for (const pt of routeCoordinates) bounds.extend(pt);
                map.fitBounds(bounds, { padding: 90, maxZoom: 16, duration: 350, essential: true });
              }
            }
          } else {
            lastFittedDestRef.current = null;
            src.setData({ type: "FeatureCollection", features: [] });
          }
        }
      } catch {
        // Style still initializing; pendingRouteRef will apply on style.load
      }
    }

    if (typeof maplibregl.Marker === "function") {
      const pinPos =
        selectedPin ??
        (routeCoordinates && routeCoordinates.length >= 2
          ? routeCoordinates[routeCoordinates.length - 1]
          : undefined);
      if (pinPos) {
        if (!destMarkerRef.current) {
          destMarkerRef.current = new maplibregl.Marker({ color: "#d93025" })
            .setLngLat(pinPos)
            .addTo(map);
        } else {
          destMarkerRef.current.setLngLat(pinPos);
        }
      } else if (destMarkerRef.current) {
        destMarkerRef.current.remove();
        destMarkerRef.current = null;
      }
    }
  }, [routeCoordinates, selectedPin]);

  return (
    <div style={{ position: "relative", width: "100%", height: "100%", minHeight: "360px" }}>
      <div ref={containerRef} data-testid="map-viewport" style={{ width: "100%", height: "100%" }} />
      <button
        type="button"
        aria-label="Center on tracked entity"
        title="Center on tracked entity"
        onClick={() => {
          const target = entityPosition ?? center;
          mapRef.current?.flyTo?.({ center: target, zoom: 15 });
          onLocateClick?.();
        }}
        style={{
          position: "absolute",
          right: "0.625rem",
          top: "7.1rem",
          width: "44px",
          height: "44px",
          borderRadius: "10px",
          background: "var(--bg-surface)",
          border: "1px solid var(--border-subtle)",
          boxShadow: "0 2px 8px rgba(0,0,0,0.25)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          cursor: "pointer",
          zIndex: 15,
        }}
      >
        <LocateFixed size={22} color="var(--text-primary)" />
      </button>
    </div>
  );
}
