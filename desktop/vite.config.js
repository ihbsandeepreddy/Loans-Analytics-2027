import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base "./" so the built app loads from any path. `npm run dev` proxies /api to the local
// engine started with: python -m lekha desktop --no-browser --token dev
// (then run Vite with VITE_LEKHA_TOKEN=dev).
export default defineConfig({
  base: "./",
  plugins: [react()],
  build: { outDir: "dist" },
  server: { proxy: { "/api": { target: "http://127.0.0.1:8502", changeOrigin: true } } },
});
