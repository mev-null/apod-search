import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The page calls /v1/... on its own origin. In development Vite forwards it to the API;
// in production nginx (or CloudFront) does.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/v1": process.env.API_PROXY_TARGET ?? "http://localhost:8000" },
  },
});
