import { describe, it, expect } from "vitest"
import { GATE_FAIL_IDS, gateFailIdList } from "@/pages/gate-flags"
import carsJson from "@/data/cars.json"

/**
 * G4② · 前端侧 C9 恒等断言（captain 裁决：本方案成立的前提，不可省）。
 *
 * gate-flags.ts 是 22 个 ❌ id 的极小常量（避免把全量 cars.json 拉回
 * 首屏预取链）。数据副本就有漂移风险，所以这里把它和真源现场派生值逐项对账：
 * 上游 gate 一旦漂移，validate_data.mjs 的 C9 会先失败；若有人只改了数据、
 * 没同步常量，本断言立即失败。二者构成「数据侧 C9 + 前端侧 C9」双门禁。
 */
type GateRow = { id: string; gateLabel?: string | null }
const ROWS = (carsJson as unknown as { cars: GateRow[] }).cars
const TRUTH_FAIL_IDS = ROWS.filter((c) => c.gateLabel === "❌").map((c) => c.id).sort()

describe("G4② · gate-flags 常量 ≡ cars.json 真源（前端侧 C9 恒等断言）", () => {
  it("❌ id 集合恒等于从 cars.json 现场 filter(gateLabel==='❌')", () => {
    expect(GATE_FAIL_IDS.size).toBe(TRUTH_FAIL_IDS.length)
    expect(gateFailIdList()).toEqual(TRUTH_FAIL_IDS)
  })

  it("真源分档仍是 ❌22 / ⚠️102 / ✅259 / null13，常量只锁 ❌22", () => {
    const fail = ROWS.filter((c) => c.gateLabel === "❌").length
    const warn = ROWS.filter((c) => c.gateLabel === "⚠️").length
    const pass = ROWS.filter((c) => c.gateLabel === "✅").length
    const nil = ROWS.filter((c) => !c.gateLabel).length
    expect([fail, warn, pass, nil]).toEqual([22, 102, 259, 13])
    // gate≠❌ = 374（上游终榜域），其中 13 款 research-pending 无判定
    expect(ROWS.length - fail).toBe(374)
    expect(warn + pass).toBe(361)
  })

  it("常量无重复 id、格式合法，且逐字钉死决策文档 §2.1 的 22 款", () => {
    const list = [...GATE_FAIL_IDS]
    expect(new Set(list).size).toBe(list.length)
    for (const id of list) expect(id).toMatch(/^c\d+$/)
    expect(gateFailIdList()).toEqual(
      [
        "c126", "c168", "c191", "c192", "c259", "c260", "c261", "c262", "c263",
        "c267", "c268", "c272", "c273", "c274", "c276", "c401", "c402", "c403", "c404",
        "c48", "c49", "c50",
      ].sort(),
    )
  })
})
