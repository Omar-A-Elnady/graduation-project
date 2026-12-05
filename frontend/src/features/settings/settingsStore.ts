import { create } from "zustand";

export type SpeedUnit = "mps" | "kmh";
export type MapMode = "osm_online" | "offline_pmtiles";
export type ThemeMode = "light" | "dark";

export interface ReferenceLocation {
  label: string;
  lat: number;
  lon: number;
}

interface SettingsState {
  theme: ThemeMode;
  speedUnit: SpeedUnit;
  showTelemetryPanel: boolean;
  staleThresholdSec: number;
  mapMode: MapMode;
  offlinePackageId: string;
  referenceLocation: ReferenceLocation;
  setTheme: (theme: ThemeMode) => void;
  setSpeedUnit: (unit: SpeedUnit) => void;
  setShowTelemetryPanel: (show: boolean) => void;
  setStaleThresholdSec: (sec: number) => void;
  setMapMode: (mode: MapMode) => void;
  setOfflinePackageId: (id: string) => void;
  setReferenceLocation: (loc: ReferenceLocation) => void;
}

const STORAGE_KEY = "tnp_settings_v1";

function loadInitial(): Partial<SettingsState> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Partial<SettingsState>) : {};
  } catch {
    return {};
  }
}

function applyTheme(theme: ThemeMode) {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
}

function saveSettings(state: SettingsState) {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        theme: state.theme,
        speedUnit: state.speedUnit,
        showTelemetryPanel: state.showTelemetryPanel,
        staleThresholdSec: state.staleThresholdSec,
        mapMode: state.mapMode,
        offlinePackageId: state.offlinePackageId,
        referenceLocation: state.referenceLocation,
      }),
    );
  } catch {
    // Ignore storage errors
  }
}

const initial = loadInitial();
const initialTheme: ThemeMode = initial.theme ?? "light";
applyTheme(initialTheme);

export const useSettingsStore = create<SettingsState>((set, get) => ({
  theme: initialTheme,
  speedUnit: initial.speedUnit ?? "mps",
  showTelemetryPanel: initial.showTelemetryPanel ?? true,
  staleThresholdSec: initial.staleThresholdSec ?? 10,
  mapMode: initial.mapMode ?? "osm_online",
  offlinePackageId: initial.offlinePackageId ?? "region_test",
  referenceLocation: initial.referenceLocation ?? {
    label: "بني سويف (Beni Suef)",
    lat: 29.0661,
    lon: 31.0994,
  },
  setTheme: (theme) => {
    applyTheme(theme);
    set({ theme });
    saveSettings(get());
  },
  setSpeedUnit: (speedUnit) => {
    set({ speedUnit });
    saveSettings(get());
  },
  setShowTelemetryPanel: (showTelemetryPanel) => {
    set({ showTelemetryPanel });
    saveSettings(get());
  },
  setStaleThresholdSec: (staleThresholdSec) => {
    set({ staleThresholdSec: Math.max(1, staleThresholdSec) });
    saveSettings(get());
  },
  setMapMode: (mapMode) => {
    set({ mapMode });
    saveSettings(get());
  },
  setOfflinePackageId: (offlinePackageId) => {
    set({ offlinePackageId });
    saveSettings(get());
  },
  setReferenceLocation: (referenceLocation) => {
    set({ referenceLocation });
    saveSettings(get());
  },
}));
