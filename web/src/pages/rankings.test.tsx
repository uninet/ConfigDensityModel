import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import RankingsPage, { topByDensity } from "@/pages/rankings"
import { CARS, findCarByName } from "@/lib/data"
import { PRICE_BUCKETS } from "@/lib/model"
import { effectiveDensity, effectiveK, kIgnored } from "@/lib/peer"
import type { Car } from "@/lib/types"
import { GATE_FAIL_IDS } from "@/pages/gate-flags"

/**
 * t9 / F6：「最值得买」榜不得用被方法页判定无效的原始 K 抬升名次。
 *
 * 事实基线（cars.json + site-catalog.kClause，本次实测）：
 *   · 零跑B10 540悦享  k = 1.147112462…，无 kClause → 方法页声明按 1.00；
 *     原始密度 0.2874，生效密度 0.2506（差 12.8%）。
 *   · 长城H10 五座Max限时 k = 1.066546875，无 kClause；
 *     原始密度 0.1735，生效密度 0.1627（差 6.2%）。
 * 旧实现 `topByDensity` 按 car.density 排序，于是这两台靠无效 K 前进：
 * 20–30 万分档里 H10 五座Max 曾排第 3（挤进 top3 推荐），SUV 组里 B10 540悦享
 * 曾排第 22、压在生效密度更高（0.2511）的 AION i60 700激光雷达版 前面。
 */

const BODY_TYPES = ["两厢车", "三厢车", "掀背轿车", "SUV", "轿跑SUV", "轿跑", "MPV"] as const

describe("t9 · 最值得买榜用生效密度排序（无效 K 不得抬升名次）", () => {
  it("K 口径自洽：有条款的用原值，无条款的一律按 1.00（v3.6 数据下无「无效 K」样本）", () => {
    // v3.6 同步后，cars.json 里 k≠1 的 8 台全部带 kClause，即「无条款却 K≠1」的样本
    // 已归零——原来那两台锚点车（B10/H10）的 k 都变成 1.0，前提不再成立。
    // 这里改成锁「口径本身」：每台车的生效 K 必须与 kClause 的有无一一对应。
    for (const car of CARS) {
      const hasClause = kIgnored(car) === false && Math.abs(car.k - 1) > 1e-9
      if (hasClause) {
        expect(effectiveK(car), `${car.name} 有条款却未生效`).toBe(car.k)
      } else {
        expect(effectiveK(car), `${car.name} 无条款却让 K 生效`).toBe(1)
      }
      // 生效密度必须严格等于 当量÷指导价×生效K，不允许出现第三套算法。
      expect(effectiveDensity(car)).toBeCloseTo((car.equivalent / car.p0) * effectiveK(car), 10)
    }
    // 无条款却 K≠1 的样本数（本用例要防的回归面）——当前应为 0。
    expect(CARS.filter((c) => kIgnored(c)).length).toBe(0)
  })

  it("topByDensity 按生效密度降序、平局按 rank 升序", () => {
    const pool = CARS.filter((c) => c.p0 >= 20 && c.p0 < 30)
    const picks = topByDensity(pool, pool.length)

    expect(picks).toHaveLength(pool.length)
    for (let i = 1; i < picks.length; i++) {
      const prev = effectiveDensity(picks[i - 1])
      const cur = effectiveDensity(picks[i])
      expect(prev).toBeGreaterThanOrEqual(cur)
      if (prev === cur) expect(picks[i - 1].rank).toBeLessThan(picks[i].rank)
    }
    // 旧口径（按原始 car.density）与新口径（生效密度）在当前数据上可能完全一致——
    // 因为已无「无条款却 K≠1」的车。所以这里不再断言「两者必须不同」，
    // 而是直接对账：每一台的排序键都必须是 effectiveDensity，且名次按 rank 破平局。
    for (let i = 0; i < picks.length; i++) {
      const expectedKey = effectiveDensity(picks[i])
      const maxRest = Math.max(...picks.slice(i).map((c) => effectiveDensity(c)))
      expect(expectedKey).toBeGreaterThanOrEqual(maxRest - 1e-12)
    }
  })

  it("任何「无条款却 K≠1」的车都不得进入任何分档 top3（回归锁，按数据派生）", () => {
    // 原用例锚定长城H10，但 v3.6 数据里它的 k 已是 1.0，锚点失效。
    // 改为对全部价格档做一遍通用回归：只要存在 kIgnored 的车，就不许它上榜。
    const ignored = CARS.filter((c) => kIgnored(c))
    if (ignored.length === 0) {
      // 当前数据确实没有这类车：明确记录，而不是让用例假通过。
      expect(ignored).toEqual([])
      return
    }
    for (const bucket of PRICE_BUCKETS) {
      const pool = CARS.filter((c) => c.priceBandId === bucket.id)
      if (!pool.length) continue
      const picks = topByDensity(pool)
      for (const p of picks) {
        expect(kIgnored(p), `${bucket.label} 上榜车 ${p.name} 依赖无效 K`).toBe(false)
      }
    }
  })

  it("SUV 组内任意两台车的先后都必须与生效密度一致（全对账，不再依赖单一样本）", () => {
    // 原用例拿 B10 / AION i60 做锚点，v3.6 后 B10 的 k 已为 1.0，两台车在新口径下
    // 的相对位置不再有区分度。改为对整组做严格单调性对账：任何逆序都是回归。
    const pool = CARS.filter((c) => c.bodyType === "SUV")
    expect(pool.length).toBeGreaterThan(10)
    const ordered = topByDensity(pool, pool.length)
    for (let i = 1; i < ordered.length; i++) {
      const prev = effectiveDensity(ordered[i - 1])
      const cur = effectiveDensity(ordered[i])
      expect(prev, `${ordered[i - 1].name} 应排在 ${ordered[i].name} 之前`).toBeGreaterThanOrEqual(
        cur - 1e-12,
      )
      if (Math.abs(prev - cur) < 1e-12) {
        expect(ordered[i - 1].rank).toBeLessThan(ordered[i].rank)
      }
    }
  })

  it("全部 5 个价格档 + 7 个车身类别的 top3 都与生效密度一致，且无被忽略 K 的车上榜", () => {
    const groups: { label: string; pool: Car[] }[] = [
      ...PRICE_BUCKETS.map((b) => ({
        label: b.label,
        pool: CARS.filter((c) => c.priceBandId === b.id),
      })),
      ...BODY_TYPES.map((bt) => ({
        label: bt,
        pool: CARS.filter((c) => c.bodyType === bt),
      })),
    ]

    for (const g of groups) {
      if (!g.pool.length) continue
      const picks = topByDensity(g.pool)
      const sorted = [...g.pool].sort(
        (a, b) => effectiveDensity(b) - effectiveDensity(a) || a.rank - b.rank,
      )
      expect(picks.map((c) => c.id), `${g.label} 排序口径`).toEqual(
        sorted.slice(0, 3).map((c) => c.id),
      )
      // 上榜车的名次不得由「无条款的 K>1」撬动：只要有 k>1 且无条款，就必须不是上榜车
      // （k<1 的折减同样无效，方向相反、不抬名次，本断言只锁抬升方向）。
      for (const c of picks) {
        expect(c.k > 1 && kIgnored(c), `${g.label} 上榜车 ${c.name} 依赖无效 K`).toBe(false)
      }
    }
  })

  it("页面渲染：最值得买区块不含长城H10 五座Max限时，并写明与「比同价位」的口径区别", () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={["/rankings"]}>
        <RankingsPage />
      </MemoryRouter>,
    )

    const picksStart = html.indexOf('id="picks-heading"')
    expect(picksStart).toBeGreaterThan(-1)
    const picksSection = html.slice(picksStart, html.indexOf("</section>", picksStart))

    // 上榜车不得依赖「无条款却 K≠1」的抬升（当前数据下这类车为 0，故等价于不出现任何此类车名）
    for (const c of CARS.filter((x) => kIgnored(x))) {
      expect(picksSection).not.toContain(c.name)
    }
    // 口径声明：生效 K + 与方法页一致 + 区别于「比同价位」。
    expect(picksSection).toContain("生效 K")
    expect(picksSection).toContain("方法页 K 口径")
    expect(picksSection).toContain("两个尺度")

    // 卡片上的数字也必须是生效密度：逐台解析「密度 X」并与 effectiveDensity 对账。
    const cards = [...picksSection.matchAll(/<span class="rank-title">([^<]+)<\/span>[\s\S]*?密度 ([\d.]+)<\/small>/g)]
    expect(cards.length).toBeGreaterThan(0)
    for (const [, name, shown] of cards) {
      const car = findCarByName(name)
      expect(car, `pick 卡片车名无法解析：${name}`).toBeTruthy()
      expect(Number(shown), `${name} 卡片密度`).toBe(
        Number(effectiveDensity(car as Car).toFixed(3)),
      )
    }
  })
})

