import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import SearchPage from "@/pages/search"
import { CARS, CAR_COUNT } from "@/lib/data"
import { PRICE_BUCKETS } from "@/lib/model"
import { SITE_CATALOG } from "@/lib/site-catalog"

function render(entry: string): string {
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[entry]}>
      <SearchPage />
    </MemoryRouter>,
  )
}

describe("搜索页 · 原型页面契约", () => {
  it("空 query 默认展示全量车型，并先渲染桌面 24 张结果卡", () => {
    const html = render("/search")
    expect(html).toContain(`${CAR_COUNT} 款`)
    expect(html).toContain(`${SITE_CATALOG.meta.brandCount} 个品牌`)
    expect(html).toContain("3 种能源")
    expect(html).toContain(`找到 <strong>${CAR_COUNT}</strong> 款车型`)
    expect((html.match(/class="result-card"/g) ?? []).length).toBe(24)
    expect(html).toContain(`显示更多车型（还有 <span>${CAR_COUNT - 24}</span> 款）`)
  })

  it("筛选面板包含页内搜索、能源多选、五档价格、品牌 details 和清空按钮", () => {
    const html = render("/search")
    expect(html).toContain("filter-panel")
    expect(html).toContain('aria-controls="filter-body"')
    expect((html.match(/name="tier"/g) ?? []).length).toBe(PRICE_BUCKETS.length + 1)
    expect((html.match(/type="checkbox"/g) ?? []).length).toBeGreaterThan(30)
    expect(html).toContain("<details")
    expect(html).toContain("不限品牌")
    expect(html).toContain("清空筛选")
    expect(html).toContain("hero-search__icon")
    expect(html).not.toContain("⌕")
  })

  it("URL 价格带筛选读取真实五档数量", () => {
    const html = render("/search?tier=lt10")
    const count = CARS.filter((car) => car.priceBandId === "lt10").length
    expect(html).toContain(`找到 <strong>${count}</strong> 款车型`)
    expect(html).toContain('value="lt10"')
  })

  it("关键词结果、无结果空态与清空入口可用", () => {
    const hit = render("/search?q=比亚迪")
    expect(hit).toContain("关键词「比亚迪」")
    expect(hit).not.toContain(`找到 <strong>${CAR_COUNT}</strong> 款车型`)
    expect(hit).toContain("result-card")

    const miss = render("/search?q=zzzz-no-such-car")
    expect(miss).toContain("没有符合条件的车型")
    expect(miss).toContain("清空筛选")
    expect(miss).not.toContain('class="result-card"')
  })

  it("结果卡使用生产口径，不出现旧星级与旧品牌", () => {
    const html = render("/search?tier=lt10")
    for (const label of ["官方指导价", "配置当量", "R 指数", "同价位百分位"]) {
      expect(html).toContain(label)
    }
    expect(html).not.toContain("推荐席")
    expect(html).not.toContain("星级")
    expect(html).not.toContain("340 款")
    expect(html).not.toContain("276 款")
    expect(html).not.toContain("密度选车")
  })
})
