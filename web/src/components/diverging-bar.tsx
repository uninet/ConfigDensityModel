import {
  DIVERGING_LIMIT,
  DIVERGING_TICKS,
  GOLD_COLOR_VAR,
  NEG_COLOR_VAR,
} from "@/lib/visuals"

/**
 * CF-09 发散柱状图（车系详情：价格与比同价位对照）。
 *
 * 口径与原型 05-series-detail.html 一致：
 *  · viewBox 900×300；固定量程 ±20%，跨车系可直接比较；
 *  · 0 轴加粗；金=正、红=负、虚线描边=估算；
 *  · 每柱上/下标数值，X 轴两行：短名（≤6 字）+ 价格（N 万）；
 *  · 颜色一律 var(--pos)/var(--neg)/var(--gold)，切主题不重绘；role=img + aria-label。
 *
 * 只接收规范化 props（短名 / 价格 / delta / 是否估算），不 import 原型元组数据。
 */

export interface DivergingBarDatum {
  /** 柱唯一键。 */
  id: string
  /** X 轴短名（渲染时截到 6 字，原型口径）。 */
  name: string
  /** 指导价（万元），X 轴第二行显示「N万」。 */
  price: number
  /** 比同价位百分数（+12.3 = +12.3%），夹在 ±20。 */
  deltaPct: number
  /** 是否为估算值：估算柱用 var(--cream) 虚线描边。 */
  estimated?: boolean
}

export interface DivergingBarProps {
  data: DivergingBarDatum[]
  label?: string
}

const W = 900
const H = 300
const PAD = { l: 48, r: 20, t: 20, b: 64 }
const CW = W - PAD.l - PAD.r
const CH = H - PAD.t - PAD.b
const ZERO = PAD.t + CH / 2
const SCALE_Y = CH / 2 / DIVERGING_LIMIT

function pctLabel(v: number): string {
  // 与散点图一致：固定一位小数并去掉尾随 .0，保证 prerender(CSR) 文本一致，
  // 避免 React 水合 #418 逐节点比对失败；同时保留 99%/0% 的简洁整数显示。
  const rounded = Number(v.toFixed(1))
  if (rounded > 0) return `+${rounded}%`
  return `${rounded}%`
}

export function DivergingBar({ data, label = "价格与比同价位对照图" }: DivergingBarProps) {
  const step = data.length ? CW / data.length : CW
  const bw = Math.min(36, step * 0.55)
  const values = data.map((d) => d.deltaPct)
  const aria =
    `${label}：固定量程 ±${DIVERGING_LIMIT}%，${data.length} 个版本，` +
    (values.length
      ? `比同价位 ${pctLabel(Math.min(...values))} 至 ${pctLabel(Math.max(...values))}；金色为正、红色为负、虚线描边为估算`
      : "暂无数据")

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={aria}
      focusable="false"
      className="diverging-bar"
    >
      {/* 水平网格：±20/±15/±10/±5/0，0 轴加粗（grid zero） */}
      {DIVERGING_TICKS.map((v) => {
        const y = ZERO - v * SCALE_Y
        const isZero = v === 0
        return (
          <g key={`g${v}`}>
            <line
              className={isZero ? "grid zero" : "grid"}
              x1={PAD.l}
              y1={y.toFixed(1)}
              x2={W - PAD.r}
              y2={y.toFixed(1)}
              stroke="var(--color-line)"
              strokeWidth={isZero ? 2 : 1}
            />
            <text
              x={PAD.l - 6}
              y={(y + 4).toFixed(1)}
              textAnchor="end"
              fill="var(--color-muted)"
              fontSize="11"
              fontFamily="var(--sans)"
            >
              {pctLabel(v)}
            </text>
          </g>
        )
      })}

      {/* 柱体：金=正 / 红=负 / 虚线描边=估算；上下标数值 */}
      {data.map((d, i) => {
        const x = PAD.l + step * i + (step - bw) / 2
        const v = Math.max(-DIVERGING_LIMIT, Math.min(DIVERGING_LIMIT, d.deltaPct))
        const barH = Math.abs(v) * SCALE_Y
        const y = v >= 0 ? ZERO - barH : ZERO
        const cls = `bar${v < 0 ? " neg" : ""}${d.estimated ? " est" : ""}`
        const fill = v < 0 ? NEG_COLOR_VAR : GOLD_COLOR_VAR
        const shortName = d.name.replace(/\s.*$/, "").slice(0, 6)
        const cx = x + bw / 2
        return (
          <g key={d.id} className="bar-group">
            <rect
              className={cls}
              x={x.toFixed(1)}
              y={y.toFixed(1)}
              width={bw.toFixed(1)}
              height={Math.max(1, barH).toFixed(1)}
              rx="2"
              fill={fill}
              stroke={d.estimated ? "var(--color-text)" : "none"}
              strokeWidth={d.estimated ? 1.5 : 0}
              strokeDasharray={d.estimated ? "4 3" : undefined}
            />
            <text
              x={cx.toFixed(1)}
              y={(v >= 0 ? y - 6 : y + barH + 14).toFixed(1)}
              textAnchor="middle"
              fill="var(--color-muted)"
              fontSize="11"
              fontFamily="var(--sans)"
            >
              {pctLabel(d.deltaPct)}
            </text>
            <text
              x={cx.toFixed(1)}
              y={H - 24}
              textAnchor="middle"
              fill="var(--color-muted)"
              fontSize="11"
              fontFamily="var(--sans)"
            >
              {shortName}
            </text>
            <text
              x={cx.toFixed(1)}
              y={H - 8}
              textAnchor="middle"
              fill="var(--color-muted)"
              fontSize="11"
              fontFamily="var(--sans)"
            >
              {d.price}万
            </text>
          </g>
        )
      })}
    </svg>
  )
}

/** 散点/柱状共用的正极语义变量，供消费方组织图例时引用。 */
export const POSITIVE_COLOR_VAR = GOLD_COLOR_VAR
