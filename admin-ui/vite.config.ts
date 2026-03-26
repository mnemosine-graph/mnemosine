/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/admin/",
  server: {
    proxy: {
      "/graphs": "http://localhost:8000",
      "/health": "http://localhost:8000",
      "/api-keys": "http://localhost:8000",
      "/role-bindings": "http://localhost:8000",
      "/auth": "http://localhost:8000",
      "/me": "http://localhost:8000",
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/test-setup.ts",
  },
});
