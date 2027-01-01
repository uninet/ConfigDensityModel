import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import {
  DEFAULT_FILTERS,
  ENERGY_COUNTS,
  FILTER_PARAM_KEYS,
  FilterBar,
  defaultSortFor,
  energyOf,
  filtersFromSearchParams,
  filtersToSearchParams,
  URL_DEFAULTS,
  withPriceDefaultSort,
  type FilterState,
} from "@/components/filter-bar"
import { CARS } from "@/lib/data"
import { matchesScene, sortCars } from "@/lib/model"
import { ENERGY_TYPES, SCENES } from "@/lib/model"
import { effectiveDensity, peerDelta } from "@/lib/peer"

/**
 * t11 · 筛选状态 ↔ URL 的双向映射，以及两个新维度（energy / scenes）的落屏。
 *
 * 这组用例锁三件事：
 *   ① 每个筛选维度都**同时**有读与写。只加读或只加写时，往返用例会红——
 *      这正是本任务之前差点犯的错（维度加在组件里，URL 规则留在页面里）。
 *   ② 默认值不写进 URL，但读回时要等价于默认（否则分享出去的干净链接会丢状态）。
 *   ③ 非法 URL 值一律回退，而不是让页面炸掉或静默筛空。
 */

/** 每个字段都离开默认值的一份状态，用来做往返基准。 */
const FULL: FilterState = {
  query: "零跑",
  highlight: "800V",
  band: "normal",
  price: "15to20",
  energy: "插混",
  scenes: ["family", "roadtrip"],
  recommendedOnly: true,
  sortKey: "r",
  sortDir: "asc",
}

describe("t11 · FilterState ↔ URL 往返", () => {
  it("全字段往返无损（写出去再读回来等于原状态）", () => {
    const back = filtersFromSearchParams(filtersToSearchParams(FULL))
    expect(back).toEqual(FULL)
  })

  it("默认视图写出空串，读回仍等于同一视图（默认值不进 URL）", () => {
    // URL_DEFAULTS 是「空 URL = 首屏默认视图」；DEFAULT_FILTERS 是「清除按钮回滚点」。
    // 两者排序不同是刻意的（见 filter-bar.tsx 注释），所以这里对 URL_DEFAULTS 做往返。
    const params = filtersToSearchParams(URL_DEFAULTS)
    expect(params.toString()).toBe("")
    expect(filtersFromSearchParams(params)).toEqual(URL_DEFAULTS)
  })

  it("清除筛选回滚点与首屏默认视图是两个状态，不许混用", () => {
    // 清除按钮必须保留用户当前排序之外的一切；若两者被合并成一个常量，
    // 这里会红——提醒后来者「清除筛选」不该悄悄改排序口径。
    expect(DEFAULT_FILTERS.sortKey).toBe("rank")
    expect(DEFAULT_FILTERS.sortDir).toBe("asc")
    expect(URL_DEFAULTS.sortKey).toBe("peer")
    expect(URL_DEFAULTS.sortDir).toBe("desc")
    expect(filtersToSearchParams(DEFAULT_FILTERS).get("sort")).toBe("rank")
  })

  it("每个维度都同时有读与写：逐字段单独往返", () => {
    // 一次只改一个字段，逐个验证「写得出去、读得回来」。
    for (const [key, value] of Object.entries(FULL) as [keyof FilterState, FilterState[keyof FilterState]][]) {
      const single: FilterState = { ...DEFAULT_FILTERS, [key]: value }
      const back = filtersFromSearchParams(filtersToSearchParams(single))
      expect(back[key], `字段 ${key} 往返失败`).toEqual(value)
    }
  })

  it("参数名与 FILTER_PARAM_KEYS 一致（改参数名只改这张表）", () => {
    const params = filtersToSearchParams(FULL)
    expect(params.get(FILTER_PARAM_KEYS.query)).toBe("零跑")
    expect(params.get(FILTER_PARAM_KEYS.energy)).toBe("插混")
    expect(params.getAll(FILTER_PARAM_KEYS.scenes)).toEqual(["family", "roadtrip"])
    expect(params.get(FILTER_PARAM_KEYS.recommendedOnly)).toBe("1")
  })

  it("场景用重复参数表示多选，且去重（同值出现两次不算两票）", () => {
    const params = new URLSearchParams("scene=family&scene=family&scene=commute")
    expect(filtersFromSearchParams(params).scenes).toEqual(["family", "commute"])
  })

  it("非法值一律回退，不炸也不静默筛空", () => {
    const dirty = new URLSearchParams(
      "highlight=不存在&band=b99&price=free&energy=氢气&scene=lunar&sort=随机&dir=up&rec=x",
    )
    const parsed = filtersFromSearchParams(dirty)
    expect(parsed.highlight).toBe("all")
    expect(parsed.band).toBe("all")
    expect(parsed.price).toBe("all")
    expect(parsed.energy).toBe("all")
    expect(parsed.scenes).toEqual([])
    expect(parsed.sortKey).toBe("peer")
    expect(parsed.sortDir).toBe("desc")
    expect(parsed.recommendedOnly).toBe(false)
  })

  it("只写非默认值：单个维度离开默认时 URL 只有那一个参数", () => {
    expect(filtersToSearchParams(URL_DEFAULTS).toString()).toBe("")
    expect(filtersToSearchParams({ ...URL_DEFAULTS, energy: "增程" }).toString()).toBe(
      "energy=%E5%A2%9E%E7%A8%8B",
    )
  })
})

