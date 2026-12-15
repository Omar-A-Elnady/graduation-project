import { MapPin, Search, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { haversineMeters } from "../../shared/geo";
import { useSettingsStore } from "../settings/settingsStore";
import { useTrackingStore } from "../tracking/store";

export interface SearchLocationItem {
  id: string;
  label: string;
  subtitle: string;
  lat: number;
  lon: number;
  isEntity?: boolean;
  keywords?: string;
}

const OFFLINE_MAP_POINTS: SearchLocationItem[] = [
  { id: "pt_benisuef", label: "بني سويف", subtitle: "Beni Suef · 29.0661, 31.0994", lat: 29.0661, lon: 31.0994, keywords: "beni suef benisuef بني سويف" },
  { id: "pt_cairo", label: "القاهرة — وسط البلد (التحرير)", subtitle: "Cairo Center · 30.0444, 31.2357", lat: 30.04442, lon: 31.23571, keywords: "cairo tahrir القاهرة التحرير وسط البلد" },
  { id: "pt_nasr", label: "مدينة نصر", subtitle: "Nasr City · 30.0511, 31.3656", lat: 30.0511, lon: 31.3656, keywords: "nasr city مدينة نصر" },
  { id: "pt_maadi", label: "المعادي", subtitle: "Maadi · 29.9602, 31.2569", lat: 29.9602, lon: 31.2569, keywords: "maadi المعادي" },
  { id: "pt_newcairo", label: "القاهرة الجديدة — التجمع", subtitle: "New Cairo · 30.0074, 31.4913", lat: 30.0074, lon: 31.4913, keywords: "new cairo tagamoa القاهرة الجديدة التجمع" },
  { id: "pt_october", label: "6 أكتوبر", subtitle: "6th of October · 29.9285, 30.9188", lat: 29.9285, lon: 30.9188, keywords: "october 6th of october اكتوبر 6 أكتوبر" },
  { id: "pt_giza", label: "الجيزة — الدقي", subtitle: "Giza / Dokki · 30.0385, 31.2119", lat: 30.0385, lon: 31.2119, keywords: "giza dokki الجيزة الدقي" },
  { id: "pt_heliopolis", label: "مصر الجديدة", subtitle: "Heliopolis · 30.091, 31.324", lat: 30.091, lon: 31.324, keywords: "heliopolis مصر الجديدة" },
  { id: "pt_alex", label: "الإسكندرية", subtitle: "Alexandria · 31.2001, 29.9187", lat: 31.2001, lon: 29.9187, keywords: "alexandria الإسكندرية اسكندرية" },
];

interface SearchBarProps {
  userLat?: number;
  userLon?: number;
  onSelectLocation: (item: SearchLocationItem) => void;
}

export function SearchBar({ userLat = 29.0661, userLon = 31.0994, onSelectLocation }: SearchBarProps) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [remoteResults, setRemoteResults] = useState<SearchLocationItem[]>([]);
  const [onlineNotice, setOnlineNotice] = useState<string | null>(null);
  const entities = useTrackingStore((s) => s.entities);
  const mapMode = useSettingsStore((s) => s.mapMode);

  useEffect(() => {
    const q = query.trim();
    if (!open || mapMode !== "osm_online" || q.length < 2) {
      return;
    }

    const controller = new AbortController();
    let timeoutId: ReturnType<typeof setTimeout> | null = null;
    const timer = setTimeout(async () => {
      timeoutId = setTimeout(() => controller.abort(), 4000);
      setOnlineNotice(null);
      const merged: Array<SearchLocationItem & { _distKm: number }> = [];
      const seenLabels = new Set<string>();
      let anySucceeded = false;

      const addResult = (item: SearchLocationItem & { _distKm: number }) => {
        const key = `${item.label.toLowerCase()}_${item.lat.toFixed(3)}_${item.lon.toFixed(3)}`;
        if (!seenLabels.has(key)) {
          seenLabels.add(key);
          merged.push(item);
        }
      };

      const fetchPhoton = async () => {
        try {
          const photonRes = await fetch(
            `https://photon.komoot.io/api/?q=${encodeURIComponent(q)}&lat=${userLat}&lon=${userLon}&limit=6`,
            { signal: controller.signal },
          );
          if (!photonRes.ok) return;
          anySucceeded = true;
          const data = (await photonRes.json()) as {
            features?: Array<{
              geometry: { coordinates: [number, number] };
              properties: {
                osm_id?: number;
                name?: string;
                street?: string;
                city?: string;
                state?: string;
                country?: string;
              };
            }>;
          };
          for (const [idx, f] of (data.features ?? []).entries()) {
            const p = f.properties;
            const lon = f.geometry.coordinates[0];
            const lat = f.geometry.coordinates[1];
            const distKm = haversineMeters(userLat, userLon, lat, lon) / 1000;
            const parts = [p.street, p.city, p.state, p.country].filter(Boolean);
            addResult({
              id: `photon_${p.osm_id ?? idx}_${lon}`,
              label: p.name || parts[0] || q,
              subtitle: `${distKm < 1 ? `${Math.round(distKm * 1000)} m` : `${distKm.toFixed(1)} km`} · ${parts.join(", ") || "OpenStreetMap"}`,
              lon,
              lat,
              _distKm: distKm,
            });
          }
        } catch {
          // Handled via anySucceeded notice
        }
      };

      const fetchNominatim = async () => {
        try {
          const res = await fetch(
            `https://nominatim.openstreetmap.org/search?format=json&limit=6&countrycodes=eg&accept-language=ar,en&q=${encodeURIComponent(q)}`,
            { signal: controller.signal },
          );
          if (!res.ok) return;
          anySucceeded = true;
          const rows = (await res.json()) as Array<{
            place_id: number;
            display_name: string;
            lat: string;
            lon: string;
          }>;
          for (const r of rows) {
            const lat = Number(r.lat);
            const lon = Number(r.lon);
            const distKm = haversineMeters(userLat, userLon, lat, lon) / 1000;
            addResult({
              id: `osm_${r.place_id}`,
              label: r.display_name.split(",")[0] ?? r.display_name,
              subtitle: `${distKm < 1 ? `${Math.round(distKm * 1000)} m` : `${distKm.toFixed(1)} km`} · ${r.display_name}`,
              lat,
              lon,
              _distKm: distKm,
            });
          }
        } catch {
          // Handled via anySucceeded notice
        }
      };

      await Promise.all([fetchNominatim(), fetchPhoton()]);
      if (timeoutId) clearTimeout(timeoutId);
      if (controller.signal.aborted) return;

      if (!anySucceeded) {
        setOnlineNotice("Online place search unavailable; showing offline results.");
      }
      if (merged.length > 0) {
        merged.sort((a, b) => a._distKm - b._distKm);
        setRemoteResults(merged.slice(0, 8));
      }
    }, 280);

    return () => {
      clearTimeout(timer);
      if (timeoutId) clearTimeout(timeoutId);
      controller.abort();
    };
  }, [open, query, mapMode, userLat, userLon]);

  const suggestions = useMemo(() => {
    const entityItems: SearchLocationItem[] = Object.values(entities).map((e) => ({
      id: e.entityId,
      label: e.entityId,
      subtitle: `Tracked Entity · ${e.status}`,
      lat: e.latitude,
      lon: e.longitude,
      isEntity: true,
    }));

    const q = query.trim().toLowerCase();
    if (!q) return [];

    const coordMatch = /^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/.exec(q);
    const coordItem: SearchLocationItem[] = coordMatch
      ? [
          {
            id: "pt_custom_coord",
            label: `Go to ${coordMatch[1]}, ${coordMatch[2]}`,
            subtitle: "Custom Coordinates",
            lat: Number(coordMatch[1]),
            lon: Number(coordMatch[2]),
          },
        ]
      : [];

    const localAll = [...coordItem, ...entityItems, ...OFFLINE_MAP_POINTS];
    const localFiltered = localAll.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.subtitle.toLowerCase().includes(q) ||
        (item.keywords?.toLowerCase().includes(q) ?? false),
    );

    return q.length >= 2 && mapMode === "osm_online"
      ? [...localFiltered, ...remoteResults]
      : localFiltered;
  }, [entities, query, remoteResults, mapMode]);

  return (
    <div style={{ position: "relative", width: "330px", maxWidth: "calc(100vw - 5rem)" }}>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "0.5rem",
          padding: "0.55rem 0.9rem",
          background: "var(--bg-surface)",
          border: "1px solid var(--border-subtle)",
          borderRadius: "999px",
          boxShadow: "0 2px 8px rgba(0,0,0,0.18)",
        }}
      >
        <Search size={17} color="var(--text-muted)" />
        <input
          type="text"
          value={query}
          placeholder="Search place or lat,lon..."
          aria-label="Search locations or entities"
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          style={{
            flex: 1,
            background: "transparent",
            border: "none",
            outline: "none",
            color: "var(--text-primary)",
            fontSize: "0.875rem",
          }}
        />
        {query && (
          <button
            type="button"
            aria-label="Clear search"
            onClick={() => {
              setQuery("");
              setRemoteResults([]);
              setOnlineNotice(null);
            }}
            style={{
              background: "transparent",
              border: "none",
              color: "var(--text-muted)",
              cursor: "pointer",
              display: "flex",
              padding: 0,
            }}
          >
            <X size={15} />
          </button>
        )}
      </div>

      {open && (suggestions.length > 0 || onlineNotice) && (
        <ul
          role="listbox"
          style={{
            position: "absolute",
            top: "calc(100% + 0.4rem)",
            left: 0,
            right: 0,
            margin: 0,
            padding: "0.35rem",
            listStyle: "none",
            background: "var(--bg-surface)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "12px",
            boxShadow: "0 6px 20px rgba(0,0,0,0.18)",
            maxHeight: "250px",
            overflowY: "auto",
            zIndex: 30,
          }}
        >
          {onlineNotice && (
            <li
              style={{
                padding: "0.35rem 0.65rem",
                fontSize: "0.72rem",
                color: "var(--text-muted)",
              }}
            >
              {onlineNotice}
            </li>
          )}
          {suggestions.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => {
                  onSelectLocation(item);
                  setQuery(item.label);
                  setOpen(false);
                }}
                style={{
                  width: "100%",
                  textAlign: "left",
                  display: "flex",
                  alignItems: "center",
                  gap: "0.6rem",
                  padding: "0.5rem 0.65rem",
                  background: "transparent",
                  border: "none",
                  borderRadius: "8px",
                  color: "var(--text-primary)",
                  cursor: "pointer",
                }}
              >
                <MapPin size={16} color={item.isEntity ? "var(--accent-primary)" : "#d93025"} />
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: "0.85rem", fontWeight: 500 }}>{item.label}</div>
                  <div
                    style={{
                      fontSize: "0.72rem",
                      color: "var(--text-muted)",
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {item.subtitle}
                  </div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
