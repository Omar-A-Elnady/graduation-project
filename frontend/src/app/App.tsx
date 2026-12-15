import { Layers, Lock, LogOut, Map as MapIcon, Menu, Navigation, Settings, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes, useNavigate } from "react-router";
import { MapViewport } from "../features/map/MapViewport";
import { SearchBar, type SearchLocationItem } from "../features/map/SearchBar";
import { NavigationPanel, type NavProfileMode } from "../features/navigation/NavigationPanel";
import { ReplayControls } from "../features/sessions/ReplayControls";
import { SettingsPanel } from "../features/settings/SettingsPanel";
import { useSettingsStore } from "../features/settings/settingsStore";
import { TelemetryPanel } from "../features/telemetry/TelemetryPanel";
import { useTrackingStore } from "../features/tracking/store";
import { ApiError, apiFetch } from "../shared/api/client";
import { haversineMeters } from "../shared/geo";
import { createLiveWsClient } from "../shared/ws/liveClient";
import "../shared/styles/tokens.css";

function getBackendUrls(): { httpBase: string; wsLiveUrl: string } {
  const envBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();
  if (envBase) {
    const httpBase = envBase.replace(/\/+$/, "");
    const wsBase = httpBase.replace(/^http/i, "ws");
    return { httpBase, wsLiveUrl: `${wsBase}/ws/v1/live` };
  }
  const isHttps = typeof window !== "undefined" && window.location.protocol === "https:";
  const hostWithPort =
    typeof window !== "undefined" && window.location.host ? window.location.host : "127.0.0.1:8000";
  const wsProto = isHttps ? "wss" : "ws";
  return {
    httpBase: "",
    wsLiveUrl: `${wsProto}://${hostWithPort}/ws/v1/live`,
  };
}

