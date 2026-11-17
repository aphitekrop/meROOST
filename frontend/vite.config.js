import { defineConfig } from "vite";
import { androidUpdateManifest } from "./buildUpdates.js";
import react from "@vitejs/plugin-react";

// Бэкенд работает только на этом компьютере (127.0.0.1:8000).
// Браузер ходит к нему через фронтенд: запросы на /api/... Vite пересылает
// бэкенду. Поэтому телефону в той же Wi-Fi сети достаточно открыть адрес
// фронтенда (http://192.168.x.x:5173) — бэкенд наружу открывать не нужно.
const BACKEND = process.env.ROOST_BACKEND_URL || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), androidUpdateManifest()],
  server: {
    // Слушаем все сетевые адреса компьютера: и 127.0.0.1, и адрес в Wi-Fi
    host: "0.0.0.0",
    port: 5173,
    // Если порт занят — не переезжать молча на 5174, а сообщить об ошибке.
    strictPort: true,
    proxy: {
      "/api": {
        target: BACKEND,
        changeOrigin: true,
        ws: true, // WebSocket мессенджера тоже идёт через этот адрес
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
