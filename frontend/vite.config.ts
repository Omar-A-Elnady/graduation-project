/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "Offline Location Tracking & Navigation",
        short_name: "TrackNav",
        theme_color: "#0b0f14",
        background_color: "#0b0f14",
        display: "standalone",
      },
      workbox: {
        navigateFallbackDenylist: [/^\/api/, /^\/ws/, /^\/maps\/tiles/],
      },
    }),
  ],
  test: {
    environment: "jsdom",
  },
});