function bearingDegrees(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const p1 = (lat1 * Math.PI) / 180;
  const p2 = (lat2 * Math.PI) / 180;
  const dl = ((lon2 - lon1) * Math.PI) / 180;
  const y = Math.sin(dl) * Math.cos(p2);
  const x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

function useIsMobile(breakpointPx = 640): boolean {
  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth <= breakpointPx : false,
  );
  useEffect(() => {
    const handleResize = () => setIsMobile(window.innerWidth <= breakpointPx);
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, [breakpointPx]);
  return isMobile;
}

function FloatingCard({
  children,
  mapCenter,
  entityPosition,
  selectedPin,
  routeCoordinates,
  pmtilesUrl,
  onMapClick,
}: {
  children: React.ReactNode;
  mapCenter: [number, number];
  entityPosition: [number, number];
  selectedPin?: [number, number];
  routeCoordinates?: [number, number][];
  pmtilesUrl?: string;
  onMapClick?: (lngLat: [number, number]) => void;
}) {
  return (
    <div style={{ position: "relative", width: "100%", height: "100%" }}>
      <MapViewport
        center={mapCenter}
        entityPosition={entityPosition}
        selectedPin={selectedPin}
        routeCoordinates={routeCoordinates}
        pmtilesUrl={pmtilesUrl}
        onMapClick={onMapClick}
        hideLayersButton
      />
      <div
        style={{
          position: "absolute",
          top: "4.25rem",
          left: "0.75rem",
          width: "min(340px, calc(100vw - 1.5rem))",
          maxHeight: "calc(100dvh - 9.5rem)",
          overflowY: "auto",
          padding: "1rem",
          background: "var(--bg-surface)",
          border: "1px solid var(--border-subtle)",
          borderRadius: "12px",
          boxShadow: "0 4px 18px rgba(0,0,0,0.18)",
          zIndex: 20,
        }}
      >
        {children}
      </div>
    </div>
  );
}

const navLinkStyle = ({ isActive }: { isActive: boolean }) => ({
  color: isActive ? "#ffffff" : "var(--text-primary)",
  background: isActive ? "var(--accent-primary)" : "var(--bg-surface)",
  border: isActive ? "1px solid #0b8043" : "1px solid var(--border-subtle)",
  textDecoration: "none",
  display: "inline-flex",
  alignItems: "center",
  gap: "0.45rem",
  padding: "0.45rem 0.85rem",
  borderRadius: "999px",
  fontSize: "0.82rem",
  fontWeight: 600,
  transition: "background 0.15s ease",
});

function ShellLayout() {
  const isMobile = useIsMobile();
  const navigate = useNavigate();
  const [mobileTelemetryOpen, setMobileTelemetryOpen] = useState(false);
  const wsStatus = useTrackingStore((s) => s.wsStatus);
  const entities = useTrackingStore((s) => s.entities);
  const selectedId = useTrackingStore((s) => s.selectedEntityId);
  const selectEntity = useTrackingStore((s) => s.selectEntity);
  const setWsStatus = useTrackingStore((s) => s.setWsStatus);
  const upsertPosition = useTrackingStore((s) => s.upsertPosition);
  const updateStatus = useTrackingStore((s) => s.updateStatus);
  const showTelemetryPanel = useSettingsStore((s) => s.showTelemetryPanel);
  const staleThresholdSec = useSettingsStore((s) => s.staleThresholdSec);
  const [authChecked, setAuthChecked] = useState(false);
  const [authEnabled, setAuthEnabled] = useState(false);
  const [authenticated, setAuthenticated] = useState(true);
  const [localBypass, setLocalBypass] = useState(false);
  const [passcodeInput, setPasscodeInput] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [authSubmitting, setAuthSubmitting] = useState(false);

  const hasLiveDevice =
    wsStatus === "CONNECTED" &&
    Object.values(entities).some((e) => e.status === "LIVE");

  useEffect(() => {
    let active = true;
    const { httpBase } = getBackendUrls();
    apiFetch<{ auth_enabled: boolean; authenticated: boolean; local_bypass?: boolean }>(
      `${httpBase}/api/v1/auth/status`,
    )
      .then((res) => {
        if (!active) return;
        setAuthEnabled(res.auth_enabled);
        setAuthenticated(res.authenticated);
        setLocalBypass(Boolean(res.local_bypass));
      })
      .catch(() => {
        // Offline or unit-test environment without backend auth endpoint
      })
      .finally(() => {
        if (active) setAuthChecked(true);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!authChecked || !authenticated) return;
    const { wsLiveUrl } = getBackendUrls();
    const client = createLiveWsClient({
      url: wsLiveUrl,
      onStatusChange: setWsStatus,
      onMessage: (msg) => {
        const data = msg as {
          event?: string;
          timestamp?: string;
          payload?: {
            entity_id?: string;
            status?: "LIVE" | "STALE" | "OFFLINE";
            location?: { latitude: number; longitude: number; altitude?: number | null };
            kinematics?: { heading_deg?: number | null; speed_mps?: number | null };
            telemetry?: Record<string, number | string | boolean | null>;
          };
        };
        if (data.event === "entity.position_updated" && data.payload?.entity_id && data.payload.location) {
          upsertPosition({
            entityId: data.payload.entity_id,
            latitude: data.payload.location.latitude,
            longitude: data.payload.location.longitude,
            altitude: data.payload.location.altitude ?? null,
            headingDeg: data.payload.kinematics?.heading_deg ?? null,
            speedMps: data.payload.kinematics?.speed_mps ?? null,
            status: data.payload.status ?? "LIVE",
            timestamp: data.timestamp ?? new Date().toISOString(),
            telemetry: data.payload.telemetry ?? {},
          });
        } else if (data.event === "entity.status_changed" && data.payload?.entity_id && data.payload.status) {
          updateStatus(data.payload.entity_id, data.payload.status);
        }
      },
    });
    return () => client.close();
  }, [authChecked, authenticated, setWsStatus, upsertPosition, updateStatus]);

  useEffect(() => {
    const interval = setInterval(() => {
      const nowMs = Date.now();
      const thresholdMs = staleThresholdSec * 1000;
      const currentEntities = useTrackingStore.getState().entities;
      for (const entity of Object.values(currentEntities)) {
        if (entity.status !== "LIVE") continue;
        const tsMs = Date.parse(entity.timestamp);
        if (Number.isFinite(tsMs) && nowMs - tsMs > thresholdMs) {
          updateStatus(entity.entityId, "STALE");
        }
      }
    }, 2000);
    return () => clearInterval(interval);
  }, [staleThresholdSec, updateStatus]);
  const speedUnit = useSettingsStore((s) => s.speedUnit);
  const mapMode = useSettingsStore((s) => s.mapMode);
  const offlinePackageId = useSettingsStore((s) => s.offlinePackageId);
  const referenceLocation = useSettingsStore((s) => s.referenceLocation);
  const setReferenceLocation = useSettingsStore((s) => s.setReferenceLocation);
  const [pickingOrigin, setPickingOrigin] = useState(false);

  const rawEntity = (selectedId ? entities[selectedId] : Object.values(entities)[0]) ?? {
    entityId: "My Tracker",
    latitude: referenceLocation.lat,
    longitude: referenceLocation.lon,
    altitude: null,
    headingDeg: 0,
    speedMps: 0,
    status: "LIVE" as const,
    timestamp: new Date().toISOString(),
    telemetry: { battery_pct: 85 },
  };

  const entityPosition: [number, number] = [rawEntity.longitude, rawEntity.latitude];
  const [searchedCenter, setSearchedCenter] = useState<[number, number] | null>(null);
  const mapCenter: [number, number] = searchedCenter ?? [
    referenceLocation.lon,
    referenceLocation.lat,
  ];
  const [menuOpen, setMenuOpen] = useState(false);
  const [layersOpen, setLayersOpen] = useState(false);
  const [selectedPlace, setSelectedPlace] = useState<{ label: string; coords: [number, number] } | null>(
    null,
  );

  const [navProfile, setNavProfile] = useState<NavProfileMode>("road_vehicle");
  const [isNavigating, setIsNavigating] = useState(false);
  const lastRoutedPosRef = useRef<[number, number] | null>(null);
  const lastRouteAtRef = useRef<number>(0);
  const [routeOptions, setRouteOptions] = useState<
    Array<{ coordinates: [number, number][]; distanceM: number; etaSec: number }>
  >([]);
  const [selectedRouteIdx, setSelectedRouteIdx] = useState(0);
  const [routeCoords, setRouteCoords] = useState<[number, number][] | undefined>(undefined);
  const [routeDistanceM, setRouteDistanceM] = useState<number | null>(null);
  const [routeEtaSec, setRouteEtaSec] = useState<number | null>(null);
  const [routeBearingDeg, setRouteBearingDeg] = useState<number | null>(null);

  const pmtilesUrl =
    mapMode === "offline_pmtiles" && offlinePackageId
      ? `/maps/tiles/${offlinePackageId}`
      : undefined;

  const calculateRouteTo = useCallback(
    async (
      originLat: number,
      originLon: number,
      destLon: number,
      destLat: number,
      profile: NavProfileMode,
    ) => {
      lastRoutedPosRef.current = [originLat, originLon];
      lastRouteAtRef.current = Date.now();
      const speedMap: Record<NavProfileMode, number> = {
        pedestrian: 1000 / 600,
        aerial_direct: 10.0,
        road_vehicle: 13.8,
      };
      const defaultSpeed = speedMap[profile];

      if (mapMode === "osm_online" && (profile === "road_vehicle" || profile === "pedestrian")) {
        try {
          const osrmProfile = profile === "pedestrian" ? "foot" : "driving";
          const osrmRes = await fetch(
            `https://router.project-osrm.org/route/v1/${osrmProfile}/${originLon},${originLat};${destLon},${destLat}?overview=simplified&geometries=geojson&alternatives=true`,
            { signal: AbortSignal.timeout(2500) },
          );
          if (osrmRes.ok) {
            const osrmData = (await osrmRes.json()) as {
              routes?: Array<{
                distance: number;
                duration: number;
                geometry: { coordinates: [number, number][] };
              }>;
            };
            const validRoutes = (osrmData.routes ?? []).filter(
              (r) => r.geometry.coordinates.length >= 2,
            );
            if (validRoutes.length > 0) {
              const mapped = validRoutes.map((r) => ({
                coordinates: r.geometry.coordinates,
                distanceM: Math.round(r.distance),
                etaSec: Math.round(
                  profile === "pedestrian" ? r.distance / (1000 / 600) : r.duration,
                ),
              }));
              setRouteOptions(mapped);
              setSelectedRouteIdx(0);
              const best = mapped[0]!;
              setRouteDistanceM(best.distanceM);
              setRouteEtaSec(best.etaSec);
              setRouteBearingDeg(
                Number(bearingDegrees(originLat, originLon, destLat, destLon).toFixed(1)),
              );
              setRouteCoords(best.coordinates);
              return;
            }
          }
        } catch {
          // Fall back to backend/local geodesic route
        }
      }

      try {
        const { httpBase } = getBackendUrls();
        const data = await apiFetch<{
          total_distance_m: number;
          estimated_duration_sec: number;
          initial_bearing_deg: number;
          geometry: { coordinates: [number, number][] };
        }>(`${httpBase}/api/v1/navigation/route`, {
          method: "POST",
          body: JSON.stringify({
            profile_mode: profile,
            default_speed_mps: defaultSpeed,
            waypoints: [
              { latitude: originLat, longitude: originLon },
              { latitude: destLat, longitude: destLon },
            ],
          }),
        });
        setRouteOptions([]);
        setSelectedRouteIdx(0);
        setRouteDistanceM(data.total_distance_m);
        setRouteEtaSec(data.estimated_duration_sec);
        setRouteBearingDeg(data.initial_bearing_deg);
        setRouteCoords(data.geometry.coordinates);
        return;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          setAuthEnabled(true);
          setAuthenticated(false);
          return;
        }
        // Offline fallback if backend is unreachable
      }
      const dist = haversineMeters(originLat, originLon, destLat, destLon);
      setRouteOptions([]);
      setSelectedRouteIdx(0);
      setRouteDistanceM(Math.round(dist));
      setRouteEtaSec(Math.round(dist / defaultSpeed));
      setRouteBearingDeg(
        Number(bearingDegrees(originLat, originLon, destLat, destLon).toFixed(1)),
      );
      setRouteCoords([
        [originLon, originLat],
        [destLon, destLat],
      ]);
    },
    [mapMode],
  );

  useEffect(() => {
    if (!isNavigating || !selectedPlace) return;
    const prev = lastRoutedPosRef.current;
    const now = Date.now();
    if (now - lastRouteAtRef.current < 3000) return;
    if (prev) {
      const movedM = haversineMeters(prev[0], prev[1], rawEntity.latitude, rawEntity.longitude);
      if (movedM < 25) return;
    }
    void calculateRouteTo(
      rawEntity.latitude,
      rawEntity.longitude,
      selectedPlace.coords[0],
      selectedPlace.coords[1],
      navProfile,
    );
  }, [rawEntity.latitude, rawEntity.longitude, isNavigating, selectedPlace, navProfile, calculateRouteTo]);

  const clearRouteAndPin = () => {
    setIsNavigating(false);
    lastRoutedPosRef.current = null;
    setSelectedPlace(null);
    setRouteOptions([]);
    setSelectedRouteIdx(0);
    setRouteCoords(undefined);
    setRouteDistanceM(null);
    setRouteEtaSec(null);
    setRouteBearingDeg(null);
  };

  const handleSelectLocation = (item: SearchLocationItem) => {
    const coords: [number, number] = [item.lon, item.lat];
    setSearchedCenter(coords);
    if (item.isEntity) {
      selectEntity(item.id);
      clearRouteAndPin();
    } else {
      setIsNavigating(false);
      setSelectedPlace({ label: item.label, coords });
      setRouteCoords(undefined);
      setRouteDistanceM(null);
      setRouteEtaSec(null);
      setRouteBearingDeg(null);
      void navigate("/");
    }
  };

  const handleMapClick = ([lng, lat]: [number, number]) => {
    if (pickingOrigin) {
      setReferenceLocation({ label: "Custom Location", lat, lon: lng });
      setSearchedCenter([lng, lat]);
      setPickingOrigin(false);
      return;
    }
    const coords: [number, number] = [lng, lat];
    setSelectedPlace({
      label: `Pinned (${lat.toFixed(4)}, ${lng.toFixed(4)})`,
      coords,
    });
    setIsNavigating(true);
    void calculateRouteTo(rawEntity.latitude, rawEntity.longitude, lng, lat, navProfile);
  };

  const displaySpeed =
    rawEntity.speedMps !== null
      ? speedUnit === "kmh"
        ? Number((rawEntity.speedMps * 3.6).toFixed(1))
        : rawEntity.speedMps
      : null;

  const activeEntity = {
    ...rawEntity,
    telemetry: {
      ...rawEntity.telemetry,
      speed_display: displaySpeed,
    },
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!passcodeInput.trim() || authSubmitting) return;
    setAuthSubmitting(true);
    setAuthError(null);
    try {
      const { httpBase } = getBackendUrls();
      await apiFetch<{ auth_enabled: boolean; authenticated: boolean }>(
        `${httpBase}/api/v1/auth/login`,
        {
          method: "POST",
          body: JSON.stringify({ passcode: passcodeInput }),
        },
      );
      setAuthenticated(true);
      setPasscodeInput("");
    } catch (err) {
      setAuthError(
        err instanceof ApiError && err.status === 401
          ? "Invalid passcode. Please try again."
          : "Unable to sign in. Check backend connection.",
      );
    } finally {
      setAuthSubmitting(false);
    }
  };

  const handleLogout = async () => {
    try {
      const { httpBase } = getBackendUrls();
      await apiFetch(`${httpBase}/api/v1/auth/logout`, { method: "POST" });
    } catch {
      // Ignore network errors on logout
    }
    setAuthenticated(false);
  };

  if (authEnabled && !authenticated) {
    return (
      <div
        style={{
          width: "100vw",
          height: "100dvh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: "1rem",
          background: "var(--bg-canvas)",
          color: "var(--text-primary)",
        }}
      >
        <form
          onSubmit={(e) => void handleLogin(e)}
          aria-label="Sign in"
          style={{
            width: "100%",
            maxWidth: "360px",
            padding: "1.5rem",
            borderRadius: "16px",
            background: "var(--bg-surface)",
            border: "1px solid var(--border-subtle)",
            boxShadow: "0 10px 30px rgba(0,0,0,0.18)",
            display: "flex",
            flexDirection: "column",
            gap: "0.9rem",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
            <Lock size={20} color="var(--accent-primary)" />
            <h1 style={{ margin: 0, fontSize: "1.05rem" }}>GeoTrack Access</h1>
          </div>
          <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)" }}>
            Enter your operator passcode to view live locations and navigation.
          </p>
          <input
            type="password"
            aria-label="Operator passcode"
            placeholder="Passcode"
            autoComplete="current-password"
            value={passcodeInput}
            onChange={(e) => setPasscodeInput(e.target.value)}
            style={{
              padding: "0.6rem 0.75rem",
              borderRadius: "8px",
              border: "1px solid var(--border-subtle)",
              background: "var(--bg-elevated)",
              color: "var(--text-primary)",
              fontSize: "0.9rem",
            }}
          />
          {authError && (
            <div
              role="alert"
              style={{
                fontSize: "0.78rem",
                color: "#d93025",
                background: "rgba(217, 48, 37, 0.1)",
                border: "1px solid rgba(217, 48, 37, 0.3)",
                padding: "0.45rem 0.65rem",
                borderRadius: "8px",
              }}
            >
              {authError}
            </div>
          )}
          <button
            type="submit"
            disabled={authSubmitting || !passcodeInput.trim()}
            style={{
              padding: "0.6rem 1rem",
              borderRadius: "8px",
              border: "none",
              background: "var(--accent-primary)",
              color: "#ffffff",
              fontWeight: 600,
              fontSize: "0.88rem",
              cursor: authSubmitting ? "wait" : "pointer",
            }}
          >
            {authSubmitting ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div style={{ position: "relative", width: "100vw", height: "100dvh", overflow: "hidden" }}>
      <header
        style={{
          position: "absolute",
          top: isMobile ? "0.6rem" : "0.75rem",
          left: isMobile ? "0.6rem" : "0.75rem",
          right: isMobile ? "3.45rem" : "3.5rem",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: isMobile ? "0.4rem" : "0.75rem",
          pointerEvents: "none",
          zIndex: 25,
          flexWrap: isMobile ? "nowrap" : "wrap",
        }}
      >
        <div style={{ pointerEvents: "auto", flex: isMobile ? "1 1 auto" : "0 1 330px", minWidth: 0 }}>
          <SearchBar
            userLat={rawEntity.latitude}
            userLon={rawEntity.longitude}
            onSelectLocation={handleSelectLocation}
          />
        </div>

        <div style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", flexShrink: 0 }}>
          <span
            data-testid="shell-status"
            className="tabular-nums"
            style={{
              pointerEvents: "auto",
              display: "inline-flex",
              alignItems: "center",
              gap: "0.35rem",
              fontSize: isMobile ? "0.7rem" : "0.75rem",
              padding: isMobile ? "0.35rem 0.55rem" : "0.35rem 0.75rem",
              background: "var(--bg-surface)",
              border: "1px solid var(--border-subtle)",
              borderRadius: "999px",
              color: "var(--text-primary)",
              boxShadow: "0 2px 8px rgba(0,0,0,0.16)",
              fontWeight: 500,
              whiteSpace: "nowrap",
            }}
          >
            <span
              aria-hidden="true"
              style={{
                width: "8px",
                height: "8px",
                borderRadius: "999px",
                background: hasLiveDevice ? "#10B981" : "#EF4444",
                display: "inline-block",
              }}
            />
            {isMobile ? (hasLiveDevice ? "Live" : "Off") : hasLiveDevice ? "Connected" : "Disconnected"}
          </span>

          {authEnabled && authenticated && !localBypass && (
            <button
              type="button"
              aria-label="Sign out"
              title="Sign out"
              onClick={() => void handleLogout()}
              style={{
                pointerEvents: "auto",
                display: "inline-flex",
                alignItems: "center",
                gap: "0.3rem",
                fontSize: "0.75rem",
                padding: isMobile ? "0.4rem 0.5rem" : "0.35rem 0.7rem",
                background: "var(--bg-surface)",
                border: "1px solid var(--border-subtle)",
                borderRadius: "999px",
                color: "var(--text-primary)",
                boxShadow: "0 2px 8px rgba(0,0,0,0.16)",
                cursor: "pointer",
                fontWeight: 500,
              }}
            >
              <LogOut size={13} />
              {!isMobile && "Sign out"}
            </button>
          )}
        </div>
      </header>

      <main style={{ width: "100%", height: "100%" }}>
        <Routes>
          <Route
            path="/"
            element={
              <div style={{ position: "relative", width: "100%", height: "100%" }}>
                <MapViewport
                  center={mapCenter}
                  entityPosition={entityPosition}
                  entityHeading={rawEntity.headingDeg}
                  selectedPin={selectedPlace?.coords}
                  routeCoordinates={routeCoords}
                  altRoutes={routeOptions
                    .filter((_, idx) => idx !== selectedRouteIdx)
                    .map((r) => r.coordinates)}
                  pmtilesUrl={pmtilesUrl}
                  onMapClick={handleMapClick}
                  layersOpen={layersOpen}
                  onLayersOpenChange={setLayersOpen}
                  hideLayersButton
                />

                {selectedPlace && (
                  <div
                    style={{
                      position: "absolute",
                      bottom: layersOpen ? "10.6rem" : isMobile ? "4.3rem" : "4.75rem",
                      right: isMobile ? "0.65rem" : "1rem",
                      left: isMobile ? "0.65rem" : "auto",
                      width: isMobile ? "auto" : "320px",
                      maxWidth: "calc(100vw - 1.3rem)",
                      maxHeight: isMobile ? "46vh" : "70vh",
                      overflowY: "auto",
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: "12px",
                      boxShadow: "0 4px 18px rgba(0,0,0,0.18)",
                      padding: isMobile ? "0.7rem" : "0.85rem",
                      zIndex: 18,
                      display: "flex",
                      flexDirection: "column",
                      gap: "0.55rem",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                      <strong style={{ fontSize: "0.9rem", color: "var(--text-primary)" }}>
                        {selectedPlace.label}
                      </strong>
                      <button
                        type="button"
                        onClick={() => {
                          setIsNavigating(true);
                          void calculateRouteTo(
                            rawEntity.latitude,
                            rawEntity.longitude,
                            selectedPlace.coords[0],
                            selectedPlace.coords[1],
                            navProfile,
                          );
                        }}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "0.35rem",
                          padding: "0.4rem 0.75rem",
                          background: "var(--accent-primary)",
                          color: "#ffffff",
                          border: "none",
                          borderRadius: "999px",
                          fontSize: "0.8rem",
                          fontWeight: 600,
                          cursor: "pointer",
                          flexShrink: 0,
                        }}
                      >
                        <Navigation size={14} /> Directions
                      </button>
                    </div>
                    {routeOptions.length > 1 && (
                      <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                        {routeOptions.map((opt, idx) => (
                          <button
                            key={idx}
                            type="button"
                            onClick={() => {
                              setSelectedRouteIdx(idx);
                              setRouteCoords(opt.coordinates);
                              setRouteDistanceM(opt.distanceM);
                              setRouteEtaSec(opt.etaSec);
                            }}
                            style={{
                              padding: "0.25rem 0.55rem",
                              borderRadius: "999px",
                              border: "1px solid var(--border-subtle)",
                              background:
                                idx === selectedRouteIdx
                                  ? "var(--accent-primary)"
                                  : "var(--bg-elevated)",
                              color: idx === selectedRouteIdx ? "#ffffff" : "var(--text-primary)",
                              fontSize: "0.75rem",
                              fontWeight: 600,
                              cursor: "pointer",
                            }}
                          >
                            Route {idx + 1} · {Math.max(1, Math.round(opt.etaSec / 60))} min
                          </button>
                        ))}
                      </div>
                    )}
                    <NavigationPanel
                      profile={navProfile}
                      distanceM={routeDistanceM}
                      etaSec={routeEtaSec}
                      bearingDeg={routeBearingDeg}
                      onProfileChange={(p) => {
                        setNavProfile(p);
                        setIsNavigating(true);
                        void calculateRouteTo(
                          rawEntity.latitude,
                          rawEntity.longitude,
                          selectedPlace.coords[0],
                          selectedPlace.coords[1],
                          p,
                        );
                      }}
                      onClear={clearRouteAndPin}
                    />
                  </div>
                )}

                {showTelemetryPanel && (!isMobile || !selectedPlace) && (
                  isMobile && !mobileTelemetryOpen ? (
                    <button
                      type="button"
                      onClick={() => setMobileTelemetryOpen(true)}
                      style={{
                        position: "absolute",
                        bottom: layersOpen ? "10.6rem" : "4.3rem",
                        left: "0.65rem",
                        padding: "0.45rem 0.75rem",
                        borderRadius: "999px",
                        background: "var(--bg-surface)",
                        border: "1px solid var(--border-subtle)",
                        color: "var(--text-primary)",
                        boxShadow: "0 2px 10px rgba(0,0,0,0.18)",
                        fontSize: "0.76rem",
                        fontWeight: 600,
                        cursor: "pointer",
                        zIndex: 12,
                      }}
                    >
                      Tracker · {rawEntity.latitude.toFixed(3)}°, {rawEntity.longitude.toFixed(3)}°
                    </button>
                  ) : (
                    <div
                      style={{
                        position: "absolute",
                        bottom: layersOpen ? "10.6rem" : isMobile ? "4.3rem" : "4.75rem",
                        left: isMobile ? "0.65rem" : "1rem",
                        right: isMobile ? "0.65rem" : "auto",
                        width: isMobile ? "auto" : "290px",
                        maxWidth: "calc(100vw - 1.3rem)",
                        maxHeight: isMobile ? "46vh" : "70vh",
                        overflowY: "auto",
                        borderRadius: "12px",
                        boxShadow: "0 4px 18px rgba(0,0,0,0.18)",
                        border: "1px solid var(--border-subtle)",
                        background: "var(--bg-surface)",
                        zIndex: 12,
                      }}
                    >
                      {isMobile && (
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "flex-end",
                            padding: "0.35rem 0.5rem 0",
                          }}
                        >
                          <button
                            type="button"
                            onClick={() => setMobileTelemetryOpen(false)}
                            style={{
                              border: "none",
                              background: "transparent",
                              color: "var(--text-muted)",
                              fontSize: "0.75rem",
                              cursor: "pointer",
                            }}
                          >
                            Hide
                          </button>
                        </div>
                      )}
                      <TelemetryPanel
                        entity={activeEntity}
                        pickingOrigin={pickingOrigin}
                        onTogglePickOrigin={() => {
                          setPickingOrigin((prev) => !prev);
                          if (isMobile) setMobileTelemetryOpen(false);
                        }}
                        capabilities={[
                          { field_id: "battery_pct", display_name: "Battery", unit: "%" },
                          {
                            field_id: "speed_display",
                            display_name: "Speed",
                            unit: speedUnit === "kmh" ? "km/h" : "m/s",
                          },
                        ]}
                      />
                    </div>
                  )
                )}
              </div>
            }
          />
          <Route
            path="/entities"
            element={
              <FloatingCard mapCenter={mapCenter} entityPosition={entityPosition} pmtilesUrl={pmtilesUrl}>
                <h2 style={{ margin: 0, fontSize: "1rem", color: "var(--text-primary)" }}>
                  Entity Management
                </h2>
                <p style={{ color: "var(--text-muted)", marginTop: "0.4rem", fontSize: "0.85rem" }}>
                  Active entity: <strong>{rawEntity.entityId}</strong> ({rawEntity.latitude.toFixed(5)},{" "}
                  {rawEntity.longitude.toFixed(5)})
                </p>
              </FloatingCard>
            }
          />
          <Route
            path="/sessions"
            element={
              <div style={{ position: "relative", width: "100%", height: "100%" }}>
                <MapViewport
                  center={mapCenter}
                  entityPosition={entityPosition}
                  pmtilesUrl={pmtilesUrl}
                />
                <div
                  style={{
                    position: "absolute",
                    bottom: "4.75rem",
                    left: "1rem",
                    right: "1rem",
                    borderRadius: "12px",
                    overflow: "hidden",
                    boxShadow: "0 4px 18px rgba(0,0,0,0.18)",
                    border: "1px solid var(--border-subtle)",
                    zIndex: 10,
                  }}
                >
                  <ReplayControls
                    isPlaying={false}
                    speed={1}
                    progressPct={0}
                    onTogglePlay={() => {}}
                    onSpeedChange={() => {}}
                    onScrub={() => {}}
                    onExport={() => {}}
                  />
                </div>
              </div>
            }
          />
          <Route
            path="/maps"
            element={
              <FloatingCard mapCenter={mapCenter} entityPosition={entityPosition} pmtilesUrl={pmtilesUrl}>
                <h2 style={{ margin: 0, fontSize: "1rem", color: "var(--text-primary)" }}>
                  Offline Maps
                </h2>
                <p style={{ color: "var(--text-muted)", marginTop: "0.4rem", fontSize: "0.85rem" }}>
                  Active mode:{" "}
                  {mapMode === "offline_pmtiles"
                    ? `Local PMTiles (${offlinePackageId})`
                    : "OpenStreetMap Online Preview"}
                </p>
              </FloatingCard>
            }
          />
          <Route
            path="/settings"
            element={
              <FloatingCard mapCenter={mapCenter} entityPosition={entityPosition} pmtilesUrl={pmtilesUrl}>
                <SettingsPanel />
              </FloatingCard>
            }
          />
        </Routes>
      </main>

      <nav
        aria-label="Primary"
        style={{
          position: "absolute",
          bottom: layersOpen ? "7.1rem" : "0.85rem",
          left: "50%",
          transform: "translateX(-50%)",
          transition: "bottom 0.2s ease",
          maxWidth: "calc(100vw - 1.5rem)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: "0.45rem",
          padding: "0.4rem 0.55rem",
          background: "var(--bg-surface)",
          border: "1px solid var(--border-subtle)",
          borderRadius: "999px",
          boxShadow: "0 4px 18px rgba(0,0,0,0.18)",
          zIndex: 25,
          overflowX: "auto",
        }}
      >
        <button
          type="button"
          aria-expanded={menuOpen}
          aria-label="Toggle Menu"
          onClick={() => setMenuOpen((prev) => !prev)}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "0.4rem",
            padding: "0.45rem 0.85rem",
            borderRadius: "999px",
            background: menuOpen ? "var(--bg-elevated)" : "var(--accent-primary)",
            color: menuOpen ? "var(--text-primary)" : "#ffffff",
            border: "1px solid var(--border-subtle)",
            fontSize: "0.82rem",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          {menuOpen ? <X size={16} /> : <Menu size={16} />}
          {menuOpen ? "Close" : "Menu"}
        </button>

        {menuOpen && (
          <>
            <NavLink
              to="/"
              style={navLinkStyle}
              onClick={() => {
                setMenuOpen(false);
              }}
            >
              <MapIcon size={16} strokeWidth={2.2} /> Map
            </NavLink>
            <button
              type="button"
              aria-label="Layers"
              onClick={() => {
                setLayersOpen((prev) => !prev);
                setMenuOpen(false);
                void navigate("/");
              }}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.45rem",
                padding: "0.45rem 0.9rem",
                borderRadius: "999px",
                textDecoration: "none",
                fontSize: "0.84rem",
                fontWeight: 600,
                background: layersOpen ? "var(--accent-primary)" : "transparent",
                color: layersOpen ? "#ffffff" : "var(--text-primary)",
                border: "none",
                cursor: "pointer",
              }}
            >
              <Layers size={16} strokeWidth={2.2} /> Layers
            </button>
            <NavLink
              to="/settings"
              style={navLinkStyle}
              onClick={() => {
                setLayersOpen(false);
                setMenuOpen(false);
              }}
            >
              <Settings size={16} strokeWidth={2.2} /> Settings
            </NavLink>
          </>
        )}
      </nav>
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <ShellLayout />
    </BrowserRouter>
  );
}

export default App;
