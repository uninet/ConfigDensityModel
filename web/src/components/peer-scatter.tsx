import { useMemo } from "react"
import { CARS } from "@/lib/data"
import { PRICE_BUCKETS } from "@/lib/model"
import {
  BUCKET_BEST,
  formatCorrelation,
  HIGH_DELTA_THRESHOLD,
  PEARSON_PRICE_DELTA,
  PEARSON_PRICE_R,
  PEER_STATS,
  peerDelta,
} from "@/lib/peer"
import {
  axisTicks,
  bandColorVar,
  BAND_COLOR_VARS,
  linearScale,
  NEG_COLOR_VAR,
  POS_COLOR_VAR,
  scatterDomain,
} from "@/lib/visuals"

/**
 * CF-03 「比同价位」全量散点图。
 *
 * 为什么纵轴是「比同价位」而不是 R：见 lib/peer.ts 顶部口径说明；价格与偏差的
 * 相关性降到 ≈0（实测 +0.01），剩下的差别才是配置本身的差别。
 *
 * 与原型 index.html 的散点图一致的可观察事实：
 *  · 按传入点集全域动态取整 X（价格万元）/ Y（比同价位 %）轴，不写死刻度；
 *  · 全量 353 点、r=3.2、fill-opacity=0.42，五档配色 var(--band-1..5)；
 *  · 0 基准线用 var(--pos) 加粗虚线并标注「同价位典型水平=0」；
 *  · 5 个空心圈（fill=none）标档内最优，附数字 1–5 做色盲冗余；
 *  · 每个点 role=link、tabIndex=0，点击/Enter/Space 调 onPointActivate 跳详情；
 *  · role=img + aria-label、图例（档 1–5 + 空心圈说明）、正绿负红用 --pos/--neg；
 *  · 只用 CSS 变量上色，切深浅主题不重绘。
 *
 * 组件接收**规范化 props**（ScenePoint/SceneBest），不 import 原型 assets 下的元组数据。
 * 无 props 时由页面便利路径从 lib/data + lib/peer 重建默认 353 点（首屏仍走数据门禁）。
 */

/** 规范化散点：X=价格万元，Y=比同价位百分数（13.1 = +13.1%）。 */
export interface ScatterPoint {
  id: string
  label: string
  price: number
  /** 比同价位，百分数（+15.4 表示 +15.4%）。 */
  deltaPct: number
  /** 0–4 的价位档序号，映射 var(--band-1..5)。 */
  band: number
}

/** 规范化「档内最优」标记：空心圈 + 数字 1–5。 */
export interface ScatterBest {
  id: string
  label: string
  price: number
  deltaPct: number
  /** 档号 1–5（既是颜色索引，也是圈旁标注的数字）。 */
  bandNumber: number
}

export interface PeerScatterProps {
  points?: ScatterPoint[]
  bests?: ScatterBest[]
  onPointActivate?: (id: string) => void
  /** 图例标题里展示的总款数；默认取 points.length。 */
  totalLabel?: number
}

interface ProjectedPoint extends ScatterPoint {
  cx: number
  cy: number
}

const W = 620
const H = 340
const PL = 56
const PR = 18
const PT = 18
const PB = 46
const IH = H - PT - PB

function pctLabel(v: number): string {
  // 固定一位小数并去掉尾随 .0：prerender(Node) 与浏览器 CSR 的 peerDelta
  // 浮点末位可能不同，原始浮点进文本节点会让 React 水合逐节点比对失败（#418），
  // 进而丢弃服务端节点。Number(toFixed(1)) 归一化后两端一致，且保留 99%/0% 的简洁显示。
  const rounded = Number(v.toFixed(1))
  if (rounded > 0) return `+${rounded}%`
  return `${rounded}%`
}

/** 从 app 数据层构造规范化 props 的默认路径（供 overview 页零参数使用）。 */
function defaultPoints(): ScatterPoint[] {
  return CARS.map((car) => ({
    id: car.trimSlug ?? car.id,
    label: car.name,
    price: car.p0,
    deltaPct: peerDelta(car) * 100,
    band: car.priceBandId === undefined ? -1 : PRICE_BUCKETS.findIndex((b) => b.id === car.priceBandId),
  }))
}

