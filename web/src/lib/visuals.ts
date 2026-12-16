/**
 * 程序化图示的纯逻辑层（无 React、无 DOM），供 SVG 组件与单测共用。
 *
 * 设计口径（2026-12 taste 整改）：
 *  · 本站是数据密度站，353 款车无法逐款配实拍图；图示一律代码生成，零版权风险、随数据更新。
 *  · 颜色只承担分类信息：每个价位档稳定映射一个 chart 色，跨页面不漂移。
 *  · 车身剪影按 bodyType 归类为 5 种轮廓，宁可抽象也不画错具体车型。
 */

import type { DimId } from "./types"

/** 价位档 → chart 色板序号（tokens.css 的 --chart-N）。稳定映射，跨页一致。 */
export const BUCKET_CHART_INDEX: Record<string, number> = {
  lt10: 2,
  "10to15": 1,
  "15to20": 3,
  "20to30": 4,
  gte30: 5,
}

export function bucketColorVar(bucketId: string): string {
  return `var(--chart-${BUCKET_CHART_INDEX[bucketId] ?? 12})`
}

/** 车身轮廓的 5 种抽象类型：实车 7 类归并，避免给每种都画错比例。 */
export type BodySilhouette = "sedan" | "suv" | "hatch" | "mpv" | "coupe"

export function silhouetteOf(bodyType: string | undefined): BodySilhouette {
  switch (bodyType) {
    case "三厢车":
      return "sedan"
    case "SUV":
    case "轿跑SUV":
      return "suv"
    case "两厢车":
    case "掀背轿车":
      return "hatch"
    case "MPV":
      return "mpv"
    case "轿跑":
      return "coupe"
    default:
      return "sedan"
  }
}

/** 车身剪影的归一化 SVG path，viewBox 0 0 100 44，车轮为独立圆。 */
export const SILHOUETTE_PATH: Record<BodySilhouette, string> = {
  sedan: "M6 30 Q10 22 24 20 L40 11 Q50 8 62 11 L80 20 Q92 22 94 30 L94 34 L6 34 Z",
  suv: "M6 29 Q8 18 20 17 L33 10 Q50 7 70 10 L86 17 Q94 19 95 29 L95 34 L6 34 Z",
  hatch: "M6 30 Q9 21 22 19 L38 10 Q49 8 60 10 L77 19 Q91 21 94 30 L94 34 L6 34 Z",
  mpv: "M5 29 Q6 17 18 15 L34 9 Q50 7 72 9 L88 15 Q95 18 96 29 L96 34 L5 34 Z",
  coupe: "M6 30 Q12 23 28 20 L44 10 Q54 8 66 12 L80 20 Q92 23 94 30 L94 34 L6 34 Z",
}

/** 雷达图顶点：n 个轴均分圆周，value∈[0,1] 映射到半径。第 0 轴从正上方开始。 */
export function radarPoint(
  index: number,
  total: number,
  value: number,
  cx: number,
  cy: number,
  radius: number,
): { x: number; y: number } {
  const angle = -Math.PI / 2 + (index / total) * Math.PI * 2
  const r = radius * Math.max(0, Math.min(1, value))
  return { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) }
}

export function radarPolygon(
  values: number[],
  cx = 110,
  cy = 110,
  radius = 82,
): string {
  return values
    .map((v, i) => {
      const p = radarPoint(i, values.length, v, cx, cy, radius)
      return `${p.x.toFixed(1)},${p.y.toFixed(1)}`
    })
    .join(" ")
}

/** 数轴刻度位置：value 在 [min,max] 内的百分比，夹在 2%–98% 避免压轴。 */
export function axisPercent(value: number, min: number, max: number): number {
  if (max <= min) return 50
  const p = ((value - min) / (max - min)) * 100
  return Math.max(2, Math.min(98, p))
}

/** 维度值归一到雷达用的 0–1（维度分满分 5）。 */
export function dimToRatio(value: number): number {
  return Math.max(0, Math.min(1, value / 5))
}

export type LegendEntry = { label: string; colorVar: string; value?: string }

/** 概念图解的三个步骤文案，与 lib/model 的公式链对应。 */
export const CONCEPT_STEPS: { title: string; detail: string; symbol: string }[] = [
  { title: "逐项打分", detail: "7 维 · 30 项配置，各评 0–5 分", symbol: "Σ" },
  { title: "加总当量", detail: "按公开权重合成配置当量", symbol: "E" },
  { title: "除以价格", detail: "每万元买到多少配置，再与同价位比", symbol: "÷P" },
]

export const DIM_ORDER_FOR_RADAR: DimId[] = ["S", "D", "A", "C", "T", "P", "F"]

