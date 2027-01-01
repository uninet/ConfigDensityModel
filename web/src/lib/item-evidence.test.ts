import { describe, expect, it } from "vitest"
import evidenceJson from "@/data/item-evidence.json"
import catalog from "@/data/site-catalog.json"
import { evidenceGrade, evidenceMeta } from "./item-evidence"

type EvidenceFile = {
  grades: string
}

const file = evidenceJson as EvidenceFile
const trims = catalog.trims as unknown as { slug: string; items?: Record<string, unknown> | unknown[] }[]

describe("逐项证据等级（展示用）", () => {
  it("按站点目录顺序拼接，覆盖全部有逐项分的车型", () => {
    const withItems = trims.filter((trim) => {
      if (!trim.items || Array.isArray(trim.items)) return false
      return catalog.items.every((item: { id: string }) => typeof (trim.items as Record<string, unknown>)[item.id] === "number")
    })
    expect(withItems.length).toBeGreaterThan(0)
    expect(file.grades).toHaveLength(withItems.length * catalog.items.length)
    expect(file.grades).toMatch(/^[AB△]+$/)
  })

  it("按项 id 取等级，未知项或缺失车型返回 null", () => {
    expect(evidenceGrade("a05-405shuxiang", "S1")).toBe("△")
    expect(evidenceGrade("a05-405shuxiang", "S2")).toBe("B")
    expect(evidenceGrade("a05-405shuxiang", "D3")).toBe("A")
    expect(evidenceGrade("a05-405shuxiang", "NOPE")).toBeNull()
    expect(evidenceGrade("no-such-trim", "S1")).toBeNull()
    expect(evidenceGrade(undefined, "S1")).toBeNull()
  })

  it("三种等级都有可读的中文标签与解释", () => {
    expect(evidenceMeta("A").label).toBe("A · 强证据")
    expect(evidenceMeta("B").label).toBe("B · 中等证据")
    expect(evidenceMeta("△").label).toBe("△ · 弱或未披露")
    expect(evidenceMeta(null).short).toBe("未提供等级")
  })
})
