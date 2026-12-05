export type NavProfileMode = "aerial_direct" | "road_vehicle" | "pedestrian";

interface NavigationPanelProps {
  profile: NavProfileMode;
  distanceM: number | null;
  etaSec: number | null;
  bearingDeg: number | null;
  onProfileChange: (mode: NavProfileMode) => void;
  onClear: () => void;
}

function formatDistance(meters: number): string {
  if (meters >= 1000) return `${(meters / 1000).toFixed(1)} km`;
  return `${Math.round(meters)} m`;
}

function formatEta(seconds: number): string {
  const totalMin = Math.round(seconds / 60);
  if (totalMin < 1) return "< 1 min";
  if (totalMin < 60) return `${totalMin} min`;
  const hrs = Math.floor(totalMin / 60);
  const mins = totalMin % 60;
  return mins > 0 ? `${hrs} hr ${mins} min` : `${hrs} hr`;
}

export function NavigationPanel({
  profile,
  distanceM,
  etaSec,
  bearingDeg,
  onProfileChange,
  onClear,
}: NavigationPanelProps) {
  return (
    <section
      aria-label="Navigation Panel"
      style={{
        padding: "0.75rem",
        background: "var(--bg-surface)",
        border: "1px solid var(--border-subtle)",
        borderRadius: "8px",
        display: "flex",
        flexDirection: "column",
        gap: "0.75rem",
      }}
    >
      <label style={{ display: "flex", flexDirection: "column", gap: "0.3rem", fontSize: "0.8rem" }}>
        <span style={{ color: "var(--text-muted)" }}>Travel Mode</span>
        <select
          value={profile}
          onChange={(e) => onProfileChange(e.target.value as NavProfileMode)}
          style={{
            padding: "0.4rem",
            background: "var(--bg-elevated)",
            color: "var(--text-primary)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "6px",
          }}
        >
          <option value="road_vehicle">Driving (Car)</option>
          <option value="pedestrian">Walking</option>
          <option value="aerial_direct">Direct / Air</option>
        </select>
      </label>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "0.5rem" }}>
        <div>
          <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>DISTANCE</div>
          <div className="tabular-nums" style={{ fontWeight: 600 }}>
            {distanceM !== null ? formatDistance(distanceM) : "N/A"}
          </div>
        </div>
        <div>
          <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>ARRIVES IN</div>
          <div className="tabular-nums" style={{ fontWeight: 600, color: "var(--accent-primary)" }}>
            {etaSec !== null ? formatEta(etaSec) : "N/A"}
          </div>
        </div>
        <div>
          <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>BEARING</div>
          <div className="tabular-nums">{bearingDeg !== null ? `${bearingDeg.toFixed(1)}°` : "N/A"}</div>
        </div>
      </div>

      <button
        type="button"
        onClick={onClear}
        style={{
          padding: "0.35rem 0.6rem",
          background: "var(--bg-elevated)",
          color: "var(--text-primary)",
          border: "1px solid var(--border-subtle)",
          borderRadius: "6px",
          cursor: "pointer",
        }}
      >
        Clear Route
      </button>
    </section>
  );
}
