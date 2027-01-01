import type { DimId } from "@/lib/types"
import {
  BUCKET_CHART_INDEX,
  CONCEPT_STEPS,
  DIM_ORDER_FOR_RADAR,
  SILHOUETTE_PATH,
  axisPercent,
  bucketColorVar,
  dimToRatio,
  radarPoint,
  radarPolygon,
  silhouetteOf,
} from "@/lib/visuals"

/**
 * 程序化图示组件（首页试点）：车形剪影、七维雷达、概念流程、K/百分位数轴。
 * 全部 SVG + CSS 变量，零图片依赖；颜色来自设计令牌 chart-1..12，随深浅主题自动切换。
 */

/** 车身类别小剪影：抽象轮廓 + 两个车轮，role=img 有无障碍说明。 */
export function CarSilhouette({
  bodyType,
  colorVar = "var(--chart-12)",
  size = 72,
  title,
}: {
  bodyType?: string
  colorVar?: string
  size?: number
  title?: string
}) {
  const kind = silhouetteOf(bodyType)
  return (
    <svg
      width={size}
      height={(size * 44) / 100}
      viewBox="0 0 100 44"
      role="img"
      aria-label={title ?? `${bodyType ?? "车辆"}车身剪影`}
      focusable="false"
    >
      <path d={SILHOUETTE_PATH[kind]} fill={colorVar} opacity="0.9" />
      <circle cx="27" cy="34" r="6" fill="var(--color-bg)" stroke={colorVar} strokeWidth="2.5" />
      <circle cx="75" cy="34" r="6" fill="var(--color-bg)" stroke={colorVar} strokeWidth="2.5" />
    </svg>
  )
}

/** 七维雷达：网格 + 数据多边形 + 顶点标签，一图看强弱；精确读数仍在旁边的条形图。 */
export function DimRadar({
  dims,
  names,
  size = 240,
  accent = "var(--color-primary)",
}: {
  dims: Record<DimId, number>
  names: Record<DimId, string>
  size?: number
  accent?: string
}) {
  const cx = 120
  const cy = 116
  const radius = 78
  const values = DIM_ORDER_FOR_RADAR.map((d) => dimToRatio(dims[d]))
  const rings = [0.25, 0.5, 0.75, 1]
  const axes = DIM_ORDER_FOR_RADAR.map((d, i) => ({
    dim: d,
    outer: radarPoint(i, 7, 1, cx, cy, radius),
    label: radarPoint(i, 7, 1.19, cx, cy, radius),
  }))
  return (
    <svg
      width={size}
      height={size * (232 / 240)}
      viewBox="0 0 240 232"
      role="img"
      aria-label={`七维雷达图：${DIM_ORDER_FOR_RADAR.map((d) => `${names[d]} ${dims[d].toFixed(2)}`).join("、")}`}
      focusable="false"
    >
      {rings.map((r) => (
        <polygon
          key={r}
          points={radarPolygon([r, r, r, r, r, r, r], cx, cy, radius)}
          fill="none"
          stroke="var(--color-line)"
          strokeWidth="1"
        />
      ))}
      {axes.map((a) => (
        <line key={a.dim} x1={cx} y1={cy} x2={a.outer.x} y2={a.outer.y} stroke="var(--color-line)" strokeWidth="1" />
      ))}
      <polygon points={radarPolygon(values, cx, cy, radius)} fill={accent} fillOpacity="0.18" stroke={accent} strokeWidth="2" />
      {values.map((v, i) => {
        const p = radarPoint(i, 7, v, cx, cy, radius)
        return <circle key={i} cx={p.x} cy={p.y} r="3" fill={accent} />
      })}
      {axes.map((a) => (
        <text
          key={`l-${a.dim}`}
          x={a.label.x}
          y={a.label.y + 4}
          textAnchor="middle"
          fontSize="11"
          fill="var(--color-muted)"
          fontFamily="var(--font-sans)"
        >
          {names[a.dim]}
        </text>
      ))}
    </svg>
  )
}

/** 当量概念图解：Σ → E → ÷P 三步流程，把公式画出来而不是写成一段话。 */
export function ConceptFlow() {
  return (
    <ol className="concept-flow">
      {CONCEPT_STEPS.map((step, i) => (
        <li className="concept-step" key={step.symbol}>
          <span className="concept-symbol" aria-hidden="true">{step.symbol}</span>
          <span className="concept-copy">
            <b>{step.title}</b>
            <small>{step.detail}</small>
          </span>
          {i < CONCEPT_STEPS.length - 1 && <span className="concept-arrow" aria-hidden="true">→</span>}
        </li>
      ))}
    </ol>
  )
}

/** 带标注的数轴：用于 K 系数、同价位百分位等单值定位。 */
export function ValueAxis({
  value,
  min,
  max,
  label,
  valueLabel,
  ticks = [min, (min + max) / 2, max],
  tone = "var(--color-primary)",
}: {
  value: number
  min: number
  max: number
  label: string
  valueLabel?: string
  ticks?: number[]
  tone?: string
}) {
  const pct = axisPercent(value, min, max)
  return (
    <svg
      viewBox="0 0 320 72"
      className="value-axis"
      role="img"
      aria-label={`${label}：${valueLabel ?? value}，位于 ${min} 到 ${max} 的 ${pct.toFixed(0)}% 处`}
      focusable="false"
    >
      <line x1="16" y1="44" x2="304" y2="44" stroke="var(--color-line-strong)" strokeWidth="1.5" />
      {ticks.map((t) => {
        const x = 16 + (axisPercent(t, min, max) / 100) * 288
        return (
          <g key={t}>
            <line x1={x} y1="40" x2={x} y2="48" stroke="var(--color-line-strong)" strokeWidth="1" />
            <text x={x} y="62" textAnchor="middle" fontSize="10" fill="var(--color-muted)" fontFamily="var(--font-sans)">
              {t}
            </text>
          </g>
        )
      })}
      <circle cx={16 + (pct / 100) * 288} cy="44" r="6" fill={tone} />
      <text x="16" y="22" fontSize="11" fill="var(--color-muted)" fontFamily="var(--font-sans)">{label}</text>
      {valueLabel && (
        <text x={304} y="22" textAnchor="end" fontSize="12" fontWeight="600" fill={tone} fontFamily="var(--font-sans)">
          {valueLabel}
        </text>
      )}
    </svg>
  )
}

/** 价位档图例：把跨页稳定的 chart 配色暴露成 legend，颜色本身携带档位信息。 */
export function BandLegend({ bucketIds, labels }: { bucketIds: string[]; labels: Record<string, string> }) {
  return (
    <ul className="band-legend">
      {bucketIds.map((id) => (
        <li key={id}>
          <i style={{ background: bucketColorVar(id) }} aria-hidden="true" />
          {labels[id] ?? id}
        </li>
      ))}
    </ul>
  )
}

export { BUCKET_CHART_INDEX, bucketColorVar }
