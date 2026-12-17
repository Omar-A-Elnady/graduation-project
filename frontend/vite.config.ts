/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig, type ProxyOptions } from "vite";
import { VitePWA } from "vite-plugin-pwa";

const configureForwardedHeaders: ProxyOptions["configure"] = (proxy) => {
  proxy.on("proxyReq", (proxyReq, req) => {
    proxyReq.setHeader("x-forwarded-for", req.socket.remoteAddress ?? "");
    proxyReq.setHeader("x-forwarded-host", req.headers.host ?? "");
  });
  proxy.on("proxyReqWs", (proxyReq, req) => {
    proxyReq.setHeader("x-forwarded-for", req.socket.remoteAddress ?? "");
    proxyReq.setHeader("x-forwarded-host", req.headers.host ?? "");
  });
};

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
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        configure: configureForwardedHeaders,
      },
      "/ws": {
        target: "ws://127.0.0.1:8000",
        ws: true,
        configure: configureForwardedHeaders,
      },
      "/maps/tiles": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        configure: configureForwardedHeaders,
      },
    },
  },
  test: {
    environment: "jsdom",
  },
});
