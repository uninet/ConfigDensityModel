import type { DimId } from "@/lib/types"
import {
  DIM_ORDER_FOR_RADAR,
  GOLD_COLOR_VAR,
  radarPoint,
  radarPolygon,
  RADAR_DIM_COUNT,
  RADAR_MAX,
  RADAR_RINGS,
} from "@/lib/visuals"

/**
 * CF-06 / CF-12 七维雷达图。
 *
 * 口径与原型 03-car-detail.html（单车 400×400）与 07-compare.html（对比台 300×300）一致：
 *  · viewBox 固定 400×400 / 参数化尺寸；量程固定 5.0，五层网格 + 顶部环刻度 1–5；
 *  · 七维名 + 数字标签；左右侧轴标签用 middle 锚点、整体收进半径避免裁切；
 *  · 数据多边形与顶点用香槟金 var(--gold)，切主题即变色，不重绘。
 *
 * 组件只接收规范化 props：values（7 个数，0–5）+ names（每维名），不碰原型元组数据。
 */

export interface RadarChartProps {
  /** 七维分值，顺序即 DIM_ORDER_FOR_RADAR；超出 [0,5] 夹取。 */
  values: number[]
  /** 每维显示名（按维度键索引）。 */
  names: Record<DimId, string>
  /** 语义标签（进 aria-label），默认「七维配置雷达图」。 */
  label?: string
  /** 输出像素边长；viewBox 恒为 400×400，参数化供对比台（300）复用。 */
  size?: number
  /** 是否显示每维的数字读数标签（对比台原型显示、单车原型显示）。 */
  showValues?: boolean
  /** 强调色 CSS 变量，默认 var(--gold)。 */
  accent?: string
}

function clamp(v: number): number {
  if (!Number.isFinite(v)) return 0
  return Math.max(0, Math.min(RADAR_MAX, v))
}

export function RadarChart({
  values,
  names,
  label = "七维配置雷达图",
  size = 400,
  showValues = true,
  accent = GOLD_COLOR_VAR,
}: RadarChartProps) {
  const cx = 200
  const cy = 195
  const R = 140

  const dims = DIM_ORDER_FOR_RADAR
  const count = Math.max(RADAR_DIM_COUNT, dims.length)
  const vals = dims.map((_, i) => clamp(values[i] ?? 0))

  const shapePoints = radarPolygon(vals, cx, cy, R)
  const aria = `${label}：满分 ${RADAR_MAX.toFixed(1)}，${dims
    .map((d, i) => `${names[d] ?? d} ${vals[i].toFixed(2)}`)
    .join("、")}`

  return (
    <svg
      viewBox="0 0 400 400"
      width={size}
      height={size}
      role="img"
      aria-label={aria}
      focusable="false"
      className="radar-svg"
      data-radar-size={size}
    >
      {/* 五层网格：第 5 层（满分）加粗，其余淡化 */}
      {RADAR_RINGS.map((lv) => {
        const ratio = lv / RADAR_MAX
        const pts = radarPolygon(dims.map(() => ratio), cx, cy, R)
        return (
          <polygon
            key={`ring-${lv}`}
            className="grid"
            points={pts}
            fill="none"
            stroke="var(--color-line)"
            opacity={lv === RADAR_MAX ? 0.9 : 0.5}
            strokeWidth={lv === RADAR_MAX ? 1.4 : 1}
          />
        )
      })}

      {/* 七条轴 */}
      {dims.map((d, i) => {
        const end = radarPoint(i, count, 1, cx, cy, R)
        return (
          <line
            key={`axis-${d}`}
            className="axis"
            x1={cx}
            y1={cy}
            x2={end.x.toFixed(1)}
            y2={end.y.toFixed(1)}
            stroke="var(--color-line)"
            strokeWidth="1"
          />
        )
      })}

      {/* 数据多边形 + 顶点 */}
      <polygon
        className="shape"
        points={shapePoints}
        fill={accent}
        fillOpacity="0.16"
        stroke={accent}
        strokeWidth="2"
      />
      {vals.map((v, i) => {
        const p = radarPoint(i, count, v / RADAR_MAX, cx, cy, R)
        return (
          <circle
            key={`dot-${i}`}
            className="dot"
            cx={p.x.toFixed(1)}
            cy={p.y.toFixed(1)}
            r="3.5"
            fill={accent}
          />
        )
      })}

      {/* 顶部环刻度 1–5，落在轴线上，明确量程 */}
      {RADAR_RINGS.map((lv) => {
        const t = radarPoint(0, count, lv / RADAR_MAX, cx, cy, R)
        return (
          <text
            key={`tick-${lv}`}
            className="lbl-num"
            x={cx + 6}
            y={(t.y + 4).toFixed(1)}
            textAnchor="start"
            fill="var(--color-text)"
            fontSize="11"
            fontFamily="var(--mono)"
          >
            {lv}
          </text>
        )
      })}

      {/* 七维名与数字：半径收到 4.15/4.2，左右侧用 middle 锚点避免裁切 */}
      {dims.map((d, i) => {
        const angle = -Math.PI / 2 + (i / count) * Math.PI * 2
        const cos = Math.cos(angle)
        // 原型里左右两侧轴（A/P）强制 middle，这里对任意接近 ±1 的方向统一收口。
        const anchor = Math.abs(cos) > 0.3 ? "middle" : cos > 0 ? "start" : "end"
        const namePos = radarPoint(i, count, 4.2 / RADAR_MAX, cx, cy, R)
        const valPos = radarPoint(i, count, 4.15 / RADAR_MAX, cx, cy, R)
        return (
          <g key={`label-${d}`}>
            <text
              className="lbl"
              x={namePos.x.toFixed(1)}
              y={namePos.y.toFixed(1)}
              textAnchor={anchor}
              dominantBaseline="middle"
              fill="var(--color-muted)"
              fontSize="12"
              fontFamily="var(--sans)"
            >
              {names[d] ?? d}
            </text>
            {showValues && (
              <text
                className="lbl-num"
                x={valPos.x.toFixed(1)}
                y={(valPos.y + 14).toFixed(1)}
                textAnchor={anchor}
                fill={accent}
                fontSize="11"
                fontFamily="var(--mono)"
              >
                {vals[i].toFixed(2)}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
}
