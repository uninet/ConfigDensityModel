import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

/**
 * T04/T06：区块头部（标题 + 可选徽章 + 可选右侧动作）。
 *
 * 存在理由：全站有 5 处「`flex items-center justify-between gap-3` + 右侧
 * `shrink-0` 按钮」的同构写法（`overview.tsx` 4 处、`sales-leaderboard.tsx` 1 处）。
 * 该组合在 375px 下不换行也不收缩，导致按钮被挤出视口——
 * 实测 `overview` 的「查看全部 N 款 →」`right=380.3 > 375`，
 * 使 `document.scrollWidth` 变成 380，是首页唯一的横向溢出源（P0）。
 *
 * 这里统一为：窄屏纵向堆叠、动作不 shrink；`sm` 起恢复左右布局。
 * 一处改完全站受益，避免逐页打补丁。
 */
export function SectionHeader({
  title,
  titleId,
  badge,
  description,
  action,
  className,
  headingLevel = "h2",
}: {
  title: string
  /** 供 role="region" 的 aria-labelledby 引用 */
  titleId?: string
  badge?: ReactNode
  description?: ReactNode
  action?: ReactNode
  className?: string
  headingLevel?: "h2" | "h3"
}) {
  const Heading = headingLevel
  return (
    <div
      className={cn(
        "flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-3",
        className
      )}
    >
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <Heading
          id={titleId}
          className={cn(
            "font-heading font-semibold leading-tight",
            headingLevel === "h2" ? "text-h2" : "text-h3"
          )}
        >
          {title}
        </Heading>
        {badge}
      </div>
      {action ? <div className="flex shrink-0 items-center">{action}</div> : null}
      {description ? (
        <p className="min-w-0 text-caption text-muted-foreground sm:hidden">{description}</p>
      ) : null}
    </div>
  )
}
