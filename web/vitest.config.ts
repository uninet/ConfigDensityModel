import path from "path"
import { fileURLToPath } from "url"
import { defineConfig } from "vitest/config"

const rootDir = path.dirname(fileURLToPath(import.meta.url))

// t20 / R4-20 单元测试基建。alias 与 vite.config.ts / tsconfig.app.json 保持一致（@ → src）。
export default defineConfig({
  resolve: { alias: { "@": path.resolve(rootDir, "./src") } },
  test: {
    environment: "node",
    globals: false,
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
  },
})
