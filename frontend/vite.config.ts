import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Interview note:
// - Local dev & Docker Nginx serve from `/`, while GitHub Pages project sites
//   serve from `/IIOT-Predictive-Maintenance-Platform/` via VITE_BASE_PATH.
export default defineConfig({
  base: process.env.VITE_BASE_PATH ?? "/",
  plugins: [react(), tailwindcss()],
  build: {
    chunkSizeWarningLimit: 600,
    // Split heavy vendor libs so the dashboard shell loads without one 1.2 MB bundle.
    rollupOptions: {
      output: {
        manualChunks(id: string) {
          if (!id.includes("node_modules")) return undefined;
          if (id.includes("three")) return "three";
          if (id.includes("recharts") || id.includes("d3-")) return "charts";
          if (id.includes("react")) return "react";
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      "/ws": {
        target: "ws://127.0.0.1:8000",
        ws: true,
      },
    },
  },
});
