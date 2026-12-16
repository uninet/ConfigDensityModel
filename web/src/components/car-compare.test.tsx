import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import {
  CarCompare,
  COMPARE_MAX,
  COMPARE_ROWS,
  addToCompare,
  compareCandidates,
  defaultCompareIds,
  isComparing,
  removeFromCompare,
  toggleCompare,
} from "@/components/car-compare"
import { CARS, findCarByName } from "@/lib/data"
import { bucketPosition, peerRankOf } from "@/lib/peer"
import type { Car } from "@/lib/types"

/**
 * t12：并排对比。
 *
 * 事实基线（本次实测）：
 *   · 零跑A05 405舒享 6.39 万、当量 2.82、密度 0.441、比同价位 +6%、全榜第 36、
 *     同档第 1；车系 a05。
 *   · 同档（10 万以下）里价格最接近的**另一车系**是 星愿 310向往 6.48 万、
 *     密度 0.406、比同价位 −1%、全榜第 170。
 *   若默认对手取成同车系的「零跑A10」之类，对比表就退化成配置差异表，
 *   所以这里把「跨车系」当成硬断言。
 */

function carByName(name: string): Car {
  const c = findCarByName(name)
  if (!c) throw new Error(`missing car ${name}`)
  return c
}

const A05 = "零跑A05 405舒享"
const XY = "星愿 310向往"

describe("t12 · 对比组的选择逻辑", () => {
  it("默认对比组是 2 台且跨车系，第二台是同档内价格最接近的另一车系", () => {
    const car = carByName(A05)
    const ids = defaultCompareIds(car)
    expect(ids).toHaveLength(2)
    expect(ids[0]).toBe(car.id)
    const other = CARS.find((c) => c.id === ids[1])!
    expect(other.series).not.toBe(car.series)
    const bucket = compareCandidates(car, 6)
    expect(bucket[0].id).toBe(other.id)
  })

  it("候选池全部跨车系、且都落在当前车所在价格档内", () => {
    const car = carByName(A05)
    const pool = compareCandidates(car, 6)
    expect(pool.length).toBeGreaterThan(0)
    for (const c of pool) {
      expect(c.series).not.toBe(car.series)
      expect(c.p0).toBeGreaterThanOrEqual(0)
      expect(c.p0).toBeLessThan(10)
    }
  })

  it("加入对比：已有该车或已满员时原样返回，不静默挤掉已有车", () => {
    expect(addToCompare(["a"], "a")).toEqual(["a"])
    expect(addToCompare(["a", "b"], "b")).toEqual(["a", "b"])
    const fullIds = ["a", "b", "c", "d"]
    expect(fullIds).toHaveLength(COMPARE_MAX)
    expect(addToCompare(fullIds, "e")).toEqual(fullIds)
  })

  it("加入/移除/切换三个动作互为逆运算，且不改原数组", () => {
    const base = ["a", "b"]
    const added = addToCompare(base, "c")
    expect(added).toEqual(["a", "b", "c"])
    expect(base).toEqual(["a", "b"])
    expect(removeFromCompare(added, "b")).toEqual(["a", "c"])
    expect(toggleCompare(base, "a")).toEqual(["b"])
    expect(toggleCompare(base, "z")).toEqual(["a", "b", "z"])
    expect(isComparing(base, "a")).toBe(true)
    expect(isComparing(base, "z")).toBe(false)
  })

  it(`上限就是 ${COMPARE_MAX} 台，且行定义覆盖价格/当量/密度/名次/R + 七个维度`, () => {
    expect(COMPARE_MAX).toBe(4)
    const keys = COMPARE_ROWS.map((r) => r.key)
    for (const k of [
      "price",
      "equivalent",
      "density",
      "delta",
      "rank",
      "bucketRank",
      "r",
      "dim-S",
      "dim-D",
      "dim-A",
      "dim-C",
      "dim-T",
      "dim-P",
      "dim-F",
    ]) {
      expect(keys).toContain(k)
    }
  })

  it("指导价这一行不参与「本行最佳」评选（预算是约束不是分数）", () => {
    const price = COMPARE_ROWS.find((r) => r.key === "price")!
    expect(price.better).toBe("none")
    const rank = COMPARE_ROWS.find((r) => r.key === "rank")!
    expect(rank.better).toBe("low")
    const density = COMPARE_ROWS.find((r) => r.key === "density")!
    expect(density.better).toBe("high")
  })
})

