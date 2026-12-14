import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: {
    assetsInlineLimit(filePath) {
      if (/\.(woff2?|ttf|otf|eot)$/i.test(filePath)) return false;
      return undefined;
    },
  },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8765",
      "/health": "http://127.0.0.1:8765",
    },
  },
});
