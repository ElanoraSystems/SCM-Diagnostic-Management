import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The browser talks to one origin; /api is proxied to Django so session cookies and CSRF work.
export default defineConfig({
  plugins: [react()],
  // changeOrigin must stay false: the browser's Host header has to reach Django unchanged or its CSRF origin check fails.
  server: { port: 5173, proxy: { "/api": { target: "http://localhost:8000", changeOrigin: false } } },
});
