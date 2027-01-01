import path from "path"
import { fileURLToPath } from "url"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"

const rootDir = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(rootDir, "./src") } },
  build: {
    // 预渲染脚本要靠这份清单把「每个路由自己的 chunk」写进对应页面的 <head>。
    // 不开的话只能靠文件名猜（series-index-*.js），一旦 Vite 改命名就静默失效。
    manifest: true,
    // Vite 8 底层为 Rolldown：rolldownOptions 为现行 API（rollupOptions 已废弃）
    // PD-P2-02a：配合前端 t18 的六页 React.lazy，把 React 运行时拆成独立 vendor chunk
    rolldownOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/react") || id.includes("node_modules/scheduler")) {
            return "react-vendor"
          }
          return null
        },
      },
    },
  },
})
