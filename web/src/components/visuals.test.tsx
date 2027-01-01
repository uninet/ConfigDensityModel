import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import {
  BandLegend,
  CarSilhouette,
  ConceptFlow,
  DimRadar,
  ValueAxis,
} from "./visuals"
import { DIM_NAMES } from "@/lib/model"
import { CARS } from "@/lib/data"
import type { DimId } from "@/lib/types"
import { PeerScatter, type ScatterPoint, type ScatterBest } from "./peer-scatter"
import { RadarChart } from "./radar-chart"
import { DivergingBar, type DivergingBarDatum } from "./diverging-bar"

const DIMS = Object.fromEntries(
  (["S", "D", "A", "C", "T", "P", "F"] as DimId[]).map((d) => [d, 4]),
) as Record<DimId, number>

describe("程序化图示组件", () => {
  it("车形剪影输出可访问 SVG，按车身类型给出不同路径", () => {
    const suv = renderToStaticMarkup(<CarSilhouette bodyType="SUV" />)
    const sedan = renderToStaticMarkup(<CarSilhouette bodyType="三厢车" />)
    expect(suv).toContain("role=\"img\"")
    expect(suv).toContain("aria-label")
    expect(suv).not.toBe(sedan) // 两种轮廓路径不同
  })

  it("七维雷达把每维的读数写进 aria-label，且不缺失顶点", () => {
    const html = renderToStaticMarkup(<DimRadar dims={DIMS} names={DIM_NAMES} />)
    expect(html).toContain("role=\"img\"")
    for (const d of Object.keys(DIMS) as DimId[]) {
      expect(html).toContain(DIM_NAMES[d])
    }
    expect(html.match(/<circle/g)?.length).toBe(7) // 7 个数据顶点
  })

  it("概念图解按 Σ→E→÷P 三步渲染", () => {
    const html = renderToStaticMarkup(<ConceptFlow />)
    expect(html).toContain("Σ")
    expect(html).toContain("E")
    expect(html).toContain("÷P")
    expect((html.match(/concept-step/g) || []).length).toBe(3)
  })

  it("数轴把数值与区间写进无障碍说明", () => {
    const html = renderToStaticMarkup(
      <ValueAxis value={13.1} min={-20} max={30} label="比同价位" valueLabel="+13.1%" />,
    )
    expect(html).toContain("aria-label")
    expect(html).toContain("+13.1%")
  })

  it("档位列图沿用稳定的 chart 配色", () => {
    const html = renderToStaticMarkup(
      <BandLegend bucketIds={["lt10", "gte30"]} labels={{ lt10: "10万以下", gte30: "30万以上" }} />,
    )
    expect(html).toContain("var(--chart-2)")
    expect(html).toContain("var(--chart-5)")
  })
})

/* ── t2-charts：三个手写 SVG 图组件 ───────────────────────────────────── */

const SCATTER_POINTS: ScatterPoint[] = [
  { id: "a", label: "A 车", price: 8, deltaPct: 13, band: 0 },
  { id: "b", label: "B 车", price: 12, deltaPct: -19.4, band: 1 },
  { id: "c", label: "C 车", price: 25, deltaPct: 0, band: 3 },
  { id: "d", label: "D 车", price: 45, deltaPct: 5, band: 4 },
]
const SCATTER_BESTS: ScatterBest[] = [
  { id: "a", label: "A 车", price: 8, deltaPct: 13, bandNumber: 1 },
  { id: "b", label: "B 车", price: 12, deltaPct: -19.4, bandNumber: 2 },
]

describe("CF-03 全量散点图组件", () => {
  it("按传入点数全量绘制、不抽样，五档配色与 fill-opacity=.42 落在圆点上", () => {
    const html = renderToStaticMarkup(
      <PeerScatter points={SCATTER_POINTS} bests={SCATTER_BESTS} />,
    )
    expect(html).toContain('role="img"')
    expect(html).toContain("aria-label")
    // 数据点：4 个 .pt（不含两个空心圈 .best）
    expect((html.match(/class="pt"/g) || []).length).toBe(4)
    expect(html).toContain('fill-opacity="0.42"')
    expect(html).toContain('r="3.2"')
    // 五档配色变量名都在图例里出现
    for (let i = 1; i <= 5; i += 1) expect(html).toContain(`var(--band-${i})`)
  })

  it("5 个档内最优是空心圈 + 数字 1–5 色盲冗余，0 基准线用 --pos 虚线", () => {
    const html = renderToStaticMarkup(
      <PeerScatter points={SCATTER_POINTS} bests={SCATTER_BESTS} />,
    )
    expect(html).toContain('class="best"')
    expect(html).toContain('fill="none"')
    expect(html).toContain('class="best-num"')
    expect(html).toContain(">1</text>")
    expect(html).toContain(">2</text>")
    expect(html).toContain('stroke="var(--pos)"')
    expect(html).toContain('stroke-dasharray="6 4"')
    expect(html).toContain("同价位典型水平=0")
  })

  it("点可键盘访问：role=link、tabindex、Enter/Space 的 handler 来自 onPointActivate", () => {
    const html = renderToStaticMarkup(<PeerScatter points={SCATTER_POINTS} bests={[]} />)
    expect(html).toContain('role="link"')
    expect(html).toContain('tabindex="0"')
    expect(html).toContain("查看 A 车 详情")
  })

  it("缺省 props 时由数据层重建全量散点", () => {
    const html = renderToStaticMarkup(<PeerScatter />)
    expect((html.match(/class="pt"/g) || []).length).toBe(CARS.length)
  })

  it("水合门禁：百分比文本无 %% 且不含原始浮点末位（prerender 与 CSR 一致）", () => {
    // 真实数据里有 peerDelta*100 的长浮点；若直接进 <title> 文本节点，
    // Node 与浏览器末位不同会触发 React #418 水合失败。
    const html = renderToStaticMarkup(<PeerScatter />)
    expect(html).not.toContain("%%")
    // 不应出现 5 位以上小数的原始浮点百分比（如 +3.168901438606331%）
    expect(html).not.toMatch(/[+-]?\d+\.\d{5,}%/)
    // 整数刻度保留简洁显示（Number(toFixed(1)) 去尾随 .0，不出现 "20.0%"）
    expect(html).toContain(">0%")
    expect(html).not.toMatch(/\d+\.0%/)
  })
})

