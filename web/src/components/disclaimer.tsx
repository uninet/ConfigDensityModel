import { useId } from "react"
import { cn } from "cn"
import { REDLINES } from "@/lib/data"

/**
 * 口径红线：免责声明必须页面可见，不能被简化掉。
 * 文本来源单一：逐条读取 cars.json.redlines.disclaimer（PD-P1-02），
 * 页面不再硬编码正文；仅把需要强调的短语作为展示层装饰包一层 <b>。
 *
 * G04：用 <aside> + 标题构成可标记的 compliment landmark，
 * 屏幕阅读器可通过 landmark 导航直接定位免责声明。
 */
const EMPHASIS = [
  "个人研究性质的开源评价模型",
  null,
  "不代表整车质量、可靠性与综合产品力",
  null,
] as const

function withEmphasis(text: string, phrase: string | null) {
  if (!phrase) return text
  const at = text.indexOf(phrase)
  if (at < 0) return text
  return (
    <>
      {text.slice(0, at)}
      <b className="text-foreground">{phrase}</b>
      {text.slice(at + phrase.length)}
    </>
  )
}

export function Disclaimer({ className }: { className?: string }) {
  const headingId = useId()
  const lines: readonly string[] = REDLINES.disclaimer
  return (
    <aside
      aria-labelledby={headingId}
      className={cn(
        "text-[0.75rem] leading-[1.7] text-muted-foreground",
        className
      )}
    >
      <h2 id={headingId} className="overline text-foreground">
        免责声明与口径
      </h2>
      {/* 短横线代替 list-disc 做条目符：项目符号会吃掉行宽，窄屏上把最后一句挤成两行。 */}
      <ul className="mt-3 space-y-1.5">
        {lines.map((line: string, i: number) => (
          <li key={i} className="relative pl-3 [line-break:strict]">
            <span
              aria-hidden="true"
              className="absolute top-[0.72em] left-0 h-px w-1.5 bg-[var(--color-line-strong)]"
            />
            <span className="text-pretty">{withEmphasis(line, EMPHASIS[i] ?? null)}</span>
          </li>
        ))}
      </ul>
    </aside>
  )
}
