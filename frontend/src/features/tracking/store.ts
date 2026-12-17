import { create } from "zustand";
import type { WsStatus } from "../../shared/ws/liveClient";

export interface LiveEntityState {
  entityId: string;
  latitude: number;
  longitude: number;
  altitude: number | null;
  headingDeg: number | null;
  speedMps: number | null;
  status: "LIVE" | "STALE" | "OFFLINE";
  timestamp: string;
  telemetry: Record<string, number | string | boolean | null>;
}

interface TrackingStore {
  wsStatus: WsStatus;
  selectedEntityId: string | null;
  entities: Record<string, LiveEntityState>;
  setWsStatus: (status: WsStatus) => void;
  selectEntity: (entityId: string | null) => void;
  upsertPosition: (state: LiveEntityState) => void;
  updateStatus: (entityId: string, status: LiveEntityState["status"]) => void;
}

export const useTrackingStore = create<TrackingStore>((set) => ({
  wsStatus: "DISCONNECTED",
  selectedEntityId: null,
  entities: {},
  setWsStatus: (wsStatus) => set({ wsStatus }),
  selectEntity: (selectedEntityId) => set({ selectedEntityId }),
  upsertPosition: (entity) =>
    set((prev) => ({
      entities: { ...prev.entities, [entity.entityId]: entity },
    })),
  updateStatus: (entityId, status) =>
    set((prev) => {
      const existing = prev.entities[entityId];
      if (!existing || existing.status === status) return prev;
      return {
        entities: {
          ...prev.entities,
          [entityId]: { ...existing, status },
        },
      };
    }),
}));
