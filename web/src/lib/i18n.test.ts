import { describe, expect, it } from "vitest"
import releaseResults from "@/data/release.results.json"
import paramsJson from "@/data/vehicle-params.json"
import catalogJson from "@/data/site-catalog.json"
import {
  alternateEnPath,
  alternateZhPath,
  buildEnCatalog,
  carNameEn,
  dimLabelEn,
  energyLabelEn,
  formatPriceEn,
  itemLabelEn,
  priceBandLabelEn,
  rBandLabelEn,
  specLabelEn,
  specValueEn,
} from "./i18n"

type Row = Parameters<typeof buildEnCatalog>[0][number]
const ALL_RESULTS = (releaseResults as { results: Row[] }).results

describe("i18n English pure helpers", () => {
  it("translates 7 dimensions, 30 items, R bands, price bands and energy labels", () => {
    for (const id of ["S", "D", "A", "C", "T", "P", "F"]) {
      expect(dimLabelEn(id)).toMatch(/^[A-Za-z &]+$/)
    }
    const ids = [
      "S1", "S2", "S3", "D1", "D2", "D3", "D4", "D5", "D6", "A1", "A2", "A3",
      "C1", "C2", "C3", "C4", "C5", "C6", "C7", "T1", "T2", "T3",
      "P1", "P2", "P3", "P4", "F1", "F2", "F3", "F4",
    ]
    expect(ids).toHaveLength(30)
    for (const id of ids) expect(itemLabelEn(id)).not.toMatch(/[\u4e00-\u9fff]|\{\{/)
    expect(rBandLabelEn("super")).toBe("Best Value")
    expect(rBandLabelEn("floor")).toBe("Low Value")
    expect(priceBandLabelEn("10to15")).toContain("100,000")
    expect(energyLabelEn("纯电")).toBe("BEV")
  })

  it("formats CNY prices explicitly and never leaks template placeholders", () => {
    expect(formatPriceEn(10.99)).toBe("¥109,900")
    expect(carNameEn("non-existent", "comfort-405")).toBe("Comfort 405")
    expect(carNameEn("{{bad}}")).not.toContain("{{")
    expect(energyLabelEn(null)).toBe("—")
  })

  it("builds a complete English catalog of 399 uniquely named models", () => {
    const list = buildEnCatalog(ALL_RESULTS, (catalogJson as unknown as { trims: Parameters<typeof buildEnCatalog>[1] }).trims)
    expect(list).toHaveLength(399)
    expect(new Set(list.map((c) => c.nameEn)).size).toBe(399)
    expect(new Set(list.map((c) => c.detailPathEn)).size).toBe(399)
    for (const c of list) {
      expect(c.nameEn).not.toMatch(/\{\{|\}\}/)
      expect(c.detailPathEn.startsWith("/en/cars/")).toBe(true)
    }
  })

  it("covers all spec labels from full parameter sheets and maps values", () => {
    const doc = paramsJson as unknown as {
      params: Record<string, { groups: Array<{ label: string; subgroups: Array<{ label: string; items: Array<{ label: string; value: string }> }> }> }>
    }
    let count = 0
    for (const sheet of Object.values(doc.params)) {
      for (const g of sheet.groups) {
        for (const sg of g.subgroups) {
          for (const item of sg.items) {
            expect(specLabelEn(item.label)).not.toBe("")
            expect(specValueEn(item.value)).not.toBe("")
            count += 1
          }
        }
      }
    }
    expect(count).toBeGreaterThan(5000)
    expect(specLabelEn("电池能量(kWh)")).toBe("Battery Capacity (kWh)")
  })

  it("maps bidirectional alternate paths between Chinese and English routes", () => {
    expect(alternateEnPath("/rankings")).toBe("/en/rankings")
    expect(alternateZhPath("/en/cars/leapmotor-a05/comfort-405")).toBe("/cars/leapmotor-a05/comfort-405")
    expect(alternateEnPath("/cars/a/b/")).toBe("/en/cars/a/b")
  })
})
