import { Pause, Play } from "lucide-react";

interface ReplayControlsProps {
  isPlaying: boolean;
  speed: 1 | 2 | 5 | 10;
  progressPct: number;
  onTogglePlay: () => void;
  onSpeedChange: (speed: 1 | 2 | 5 | 10) => void;
  onScrub: (pct: number) => void;
  onExport: (format: "gpx" | "geojson") => void;
}

export function ReplayControls({
  isPlaying,
  speed,
  progressPct,
  onTogglePlay,
  onSpeedChange,
  onScrub,
  onExport,
}: ReplayControlsProps) {
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: "0.75rem",
        padding: "0.6rem 1rem",
        background: "var(--bg-surface)",
        borderTop: "1px solid var(--border-subtle)",
      }}
    >
      <button
        type="button"
        onClick={onTogglePlay}
        aria-label={isPlaying ? "Pause" : "Play"}
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: "0.3rem",
          padding: "0.35rem 0.7rem",
          background: "var(--accent-primary)",
          color: "#fff",
          border: "none",
          cursor: "pointer",
        }}
      >
        {isPlaying ? <Pause size={16} /> : <Play size={16} />}
        {isPlaying ? "Pause" : "Play"}
      </button>

      <input
        type="range"
        min={0}
        max={100}
        value={progressPct}
        aria-label="Replay Timeline"
        onChange={(e) => onScrub(Number(e.target.value))}
        style={{ flex: 1 }}
      />

      <div style={{ display: "flex", gap: "0.25rem" }}>
        {([1, 2, 5, 10] as const).map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => onSpeedChange(s)}
            className="tabular-nums"
            style={{
              padding: "0.25rem 0.5rem",
              background: speed === s ? "var(--bg-elevated)" : "transparent",
              color: "var(--text-primary)",
              border: "1px solid var(--border-subtle)",
              cursor: "pointer",
            }}
          >
            {s}x
          </button>
        ))}
      </div>

      <button
        type="button"
        onClick={() => onExport("gpx")}
        style={{
          padding: "0.3rem 0.6rem",
          background: "var(--bg-elevated)",
          color: "var(--text-primary)",
          border: "1px solid var(--border-subtle)",
          cursor: "pointer",
        }}
      >
        GPX
      </button>
      <button
        type="button"
        onClick={() => onExport("geojson")}
        style={{
          padding: "0.3rem 0.6rem",
          background: "var(--bg-elevated)",
          color: "var(--text-primary)",
          border: "1px solid var(--border-subtle)",
          cursor: "pointer",
        }}
      >
        GeoJSON
      </button>
    </div>
  );
}
