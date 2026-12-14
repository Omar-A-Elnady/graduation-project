import {
  Check,
  Globe,
  Layers,
  Loader2,
  LocateFixed,
  Map as MapIcon,
  Mountain,
  Navigation,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { Protocol } from "pmtiles";
import {
  MAP_LAYERS,
  type MapLayerId,
  buildStandardStyle,
  resolveMapStyle,
} from "./mapLayers";

let pmtilesRegistered = false;

export interface MapViewportProps {
  pmtilesUrl?: string;
  center?: [number, number];
  zoom?: number;
  entityPosition?: [number, number];
  entityHeading?: number | null;
  selectedPin?: [number, number];
  routeCoordinates?: [number, number][];
  altRoutes?: [number, number][][];
  onMapClick?: (lngLat: [number, number]) => void;
  onLocateClick?: () => void;
  layersOpen?: boolean;
  onLayersOpenChange?: (open: boolean) => void;
  hideLayersButton?: boolean;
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

function renderLayerThumbnail(id: MapLayerId) {
  const thumbMap: Record<MapLayerId, { bg: string; fg: string; icon: typeof MapIcon }> = {
    standard: { bg: "#e8f0fe", fg: "#1a73e8", icon: MapIcon },
    satellite: { bg: "#1e293b", fg: "#38bdf8", icon: Globe },
    satellite_hybrid: { bg: "#0f172a", fg: "#34d399", icon: Layers },
    topographic: { bg: "#ecfdf5", fg: "#059669", icon: Mountain },
    navigation: { bg: "#fef3c7", fg: "#d97706", icon: Navigation },
  };
  const cfg = thumbMap[id];
  const Icon = cfg.icon;
  return (
    <span
      aria-hidden="true"
      style={{
        width: "28px",
        height: "28px",
        borderRadius: "6px",
        background: cfg.bg,
        color: cfg.fg,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0,
        border: "1px solid var(--border-subtle)",
      }}
    >
      <Icon size={15} />
    </span>
  );
}

function restoreRouteOverlays(
  map: maplibregl.Map,
  altRoutes?: [number, number][][],
  routeCoordinates?: [number, number][],
) {
  if (typeof map.getSource !== "function" || typeof map.addSource !== "function") return;

  if (!map.getSource("nav-alt-routes")) {
    map.addSource("nav-alt-routes", {
      type: "geojson",
      data: {
        type: "FeatureCollection",
        features: (altRoutes ?? [])
          .filter((coords) => coords.length >= 2)
          .map((coords) => ({
            type: "Feature" as const,
            properties: {},
            geometry: { type: "LineString" as const, coordinates: coords },
          })),
      },
    });
  }
  if (!map.getLayer("nav-alt-routes-line")) {
    map.addLayer({
      id: "nav-alt-routes-line",
      type: "line",
      source: "nav-alt-routes",
      layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": "#80868b", "line-width": 4, "line-opacity": 0.7 },
    });
  }

  if (!map.getSource("nav-route")) {
    map.addSource("nav-route", {
      type: "geojson",
      data:
        routeCoordinates && routeCoordinates.length >= 2
          ? {
              type: "Feature",
              properties: {},
              geometry: { type: "LineString", coordinates: routeCoordinates },
            }
          : { type: "FeatureCollection", features: [] },
    });
  }
  if (!map.getLayer("nav-route-line")) {
    map.addLayer({
      id: "nav-route-line",
      type: "line",
      source: "nav-route",
      layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": "#0f9d58", "line-width": 5 },
    });
  }
}

export function MapViewport({
  pmtilesUrl,
  center = [31.23571, 30.04442],
  zoom = 13,
  entityPosition,
  entityHeading,
  selectedPin,
  routeCoordinates,
  altRoutes,
  onMapClick,
  onLocateClick,
  layersOpen: controlledLayersOpen,
  onLayersOpenChange,
  hideLayersButton = false,
}: MapViewportProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const mapLoadedRef = useRef(false);
  const pendingRouteRef = useRef<[number, number][] | undefined>(routeCoordinates);
  const pendingAltRoutesRef = useRef<[number, number][][] | undefined>(altRoutes);
  const lastFittedDestRef = useRef<string | null>(null);
  const cumulativeHeadingRef = useRef<number>(entityHeading ?? 0);
  const entityMarkerRef = useRef<maplibregl.Marker | null>(null);
  const destMarkerRef = useRef<maplibregl.Marker | null>(null);
  const onMapClickRef = useRef(onMapClick);
  const layersControlRef = useRef<HTMLDivElement | null>(null);

  const [activeLayerId, setActiveLayerId] = useState<MapLayerId>("standard");
  const [uncontrolledOpen, setUncontrolledOpen] = useState(false);
  const [isSwitchingLayer, setIsSwitchingLayer] = useState(false);
  const [layerError, setLayerError] = useState<string | null>(null);

  const dropdownOpen = controlledLayersOpen ?? uncontrolledOpen;
  const setDropdownOpen = useCallback(
    (next: boolean | ((prev: boolean) => boolean)) => {
      const resolved =
        typeof next === "function" ? next(dropdownOpen) : next;
      setUncontrolledOpen(resolved);
      onLayersOpenChange?.(resolved);
    },
    [dropdownOpen, onLayersOpenChange],
  );

  useEffect(() => {
    onMapClickRef.current = onMapClick;
  }, [onMapClick]);

  useEffect(() => {
    pendingRouteRef.current = routeCoordinates;
    pendingAltRoutesRef.current = altRoutes;
  }, [routeCoordinates, altRoutes]);

  useEffect(() => {
    if (!dropdownOpen) return;
    const handleOutsideClick = (event: PointerEvent) => {
      if (layersControlRef.current && !layersControlRef.current.contains(event.target as Node)) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener("pointerdown", handleOutsideClick);
    return () => document.removeEventListener("pointerdown", handleOutsideClick);
  }, [dropdownOpen, setDropdownOpen]);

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

    const style = buildStandardStyle(pmtilesUrl);

    const map = new maplibregl.Map({
      container: containerRef.current,
      style,
      center,
      zoom,
      attributionControl: { compact: true },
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
        restoreRouteOverlays(map, pendingAltRoutesRef.current, pendingRouteRef.current);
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

  const prevCenterRef = useRef<[number, number]>(center);
  const prevZoomRef = useRef<number>(zoom);

  useEffect(() => {
    const [lng, lat] = center;
    const [prevLng, prevLat] = prevCenterRef.current;
    if (lng === prevLng && lat === prevLat && zoom === prevZoomRef.current) {
      return;
    }
    prevCenterRef.current = [lng, lat];
    prevZoomRef.current = zoom;

    const map = mapRef.current;
    if (map && typeof map.easeTo === "function" && typeof map.getZoom === "function") {
      map.easeTo({ center: [lng, lat], zoom: Math.max(map.getZoom(), 14), duration: 300 });
    } else if (map && typeof map.flyTo === "function") {
      map.flyTo({ center: [lng, lat], zoom });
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
        if (!map.getSource("nav-alt-routes") && typeof map.addSource === "function") {
          map.addSource("nav-alt-routes", {
            type: "geojson",
            data: { type: "FeatureCollection", features: [] },
          });
          map.addLayer({
            id: "nav-alt-routes-line",
            type: "line",
            source: "nav-alt-routes",
            layout: { "line-join": "round", "line-cap": "round" },
            paint: { "line-color": "#80868b", "line-width": 4, "line-opacity": 0.7 },
          });
        }
        const altSrc = map.getSource("nav-alt-routes") as maplibregl.GeoJSONSource | undefined;
        if (altSrc) {
          altSrc.setData({
            type: "FeatureCollection",
            features: (altRoutes ?? [])
              .filter((coords) => coords.length >= 2)
              .map((coords) => ({
                type: "Feature" as const,
                properties: {},
                geometry: { type: "LineString" as const, coordinates: coords },
              })),
          });
        }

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
  }, [routeCoordinates, altRoutes, selectedPin]);

  const handleSelectLayer = useCallback(
    async (layerId: MapLayerId) => {
      if (isSwitchingLayer) return;
      if (layerId === activeLayerId && !layerError) {
        setDropdownOpen(false);
        return;
      }

      const map = mapRef.current;
      if (!map) return;

      setIsSwitchingLayer(true);
      setLayerError(null);

      try {
        const nextStyle = await resolveMapStyle(layerId, {
          pmtilesUrl,
          apiKey: import.meta.env.VITE_ARCGIS_API_KEY as string | undefined,
        });

        const cameraSnapshot =
          typeof map.getCenter === "function" &&
          typeof map.getZoom === "function" &&
          typeof map.getBearing === "function" &&
          typeof map.getPitch === "function"
            ? {
                center: map.getCenter(),
                zoom: map.getZoom(),
                bearing: map.getBearing(),
                pitch: map.getPitch(),
              }
            : null;

        if (typeof map.setStyle === "function") {
          if (typeof map.once === "function") {
            await new Promise<void>((resolve, reject) => {
              const onLoaded = () => {
                map.off?.("error", onErrored);
                if (cameraSnapshot && typeof map.jumpTo === "function") {
                  map.jumpTo(cameraSnapshot);
                }
                restoreRouteOverlays(
                  map,
                  pendingAltRoutesRef.current,
                  pendingRouteRef.current,
                );
                resolve();
              };
              const onErrored = (ev: { error?: unknown }) => {
                map.off?.("style.load", onLoaded);
                reject(
                  ev?.error instanceof Error
                    ? ev.error
                    : new Error("Failed to apply map style."),
                );
              };
              map.once("style.load", onLoaded);
              map.once("error", onErrored);
              map.setStyle(nextStyle);
            });
          } else {
            map.setStyle(nextStyle);
          }
        }

        setActiveLayerId(layerId);
        setDropdownOpen(false);
      } catch (err) {
        const message =
          err instanceof Error ? err.message : "Failed to switch map layer.";
        setLayerError(message);
      } finally {
        setIsSwitchingLayer(false);
      }
    },
    [activeLayerId, isSwitchingLayer, layerError, pmtilesUrl, setDropdownOpen],
  );

  return (
    <div style={{ position: "relative", width: "100%", height: "100%", minHeight: "360px" }}>
      <div ref={containerRef} data-testid="map-viewport" style={{ width: "100%", height: "100%" }} />
      <button
        type="button"
        aria-label="Center on tracked entity"
        title="Center on tracked entity"
        onClick={() => {
          const target = entityPosition ?? center;
          const map = mapRef.current;
          const currentZoom = typeof map?.getZoom === "function" ? map.getZoom() : 15;
          map?.flyTo?.({ center: target, zoom: Math.max(currentZoom, 15), duration: 500 });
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

      {!hideLayersButton && (
        <button
          type="button"
          aria-label="Layers"
          aria-haspopup="menu"
          aria-expanded={dropdownOpen}
          onClick={() => setDropdownOpen((prev) => !prev)}
          style={{
            position: "absolute",
            right: "0.625rem",
            top: "10.35rem",
            zIndex: 20,
            height: "38px",
            padding: "0 0.7rem",
            borderRadius: "10px",
            background: "var(--bg-surface)",
            border: "1px solid var(--border-subtle)",
            boxShadow: "0 2px 8px rgba(0,0,0,0.25)",
            display: "inline-flex",
            alignItems: "center",
            gap: "0.4rem",
            cursor: "pointer",
            color: "var(--text-primary)",
            fontSize: "0.8rem",
            fontWeight: 600,
          }}
        >
          {isSwitchingLayer ? (
            <Loader2 size={16} className="animate-spin" />
          ) : (
            <Layers size={16} />
          )}
          <span>Layers</span>
        </button>
      )}

      {dropdownOpen && (
        <div
          ref={layersControlRef}
          role="menu"
          aria-label="Map layers"
          style={{
            position: "absolute",
            bottom: "0.85rem",
            left: "50%",
            transform: "translateX(-50%)",
            maxWidth: "calc(100vw - 1.5rem)",
            background: "var(--bg-surface)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "16px",
            boxShadow: "0 10px 30px rgba(0,0,0,0.24)",
            padding: "0.55rem",
            display: "flex",
            flexDirection: "column",
            gap: "0.45rem",
            zIndex: 30,
          }}
        >
          <div
            style={{
              display: "flex",
              flexDirection: "row",
              gap: "0.45rem",
              overflowX: "auto",
              paddingBottom: "2px",
            }}
          >
            {MAP_LAYERS.map((layer) => {
              const isActive = layer.id === activeLayerId;
              return (
                <button
                  key={layer.id}
                  type="button"
                  role="menuitemradio"
                  aria-checked={isActive}
                  title={layer.description}
                  disabled={isSwitchingLayer}
                  onClick={() => void handleSelectLayer(layer.id)}
                  style={{
                    position: "relative",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    gap: "0.35rem",
                    width: "84px",
                    flexShrink: 0,
                    padding: "0.45rem 0.3rem",
                    borderRadius: "12px",
                    border: isActive
                      ? "2px solid #0f9d58"
                      : "1px solid var(--border-subtle)",
                    background: isActive
                      ? "rgba(15, 157, 88, 0.1)"
                      : "transparent",
                    color: "var(--text-primary)",
                    cursor: isSwitchingLayer ? "wait" : "pointer",
                    textAlign: "center",
                    opacity: isSwitchingLayer && !isActive ? 0.65 : 1,
                  }}
                >
                  {renderLayerThumbnail(layer.id)}
                  <span
                    style={{
                      fontSize: "0.73rem",
                      fontWeight: isActive ? 700 : 600,
                      lineHeight: 1.2,
                    }}
                  >
                    {layer.label}
                  </span>
                  {isActive && (
                    <span
                      aria-label="Selected"
                      style={{
                        position: "absolute",
                        top: "4px",
                        right: "4px",
                        width: "16px",
                        height: "16px",
                        borderRadius: "999px",
                        background: "#0f9d58",
                        display: "inline-flex",
                        alignItems: "center",
                        justifyContent: "center",
                      }}
                    >
                      <Check size={11} color="#ffffff" />
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {layerError && (
            <div
              role="alert"
              style={{
                padding: "0.45rem 0.55rem",
                borderRadius: "8px",
                background: "rgba(217, 48, 37, 0.1)",
                border: "1px solid rgba(217, 48, 37, 0.35)",
                color: "#d93025",
                fontSize: "0.72rem",
                lineHeight: 1.35,
              }}
            >
              {layerError}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