describe("t11 · 能源维度（数据源 site-catalog.trims[].energy）", () => {
  it("全量车款都能按 trimSlug 解析出能源类型，没有未收录的车", () => {
    const missing = CARS.filter((c) => energyOf(c.id) === null)
    expect(missing.map((c) => c.name)).toEqual([])
  })

  it("各档计数与库内实测一致", () => {
    // 计数随车型库同步变化；这里守的是「三档之和必须等于全量」这条自洽性红线。
    const actual = { 纯电: 0, 插混: 0, 增程: 0, 燃油: 0 }
    for (const car of CARS) {
      const energy = energyOf(car.id)
      if (energy) actual[energy] += 1
    }
    expect(ENERGY_COUNTS).toEqual(actual)
    expect(ENERGY_COUNTS.纯电 + ENERGY_COUNTS.插混 + ENERGY_COUNTS.增程).toBe(CARS.length)
  })

  it("未知车 id 返回 null，不当纯电（否则纯电档会混入动力未知的车）", () => {
    expect(energyOf("不存在的车")).toBeNull()
  })

  it("能源 chip 组：4 档全在，燃油档渲染成真 disabled 并写明「暂未收录」", () => {
    const html = renderToStaticMarkup(
      <FilterBar filters={URL_DEFAULTS} onChange={() => {}} resultCount={CARS.length} totalCount={CARS.length} />,
    )
    expect(html).toContain('aria-label="按能源类型筛选"')
    for (const energy of ENERGY_TYPES) expect(html).toContain(energy)
    // 燃油档：不可点、无假数字、带原因
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>燃油<span class="tabular">暂未收录<\/span><\/button>/)
    expect(html).toContain('title="本站暂未收录燃油车型"')
    // 其余三档带真实计数
    expect(html).toContain(`纯电<span class="tabular">${ENERGY_COUNTS.纯电}</span>`)
    expect(html).toContain(`插混<span class="tabular">${ENERGY_COUNTS.插混}</span>`)
    expect(html).toContain(`增程<span class="tabular">${ENERGY_COUNTS.增程}</span>`)
  })

  it("选中态可被读屏识别：选中档 aria-pressed=true 且带 is-active", () => {
    const html = renderToStaticMarkup(
      <FilterBar
        filters={{ ...URL_DEFAULTS, energy: "增程", sortKey: "peer", sortDir: "desc" }}
        onChange={() => {}}
        resultCount={24}
        totalCount={CARS.length}
      />,
    )
    expect(html).toMatch(/aria-pressed="true" class="chip is-active">增程/)
    expect(html).toMatch(/aria-pressed="false" class="chip">纯电/)
  })
})

describe("t11 · 场景维度落屏", () => {
  it("三个场景 chip 都在，且每个都带判据 title（悬停即可自证）", () => {
    const html = renderToStaticMarkup(
      <FilterBar filters={URL_DEFAULTS} onChange={() => {}} resultCount={CARS.length} totalCount={CARS.length} />,
    )
    for (const scene of SCENES) {
      expect(html).toContain(scene.label)
      expect(html).toContain(`title="${scene.basis}"`)
    }
  })

  it("场景计数与判据一致", () => {
    const html = renderToStaticMarkup(
      <FilterBar filters={URL_DEFAULTS} onChange={() => {}} resultCount={CARS.length} totalCount={CARS.length} />,
    )
    // 计数随车型库同步变化；从当前真源计算，避免扩库后再次写死。
    for (const scene of SCENES) {
      const count = CARS.filter((c) => matchesScene(c, scene)).length
      expect(html).toContain(`${scene.label}<span class="tabular">${count}</span>`)
    }
  })

  it("选中场景时把判据原文印在页面上，并说明多选取交集", () => {
    const html = renderToStaticMarkup(
      <FilterBar
        filters={{ ...URL_DEFAULTS, scenes: ["family", "commute"], sortKey: "peer", sortDir: "desc" }}
        onChange={() => {}}
        resultCount={41}
        totalCount={CARS.length}
      />,
    )
    expect(html).toContain("家庭＝空间 P ≥ 3.5 且 安全 S ≥ 3.7")
    expect(html).toContain("通勤＝智驾 A ≥ 4.2 且 补能 C ≥ 3.3 且 座舱 T ≥ 3.5")
    expect(html).toContain("多个场景取交集")
  })

  it("未选场景时不渲染判据行（默认状态不多出噪音）", () => {
    const html = renderToStaticMarkup(
      <FilterBar filters={URL_DEFAULTS} onChange={() => {}} resultCount={CARS.length} totalCount={CARS.length} />,
    )
    expect(html).not.toContain("多个场景取交集")
  })

  it("选中场景即视为「已筛」：出现清除筛选按钮", () => {
    const withScene = renderToStaticMarkup(
      <FilterBar
        filters={{ ...URL_DEFAULTS, scenes: ["roadtrip"], sortKey: "peer", sortDir: "desc" }}
        onChange={() => {}}
        resultCount={62}
        totalCount={CARS.length}
      />,
    )
    expect(withScene).toContain("清除筛选")
    // 清除按钮要把 scenes 也清掉，而不是只清别的维度
    expect(filtersToSearchParams({ ...DEFAULT_FILTERS, sortKey: "peer", sortDir: "desc" }).getAll("scene")).toEqual([])
  })
})

