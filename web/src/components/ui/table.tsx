import * as React from "react"
import { cn } from "cn"

/**
 * Ant Design Table 对齐（D03）+ 可访问性（G05）：
 * - 表头使用 surface-2 底色、行高 36px；行 hover 使用 color-mix 淡化底色。
 * - 三档密度：compact(td 32px) / default(40px) / relaxed(48px)。
 * - 表头单元格默认 scope="col"，行头可显式传 scope="row"。
 * - 横向滚动容器 role="region" + tabindex=0 + 可访问名称，键盘可滚动。
 */
const densityClasses: Record<"compact" | "default" | "relaxed", string> = {
  compact: "[&_td]:h-9 [&_th]:h-9",
  default: "[&_td]:h-[var(--table-row-height)] [&_th]:h-10",
  relaxed: "[&_td]:h-14 [&_th]:h-11",
}

function Table({
  className,
  density = "default",
  label = "可滚动表格",
  ...props
}: React.ComponentProps<"table"> & {
  density?: "compact" | "default" | "relaxed"
  /** 横向滚动容器的可访问名称 */
  label?: string
}) {
  return (
    <div
      data-slot="table-container"
      role="region"
      aria-label={label}
      tabIndex={0}
      className="relative w-full overflow-x-auto focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      <table
        data-slot="table"
        data-density={density}
        /* T02：表格用 text-caption(12px) 而非 text-sm。density 三档行高
         32/40/48 是按 12px 行文设计的；T01 把 --text-sm 恢复为 14px 后，
         若表格继续用 text-sm，default 40px 行高会被撑破。 */
        className={cn("w-full caption-bottom text-[0.8125rem]", densityClasses[density], className)}
        {...props}
      />
    </div>
  )
}

function TableHeader({ className, ...props }: React.ComponentProps<"thead">) {
  return (
    <thead
      data-slot="table-header"
      className={cn(
        "border-t-2 border-b border-t-foreground border-b-border [&_tr]:border-b-0",
        className
      )}
      {...props}
    />
  )
}

function TableBody({ className, ...props }: React.ComponentProps<"tbody">) {
  return (
    <tbody
      data-slot="table-body"
      className={cn("[&_tr:last-child]:border-0", className)}
      {...props}
    />
  )
}

function TableFooter({ className, ...props }: React.ComponentProps<"tfoot">) {
  return (
    <tfoot
      data-slot="table-footer"
      className={cn(
        "border-t bg-muted/50 font-medium [&>tr]:last:border-b-0",
        className
      )}
      {...props}
    />
  )
}

function TableRow({ className, ...props }: React.ComponentProps<"tr">) {
  return (
    <tr
      data-slot="table-row"
      className={cn(
        "border-b border-border transition-colors hover:bg-[var(--color-surface-2)] has-aria-expanded:bg-muted/50 data-[state=selected]:bg-muted",
        className
      )}
      {...props}
    />
  )
}

function TableHead({ className, scope = "col", ...props }: React.ComponentProps<"th">) {
  return (
    <th
      data-slot="table-head"
      scope={scope}
      className={cn(
        "px-3 text-left align-bottom text-[0.6875rem] font-medium tracking-[0.1em] whitespace-nowrap text-muted-foreground uppercase [&:has([role=checkbox])]:pr-0",
        className
      )}
      {...props}
    />
  )
}

function TableCell({ className, ...props }: React.ComponentProps<"td">) {
  return (
    <td
      data-slot="table-cell"
      className={cn(
        "px-3 py-2 align-middle whitespace-nowrap [&:has([role=checkbox])]:pr-0",
        className
      )}
      {...props}
    />
  )
}

function TableCaption({
  className,
  ...props
}: React.ComponentProps<"caption">) {
  return (
    <caption
      data-slot="table-caption"
      className={cn("mt-3 text-[0.75rem] text-muted-foreground", className)}
      {...props}
    />
  )
}

export {
  Table,
  TableHeader,
  TableBody,
  TableFooter,
  TableHead,
  TableRow,
  TableCell,
  TableCaption,
}
