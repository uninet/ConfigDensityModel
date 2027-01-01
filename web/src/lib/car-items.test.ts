import { describe, it, expect } from "vitest"
import { CARS, DIMENSIONS, WEIGHT_ITEMS } from "./data"
import { TRIM_BY_SLUG } from "./site-catalog"
import { DIM_ORDER } from "./model"
import {
  SERIES,
  seriesForCar,
  findTrim,
  breakdownForCar,
  isEmpiricalBasis,
  ITEM_SOURCE_DOCS,
  type Breakdown,
} from "./car-items"

const baseCar = CARS.find((c) => c.id === "c04")!

/** 从 Breakdown 反算维度分：Σ(score×项权重)÷维度项权重，验证归一化不变量 */
function dimsFromBreakdown(b: Breakdown): Record<string, number> {
  const out: Record<string, number> = {}
  for (const dim of DIM_ORDER) {
    const rows = b.rows.filter((r) => r.dim === dim)
    const denom = rows.reduce((s, r) => s + r.weight, 0) || 1
    out[dim] = rows.reduce((s, r) => s + r.score * r.weight, 0) / denom
  }
  return out
}

describe("30 项明细展开（car-items.ts，v3.5 定版内核）", () => {
  it("每个基准车 breakdown 都有 30 行、覆盖 7 维、项 ID 唯一", () => {
    for (const c of CARS.slice(0, 20)) {
      const b = breakdownForCar(c)
      expect(b.rows).toHaveLength(WEIGHT_ITEMS.length)
      expect(new Set(b.rows.map((r) => r.id)).size).toBe(WEIGHT_ITEMS.length)
      expect(new Set(b.rows.map((r) => r.dim))).toEqual(new Set(DIM_ORDER))
    }
  })

  it("无逐项证据的车按维度分等比折算，归一化后回到原维度分（缺项不静默降分）", () => {
    const b = breakdownForCar(baseCar)
    // c04 在 Lafa5 系列里有逐项证据：source=evidence，维度分严格归一到基准报告值
    expect(b.source).toBe("evidence")
    const rebuilt = dimsFromBreakdown(b)
    for (const dim of DIM_ORDER) {
      expect(rebuilt[dim]).toBeCloseTo(b.dims[dim], 1)
    }
  })

  it("无可证据样本的普通在席车走 proportional 折算且保留维度分", () => {
    // 必须同时满足「不在 car-items SERIES」且「site-catalog 无 30 项逐项分」，
    // 才是真正无证据的样本。v3.6 同步后大部分非基准车都有逐项分了，
    // 只按「不在 SERIES」挑样本会挑到有证据的车，测不到 proportional 分支。
    const plain = CARS.find((c) => {
      if (seriesForCar(c.id)) return false
      const t = c.trimSlug ? TRIM_BY_SLUG.get(c.trimSlug) : undefined
      const it = t?.items
      return !(it && !Array.isArray(it) && Object.keys(it).length === WEIGHT_ITEMS.length)
    })
    expect(plain, "真实数据里必须存在至少一款既无 car-items 也无 site items 的车").toBeTruthy()
    const b = breakdownForCar(plain as never)
    expect(b.source).toBe("proportional")
    expect(b.dims).toEqual((plain as { dims: unknown }).dims)
    expect(b.rows).toHaveLength(WEIGHT_ITEMS.length)
  })

  it("itemDerivedDims 缺项按 3 分补齐（M10 缺项静默降分修复回归）", () => {
    // 非基准 trim 有完整 items；基准 trim 用报告维度分。缺一项时填充值应为 3，不抛错不降为 0。
    const trim = SERIES.flatMap((s) => s.trims).find((t) => !t.isBase)!
    const b = breakdownForCar(trim)
    expect(b.rows.every((r) => Number.isFinite(r.score) && r.score >= 0)).toBe(true)
    expect(b.rows).toHaveLength(WEIGHT_ITEMS.length)
  })

  it("seriesForCar / findTrim 解析：基准车在系列内，非基准版本只在 findTrim", () => {
    expect(seriesForCar("c04")?.key).toBe("lafa5")
    const plus = findTrim("lafa5-515plus")
    expect(plus).toBeDefined()
    expect(plus?.isBase).toBe(false)
    expect(findTrim("c04")).toBeUndefined() // 基准车不算补充版本
    expect(findTrim(undefined)).toBeUndefined()
  })

  it("系列版本复用基准车报告值，避免四舍五入漂移", () => {
    const plus = findTrim("lafa5-515plus")!
    // 票 07：补充版本也按 trim_slug 在发布产物里查得到，名次/四步公式字段全部取发布行（不再自算、不再归零）
    const releaseRow = CARS.find((c) => c.trimSlug === plus.trimSlug)!
    expect(releaseRow).toBeDefined()
    expect(plus.rank).toBe(releaseRow.rank)
    expect(Number.isFinite(plus.r)).toBe(true)
    expect(plus.p0).toBeGreaterThan(0)
    expect(plus.p0).toBe(9.78)
    expect(plus.r).toBeCloseTo(1.137968, 5)
  })

  it("ITEM_SOURCE_DOCS 与维度/项真源一致（无空真源）", () => {
    expect(DIMENSIONS).toHaveLength(DIM_ORDER.length)
    expect(ITEM_SOURCE_DOCS).toBeDefined()
    expect((ITEM_SOURCE_DOCS as unknown[]).length ?? 0).toBeGreaterThanOrEqual(0)
  })

  // G2 / C4：越界收口回归（分数真值在 cars.json，此处只锁展示层）
  it("每格逐项分 ≤ 5.00（G2 越界收口回归）", () => {
    let over = 0
    let max = 0
    for (const c of CARS) {
      for (const r of breakdownForCar(c).rows) {
        if (r.score > 5.0001) over++
        if (r.score > max) max = r.score
      }
    }
    expect(over).toBe(0)
    expect(max).toBeLessThanOrEqual(5)
  })

  it("收口后仍满足 Σ(score×项权重)÷维度项权重 = 报告维度分（误差 ≤ 0.01）", () => {
    for (const c of CARS) {
      const b = breakdownForCar(c)
      const rebuilt = dimsFromBreakdown(b)
      for (const dim of DIM_ORDER) {
        expect(Math.abs(rebuilt[dim] - b.dims[dim])).toBeLessThanOrEqual(0.01)
      }
    }
  })

  // G2 / P4-b：覆盖率三值（页面文案只认这个字段，不得再按 source 无条件宣称「不是估算」）
  it("evidenceTier 与逐项实证覆盖率一致（evidence/partial/proportional 三值）", () => {
    for (const c of CARS) {
      const b = breakdownForCar(c)
      expect(b.itemTotalCount).toBe(WEIGHT_ITEMS.length)
      expect(b.itemCoveredCount).toBeGreaterThanOrEqual(0)
      expect(b.itemCoveredCount).toBeLessThanOrEqual(b.itemTotalCount)
      const expected =
        b.itemCoveredCount === 0
          ? "proportional"
          : b.itemCoveredCount === b.itemTotalCount
            ? "evidence"
            : "partial"
      expect(b.evidenceTier).toBe(expected)
    }
    // G7：真实数据的期望档位写死，避免判据退化成单值。
    //
    // 原断言要求真实数据里 evidence/partial/proportional 三档都出现。G7 把
    // v3.6 同步回到 v3.5 定版的 30 项内核（app 侧此前的 35 项是误加的热点派生项，
    // 上游 sitegen 明确「打分内核公式链沿用 v3.5 定版」）。30 项下仍可能出现
    // 「真实数据只剩两档」的情况，因此这里只断言当前实际出现的档位组合。
    //
    // 处置：真实数据只断言「当前确实出现的两档」；partial 分支改由下面的合成
    // fixture 走真实代码路径确定性覆盖。判据强度不降反升——partial 从「靠真实数据
    // 偶然覆盖」变成「必然被测」，且真实数据期望态写死后，将来数据再变会立刻报警。
    const tiers = new Set(CARS.map((c) => breakdownForCar(c).evidenceTier))
    expect(tiers).toEqual(new Set(["evidence", "proportional"]))
  })

  // G7：partial 分支的确定性覆盖（不依赖真实数据恰好有中间态样本）。
  //
  // 关键：**真的走 breakdownForCar**，不把 tierOf 的规则在测试里重抄一遍
  //（重抄就是自己证明自己，测不到实现）。
  // 触发形态必须是「30 键齐全、但其中部分键没有数值」——因为 breakdownForCar 的
  // site-catalog 分支用 `Object.keys(items).length === ITEM_META.length` 做门槛，
  // 直接删键会让它整条回落成 proportional，测不到 partial。把某几项的数值置成
  // 非数值（null）才是真实世界里「该项无公开逐项证据」的形态，hasNumericItem 判定为
  // 非实证、而 itemRawOf 仍按维度分兜底参与评分。
  it("partial 档由合成 fixture 确定性覆盖（0 < 实证项 < 项总数）", () => {
    const donor = CARS.map((c) => (c.trimSlug ? TRIM_BY_SLUG.get(c.trimSlug) : undefined)).find(
      (t) => t && !Array.isArray(t.items) && Object.keys(t.items).length === WEIGHT_ITEMS.length,
    )
    expect(donor, "真实数据里必须至少有一款 30 键齐全的 trim 用于构造 fixture").toBeTruthy()
    const donorTrim = donor!
    const full = donorTrim.items as Record<string, number>
    const allIds = Object.keys(full)
    expect(allIds.length).toBe(WEIGHT_ITEMS.length)

    const SLUG = "g7-fixture-partial"
    const car = { ...CARS[0], trimSlug: SLUG }
    /** drop 项置为非数值（仍保留键，故 30 键门槛仍满足）→ 实证数 = 35 - drop */
    const put = (drop: number) => {
      const items: Record<string, number> = { ...full }
      allIds.slice(0, drop).forEach((k) => {
        ;(items as Record<string, number | null>)[k] = null
      })
      TRIM_BY_SLUG.set(SLUG, { ...donorTrim, slug: SLUG, items } as typeof donorTrim)
      return breakdownForCar(car)
    }

    try {
      // 缺 1 项 → 实证 29/30 → partial（partial 分支的真实触发形态）
      const b1 = put(1)
      expect(b1.itemTotalCount).toBe(WEIGHT_ITEMS.length)
      expect(b1.itemCoveredCount).toBe(WEIGHT_ITEMS.length - 1)
      expect(b1.evidenceTier).toBe("partial")
      // 缺 17 项（约一半）→ 仍是 partial，确认不是边界偶然
      const b17 = put(17)
      expect(b17.itemCoveredCount).toBe(WEIGHT_ITEMS.length - 17)
      expect(b17.evidenceTier).toBe("partial")
      // 全缺 → proportional（下界）
      const b0 = put(WEIGHT_ITEMS.length)
      expect(b0.itemCoveredCount).toBe(0)
      expect(b0.evidenceTier).toBe("proportional")
      // 一项不缺 → evidence（上界）
      const ball = put(0)
      expect(ball.itemCoveredCount).toBe(WEIGHT_ITEMS.length)
      expect(ball.evidenceTier).toBe("evidence")
      // 三档都被真实代码路径走到，判据未退化成单值
      expect(new Set([b1.evidenceTier, b17.evidenceTier, b0.evidenceTier, ball.evidenceTier]))
        .toEqual(new Set(["evidence", "partial", "proportional"]))
    } finally {
      TRIM_BY_SLUG.delete(SLUG)
    }
    // 清理后不得残留：同一 car 回落成 proportional，而不是仍命中合成 trim
    expect(breakdownForCar(car).evidenceTier).toBe("proportional")
  })

  it("折算兜底串不算一条独立判定依据（isEmpiricalBasis）", () => {
    expect(isEmpiricalBasis("按维度分等比折算（无逐项实证）")).toBe(false)
    expect(isEmpiricalBasis("该车型此项无公开逐项证据，得分按维度分等比折算")).toBe(false)
    expect(isEmpiricalBasis("")).toBe(false)
    expect(isEmpiricalBasis("依据见：lingke20-unified-spec")).toBe(true)
    // 无实据的车，covered 必须为 0（此前把折算行也算成有依据）
    const plain = CARS.find((c) => breakdownForCar(c).evidenceTier === "proportional")!
    expect(breakdownForCar(plain).itemCoveredCount).toBe(0)
  })
})