/* ── 10 万以下默认按实际配置密度排序（2026-12-10） ──────────────────
 * 需求：算法算完后，10 万以下的排名要按实际配置密度。
 * 这里锁三件事：① 只给 lt10 这一档换默认口径 ② URL 往返仍成立
 * ③ 用户手动挑的排序不被切档覆盖。
 */
describe("价位档默认排序：10 万以下按配置密度", () => {
  it("lt10 的默认排序是 density 降序，其余档仍是 peer 降序", () => {
    expect(defaultSortFor("lt10")).toEqual({ sortKey: "density", sortDir: "desc" })
    for (const id of ["all", "10to15", "15to20", "20to30", "gte30"]) {
      expect(defaultSortFor(id)).toEqual({ sortKey: "peer", sortDir: "desc" })
    }
  })

  it("?price=lt10 且没给 sort 时解析出 density/desc", () => {
    const parsed = filtersFromSearchParams(new URLSearchParams("price=lt10"))
    expect(parsed.sortKey).toBe("density")
    expect(parsed.sortDir).toBe("desc")
  })

  it("?price=lt10 显式给了 sort 时以 URL 为准", () => {
    const parsed = filtersFromSearchParams(new URLSearchParams("price=lt10&sort=r&dir=asc"))
    expect(parsed.sortKey).toBe("r")
    expect(parsed.sortDir).toBe("asc")
  })

  it("lt10 的默认密度排序不落 URL，切换档位后 URL 仍然干净", () => {
    const lt10 = withPriceDefaultSort(URL_DEFAULTS, "lt10")
    expect(lt10.sortKey).toBe("density")
    // density/desc 正是该档默认值，所以不该写进 URL
    expect(filtersToSearchParams(lt10).toString()).toBe("price=lt10")
    // 往返一致
    expect(filtersFromSearchParams(filtersToSearchParams(lt10))).toEqual(lt10)
  })

  it("切档时若排序还停在上一档默认值，跟着换成新档默认值", () => {
    const onAll = { ...URL_DEFAULTS } // peer/desc = 全部档默认
    expect(withPriceDefaultSort(onAll, "lt10").sortKey).toBe("density")
    // 反向：从 lt10 回全部档，应回到 peer
    const onLt10 = withPriceDefaultSort(URL_DEFAULTS, "lt10")
    const back = withPriceDefaultSort(onLt10, "all")
    expect(back.sortKey).toBe("peer")
    expect(back.sortDir).toBe("desc")
  })

  it("用户手动挑的排序不被切档覆盖", () => {
    const manual = { ...URL_DEFAULTS, sortKey: "r" as const, sortDir: "asc" as const }
    const switched = withPriceDefaultSort(manual, "lt10")
    expect(switched.price).toBe("lt10")
    expect(switched.sortKey).toBe("r")
    expect(switched.sortDir).toBe("asc")
  })

  it("10 万以下按密度降序的第 1 名是奔腾小马 222km 悦享（上游同段榜第 1）", () => {
    const lt10 = CARS.filter((c) => c.p0 >= 0 && c.p0 < 10)
    const top = sortCars(lt10, "density", "desc")[0]
    // 密度口径用生效 K（无条款按 1.00），与榜首口径一致
    expect(top.name).toContain("奔腾小马")
    // 用 effectiveDensity（生效 K 口径）而不是手算，避免测试自己实现一遍口径
    // v3.7 实测 0.5869341870824054（v3.5 为 0.5882），精度位仍为 3，不放宽容差
    expect(effectiveDensity(top)).toBeCloseTo(0.5869341870824054, 3)
    // 顺带锁住：这一档用 peer 排出来的榜首不是它，证明换口径确有必要
    const peerTop = [...lt10].sort((a, b) => peerDelta(b) - peerDelta(a))[0]
    expect(peerTop.name).not.toContain("奔腾小马")
  })
})
