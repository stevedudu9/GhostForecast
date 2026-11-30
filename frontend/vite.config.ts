import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode, command }) => {
  const env = loadEnv(mode, ".", "GHOSTFORECAST_");
  const localCustom = command === "serve" && env.GHOSTFORECAST_CUSTOM === "1";
  const liveBuild = command === "build" && env.GHOSTFORECAST_LIVE_BUILD === "1";

  return {
    plugins: [react(), tailwindcss()],
    define: { "import.meta.env.VITE_GHOSTFORECAST_CUSTOM": JSON.stringify(localCustom || liveBuild) },
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      proxy: {
        ...(localCustom ? { "/api/v1/custom": "http://127.0.0.1:8001" } : {}),
        "/api": env.GHOSTFORECAST_API_TARGET || "http://127.0.0.1:8000",
      },
    },
  };
});
