import { describe, it, expect } from "vitest"
import {
  BAND_COLOR_VARS,
  BUCKET_CHART_INDEX,
  DIVERGING_LIMIT,
  DIVERGING_TICKS,
  GOLD_COLOR_VAR,
  NEG_COLOR_VAR,
  POS_COLOR_VAR,
  RADAR_DIM_COUNT,
  RADAR_MAX,
  RADAR_RINGS,
  axisPercent,
  axisTicks,
  bandColorVar,
  bucketColorVar,
  dimToRatio,
  linearScale,
  niceCeil,
  niceFloor,
  radarPoint,
  radarPolygon,
  radarRingPoints,
  scatterDomain,
  silhouetteOf,
} from "./visuals"

describe("程序化图示的纯逻辑", () => {
  it("价位档到 chart 色是稳定映射，未知档回退到中性色", () => {
    expect(Object.keys(BUCKET_CHART_INDEX)).toEqual(["lt10", "10to15", "15to20", "20to30", "gte30"])
    expect(bucketColorVar("20to30")).toBe("var(--chart-4)")
    expect(bucketColorVar("unknown")).toBe("var(--chart-12)")
  })

  it("7 类车身归并成 5 种剪影，未知按三厢处理", () => {
    expect(silhouetteOf("SUV")).toBe("suv")
    expect(silhouetteOf("轿跑SUV")).toBe("suv")
    expect(silhouetteOf("掀背轿车")).toBe("hatch")
    expect(silhouetteOf("MPV")).toBe("mpv")
    expect(silhouetteOf(undefined)).toBe("sedan")
  })

  it("雷达顶点：第 0 轴正上方，value 线性映射到半径并夹在 0–1", () => {
    const top = radarPoint(0, 7, 1, 100, 100, 50)
    expect(top.x).toBeCloseTo(100)
    expect(top.y).toBeCloseTo(50)
    expect(radarPoint(0, 7, 2, 100, 100, 50).y).toBeCloseTo(50) // 夹到 1
    expect(radarPoint(0, 7, -1, 100, 100, 50).y).toBeCloseTo(100) // 夹到 0
    expect(radarPolygon([1, 1, 1, 1, 1, 1, 1]).split(" ").length).toBe(7)
  })

  it("数轴夹在 2%–98%，端点不会压轴", () => {
    expect(axisPercent(0, 0, 100)).toBe(2)
    expect(axisPercent(100, 0, 100)).toBe(98)
    expect(axisPercent(50, 0, 100)).toBe(50)
    expect(axisPercent(5, 5, 5)).toBe(50) // 退化区间不崩
  })

  it("维度分 0–5 归一到雷达 0–1", () => {
    expect(dimToRatio(0)).toBe(0)
    expect(dimToRatio(2.5)).toBe(0.5)
    expect(dimToRatio(5)).toBe(1)
    expect(dimToRatio(6)).toBe(1)
  })
})

describe("三张手写 SVG 图的纯逻辑（t2-charts）", () => {
  it("五档配色是 var(--band-1..5)，越界夹取，未知非数回退中档", () => {
    expect(BAND_COLOR_VARS).toEqual([
      "var(--band-1)",
      "var(--band-2)",
      "var(--band-3)",
      "var(--band-4)",
      "var(--band-5)",
    ])
    expect(bandColorVar(0)).toBe("var(--band-1)")
    expect(bandColorVar(4)).toBe("var(--band-5)")
    expect(bandColorVar(-3)).toBe("var(--band-1)")
    expect(bandColorVar(99)).toBe("var(--band-5)")
    expect(bandColorVar(Number.NaN)).toBe("var(--band-3)")
  })

  it("语义色/强调色都是 CSS 变量名，切主题不重绘", () => {
    expect(POS_COLOR_VAR).toBe("var(--pos)")
    expect(NEG_COLOR_VAR).toBe("var(--neg)")
    expect(GOLD_COLOR_VAR).toBe("var(--gold)")
  })

  it("nice 取整与刻度序列按全域动态生成", () => {
    expect(niceFloor(13, 10)).toBe(10)
    expect(niceFloor(-19.4, 5)).toBe(-20)
    expect(niceCeil(13.1, 10)).toBe(20)
    expect(niceCeil(63, 5)).toBe(65)
    expect(axisTicks(-8, 12, 5)).toEqual([-10, -5, 0, 5, 10])
  })

  it("散点域按数据全域动态取整：价格按 10、delta 按 5 并留边距", () => {
    const domain = scatterDomain([7.99, 13.5, 68], [-19.4, 0, 13.1])
    // x.min = max(0, floor(7.99/10)*10 - 2) = 0; x.max = ceil((68+2)/10)*10 = 70
    expect(domain.x).toEqual({ min: 0, max: 70, step: 10 })
    // y: floor(-19.4/5)*5-2 = -22; ceil((13.1+2)/5)*5 = 20
    expect(domain.y).toEqual({ min: -22, max: 20, step: 5 })
    const empty = scatterDomain([], [])
    expect(empty.x.max).toBeGreaterThanOrEqual(empty.x.min)
  })

  it("线性比例尺把全域映射到绘图区，退化区间落中点", () => {
    const sx = linearScale(0, 100, 56, 602)
    expect(sx(0)).toBe(56)
    expect(sx(100)).toBe(602)
    expect(sx(50)).toBe(329)
    expect(linearScale(5, 5, 10, 20)(5)).toBe(15)
  })

  it("雷达量程固定 5.0 / 五层网格 / 七维，环顶点 7 个且不越界", () => {
    expect(RADAR_MAX).toBe(5)
    expect(RADAR_DIM_COUNT).toBe(7)
    expect(RADAR_RINGS).toEqual([1, 2, 3, 4, 5])
    const full = radarRingPoints(5, 200, 195, 140)
    expect(full.split(" ").length).toBe(7)
    const top = radarRingPoints(5, 200, 195, 140).split(" ")[0].split(",").map(Number)
    expect(top[1]).toBeCloseTo(55) // 195 - 140 = 55，第 0 轴正上方
    const inner = radarRingPoints(1, 200, 195, 140).split(" ")[0].split(",").map(Number)
    expect(inner[1]).toBeCloseTo(167) // 195 - 28 = 167
  })

  it("发散柱状图量程固定 ±20，九档网格含加粗 0 轴", () => {
    expect(DIVERGING_LIMIT).toBe(20)
    expect(DIVERGING_TICKS).toEqual([20, 15, 10, 5, 0, -5, -10, -15, -20])
    expect(DIVERGING_TICKS.filter((v) => v === 0).length).toBe(1)
  })
})
