import { useCallback, useEffect, useState } from "react"

/**
 * CF-13 日间/夜间主题：与原型 site.js 及 index.html 首绘前引导脚本同一套契约。
 *
 * - localStorage 键固定 `cdm:theme`，只认 `"light"` 为浅色；其余值/未设置都是深色。
 * - 浅色写 `documentElement[data-theme="light"]`；深色**移除**该属性（不写 "dark"），
 *   这样 html:root 的深色 token 生效，且与 index.html 的同步引导脚本逐字一致。
 * - 颜色本身全部由 design.css 的 token 提供，本模块不定义任何色值；图表 SVG 同样
 *   用 CSS 变量填充，切主题不需要重绘任何数据图形。
 *
 * SSR 安全：服务端没有 document/localStorage，`readTheme()` 返回 "dark"；客户端首帧
 * 也从 "dark" 起，effect 里再读真实值校正。视觉正确性不依赖这个 state —— 引导脚本
 * 已在首绘前设好 html 属性，CSS 属性选择器天然给出正确配色。
 */
export type Theme = "light" | "dark"
export const THEME_KEY = "cdm:theme"

export function readTheme(): Theme {
  if (typeof document === "undefined") return "dark"
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark"
}

export function applyTheme(theme: Theme, persist = true): void {
  if (typeof document === "undefined") return
  if (theme === "light") document.documentElement.setAttribute("data-theme", "light")
  else document.documentElement.removeAttribute("data-theme")
  if (persist) {
    try {
      localStorage.setItem(THEME_KEY, theme)
    } catch {
      // 隐私模式 / 存储配额满：内存态仍正确，不打断交互。
    }
  }
}

export function useTheme(): { theme: Theme; toggleTheme: () => void } {
  const [theme, setTheme] = useState<Theme>("dark")

  // 引导脚本已经把 html 属性设好，这里只把真实值同步给按钮的 aria-label/title。
  useEffect(() => {
    setTheme(readTheme())
  }, [])

  const toggleTheme = useCallback(() => {
    const next: Theme = readTheme() === "light" ? "dark" : "light"
    applyTheme(next)
    setTheme(next)
  }, [])

  return { theme, toggleTheme }
}
