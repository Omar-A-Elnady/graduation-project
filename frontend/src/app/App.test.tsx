import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

vi.mock("../shared/ws/liveClient", () => ({
  createLiveWsClient: () => ({ close: vi.fn() }),
}));

vi.mock("maplibre-gl", () => ({
  addProtocol: vi.fn(),
  setWorkerUrl: vi.fn(),
  LngLatBounds: class {
    extend = vi.fn();
  },
  NavigationControl: class {},
  Marker: class {
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
  },
  Map: class {
    addControl = vi.fn();
    flyTo = vi.fn();
    remove = vi.fn();
  },
}));

describe("App shell", () => {
  const originalFetch = globalThis.fetch;

  afterEach(() => {
    cleanup();
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("renders Google Maps-style search bar, bottom nav, and status without drone assumptions", () => {
    render(<App />);

    expect(screen.getByLabelText(/search locations or entities/i)).toBeTruthy();
    expect(screen.getByRole("navigation", { name: "Primary" })).toBeTruthy();
    expect(screen.getByTestId("shell-status").textContent).toMatch(/Connected|Disconnected/);
    expect(document.body.textContent?.toLowerCase()).not.toContain("drone");
    expect(document.body.textContent?.toLowerCase()).not.toContain("offline location");
  });

  it("prompts for passcode when auth is enabled and unlocks after login", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/status")) {
        return {
          ok: true,
          json: async () => ({ auth_enabled: true, authenticated: false }),
        } as Response;
      }
      if (url.endsWith("/api/v1/auth/login")) {
        return {
          ok: true,
          json: async () => ({ auth_enabled: true, authenticated: true }),
        } as Response;
      }
      return { ok: false, status: 404, text: async () => "Not found" } as Response;
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    render(<App />);

    const input = await screen.findByLabelText("Operator passcode");
    fireEvent.change(input, { target: { value: "my-passcode" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByLabelText(/search locations or entities/i)).toBeTruthy();
      expect(screen.getByRole("button", { name: "Sign out" })).toBeTruthy();
    });
  });
});
