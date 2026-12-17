import { useSettingsStore } from "./settingsStore";

export function SettingsPanel() {
  const {
    theme,
    speedUnit,
    staleThresholdSec,
    mapMode,
    offlinePackageId,
    setTheme,
    setSpeedUnit,
    setStaleThresholdSec,
    setMapMode,
    setOfflinePackageId,
  } = useSettingsStore();

  return (
    <section
      aria-label="Settings"
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "0.9rem",
        color: "var(--text-primary)",
        fontSize: "0.85rem",
      }}
    >
      <h2 style={{ margin: 0, fontSize: "1rem" }}>Settings</h2>

      <label style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
        <span style={{ color: "var(--text-muted)" }}>Appearance (Theme)</span>
        <select
          aria-label="Appearance"
          value={theme}
          onChange={(e) => setTheme(e.target.value as "light" | "dark")}
          style={{
            padding: "0.45rem",
            background: "var(--bg-elevated)",
            color: "var(--text-primary)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "6px",
          }}
        >
          <option value="light">Light Mode</option>
          <option value="dark">Dark Mode</option>
        </select>
      </label>

      <label style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
        <span style={{ color: "var(--text-muted)" }}>Map Source Mode</span>
        <select
          aria-label="Map Source Mode"
          value={mapMode}
          onChange={(e) => setMapMode(e.target.value as "osm_online" | "offline_pmtiles")}
          style={{
            padding: "0.45rem",
            background: "var(--bg-elevated)",
            color: "var(--text-primary)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "6px",
          }}
        >
          <option value="osm_online">OpenStreetMap (Online Preview)</option>
          <option value="offline_pmtiles">Local Offline PMTiles</option>
        </select>
      </label>

      {mapMode === "offline_pmtiles" && (
        <label style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
          <span style={{ color: "var(--text-muted)" }}>Offline Map Package ID</span>
          <input
            type="text"
            value={offlinePackageId}
            onChange={(e) => setOfflinePackageId(e.target.value)}
            style={{
              padding: "0.45rem",
              background: "var(--bg-elevated)",
              color: "var(--text-primary)",
              border: "1px solid var(--border-subtle)",
              borderRadius: "6px",
            }}
          />
        </label>
      )}

      <label style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
        <span style={{ color: "var(--text-muted)" }}>Speed Unit</span>
        <select
          aria-label="Speed Unit"
          value={speedUnit}
          onChange={(e) => setSpeedUnit(e.target.value as "mps" | "kmh")}
          style={{
            padding: "0.45rem",
            background: "var(--bg-elevated)",
            color: "var(--text-primary)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "6px",
          }}
        >
          <option value="mps">Meters / sec (m/s)</option>
          <option value="kmh">Kilometers / hour (km/h)</option>
        </select>
      </label>

      <label style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
        <span style={{ color: "var(--text-muted)" }}>Stale Data Threshold (seconds)</span>
        <input
          type="number"
          min={1}
          max={300}
          value={staleThresholdSec}
          onChange={(e) => setStaleThresholdSec(Number(e.target.value) || 10)}
          className="tabular-nums"
          style={{
            padding: "0.45rem",
            background: "var(--bg-elevated)",
            color: "var(--text-primary)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "6px",
          }}
        />
      </label>

      <div
        style={{
          marginTop: "0.35rem",
          paddingTop: "0.75rem",
          borderTop: "1px solid var(--border-subtle)",
          display: "flex",
          flexDirection: "column",
          gap: "0.35rem",
          fontSize: "0.78rem",
          color: "var(--text-muted)",
        }}
      >
        <div style={{ fontWeight: 700, color: "var(--text-primary)", fontSize: "0.82rem" }}>
          Map Sources
        </div>
        <div>• OpenStreetMap (Standard map tiles)</div>
        <div>• Esri ArcGIS (Satellite, Hybrid, Topographic, Navigation)</div>
      </div>
    </section>
  );
}
