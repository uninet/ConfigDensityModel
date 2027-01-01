import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import RankingsPage, { topByDensity } from "@/pages/rankings"
import { CARS } from "@/lib/data"
import { PRICE_BUCKETS } from "@/lib/model"
import { effectiveDensity, effectiveK, kIgnored } from "@/lib/peer"
import type { Car } from "@/lib/types"

const BODY_TYPES = ["两厢车", "三厢车", "掀背轿车", "SUV", "轿跑SUV", "轿跑", "MPV"] as const

describe("topByDensity · 只使用生效 K", () => {
  it("每台车的生效 K 与条款一致，生效密度只按同一条公式计算", () => {
    for (const car of CARS) {
      const hasClause = !kIgnored(car) && Math.abs(car.k - 1) > 1e-9
      expect(effectiveK(car)).toBe(hasClause ? car.k : 1)
      expect(effectiveDensity(car)).toBeCloseTo(
        (car.equivalent / car.p0) * effectiveK(car),
        10,
      )
    }
    expect(CARS.filter((car) => kIgnored(car))).toEqual([])
  })

  it("按生效密度降序，平局按官方 rank 升序", () => {
    const pool = CARS.filter((car) => car.p0 >= 20 && car.p0 < 30)
    const picks = topByDensity(pool, pool.length)
    for (let index = 1; index < picks.length; index++) {
      const previous = effectiveDensity(picks[index - 1])
      const current = effectiveDensity(picks[index])
      expect(previous).toBeGreaterThanOrEqual(current)
      if (Math.abs(previous - current) < 1e-12) {
        expect(picks[index - 1].rank).toBeLessThan(picks[index].rank)
      }
    }
  })

  it("五个价格带与七个车身类别的 top3 都与生效密度对账", () => {
    const groups: { label: string; pool: Car[] }[] = [
      ...PRICE_BUCKETS.map((bucket) => ({
        label: bucket.label,
        pool: CARS.filter((car) => car.priceBandId === bucket.id),
      })),
      ...BODY_TYPES.map((bodyType) => ({
        label: bodyType,
        pool: CARS.filter((car) => car.bodyType === bodyType),
      })),
    ]

    for (const group of groups) {
      if (!group.pool.length) continue
      const expected = [...group.pool]
        .sort((a, b) => effectiveDensity(b) - effectiveDensity(a) || a.rank - b.rank)
        .slice(0, 3)
        .map((car) => car.id)
      expect(topByDensity(group.pool).map((car) => car.id), group.label).toEqual(expected)
    }
  })
})

describe("市场对比 · 原型页面契约", () => {
  const render = (entry = "/rankings") =>
    renderToStaticMarkup(
      <MemoryRouter initialEntries={[entry]}>
        <RankingsPage />
      </MemoryRouter>,
    )

  it("包含五档色卡、图表、仪表盘和六列表格", () => {
    const html = render()
    expect((html.match(/class="tier-tile"/g) ?? []).length).toBe(5)
    expect(html).toContain("market-chart-panel")
    expect(html).toContain('class="dashboard"')
    expect(html).toContain("market-table")
    for (const label of [
      "车型",
      "指导价",
      "配置当量",
      "R 指数",
      "同价位百分位",
      "操作",
    ]) {
      expect(html).toContain(label)
    }
    expect(html).not.toContain('<th scope="col">智驾资料门槛</th>')
    expect(html).not.toContain("推荐席")
    expect(html).not.toContain("读懂全榜的五个口径")
  })

  it("默认按 R 降序载入前 30 款，本站榜单名次保持连续", () => {
    const html = render()
    const expectedRanks = [...CARS]
      .sort((a, b) => b.r - a.r || a.rank - b.rank)
      .slice(0, 30)
      .map((car) => car.rank)
    const rows = [
      ...html.matchAll(/<tr[^>]*data-rank="(\d+)"[^>]*>([\s\S]*?)<\/tr>/g),
    ]
    expect(rows.map((row) => Number(row[1]))).toEqual(expectedRanks)
    expect(html).toContain("筛出 <strong>353</strong> 款")
  })

  it("榜单行与移动卡不重复资料门槛徽章，门槛说明仍在详情与方法页可查", () => {
    const html = render()
    const rows = [
      ...html.matchAll(/<tr[^>]*data-rank="(\d+)"[^>]*>([\s\S]*?)<\/tr>/g),
    ]
    for (const [, , body] of rows) {
      expect(body).not.toContain("智驾资料")
    }
    expect(html).toContain("智驾资料门槛在车型详情展示")
    expect(html).toContain("不参与打分")
  })

  it("散点标题、纵轴和图例都指向相对同价位典型水平", () => {
    const html = render()
    expect(html).toContain("比同价位典型水平 × 官方指导价")
    expect(html).toContain("纵轴 0% 是同价位典型水平")
    expect(html).toContain("比同价位典型（%）")
    expect(html).toContain("0% = 同价位典型水平")
    expect(html).not.toContain("配置当量 × 官方指导价")
    expect(html).not.toContain("价格—当量分布图")
  })

  it("价格带筛选读取 URL，并显示该档的真实总数", () => {
    const html = render("/rankings?price=lt10")
    const count = CARS.filter((car) => car.priceBandId === "lt10").length
    expect(count).toBe(55)
    expect(html).toContain(`筛出 <strong>${count}</strong> 款`)
    expect(html).toContain('aria-pressed="true"')
    expect(html).toContain("10 万以下")
  })

  it("筛选没有结果时图表、表格和移动端共用空态", () => {
    const html = render("/rankings?q=zzzz-no-such-car")
    expect(html).toContain("这个筛选下没有车型")
    expect(html).toContain("取消「只看智驾资料符合收录门槛」")
    expect(html).toContain("清除筛选")
  })
})
