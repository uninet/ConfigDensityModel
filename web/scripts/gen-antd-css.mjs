/**
 * 烘焙 antd 静态样式（zeroRuntime 模式的配套 CSS）。
 *
 * 为什么需要：DensityPick 是「预渲染 328 页 + hydrateRoot 就地接管」架构，
 * antd 运行时 CSS-in-JS 注入会造成首屏 FOUC 并干扰水合对齐。方案：
 *   - 主题真源：src/lib/antd-theme.ts（墨线 Ink Rule → antd Token）
 *   - 本脚本用 vite.ssrLoadModule 加载同一份主题，走
 *     @ant-design/static-style-extract 把完整组件样式烘成静态 CSS
 *   - 应用侧 ConfigProvider theme={antdTheme}（含 zeroRuntime:true,
 *     cssVar.key:"ink", hashed:false），类名作用域与烘焙产物严格一致
 *
 * 产物：src/styles/antd/antd-ink.css，由 src/main.tsx 静态引入。
 * 主题变更后重跑：npm run gen:antd-css
 */
import fs from "node:fs/promises"
import path from "node:path"
import { fileURLToPath } from "node:url"
import { createServer } from "vite"
import React from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { extractStyle } from "@ant-design/static-style-extract"
import { ConfigProvider } from "antd"

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
const OUT = path.join(ROOT, "src/styles/antd/antd-ink.css")

// 本项目实际使用的 antd 组件面（新增组件时同步补充，避免样式缺失）
const INCLUDES = [
  "Button", "Input", "Select", "Tabs", "Collapse", "Tag", "Table",
  "Tooltip", "Checkbox", "Typography", "Pagination", "Spin", "Empty",
]

const vite = await createServer({
  root: ROOT,
  server: { middlewareMode: true, hmr: false },
  appType: "custom",
  logLevel: "error",
})
let antdTheme
try {
  antdTheme = (await vite.ssrLoadModule("/src/lib/antd-theme.ts")).antdTheme
  if (!antdTheme || typeof antdTheme !== "object") {
    throw new Error("antd-theme.ts 未导出 antdTheme")
  }
} finally {
  await vite.close()
}

// 烘焙时必须关掉 zeroRuntime：让 cssinjs 完整产出组件样式再被 extractStyle 收集；
// 应用运行时才用 zeroRuntime（样式来自本脚本产物，不再运行时生成）。
const bakeTheme = { ...antdTheme, zeroRuntime: false }

const css = extractStyle({
  includes: INCLUDES,
  customTheme: (node) =>
    React.createElement(ConfigProvider, { theme: bakeTheme }, node),
})

// 层级策略：包裹进 @layer antd（首个出现的 layer，序位在 Tailwind theme/base/components/utilities 之前）：
// antd 压过 Tailwind preflight(base)，页面 Tailwind 工具类(utilities)仍可覆盖 antd 默认样式。
await fs.mkdir(path.dirname(OUT), { recursive: true })
await fs.writeFile(OUT, `@layer antd {
${css}
}
`)
console.log(`gen-antd-css: ${INCLUDES.length} 组件 → ${OUT} (${(css.length / 1024).toFixed(0)} KB)`)
