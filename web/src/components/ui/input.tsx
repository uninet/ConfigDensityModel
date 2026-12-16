import * as React from "react"
import { cn } from "cn"

/**
 * Ant Design Input 对齐（D04）：small=28 / middle=32 / large=40 px，
 * focus 使用 3px 语义 ring（--ring），不改变 DOM 结构，兼容所有现有调用。
 */
function Input({
  className,
  type,
  size = "default",
  ...props
}: Omit<React.ComponentProps<"input">, "size"> & {
  size?: "sm" | "default" | "lg"
}) {
  return (
    <input
      type={type}
      data-slot="input"
      data-size={size}
      className={cn(
        "flex w-full min-w-0 rounded-lg border border-input bg-transparent px-2.5 py-1 text-sm shadow-none transition-colors outline-none selection:bg-primary selection:text-primary-foreground file:inline-flex file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-destructive/20 dark:bg-input/30 dark:aria-invalid:ring-destructive/40",
        size === "sm" && "h-7",
        size === "default" && "h-8",
        size === "lg" && "h-10",
        className
      )}
      {...props}
    />
  )
}

export { Input }
