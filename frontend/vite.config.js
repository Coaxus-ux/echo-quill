import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";

// FastAPI serves dist/ on :8765. `npm run dev` proxies the API to it.
// Tailwind is only here for the animation components (see app.css).
export default defineConfig({
  plugins: [tailwindcss(), svelte()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8765" } },
  build: { outDir: "dist", emptyOutDir: true },
});
