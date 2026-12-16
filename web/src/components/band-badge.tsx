import { Badge } from "@/components/ui/badge"
import { cn } from "cn"
import { rBandOf } from "@/lib/model"
import type { Car, Highlight } from "@/lib/types"

const BAND_CLASS: Record<string, string> = {
  super: "bg-band-super/12 text-band-super-text ring-1 ring-band-super/30",
  excellent: "bg-band-excellent/12 text-band-excellent-text ring-1 ring-band-excellent/30",
  normal: "bg-band-normal/10 text-band-normal-text ring-1 ring-band-normal/25",
  low: "bg-band-low/14 text-band-low-text ring-1 ring-band-low/30",
  floor: "bg-band-floor/12 text-band-floor-text ring-1 ring-band-floor/30",
}

/** 票 07：R 档分类只读发布产物 r_band_id / r_band（car.rBandId / car.rBand）。 */
export function BandBadge({
  car,
  showLabel = true,
  className,
}: {
  car: Pick<Car, "r" | "rBandId" | "rBand">
  showLabel?: boolean
  className?: string
}) {
  const r = car.r
  const band = rBandOf(car)
  return (
    <Badge
      variant="outline"
      className={cn("gap-1.5", BAND_CLASS[band.id], className)}
      title={`${band.label} · ${band.range} · ${band.reading}`}
    >
      <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full bg-current" />
      {showLabel ? band.label : null}
      <span className="tabular">{r.toFixed(2)}</span>
    </Badge>
  )
}

/**
 * 亮点徽章：只展示已核实（verified=true）亮点的 value，最多 3 个，超出以 +N 汇总。
 * 无已核实亮点时诚实显示「暂无已核实亮点」，不编造。
 * 亮点仅作展示/筛选属性，与 R 档位分色（BandBadge）彼此独立。
 */
export function HighlightBadge({
  highlights,
  max = 3,
  className,
}: {
  highlights: Pick<Highlight, "value" | "verified">[] | undefined
  max?: number
  className?: string
}) {
  const verified = (highlights ?? []).filter((h) => h.verified).map((h) => h.value)
  if (verified.length === 0) {
    return (
      <Badge variant="outline" className={cn("gap-1 text-muted-foreground", className)}>
        暂无已核实亮点
      </Badge>
    )
  }
  const shown = verified.slice(0, max)
  const rest = verified.length - shown.length
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-1", className)}>
      {shown.map((value, i) => (
        <Badge key={`${value}-${i}`} variant="secondary" className="tabular">
          {value}
        </Badge>
      ))}
      {rest > 0 ? (
        <Badge variant="outline" className="text-muted-foreground">+{rest}</Badge>
      ) : null}
    </span>
  )
}
