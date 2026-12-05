import { Crosshair } from "lucide-react";
import type { LiveEntityState } from "../tracking/store";

export interface TelemetryCapabilityItem {
  field_id: string;
  display_name: string;
  unit: string | null;
  decimals?: number;
}

interface TelemetryPanelProps {
  entity: LiveEntityState | null;
  capabilities: TelemetryCapabilityItem[];
  pickingOrigin?: boolean;
  onTogglePickOrigin?: () => void;
}

export function TelemetryPanel({
  entity,
  capabilities,
  pickingOrigin = false,
  onTogglePickOrigin,
}: TelemetryPanelProps) {
  if (!entity) {
    return (
      <aside style={{ padding: "1rem", borderLeft: "1px solid var(--border-subtle)", background: "var(--bg-surface)" }}>
        <p style={{ margin: 0, color: "var(--text-muted)", fontSize: "0.875rem" }}>
          Select an entity to inspect live telemetry.
        </p>
      </aside>
    );
  }

  return (
    <aside
      aria-label="Telemetry Panel"
      style={{
        padding: "1rem",
        borderLeft: "1px solid var(--border-subtle)",
        background: "var(--bg-surface)",
        display: "flex",
        flexDirection: "column",
        gap: "0.75rem",
      }}
    >
      <div style={{ display: "flex", justifyContent: "flex-end", alignItems: "center" }}>
        <span
          className="tabular-nums"
          style={{
            fontSize: "0.75rem",
            padding: "0.15rem 0.45rem",
            border: "1px solid var(--border-subtle)",
            borderRadius: "4px",
            color:
              entity.status === "LIVE"
                ? "var(--status-live)"
                : entity.status === "STALE"
                  ? "var(--status-stale)"
                  : "var(--status-offline)",
          }}
        >
          {entity.status}
        </span>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: "0.5rem",
          padding: "0.6rem",
          background: "var(--bg-elevated)",
          border: "1px solid var(--border-subtle)",
        }}
      >
        <div>
          <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>LAT</div>
          <div className="tabular-nums">{entity.latitude.toFixed(6)}°</div>
        </div>
        <div>
          <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>LON</div>
          <div className="tabular-nums">{entity.longitude.toFixed(6)}°</div>
        </div>
      </div>

      {capabilities.length > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5rem" }}>
          {capabilities.map((cap) => {
            const raw = entity.telemetry[cap.field_id];
            const formatted =
              raw === null || raw === undefined
                ? "N/A"
                : typeof raw === "number" && cap.decimals !== undefined
                  ? raw.toFixed(cap.decimals)
                  : String(raw);
            return (
              <div
                key={cap.field_id}
                style={{
                  padding: "0.5rem 0.6rem",
                  background: "var(--bg-elevated)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>{cap.display_name}</div>
                <div className="tabular-nums" style={{ fontSize: "0.95rem", marginTop: "0.15rem" }}>
                  {formatted}
                  {formatted !== "N/A" && cap.unit ? ` ${cap.unit}` : ""}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {onTogglePickOrigin && (
        <button
          type="button"
          onClick={onTogglePickOrigin}
          style={{
            width: "100%",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: "0.45rem",
            fontSize: "0.84rem",
            padding: "0.55rem 0.9rem",
            borderRadius: "8px",
            border: "none",
            background: pickingOrigin ? "#d93025" : "var(--accent-primary)",
            color: "#ffffff",
            boxShadow: "0 2px 6px rgba(0,0,0,0.18)",
            cursor: "pointer",
            fontWeight: 600,
          }}
        >
          <Crosshair size={16} />
          {pickingOrigin ? "Tap Anywhere on Map..." : "Set My Location"}
        </button>
      )}
    </aside>
  );
}