describe("G4② · 榜单行 gate=❌ 标注（只标注、不改名次与排序）", () => {
  const render = () =>
    renderToStaticMarkup(
      <MemoryRouter initialEntries={["/rankings"]}>
        <RankingsPage />
      </MemoryRouter>,
    )

  it("默认视图第一页的 ❌ 车带标注、非 ❌ 车不带；data-rank 与名次不变", () => {
    const html = render()
    // 第一页按默认「比同价位」排，取 data-rank 序列作为排序指纹
    const ranks = [...html.matchAll(/data-rank="(\d+)"/g)].map((m) => m[1])
    expect(ranks.length).toBeGreaterThan(0)
    for (const r of ranks) expect(Number(r)).toBeGreaterThan(0)

    // 每个 rank-row：解析其车名与是否带 gate 标注，对账常量集合
    const rows = [...html.matchAll(/class="rank-row" data-rank="(\d+)"[\s\S]*?<span class="rank-title">([^<]+)<\/span>([\s\S]*?)<span class="rank-delta">/g)]
    expect(rows.length).toBeGreaterThan(0)
    for (const [, rank, name, middle] of rows) {
      const car = findCarByName(name) as Car
      expect(car, `车名无法解析：${name}`).toBeTruthy()
      const hasMark = middle.includes('data-gate-fail="1"')
      expect(hasMark, `${name}(rank ${rank}) 标注与常量不一致`).toBe(GATE_FAIL_IDS.has(car.id))
      // data-rank 不因标注而变化：默认排序下 = peerRank
      expect(Number(rank)).toBeGreaterThan(0)
    }
  })

  it("文案为「智驾门槛未通过」，禁用废弃词「推荐席」，并给出方法页链接", () => {
    const html = render()
    expect(html).toContain("上游智驾门槛未通过")
    expect(html).toContain("智驾门槛未通过")
    expect(html).not.toContain("推荐席")
    expect(html).toContain('href="/method#gate"')
    // 口径条目：五个口径 + 标注说明
    expect(html).toContain("读懂全榜的五个口径")
    expect(html).toContain("门槛标注")
  })
})
