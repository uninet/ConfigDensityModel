import { describe, it, expect } from "vitest"
import { CARS } from "@/lib/data"
import { effectiveDensity, effectiveK, kIgnored } from "@/lib/peer"
import { displayDensity } from "@/lib/display-density"

describe("display-density · 展示密度 read model（架构审查候选 #4）", () => {
  it("全库每台车的展示密度与 peer 层生效口径逐字一致", () => {
    for (const car of CARS) {
      const d = displayDensity(car)
      expect(d.density).toBeCloseTo(effectiveDensity(car), 12)
      expect(d.densityText).toBe(effectiveDensity(car).toFixed(3))
      expect(d.k).toBe(effectiveK(car))
      expect(d.kIgnored).toBe(kIgnored(car))
    }
  })

  it("无条款的原始 K 一律按 1.00：read model 不暴露被忽略的原始 K 作为生效值", () => {
    for (const car of CARS) {
      const d = displayDensity(car)
      if (d.kIgnored) {
        expect(d.k).toBe(1)
        expect(d.kNote).toContain("按 1.00 处理")
      } else {
        expect(d.kNote).toBe("")
      }
    }
  })

  it("densityText 是页面唯一展示字符串，不再从 car.density 直接派生", () => {
    const car = CARS[0]
    const d = displayDensity(car)
    expect(d.densityText).toBe(d.density.toFixed(3))
    expect(typeof d.densityText).toBe("string")
  })
})