function defaultBests(): ScatterBest[] {
  return PRICE_BUCKETS.map((bucket, i) => {
    const id = bucket.id
    const car = BUCKET_BEST[id]
    return {
      id: car ? car.trimSlug ?? car.id : id,
      label: car?.name ?? id,
      price: car?.p0 ?? 0,
      deltaPct: car ? peerDelta(car) * 100 : 0,
      bandNumber: i + 1,
    }
  })
}

export function PeerScatter({
  points: pointsProp,
  bests: bestsProp,
  onPointActivate,
  totalLabel,
}: PeerScatterProps = {}) {
  const points = useMemo(() => pointsProp ?? defaultPoints(), [pointsProp])
  const bests = useMemo(() => bestsProp ?? defaultBests(), [bestsProp])

  const domain = useMemo(
    () => scatterDomain(points.map((p) => p.price), points.map((p) => p.deltaPct)),
    [points],
  )
  const xOf = useMemo(
    () => linearScale(domain.x.min, domain.x.max, PL, W - PR),
    [domain],
  )
  const yOf = useMemo(
    () => linearScale(domain.y.min, domain.y.max, PT + IH, PT),
    [domain],
  )

  const projected = useMemo<ProjectedPoint[]>(
    () => points.map((p) => ({ ...p, cx: xOf(p.price), cy: yOf(p.deltaPct) })),
    [points, xOf, yOf],
  )

  const activate = (id: string) => {
    if (onPointActivate) onPointActivate(id)
  }

  const hiPct = Math.round(HIGH_DELTA_THRESHOLD * 100)
  const count = totalLabel ?? points.length
  const yTicks = axisTicks(domain.y.min, domain.y.max, domain.y.step)
  const xTicks = axisTicks(domain.x.min, domain.x.max, domain.x.step)

  const ariaLabel =
    `${count} 款在售车型的指导价与「比同价位」散点图，` +
    `横轴价格 ${domain.x.min}–${domain.x.max} 万元，纵轴比同价位 ${domain.y.min}%–${domain.y.max}%，` +
    `0% 为同价位典型水平；五档配色并有数字 1–5 标出档内最优。`

  return (
    <figure className="m-0">
      <svg
        className="scatter"
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={ariaLabel}
        focusable="false"
      >
        {/* 水平网格 + Y 轴 % 刻度（含全域负值） */}
        {yTicks.map((v) => (
          <line
            key={`y${v}`}
            className="grid"
            x1={PL}
            y1={yOf(v)}
            x2={W - PR}
            y2={yOf(v)}
            stroke="var(--color-line)"
            strokeWidth="1"
          />
        ))}
        {yTicks.map((v) => (
          <text
            key={`yl${v}`}
            className="lbl"
            x={PL - 8}
            y={yOf(v) + 4}
            textAnchor="end"
            fill="var(--color-muted)"
            fontSize="11"
            fontFamily="var(--sans)"
          >
            {pctLabel(v)}
          </text>
        ))}

        {/* 0 基准线：加粗虚线 + 语义色 + 文案标注 */}
        <line
          x1={PL}
          y1={yOf(0)}
          x2={W - PR}
          y2={yOf(0)}
          stroke={POS_COLOR_VAR}
          strokeWidth="1.8"
          strokeDasharray="6 4"
        />
        <text
          className="lbl"
          x={W - PR}
          y={yOf(0) - 7}
          textAnchor="end"
          fill="var(--color-muted)"
          fontSize="11"
          fontFamily="var(--sans)"
        >
          同价位典型水平=0
        </text>

        {/* X 轴刻度：按全域动态生成 */}
        {xTicks.map((p) => (
          <text
            key={`x${p}`}
            className="lbl"
            x={xOf(p)}
            y={H - 22}
            textAnchor="middle"
            fill="var(--color-muted)"
            fontSize="11"
            fontFamily="var(--sans)"
          >
            {p}
          </text>
        ))}
        <line
          className="axis"
          x1={PL}
          y1={PT + IH}
          x2={W - PR}
          y2={PT + IH}
          stroke="var(--color-line-strong)"
          strokeWidth="1.2"
        />

        {/* 轴名 */}
        <text
          className="lbl"
          x={PL - 6}
          y={PT - 4}
          textAnchor="start"
          fill="var(--color-muted)"
          fontSize="11"
          fontFamily="var(--sans)"
        >
          比同价位 (%)
        </text>
        <text
          className="lbl"
          x={W - PR}
          y={H - 5}
          textAnchor="end"
          fill="var(--color-muted)"
          fontSize="11"
          fontFamily="var(--sans)"
        >
          价格（万元）
        </text>

        {/* 全量点：r=3.2 / fill-opacity=.42 / 五档配色 / 键盘可达 */}
        {projected.map((d) => (
          <circle
            key={d.id}
            className="pt"
            data-slug={d.id}
            cx={d.cx.toFixed(1)}
            cy={d.cy.toFixed(1)}
            r="3.2"
            fill={bandColorVar(d.band)}
            fillOpacity="0.42"
            tabIndex={0}
            role="link"
            aria-label={`查看 ${d.label} 详情，${d.price}万元，比同价位 ${pctLabel(d.deltaPct)}`}
            onClick={() => activate(d.id)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault()
                activate(d.id)
              }
            }}
          >
            <title>{`${d.label} · ${d.price}万 · ${pctLabel(d.deltaPct)}`}</title>
          </circle>
        ))}

        {/* 档内最优：空心圈 + 数字 1–5（色盲冗余） */}
        {bests.map((b) => {
          const cx = xOf(b.price)
          const cy = yOf(b.deltaPct)
          const color = bandColorVar(b.bandNumber - 1)
          return (
            <g key={`best-${b.id}`}>
              <circle
                className="best"
                cx={cx.toFixed(1)}
                cy={cy.toFixed(1)}
                r="8"
                fill="none"
                stroke={color}
                strokeWidth="2.2"
              >
                <title>{`${b.label} · ${pctLabel(b.deltaPct)}（档内最优）`}</title>
              </circle>
              <text
                className="best-num"
                x={(cx + 11).toFixed(1)}
                y={(cy - 8).toFixed(1)}
                fill={color}
              >
                {b.bandNumber}
              </text>
            </g>
          )
        })}
      </svg>

      {/* 图例：档 1–5 数字冗余 + 空心圈含义 + 正/负极语义说明 */}
      <div className="legend" aria-label="散点图图例">
        {BAND_COLOR_VARS.map((colorVar, i) => (
          <span key={colorVar}>
            <i style={{ background: colorVar }} aria-hidden="true" />
            档 {i + 1} {["10万以下", "10–15万", "15–20万", "20–30万", "30万以上"][i]}
          </span>
        ))}
        <span className="legend-note">空心圈＝档内最优（数字 1–5 对应 5 档）</span>
        <span>
          <i style={{ background: POS_COLOR_VAR }} aria-hidden="true" />高于典型水平
        </span>
        <span>
          <i style={{ background: NEG_COLOR_VAR }} aria-hidden="true" />低于典型水平
        </span>
      </div>

      <figcaption className="chart-caption">
        <p>
          横轴是价格，纵轴是它比同价位典型水平多买了多少。把 {count} 款车按原始 R
          放在同一条轴上比，价格几乎决定了名次（相关系数 {formatCorrelation(PEARSON_PRICE_R)}）；
          改成「和同价位比」之后，这个偏差降到 {formatCorrelation(PEARSON_PRICE_DELTA)}。
          贵车不再天然垫底，剩下的差别才是配置本身的差别。
        </p>
        <p>
          「同价位」取的是每台车周围的价格邻域（至少 ±15%，样本稀疏时放宽），
          所以<strong>两台车的百分比只在价格相近时才有可比性</strong>，
          不要拿 30 万的车和 7 万的车比这个数。高亮阈值 {hiPct}%（{PEER_STATS.highDeltaCount} 款）。
        </p>
      </figcaption>
    </figure>
  )
}
