import * as React from "react"
import { cn } from "cn"

/**
 * D09：Card 默认仅描边无阴影（对齐 .card）；只有显式 raised 时才浮起（对齐 .card-raised）。
 */
function Card({
  className,
  size = "default",
  raised = false,
  ...props
}: React.ComponentProps<"div"> & {
  size?: "default" | "sm"
  raised?: boolean
}) {
  return (
    <div
      data-slot="card"
      data-size={size}
      data-raised={raised ? "" : undefined}
      className={cn(
        // 墨线 Ink Rule：卡片降级为「一条墨线起头的刊物区块」，不再描边套盒。
        "group/card flex flex-col gap-3 overflow-hidden border-t border-border bg-transparent pt-4 text-sm text-card-foreground [--card-spacing:0px] data-[size=sm]:gap-2 data-raised:border-t-2 data-raised:border-t-foreground *:[img:first-child]:rounded-t-none *:[img:last-child]:rounded-b-none",
        className
      )}
      {...props}
    />
  )
}

function CardHeader({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-header"
      className={cn(
        "group/card-header @container/card-header grid auto-rows-min items-start gap-1.5 has-data-[slot=card-action]:grid-cols-[1fr_auto] has-data-[slot=card-description]:grid-rows-[auto_auto] [.border-b]:pb-3",
        className
      )}
      {...props}
    />
  )
}

function CardTitle({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-title"
      className={cn(
        "font-heading text-[1.0625rem] leading-snug font-semibold tracking-[-0.012em] group-data-[size=sm]/card:text-[0.9375rem]",
        className
      )}
      {...props}
    />
  )
}

function CardDescription({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-description"
      className={cn("text-[0.8125rem] leading-[1.65] text-muted-foreground", className)}
      {...props}
    />
  )
}

function CardAction({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-action"
      className={cn(
        "col-start-2 row-span-2 row-start-1 self-start justify-self-end",
        className
      )}
      {...props}
    />
  )
}

function CardContent({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-content"
      className={cn("min-w-0", className)}
      {...props}
    />
  )
}

function CardFooter({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-footer"
      className={cn(
        "flex items-center border-t border-border pt-3",
        className
      )}
      {...props}
    />
  )
}

export {
  Card,
  CardHeader,
  CardFooter,
  CardTitle,
  CardAction,
  CardDescription,
  CardContent,
}
