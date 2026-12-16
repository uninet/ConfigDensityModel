import { describe, expect, it } from "vitest"

import { CARS } from "./data"
import { carHaystack } from "./search"
import catalogJson from "../data/site-catalog.json"

type Car = (typeof CARS)[number]

// 独立 oracle：从原始 JSON 自己算品牌，绝不复用生产 carHaystack，
// 否则测试和生产用同一份错误逻辑就会一起错、互相证明。
const seriesBrand = new Map(catalogJson.series.map((s) => [s.key, s.brand]))
const trimBySlug = new Map(catalogJson.trims.map((t) => [t.slug, t]))
function oracleBrand(car: Car): string {
  const trim = trimBySlug.get(car.trimSlug ?? "")
  return trim ? (seriesBrand.get(trim.series) ?? "") : ""
}

describe("carHaystack：搜索索引覆盖品牌与英文名", () => {
  it("品牌「比亚迪」命中一批车，其中不少车型名里根本没有「比亚迪」三字", () => {
    const hits = CARS.filter((c) => carHaystack(c).includes("比亚迪"))
    expect(hits.length, "品牌搜索应有命中").toBeGreaterThan(0)
    const brandOnly = hits.filter(
      (c) => !c.name.toLowerCase().includes("比亚迪") && oracleBrand(c).includes("比亚迪"),
    )
    expect(brandOnly.length, "应有车型名不含但品牌命中的车").toBeGreaterThan(0)
  })

  it("品牌「特斯拉」命中 9 台，且这些车名里都不含品牌字（0→有的修复）", () => {
    const hits = CARS.filter((c) => carHaystack(c).includes("特斯拉"))
    expect(hits.length).toBe(9)
    expect(hits.every((c) => !c.name.includes("特斯拉"))).toBe(true)
  })

  it("车型名命中不回退：原名含「零跑」的车全部仍命中", () => {
    const byName = CARS.filter((c) => c.name.toLowerCase().includes("零跑"))
    expect(byName.length).toBeGreaterThan(0)
    for (const c of byName) expect(carHaystack(c)).toContain("零跑")
  })

  it("返回串恒为小写，配合调用方小写化查询实现大小写不敏感", () => {
    for (const car of CARS.slice(0, 20)) {
      const h = carHaystack(car)
      expect(h).toBe(h.toLowerCase())
    }
  })
})