describe("G4① · 对比表「全榜名次」取 car.rank，不是 peerRank", () => {
  it("rank 行 value 恒等于 car.rank，且与同价位排名行口径不同", () => {
    const rankRow = COMPARE_ROWS.find((r) => r.key === "rank")!
    const bucketRow = COMPARE_ROWS.find((r) => r.key === "bucketRank")!
    // 标签可保留「全榜名次」，但取值必须是全量榜名次。
    expect(rankRow.label).toContain("全榜名次")
    for (const name of ["MG4 437智趣", "零跑A05 405舒享", "星愿 310向往"]) {
      const car = carByName(name)
      expect(rankRow.value(car)).toBe(car.rank)
      expect(rankRow.value(car)).not.toBe(peerRankOf(car))
      // 同价位排名是独立口径：单独用 bucketPosition 求值，不复用 rank 行。
      expect(bucketRow.value(car)).toBe(bucketPosition(car).position)
    }
  })

  it("渲染出的「全榜名次」格显示 car.rank 而非 peerRank（c09 golden）", () => {
    const car = carByName("MG4 437智趣") // rank=55 / peerRank=308
    expect(car.rank).toBe(55)
    expect(peerRankOf(car)).toBe(308)
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <CarCompare cars={[car]} candidates={[]} />
      </MemoryRouter>,
    )
    const row = html.slice(html.indexOf(">全榜名次"), html.indexOf("同价位内排名"))
    expect(row).toContain(`第 ${car.rank} 名`)
    expect(row).not.toContain(`第 ${peerRankOf(car)} 名`)
  })
})

describe("t12 · 对比表渲染", () => {
  const car = carByName(A05)
  const other = carByName(XY)

  function render(cars: Car[], candidates: Car[] = []) {
    return renderToStaticMarkup(
      <MemoryRouter>
        <CarCompare cars={cars} candidates={candidates} />
      </MemoryRouter>,
    )
  }

  it("两台异系车并排：两列表头 + 14 行维度，各自数值都上屏", () => {
    const html = render([car, other])
    expect(html).toContain("零跑A05 405舒享")
    expect(html).toContain("星愿 310向往")
    expect(html).toContain("6.39 万")
    expect(html).toContain("6.48 万")
    // 14 行数据行 = 7 个口径行 + 7 个维度行
    expect(html.match(/<tr>/g)?.length).toBe(1 + COMPARE_ROWS.length)
    for (const label of ["指导价", "配置当量", "密度（每万元）", "比同价位", "R 指数"]) {
      expect(html).toContain(`>${label}<`)
    }
  })

  it("每行最优格子被标注，且指导价不算最优", () => {
    const html = render([car, other])
    // 当前车在这 5 行上占优
    expect(html).toContain('data-best="1"')
    const priceRow = html.slice(html.indexOf(">指导价<"), html.indexOf(">配置当量<"))
    expect(priceRow).not.toContain('data-best="1"')
    // 最优格必须有给读屏的文字，不能只靠加粗
    expect(html).toContain("本行最佳：")
  })

  it("只有一台时不评最优，也不给「移除」按钮的可点态", () => {
    const html = render([car])
    expect(html).not.toContain('data-best="1"')
    expect(html).toContain("disabled")
    expect(html).not.toContain("清空对比")
  })

  it("达到上限时候选按钮 disabled 并说明原因，不静默丢弃", () => {
    const third = carByName("零跑A10 403悦享")
    const fourth = carByName("MG4 2026款改款 437随心")
    // 候选必须是「不在组内」的车，否则被候选池过滤，满员按钮根本不渲染
    const pending = carByName("奔腾小马五门版 五门版 222km 悦享")
    expect(pending.id).not.toBe(car.id)
    const html = render([car, other, third, fourth], [pending])
    expect(html).toContain("最多 4 台，先移除一台才能再加")
    expect(html).toContain("先移除一台")
    expect(html.match(/disabled/g)?.length).toBeGreaterThan(0)
  })

  it("已在组内的车不再出现在候选区", () => {
    const html = render([car, other], [car, other, carByName("MG4 2026款改款 437随心")])
    const pendingBlock = html.slice(html.indexOf("加入对比<"))
    expect(pendingBlock).toContain("MG4")
    expect(pendingBlock).not.toContain("星愿 310向往")
  })

  it("滚动容器必须是定位上下文，否则 1px 的 sr-only 会撑破整页横向宽度", () => {
    // 回归：.table-wrap 原为 static，而 .sr-only 是 position:absolute，
    // 其包含块落到容器之外，overflow-x:auto 裁不住 → 390px 下整页横向滚动。
    const html = render([car, other])
    expect(html).toContain('class="table-wrap relative"')
    expect(html.match(/class="sr-only"/g)?.length).toBeGreaterThan(0)
  })

  it("候选区按钮的可见文案与 title 都指向同一动作，且带价格便于同档比较", () => {
    const html = render([car], [other])
    expect(html).toContain("+ 星愿 310向往")
    expect(html).toContain("把 星愿 310向往 加入对比")
    // 按钮里的价格要能对上表头，否则候选区凭空多一组数字
    expect(html).toContain("6.48 万")
  })
})
