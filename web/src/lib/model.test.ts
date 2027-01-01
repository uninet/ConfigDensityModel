import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { describe, it, expect } from "vitest"
import { CARS, ANCHOR, WEIGHT_ITEMS, DIMENSIONS, findCar, findCarByName } from "./data"
import {
  R_BANDS,
  rBandOf,
  HIGHLIGHT_DIMENSIONS,
  seatRankOf,
  CHAIN_STEPS,
  chainExpr,
  compareSearchHits,
  sortCars,
  SCENES,
  DIM_SHORT_NAMES,
  matchesScene,
  matchesScenes,
  type SceneId,
} from "./model"
import { energyOf } from "@/components/filter-bar"

const car = (id: string) => {
  const c = findCar(id)
  if (!c) throw new Error(`missing car ${id}`)
  return c
}

// ---- 真实数据基线（R5 全量连续名次，红线真源） ----
describe("R5 全量连续名次（红线真源，不可回退）", () => {
  it("全量在售版本 / rank 1..N 连续唯一无 0 / 锚点 0.27", () => {
    // 车数随上游同步变化（v3.6 起 353），这里只守住「名次必须连续覆盖全量」这条红线，
    // 不再写死具体车数——写死会让每次同步都变成改测试而不是改数据。
    const n = CARS.length
    expect(n).toBeGreaterThanOrEqual(276)
    expect(ANCHOR).toBe(0.27)
    const ranks = CARS.map((c) => c.rank).sort((a, b) => a - b)
    expect(ranks).toEqual(Array.from({ length: n }, (_, i) => i + 1))
    expect(ranks.includes(0)).toBe(false)
  })

  it("亮点字段存在率：每车 highlights 为数组，字段结构完整，维度限 9 类", () => {
    const dimSet = new Set<string>(HIGHLIGHT_DIMENSIONS)
    for (const c of CARS) {
      expect(Array.isArray(c.highlights), `${c.id} highlights 非数组`).toBe(true)
      // round4：允许 0 条亮点。真实联网核查后部分车型不具备任何可背书亮点，
      // 原 2–6 条断言是 round3 无差别套占位符的根源，已按用户授权改为「逐条验可核源」。
      for (const h of c.highlights) {
        expect(typeof h.dimension).toBe("string")
        expect(dimSet.has(h.dimension)).toBe(true)
        expect(typeof h.value).toBe("string")
        expect(h.value.length).toBeGreaterThan(0)
        expect(typeof h.verified).toBe("boolean")
        expect(typeof h.sourceUrl).toBe("string")
        expect(typeof h.note).toBe("string")
        // 未核实亮点必须以「未核实」开头（实测 100% 满足）；
        // 部分未核实项仍保留车家号原文来源链接，字段类型为 string 即可，不强制空串。
        if (!h.verified) {
          expect(h.note.startsWith("未核实")).toBe(true)
        }
        // round4 新增（强度不降）：verified=true 必须带真实 http(s) 来源 + 非空 note
        if (h.verified) {
          expect(/^https?:\/\//.test(h.sourceUrl), `${c.id} 已核实亮点缺真实来源`).toBe(true)
          expect(h.note.length).toBeGreaterThan(0)
        }
      }
    }
  })

  it("7 维 30 项，维度权重合计 100%（v3.5 定版内核，v3.6 未改公式链）", () => {
    expect(DIMENSIONS).toHaveLength(7)
    expect(WEIGHT_ITEMS).toHaveLength(30)
    expect(DIMENSIONS.reduce((s, d) => s + d.weight, 0)).toBeCloseTo(100, 9)
    expect(WEIGHT_ITEMS.reduce((s, i) => s + i.weight, 0)).toBeCloseTo(100, 9)
  })

  it("reportRank 仅溯源：旧 47 席有值，其余为 null，且不当作正式名次", () => {
    const traced = CARS.filter((c) => c.reportRank !== null)
    expect(traced).toHaveLength(47)
    for (const c of traced) {
      expect(c.reportRank).toBeGreaterThan(0)
      expect(c.reportRank!).toBeLessThanOrEqual(47)
    }
    // 正式名次一律取 rank（全量 1..276），与 reportRank 可能不同
    expect(seatRankOf(car("c01"))).toBe(car("c01").rank)
  })
})

// ---- §5.3 机器断言：纯 R 降序，rank 唯一连续 ----
describe("纯 R 降序全量排序口径（亮点不作排序键）", () => {
  const byRank = [...CARS].sort((a, b) => a.rank - b.rank)

  it("断言1：rank 严格按 R 降序（R 相等按 id 字典序破平局）", () => {
    for (let i = 1; i < byRank.length; i++) {
      const prev = byRank[i - 1]
      const cur = byRank[i]
      if (prev.r === cur.r) {
        expect(prev.id < cur.id, `R 相等时 rank ${prev.rank}→${cur.rank} 未按 id 字典序破平局`).toBe(true)
      } else {
        expect(cur.r, `rank ${prev.rank}→${cur.rank} 出现 r 递增`).toBeLessThan(prev.r)
      }
    }
  })

  it("断言2：rank 唯一连续 1..N，且 seatRankOf 直接消费 rank", () => {
    expect(byRank.map((c) => c.rank)).toEqual(Array.from({ length: CARS.length }, (_, i) => i + 1))
    for (const c of CARS) expect(seatRankOf(c)).toBe(c.rank)
  })

  it("断言3：高 R 车型不得排在低 R 车型之后（反例锁，亮点不改变顺序）", () => {
    const a10 = CARS.find((c) => c.name.includes("零跑A10"))
    const modelY = CARS.find((c) => c.name.includes("Model Y"))
    expect(a10).toBeDefined()
    expect(modelY).toBeDefined()
    expect(a10!.r).toBeGreaterThan(modelY!.r)
    expect(a10!.rank).toBeLessThan(modelY!.rank)
  })
})

// ---- seatRankOf / compareRank / compareSearchHits 单一来源 ----
describe("全量名次单一来源（无 rank0 特例）", () => {
  it("seatRankOf 直接返回 rank（全量均有正式名次，无 null）", () => {
    for (const c of CARS) expect(seatRankOf(c)).toBe(c.rank)
    expect(seatRankOf(car("c48"))).toBe(car("c48").rank)
    expect(seatRankOf(car("c48"))).toBeGreaterThan(0)
  })

  it("sortCars rank 升序 1..N / 降序 N..1（纯 rank 比较）", () => {
    const asc = sortCars(CARS, "rank", "asc")
    const desc = sortCars(CARS, "rank", "desc")
    expect(asc.map((c) => c.rank)).toEqual(Array.from({ length: CARS.length }, (_, i) => i + 1))
    expect(desc.map((c) => c.rank)).toEqual(Array.from({ length: CARS.length }, (_, i) => CARS.length - i))
  })

  it("compareSearchHits：rank 升序 → R 降序（同名次时按 R）", () => {
    const hits = [car("c50"), car("c48"), car("c09"), car("c49")]
    const sorted = [...hits].sort(compareSearchHits)
    expect(sorted.map((c) => c.rank)).toEqual(
      [car("c50"), car("c09"), car("c49"), car("c48")].map((c) => c.rank),
    )
    // 全部命中均为正式名次（>0）
    expect(sorted.every((c) => c.rank > 0)).toBe(true)
  })
})

// ---- 档位 / 公式链（内核不动） ----
describe("R 档位边界与公式链", () => {
  it("票 07：R 档只读发布产物 r_band_id / r_band，不再在站点按阈值二次分档", async () => {
    const release = JSON.parse(readFileSync(new URL("../data/release.results.json", import.meta.url), "utf8")) as {
      results: Array<{ id: string; r: number; r_band_id: string; r_band: string }>
    }
    const byId = new Map(release.results.map((x) => [x.id, x]))
    // 全量逐车：站点 CARS 的 R 档与发布行逐字一致（不按 r 阈值重算）
    for (const c of CARS) {
      const row = byId.get(c.id)!
      expect(c.rBandId).toBe(row.r_band_id)
      expect(rBandOf(c).id).toBe(row.r_band_id)
      expect(rBandOf(c).label).toBe(row.r_band)
    }
    // 聚合出的档位集合恰为发布产物出现过的 5 档（顺序 super → floor）
    expect(R_BANDS.map((b) => b.id)).toEqual(["super", "excellent", "normal", "low", "floor"])
    expect(new Set(release.results.map((x) => x.r_band_id))).toEqual(new Set(R_BANDS.map((b) => b.id)))
    // 源码不再持有阈值表：分类函数只按发布档位 id 查找
    const src = readFileSync(new URL("./model.ts", import.meta.url), "utf8")
    expect(src).not.toMatch(/r\s*>=\s*band\.min/)
  })

  it("公式链四步唯一真源，{anchor} 在渲染时替换（内核不动）", () => {
    expect(CHAIN_STEPS.map((s) => s.key)).toEqual(["equivalent", "paper", "density", "r"])
    expect(chainExpr(CHAIN_STEPS[3], ANCHOR)).toBe("修正后密度 ÷ 0.27")
  })

  // 票 07：站点不再自己复算公式链；CARS 的当量/纸面密度/修正后密度/R/排名/门槛均来自发布产物。
  // K3 分子扣减的引擎语义测试在公开仓库侧（scoring/tests），这里只断言「消费的是发布值且与发布行逐位一致」。
  it("站点 CARS 直接消费发布产物：四步公式字段与 release.results.json 逐位一致", () => {
    const release = JSON.parse
      (readFileSync(fileURLToPath(new URL("../data/release.results.json", import.meta.url)), "utf8")) as {
        release_id: string
        results: Array<{ id: string; equivalent: number; paper_density: number; density: number; r: number; rank: number; local_typical_density: number; vs_same_price: number; k_effective: number; gate: string | null }>
      }
    const byId = new Map(release.results.map((r) => [r.id, r]))
    expect(CARS).toHaveLength(release.results.length)
    for (const c of CARS) {
      const r = byId.get(c.id)
      expect(r, `${c.id} 不在发布结果中`).toBeDefined()
      expect(Object.is(c.equivalent, r!.equivalent)).toBe(true)
      expect(Object.is(c.paperDensity, r!.paper_density)).toBe(true)
      expect(Object.is(c.density, r!.density)).toBe(true)
      expect(Object.is(c.r, r!.r)).toBe(true)
      expect(c.rank).toBe(r!.rank)
      expect(Object.is(c.localTypicalDensity, r!.local_typical_density)).toBe(true)
      expect(Object.is(c.vsSamePrice, r!.vs_same_price)).toBe(true)
      expect(Object.is(c.kEffective, r!.k_effective)).toBe(true)
      expect(c.gateLabel ?? null).toBe(r!.gate ?? null)
    }
    // c09（MG4 437智趣）：发布存储值 0.3092525545150501（旧站点自算值多 1ulp，现改为逐位取发布值）
    const c09 = car("c09")
    expect(c09.density).toBe(0.3092525545150501)
    expect(c09.kEffective).toBe(0.949056856187291)
    // 站点侧不得再存在评分复算函数
    expect(readFileSync(fileURLToPath(new URL("./model.ts", import.meta.url)), "utf8")).not.toMatch(/function recompute\b/)
  })

  it("findCarByName 精确/归一化唯一命中，歧义返回 undefined", () => {
    expect(findCarByName(car("c09").name)?.id).toBe("c09")
    expect(findCarByName("不存在的车型XYZ")).toBeUndefined()
  })
})

// ---- 其它排序键：非破坏性 ----
describe("其它排序键行为", () => {
  it("按 R 降序按值排序，全量不丢失", () => {
    const sorted = sortCars(CARS, "r", "desc")
    expect(sorted[0].r).toBeGreaterThanOrEqual(sorted[sorted.length - 1].r)
    expect(sorted).toHaveLength(CARS.length)
  })

  it("所有排序均为非破坏性（返回新数组）", () => {
    const original = [...CARS]
    const sorted = sortCars(CARS, "rank", "asc")
    expect(sorted).not.toBe(CARS)
    expect(CARS).toEqual(original)
  })
})

/* ── t11 新增：用车场景判据（维度阈值 → 命中集合） ─────────────────────
 * 这些用例锁的是**判据本身**，不是某个数字好看：
 *   · 阈值必须与 model.ts 里 SCENES[].basis 文案一致（改一处忘另一处会红）；
 *   · 命中数必须与当前全量实测一致（v3.7：96 / 72 / 45），数据一改就会红，
 *     逼下一个人回来重算阈值而不是让文案继续撒谎；
 *   · 空选必须等于不筛（而不是筛掉全部）——这是最容易写反的一处。
 */
describe("t11 · 用车场景判据", () => {
  it("SCENES 的 basis 由 requires 派生：每个维度码与阈值都在文案里", () => {
    expect(SCENES.map((s) => s.id)).toEqual(["family", "commute", "roadtrip"])
    for (const scene of SCENES) {
      for (const req of scene.requires) {
        expect(scene.basis).toContain(DIM_SHORT_NAMES[req.dim])
        expect(scene.basis).toContain(req.dim)
        expect(scene.basis).toContain(String(req.min))
      }
      // 「≥」个数 = 判据条数：只加判据不改文案在这里就会红
      expect(scene.basis.split("≥").length - 1).toBe(scene.requires.length)
      // 「且」个数 = 判据条数 − 1
      expect(scene.basis.split("且").length - 1).toBe(scene.requires.length - 1)
    }
  })

  it("basis 逐字锁定（上屏文案，改动必须有人签字）", () => {
    expect(SCENES.map((s) => s.basis)).toEqual([
      "空间 P ≥ 3.5 且 安全 S ≥ 3.7",
      "智驾 A ≥ 4.2 且 补能 C ≥ 3.3 且 座舱 T ≥ 3.5",
      "舒适 F ≥ 3.5 且 安全 S ≥ 3.5",
    ])
  })

  it("三个场景在全量上的命中数与实测一致（399 款快照）", () => {
    // 数字随车型库同步变化；这里守的是「场景判据仍在生效且未被静默放空」，
    // 同步上游后按实测更新这一行，不要改成恒真断言。
    const counts = Object.fromEntries(
      SCENES.map((s) => [s.id, CARS.filter((c) => matchesScene(c, s)).length]),
    )
    // family / commute 的判据（P≥3.5&S≥3.7 / A≥4.2&C≥3.3&T≥3.5）不含 F 维；
    // roadtrip 的 F≥3.5&S≥3.5 在 v3.7 下被 F3 氛围灯权重抬升击穿（详见下方长途用例）。
    // 2027-01-01 更新器导入 3 款 ID.AURA L5 后实测：114 / 75 / 63。
    expect(counts).toEqual({ family: 114, commute: 75, roadtrip: 63 })
  })

  it("matchesScenes 空数组 = 不筛（不是筛掉全部）", () => {
    for (const car of CARS.slice(0, 20)) expect(matchesScenes(car, [])).toBe(true)
  })

  it("多场景取交集：family+commute 命中最少，且是两者的子集", () => {
    const family = CARS.filter((c) => matchesScenes(c, ["family"]))
    const commute = CARS.filter((c) => matchesScenes(c, ["commute"]))
    const both = CARS.filter((c) => matchesScenes(c, ["family", "commute"]))
    // v3.7 实测 38（family 96 ∩ commute 72）；两项判据都不含 F 维，不受长途裁决影响。
    expect(both.length).toBe(38)
    expect(both.length).toBeLessThanOrEqual(family.length)
    expect(both.length).toBeLessThanOrEqual(commute.length)
    for (const car of both) {
      expect(family).toContain(car)
      expect(commute).toContain(car)
    }
  })

  it("未知场景 id 视为不筛，不静默清空结果", () => {
    const car = CARS[0]
    expect(matchesScenes(car, ["nope" as SceneId])).toBe(true)
  })

  it("阈值是闭区间：恰好等于阈值的车命中，差 0.01 的不命中", () => {
    const scene = SCENES.find((s) => s.id === "roadtrip")!
    const onEdge = { dims: { ...CARS[0].dims, F: 3.5, S: 3.5 } }
    const justBelow = { dims: { ...CARS[0].dims, F: 3.49, S: 3.5 } }
    expect(matchesScene(onEdge, scene)).toBe(true)
    expect(matchesScene(justBelow, scene)).toBe(false)
  })
})

describe("t11 · 场景判据不得结构性排除某种动力形式（回归）", () => {
  /**
   * 长途最初写成「补能 C ≥ 3.5 + 舒适 F ≥ 3.3」，43 款命中里插混 **0 款**。
   * 根因：C 的高分只给大电池快充的纯电（库内 35 台插混的 C 上限 3.31），
   * 于是判据把最不依赖沿途补能的动力形式整个筛掉了——语义筛反。
   * 这条用例不锁具体阈值，只锁「每种动力至少有车能进」这一性质，
   * 以后谁再拍一个阈值把某类车全排除掉，这里就会红。
   */
  it("每个场景在纯电/插混/增程三种动力上都有车（燃油库内 0 款，不参与）", () => {
    const powertrains = ["纯电", "插混", "增程"] as const
    for (const scene of SCENES) {
      const hits = CARS.filter((c) => matchesScene(c, scene))
      expect(hits.length, `${scene.label} 命中为空`).toBeGreaterThan(0)
      for (const powertrain of powertrains) {
        const n = hits.filter((c) => energyOf(c.id) === powertrain).length
        expect(n, `${scene.label} 一个${powertrain}都没有，判据把这类动力整体排除了`).toBeGreaterThan(0)
      }
    }
  })

  it("长途场景实测：63 款，其中插混 4 / 增程 10（396 款快照）", () => {
    /* v3.7 数据变化（非实现缺陷）：F3 氛围灯 item 权重 1.0 → 2.2123（+121%），
     * 大批车型 F 维被同一台阶从 3.672 拉到 3.4105，距长途阈值 F≥3.5 只差 0.0895。
     * 插混受影响最重：v3.5 的 9 款里 8 款跌破阈值，只剩长城H10 Ultra 六座 1 款。
     * 这是权重口径变化的合法结果，**不是判据把某类动力整体排除**——
     * 上方「每个场景在纯电/插混/增程三种动力上都有车」的结构保护断言仍通过（插混 ≥1）。
     * 若将来要恢复插混覆盖，应调判据（需产品裁决），不得回头改这里的实测数字。 */
    const roadtrip = SCENES.find((s) => s.id === "roadtrip")!
    const hits = CARS.filter((c) => matchesScene(c, roadtrip))
    expect(hits.length).toBe(63)
    expect(hits.filter((c) => energyOf(c.id) === "插混").length).toBe(4)
    expect(hits.filter((c) => energyOf(c.id) === "增程").length).toBe(10)
  })
})
