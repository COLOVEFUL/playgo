import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      // 保留开发页面的 Host，让后端能按实际页面地址校验退出请求的 Origin。
      "/api": { target: "http://127.0.0.1:8900", changeOrigin: false },
      "/ws": { target: "ws://127.0.0.1:8900", changeOrigin: false, ws: true },
    },
  },
  build: { outDir: "dist", sourcemap: false },
});