/* ── 三张手写 SVG 图的纯几何 / 配色真源（t2-charts）───────────────────────
 *
 * 为什么放在这里：颜色变量、量程、取整口径是图表的「事实」，组件和单测必须
 * 消费同一份。切主题只改 CSS 变量，组件不重算、不重绘；单测不渲染也能断言
 * 变量名与量程。原型 assets 下的元组数据不在这里也不在组件里 import。
 */

/** 五档配色：价位档 0–4 稳定映射 var(--band-1)..var(--band-5)。 */
export const BAND_COLOR_VARS: readonly string[] = [
  "var(--band-1)",
  "var(--band-2)",
  "var(--band-3)",
  "var(--band-4)",
  "var(--band-5)",
]

export function bandColorVar(index: number): string {
  if (!Number.isFinite(index)) return BAND_COLOR_VARS[2]
  const i = Math.max(0, Math.min(BAND_COLOR_VARS.length - 1, Math.trunc(index)))
  return BAND_COLOR_VARS[i]
}

/** 语义色 / 强调色变量：散点 0 线、发散柱状图正负极与估算描边共用。 */
export const POS_COLOR_VAR = "var(--pos)"
export const NEG_COLOR_VAR = "var(--neg)"
export const GOLD_COLOR_VAR = "var(--gold)"

/** 向下 / 向上取整到 step 的整数倍（原型 index.html 的 nice 口径）。 */
export function niceFloor(value: number, step: number): number {
  return step > 0 ? Math.floor(value / step) * step : value
}
export function niceCeil(value: number, step: number): number {
  return step > 0 ? Math.ceil(value / step) * step : value
}

export interface ScatterDomainAxis {
  min: number
  max: number
  step: number
}
export interface ScatterDomain {
  x: ScatterDomainAxis
  y: ScatterDomainAxis
}

/**
 * 散点图 X/Y 全域动态取整范围，口径与原型一致：
 *   x.min = max(0, floor(minP/10)*10 - 2); x.max = ceil((maxP+2)/10)*10
 *   y.min = floor(minV/5)*5 - 2;           y.max = ceil((maxV+2)/5)*5
 * delta 以「百分数」传入（13.1 表示 +13.1%），与 Y 轴 % 标注同单位。
 */
export function scatterDomain(prices: number[], deltasPct: number[]): ScatterDomain {
  const pMin = prices.length ? Math.min(...prices) : 0
  const pMax = prices.length ? Math.max(...prices) : 0
  const vMin = deltasPct.length ? Math.min(...deltasPct) : 0
  const vMax = deltasPct.length ? Math.max(...deltasPct) : 0
  return {
    x: { min: Math.max(0, niceFloor(pMin, 10) - 2), max: niceCeil(pMax + 2, 10), step: 10 },
    y: { min: niceFloor(vMin, 5) - 2, max: niceCeil(vMax + 2, 5), step: 5 },
  }
}

/** 线性比例尺：把 [d0,d1] 映到 [r0,r1]；退化区间落在中点，不会除零。 */
export function linearScale(d0: number, d1: number, r0: number, r1: number): (value: number) => number {
  if (d1 === d0) return () => (r0 + r1) / 2
  return (value: number) => r0 + ((value - d0) / (d1 - d0)) * (r1 - r0)
}

/** 域名内的刻度序列（含 niceFloor(min) 与 max），步长固定。 */
export function axisTicks(min: number, max: number, step: number): number[] {
  if (step <= 0) return []
  const out: number[] = []
  for (let v = niceFloor(min, step); v <= max; v += step) out.push(Math.round(v * 1e6) / 1e6)
  return out
}

/** 雷达图：量程固定 5.0、五层网格、七维。 */
export const RADAR_MAX = 5
export const RADAR_DIM_COUNT = 7
export const RADAR_RINGS: readonly number[] = [1, 2, 3, 4, 5]

/** 某一层网格的七边形顶点串，复用 radarPoint，保证与数据多边形同一映射。 */
export function radarRingPoints(
  level: number,
  cx: number,
  cy: number,
  radius: number,
  count = RADAR_DIM_COUNT,
  max = RADAR_MAX,
): string {
  const ratio = Math.max(0, Math.min(1, level / max))
  return Array.from({ length: count }, (_, i) => {
    const p = radarPoint(i, count, ratio, cx, cy, radius)
    return `${p.x.toFixed(1)},${p.y.toFixed(1)}`
  }).join(" ")
}

/** 发散柱状图：固定量程 ±20%。 */
export const DIVERGING_LIMIT = 20
/** 发散柱状图的水平网格刻度（自上而下）。 */
export const DIVERGING_TICKS: readonly number[] = [20, 15, 10, 5, 0, -5, -10, -15, -20]
