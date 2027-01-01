import { useTheme } from "@/lib/use-theme"

/**
 * CF-13 顶栏日间/夜间按钮：月亮/太阳两套 SVG + 两段文案同时在 DOM 里，
 * 只靠 html[data-theme] 的 CSS 显隐切换——切换时 React 不改图标 DOM，
 * 零 SVG 重绘，且首绘前引导脚本设定的主题立刻反映到按钮上（无 flash）。
 *
 * React state 只用于 aria-label/title（对读屏准确），首帧固定为暗态文案，
 * effect 里再按 documentElement 的真实值校正；这不产生可见的样式抖动。
 */
const MOON = (
  <svg
    className="icon-moon"
    width="17"
    height="17"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
  </svg>
)

const SUN = (
  <svg
    className="icon-sun"
    width="17"
    height="17"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    aria-hidden="true"
    focusable="false"
  >
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </svg>
)

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme()
  const label = theme === "light" ? "切换到夜间模式" : "切换到日间模式"

  return (
    <button
      type="button"
      className="theme-toggle"
      aria-label={label}
      title={label}
      onClick={toggleTheme}
    >
      {MOON}
      {SUN}
      <span className="theme-label-night">夜间</span>
      <span className="theme-label-day">日间</span>
    </button>
  )
}