describe("CF-06 / CF-12 七维雷达图组件", () => {
  const names = DIM_NAMES

  it("viewBox 400×400、量程 5.0、五层网格、七维顶点与数字标签", () => {
    const html = renderToStaticMarkup(
      <RadarChart values={[4, 3, 4.72, 3, 3.5, 2, 4]} names={names} />,
    )
    expect(html).toContain('viewBox="0 0 400 400"')
    expect(html).toContain('role="img"')
    expect(html).toContain("满分 5.0")
    // 五层网格 + 一个数据多边形
    expect((html.match(/class="grid"/g) || []).length).toBe(5)
    expect(html).toContain('class="shape"')
    // 7 个顶点圆点
    expect((html.match(/class="dot"/g) || []).length).toBe(7)
    // 七维名都出现
    for (const d of ["S", "D", "A", "C", "T", "P", "F"] as DimId[]) {
      expect(html).toContain(names[d])
    }
    // 环刻度 1–5 + 数字读数
    expect(html).toContain(">5</text>")
    expect(html).toContain("4.72")
  })

  it("尺寸参数化供对比台 300×300 复用，强调色用 var(--gold)", () => {
    const html = renderToStaticMarkup(
      <RadarChart values={[4, 4, 4, 4, 4, 4, 4]} names={names} size={300} label="对比车雷达" />,
    )
    expect(html).toContain('viewBox="0 0 400 400"')
    expect(html).toContain('width="300"')
    expect(html).toContain('height="300"')
    expect(html).toContain('var(--gold)')
    expect(html).toContain("对比车雷达")
  })

  it("越界值夹到 [0,5]，不会画到 viewBox 外", () => {
    const html = renderToStaticMarkup(
      <RadarChart values={[9, -3, 5, 0, 2, 6, 1]} names={names} />,
    )
    // 夹取后最大 5.00、最小 0.00 都出现在数字标签中
    expect(html).toContain("5.00")
    expect(html).toContain("0.00")
  })
})

describe("CF-09 发散柱状图组件", () => {
  const DATA: DivergingBarDatum[] = [
    { id: "1", name: "星愿 410km", price: 7.98, deltaPct: 15.4 },
    { id: "2", name: "秦L DM-i", price: 11.98, deltaPct: -12.3, estimated: true },
    { id: "3", name: "海豹", price: 18.98, deltaPct: 0 },
  ]

  it("viewBox 900×300、固定量程 ±20、九档网格含加粗 0 轴", () => {
    const html = renderToStaticMarkup(<DivergingBar data={DATA} />)
    expect(html).toContain('viewBox="0 0 900 300"')
    expect(html).toContain('role="img"')
    expect(html).toContain("±20%")
    // 9 条水平网格
    expect((html.match(/class="grid/g) || []).length).toBe(9)
    expect(html).toContain('class="grid zero"')
    expect(html).toContain('stroke-width="2"')
  })

  it("金=正 / 红=负 / 虚线描边=估算，柱上下标数值与 X 轴短名+价格", () => {
    const html = renderToStaticMarkup(<DivergingBar data={DATA} />)
    expect(html).toContain('fill="var(--gold)"')
    expect(html).toContain('fill="var(--neg)"')
    expect(html).toContain('class="bar neg est"')
    expect(html).toContain('stroke-dasharray="4 3"')
    // 上下标数值：+15.4%、−12.3%、0%
    expect(html).toContain("+15.4%")
    expect(html).toContain("-12.3%")
    // X 轴短名（截 6 字）+ 价格
    expect(html).toContain("星愿")
    expect(html).toContain("7.98万")
  })

  it("超出 ±20 的值被夹取，保证跨车系可比", () => {
    const html = renderToStaticMarkup(
      <DivergingBar data={[{ id: "x", name: "极端", price: 30, deltaPct: 99 }]} />,
    )
    expect(html).toContain("+99%") // 标注显示原值
    // 柱高被夹：CH = 300-20-64 = 216, SCALE_Y = 216/2/20 = 5.4, 20*5.4 = 108
    expect(html).toContain('height="108.0"')
  })

  it("水合门禁：柱标百分比不含原始浮点末位", () => {
    const html = renderToStaticMarkup(
      <DivergingBar
        data={[{ id: "x", name: "浮点", price: 30, deltaPct: 3.168901438606331 }]}
      />,
    )
    expect(html).toContain("+3.2%")
    expect(html).not.toMatch(/[+-]?\d+\.\d{5,}%/)
  })
})
