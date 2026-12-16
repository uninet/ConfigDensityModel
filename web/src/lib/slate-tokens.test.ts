import { describe, it, expect } from "vitest"
import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { createHash } from "node:crypto"

/**
 * 「墨线 Ink Rule」必须真正落地到用户访问的 React SPA（app/）。
 * 以源码文本断言 @import 链与 token 桥接存在，核对两份 CSS 的 sha256 为当前设计真源值，
 * 并断言改版新增的关键 token（刊物留白 / 行宽 / 拉开的字阶 / 动效）已落地，
 * 使门禁在改版语义下仍有实际价值。
 * （计算样式与对比度由浏览器 E2E / 独立验收覆盖；此处是单元层可复跑的静态门禁。）
 */
const root = resolve(__dirname, "..")
const read = (p: string) => readFileSync(resolve(root, p), "utf8")

describe("墨线 Ink Rule 落地 React SPA", () => {
  const indexCss = read("index.css")
  const tokens = read("styles/slate/tokens.css")
  const components = read("styles/slate/components.css")

  it("index.css 顶部按顺序 @import tokens.css 与 components.css（且位于 tailwind 之前）", () => {
    const t = indexCss.indexOf('@import "./styles/slate/tokens.css"')
    const c = indexCss.indexOf('@import "./styles/slate/components.css"')
    const tw = indexCss.indexOf('@import "tailwindcss"')
    expect(t).toBeGreaterThanOrEqual(0)
    expect(c).toBeGreaterThan(t)
    expect(tw).toBeGreaterThan(c)
  })

  it("shadcn 基变量桥接到设计 token（--background/--primary/--radius 单一取值来源）", () => {
    expect(indexCss).toMatch(/--background:\s*var\(--color-bg\)/)
    expect(indexCss).toMatch(/--foreground:\s*var\(--color-text\)/)
    expect(indexCss).toMatch(/--primary:\s*var\(--color-primary\)/)
    expect(indexCss).toMatch(/--border:\s*var\(--color-line\)/)
    expect(indexCss).toMatch(/--radius:\s*var\(--radius-md\)/)
  })

  it("tokens.css 含墨线权威色值（纸底 #F7F8FA / 靛蓝主色 #2E3BAF / 反色字 #F4F6F9 / 二级文本 #5B6472）", () => {
    expect(tokens).toMatch(/--color-bg:\s*#F7F8FA/i)
    expect(tokens).toMatch(/--color-primary:\s*#2E3BAF/i)
    expect(tokens).toMatch(/--color-inverse-ink:\s*#F4F6F9/i)
    expect(tokens).toMatch(/--color-muted:\s*#5B6472/i)
  })

  it("品牌梯度 / 语义色 / 字阶 / 栅格 / 焦点 / 深色统一已落地", () => {
    // 品牌梯度与语义色
    expect(tokens).toMatch(/--color-brand-6:\s*#2e3baf/i)      // 主色种子
    expect(tokens).toMatch(/--color-primary-hover:\s*#4553C9/i)
    expect(tokens).toMatch(/--color-primary-active:\s*#232E8C/i)
    expect(tokens).toMatch(/--color-success:\s*#146C43/i)
    expect(tokens).toMatch(/--color-warning:\s*#8A5A00/i)
    expect(tokens).toMatch(/--color-danger:\s*#B03028/i)
    expect(tokens).toMatch(/--color-accent:\s*#9C3B1B/i)
    expect(tokens).toMatch(/--color-text-tertiary:/)
    expect(tokens).toMatch(/--color-text-disabled:/)
    expect(tokens).toMatch(/--chart-12:/)
    // 字号 / 字重 / 代码字体栈
    expect(tokens).toMatch(/--font-size:\s*15px/)
    expect(tokens).toMatch(/--line-height:\s*26px/)
    expect(tokens).toMatch(/--font-weight-strong:\s*600/)
    expect(tokens).toMatch(/--font-code:\s*"SFMono-Regular"/i)
    expect(components).toMatch(/--color-text-disabled/)
    // 栅格与断点
    expect(tokens).toMatch(/--grid-columns:\s*12/)
    expect(tokens).toMatch(/--screen-xs:\s*576px/)
    expect(tokens).toMatch(/--screen-xl:\s*1600px/)
    expect(tokens).toMatch(/--card-padding:\s*24px/)
    // 圆角 / 焦点 / 动效
    expect(tokens).toMatch(/--radius-sm:\s*2px/)
    expect(tokens).toMatch(/--radius-md:\s*3px/)
    expect(tokens).toMatch(/--radius-lg:\s*4px/)
    expect(tokens).toMatch(/--focus-ring-width:\s*2px/)
    expect(tokens).toMatch(/--dur-fast:\s*100ms/)
    expect(tokens).toMatch(/--dur:\s*200ms/)
    expect(tokens).toMatch(/--dur-slow:\s*300ms/)
    // 深色机制统一：两套选择器共用一组派生值
    expect(tokens).toMatch(/\[data-theme="dark"\], \.dark/)
    const darkBridge = indexCss.match(/\.dark\s*\{([\s\S]*?)\n\}/)
    expect(darkBridge).not.toBeNull()
    expect(darkBridge![1]).toMatch(/--background:\s*var\(--color-bg\)/)
    expect(darkBridge![1]).not.toMatch(/oklch/)
  })

  it("components.css 含组件类（.btn-secondary / .card / .badge）与刊物零件（.kicker / .rule-ink）", () => {
    expect(components).toMatch(/\.btn-secondary/)
    expect(components).toMatch(/\.card/)
    expect(components).toMatch(/\.badge/)
    expect(components).toMatch(/\.kicker/)
    expect(components).toMatch(/\.rule-ink/)
  })

  it("两份 CSS 的 sha256 为当前设计真源值，且关键 token 已落地（可复现）", () => {
    const sha = (p: string) => createHash("sha256").update(readFileSync(resolve(root, p))).digest("hex")
    // 2026-12-03 全站改版：青石 Slate → 墨线 Ink Rule（主色 #2D5E91 → #2E3BAF，
    // 字阶拉开到 1.25 比例、正文 15px/26px、圆角收到 2/3/4、留白放大到 88px 封顶）。
    // 设计真源变更，sha 随之更新；真正的行为约束由下方语义断言承担。
    expect(sha("styles/slate/tokens.css")).toBe(
      "2e9afec6273576d1343de439d754c5ef495288f2bb6a4e969fccb0b2179087a0",
    )
    expect(sha("styles/slate/components.css")).toBe(
      "c92bfe883976c00f28543e719576972ba8b6cbfa074d203b1688eb4a9cf68cb8",
    )
    // 语义断言：刊物留白 / 行宽 / 拉开的字阶 / spring 动效 token 已落地。
    expect(tokens).toMatch(/--space-section:\s*clamp\(/)
    expect(tokens).toMatch(/--measure:\s*65ch\b/)
    expect(tokens).toMatch(/--fs-h1:\s*clamp\(/)
    expect(tokens).toMatch(/--ease-spring:\s*cubic-bezier\(/)
    // 正文必须是 15px（--text-sm 保持 Tailwind 语义 0.875rem）
    expect(tokens).toMatch(/--text-sm:\s*0\.875rem/)
    expect(tokens).toMatch(/--fs-body:\s*0\.9375rem/)
    // 分区净距桌面封顶 88px（5.5rem），比工具式的 72px 更松
    expect(tokens).toMatch(/--space-section:\s*clamp\([^)]*5\.5rem\)/)
    expect(tokens).toMatch(/--space-section-tight:\s*clamp\(/)
    // 行内链命中区与长文行宽的唯一实现处
    expect(components).toMatch(/\.link-inline\s*\{[^}]*min-height:\s*24px/)
    expect(components).toMatch(/\.prose-measure\s*\{[^}]*max-width:\s*var\(--measure\)/)
  })
})
