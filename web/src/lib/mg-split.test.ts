import { describe, it, expect } from "vitest"
import siteCatalog from "@/data/site-catalog.json"
import carItems from "@/data/car-items.json"
import carsJson from "@/data/cars.json"

/**
 * t4/t19 / P1：MG4 与 MG4X 是两个独立车系，展示层不得再合并。
 * 只读三个数据文件（不修改生产源码），断言拆分结果与跨文件一致性。
 */
const MERGED = /MG4\s*\/\s*MG4X|MG4\/MG4X/

describe("MG4 / MG4X 拆分为两个独立车系（t4+t19 / P1）", () => {
  const sc = siteCatalog as unknown as {
    meta: { seriesCount: number; pageCount: number; trimCount: number }
    series: { key: string; name: string; trimSlugs: string[]; bestSlug: string }[]
    trims: { slug: string; series: string; name: string }[]
  }
  const ci = carItems as unknown as {
    series: { key: string; name: string; trims: { id: string }[] }[]
  }
  const cars = carsJson.cars as { id: string; trimSlug: string | null; name: string; series: string | null }[]

  it("site-catalog：MG4/MG4X 拆分不回退（series 数、页面数、trim 数与 meta 自洽）", () => {
    // 具体车数随上游同步变化（v3.6 起 84 车系 / 353 版本 / 439 页），
    // 这里守的是「meta 三个计数必须与数组实际长度一致」——拆分回退会立刻让它们对不上。
    expect(sc.series).toHaveLength(sc.meta.seriesCount)
    expect(sc.trims).toHaveLength(sc.meta.trimCount)
    expect(sc.meta.pageCount).toBe(sc.meta.seriesCount + sc.meta.trimCount + 2)
    expect(sc.meta.seriesCount).toBeGreaterThanOrEqual(46)
    expect(sc.meta.trimCount).toBeGreaterThanOrEqual(276)
  })

  it("site-catalog：mg4 与 mg4x 是两个独立 series，分别 8 / 4 款（13 补评分后 mg4 增 1）", () => {
    const mg4 = sc.series.find((s) => s.key === "mg4")
    const mg4x = sc.series.find((s) => s.key === "mg4x")
    expect(mg4).toBeDefined()
    expect(mg4x).toBeDefined()
    expect(mg4!.name).toBe("MG4")
    expect(mg4x!.name).toBe("MG4X")
    expect(mg4!.trimSlugs).toHaveLength(8)
    expect(mg4x!.trimSlugs).toHaveLength(4)
    // 两车系 slug 集合无交集
    const overlap = mg4!.trimSlugs.filter((s) => mg4x!.trimSlugs.includes(s))
    expect(overlap).toEqual([])
  })

  it("site-catalog：437从容(bestSlug)归 MG4，不归 MG4X", () => {
    const mg4 = sc.series.find((s) => s.key === "mg4")!
    const mg4x = sc.series.find((s) => s.key === "mg4x")!
    expect(mg4.bestSlug).toBe("mg4-437congrong")
    expect(mg4.trimSlugs).toContain("mg4-437congrong")
    expect(mg4x.trimSlugs).not.toContain("mg4-437congrong")
  })

  it("三文件无合并名残留：series 名与 trim 名均不含 MG4 / MG4X 或 MG4/MG4X", () => {
    for (const s of sc.series) expect(MERGED.test(s.name), `series ${s.key} 名为 ${s.name}`).toBe(false)
    for (const t of sc.trims) expect(MERGED.test(t.name), `trim ${t.slug} 名为 ${t.name}`).toBe(false)
    for (const s of ci.series) expect(MERGED.test(s.name), `car-items series ${s.key}`).toBe(false)
    for (const c of cars) expect(MERGED.test(c.name), `cars ${c.id} 名为 ${c.name}`).toBe(false)
  })

  it("跨文件一致：car-items 与 site-catalog 的 mg4/mg4x 各 8/4 款，437从容归 MG4", () => {
    const ciMg4 = ci.series.find((s) => s.key === "mg4")
    const ciMg4x = ci.series.find((s) => s.key === "mg4x")
    expect(ciMg4?.trims).toHaveLength(8)
    expect(ciMg4x?.trims).toHaveLength(4)
    expect(ciMg4?.trims.some((t) => t.id === "c169")).toBe(true) // 437从容
    expect(ciMg4x?.trims.some((t) => t.id === "c169")).toBe(false)

    const c169 = cars.find((c) => c.id === "c169")!
    expect(c169.trimSlug).toBe("mg4-437congrong")
    expect(c169.series).toBe("mg4")
    expect(c169.name.startsWith("MG4 ")).toBe(true)
  })

  it("cars.json 中所有 mg4-* / mg4x-* trimSlug 归属到正确 series（前缀权威）", () => {
    for (const c of cars) {
      const slug = c.trimSlug ?? ""
      if (slug.startsWith("mg4x-")) expect(c.series).toBe("mg4x")
      else if (slug.startsWith("mg4-")) expect(c.series).toBe("mg4")
    }
  })
})
