import { defineConfig } from "vite";

// In development the Python backend runs on :8000 and Vite proxies the API and WebSockets to it.
const backend = process.env.LIFESYNTH_BACKEND || "http://127.0.0.1:8000";

export default defineConfig({
  base: "./", // relative asset paths, so the build also works from GitHub Pages or any sub-folder
  server: {
    port: 5173,
    proxy: {
      "/api": { target: backend, changeOrigin: true },
      "/ws": { target: backend.replace(/^http/, "ws"), ws: true },
    },
  },
  build: {
    outDir: "dist",
    chunkSizeWarningLimit: 1200,
  },
});
