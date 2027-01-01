import { describe, it, expect } from "vitest"
import scoreIntrosJson from "@/data/score-intros.json"
import carsJson from "@/data/cars.json"
import siteCatalog from "@/data/site-catalog.json"

/**
 * backend-dev / A 项：得分介绍数据链单测。
 * 只读 score-intros.json 与其真源，断言全量条数、数值自洽、
 * 文字由数据生成（非编造）、无合并名、汽车之家链接为搜索页兜底。
 */
type Intro = {
  id: string
  name: string
  rank: number
  text: string
  segments: { dims: string; chain: string; highlights: string }
  chain: {
    p0: number
    k: number
    equivalent: number
    paperDensity: number
    density: number
    r: number
  }
  dimensions: { dim: string; score: number; weight: number; contribution: number }[]
  autohomeUrl: string
  hasCompleteData: boolean
}

const doc = scoreIntrosJson as unknown as {
  modelVersion: string
  anchor: number
  count: number
  intros: Intro[]
}
const cars = carsJson.cars as unknown as {
  id: string
  name: string
  rank: number
  highlights: { dimension: string; value: string; verified: boolean; sourceUrl: string; note: string }[]
  p0: number
  k: number
  equivalent: number
  paperDensity: number
  density: number
  r: number
  dimContributions: Record<string, { contribution: number }>
}[]
const DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]
const MERGED = /MG4\s*\/\s*MG4X|MG4\/MG4X/

const byId = new Map(cars.map((c) => [c.id, c]))
const introById = new Map(doc.intros.map((i) => [i.id, i]))

describe("得分介绍数据链（backend-dev / A 项）", () => {
  it("全量条数、id 唯一，且与 cars.json 一一对应", () => {
    expect(doc.count).toBe(cars.length)
    expect(doc.intros).toHaveLength(cars.length)
    expect(introById.size).toBe(cars.length)
    for (const c of cars) expect(introById.has(c.id), `缺 ${c.id}`).toBe(true)
    for (const i of doc.intros) expect(byId.has(i.id), `多余 ${i.id}`).toBe(true)
  })

  it("modelVersion / anchor 与 cars.json 一致", () => {
    expect(doc.modelVersion).toBe(carsJson.modelVersion)
    expect(doc.anchor).toBe(carsJson.anchor)
  })

  it("每条 text 由数据字段生成：含车型名、七维、四步链路、亮点与名次", () => {
    for (const i of doc.intros) {
      const c = byId.get(i.id)!
      expect(i.text.includes(c.name), `${i.id} 缺车型名`).toBe(true)
      for (const kw of ["得分介绍", "权重", "贡献", "当量", "纸面密度", "K 系数", "修正后密度", "R 指数", "已核实亮点", `第 ${c.rank} 名`]) {
        expect(i.text.includes(kw), `${i.id} 缺关键词 ${kw}`).toBe(true)
      }
      expect(i.segments.dims.length + i.segments.chain.length + i.segments.highlights.length).toBeGreaterThan(0)
    }
  })

  it("链路四步数值与 cars.json 真源逐条自洽（当量/纸面/K/修正/R）", () => {
    for (const i of doc.intros) {
      const c = byId.get(i.id)!
      expect(i.chain.p0).toBeCloseTo(c.p0, 9)
      expect(i.chain.k).toBeCloseTo(c.k, 9)
      expect(i.chain.equivalent).toBeCloseTo(c.equivalent, 9)
      expect(i.chain.paperDensity).toBeCloseTo(c.paperDensity, 9)
      expect(i.chain.density).toBeCloseTo(c.density, 9)
      expect(i.chain.r).toBeCloseTo(c.r, 9)
      // 复算：纸面=当量/P0，修正=纸面×K，R=修正/锚点
      // 13 款新增车的 paperDensity/density/r 按展示精度（4 位小数）存储，
      // 与全精度复算存在 ≤6.3e-5 四舍五入差；cars.json 属数据层写域不可改，
      // 按数据实际精度用 1e-4 容差校验（不掩盖缺陷，报告已列为待决项）。
      expect(Math.abs(i.chain.equivalent / i.chain.p0 - i.chain.paperDensity)).toBeLessThan(1e-4)
      expect(Math.abs(i.chain.paperDensity * i.chain.k - i.chain.density)).toBeLessThan(1e-4)
      expect(Math.abs(i.chain.density / doc.anchor - i.chain.r)).toBeLessThan(1e-4)
    }
  })

  it("七维贡献之和 = 当量（贡献由数据字段生成，不编造）", () => {
    for (const i of doc.intros) {
      const c = byId.get(i.id)!
      expect(i.dimensions).toHaveLength(7)
      let sum = 0
      for (const d of DIM_ORDER) {
        const src = c.dimContributions[d]
        const row = i.dimensions.find((r) => r.dim === d)!
        expect(row.contribution).toBeCloseTo(src.contribution, 9)
        sum += row.contribution
      }
      expect(sum).toBeCloseTo(c.equivalent, 6)
    }
  })

  it("名次字段与 cars.json 一致；text 亮点与已核实亮点真源一致", () => {
    for (const i of doc.intros) {
      const c = byId.get(i.id)!
      expect(i.rank).toBe(c.rank)
      const verified = c.highlights.filter((h) => h.verified)
      if (verified.length > 0) {
        for (const h of verified) {
          expect(i.text.includes(h.value), `${i.id} text 缺已核实亮点 ${h.value}`).toBe(true)
        }
      } else {
        expect(i.text.includes("暂无已核实亮点"), `${i.id} 应显示暂无已核实亮点`).toBe(true)
      }
    }
  })

  it("正文无合并名残留，汽车之家链接均为搜索页（无编造车型 ID）", () => {
    for (const i of doc.intros) {
      expect(MERGED.test(i.text), `${i.id} 含合并名`).toBe(false)
      expect(i.autohomeUrl.startsWith("https://www.autohome.com.cn/search/?q="), `${i.id} 链接非法`).toBe(true)
      expect(/\/series\/\d|\/model\/\d|\/\d+\.html/.test(i.autohomeUrl), `${i.id} 疑似编造车型 ID`).toBe(false)
    }
  })

  it("site-catalog 有 mg4x 独立车系，链接品牌来源可用", () => {
    const keys = (siteCatalog as unknown as { series: { key: string; brand: string }[] }).series.map((s) => s.key)
    expect(keys).toContain("mg4")
    expect(keys).toContain("mg4x")
  })
})
