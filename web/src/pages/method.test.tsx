import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import MethodPage from "@/pages/method"
import SeriesIndexPage from "@/pages/series-index"
import { GATE_FAIL_IDS } from "@/pages/gate-flags"
import { ANCHOR, DATA_AS_OF, DIM_WEIGHTS, MODEL_VERSION, WEIGHT_ITEMS } from "@/lib/data"
import { DIM_ORDER } from "@/lib/model"
import { ITEMS_BY_DIM, SITE_CATALOG } from "@/lib/site-catalog"

/**
 * G4② · 方法页 gate 口径说明。
 * 文案需解释「门槛只标注、不改分」，给出 ❌ 计数（来自 gate-flags 常量），
 * 并禁用废弃词「推荐席」。
 */
describe("G4② · 方法页智驾门槛口径说明", () => {
  const html = renderToStaticMarkup(
    <MemoryRouter initialEntries={["/method"]}>
      <MethodPage />
    </MemoryRouter>,
  )

  it("有 #gate 锚点、标题与「只标注不改分」说明", () => {
    expect(html).toContain('id="gate"')
    expect(html).toContain("智驾准入门槛")
    expect(html).toContain("不改分")
    expect(html).toContain("不参与打分")
  })

  it("❌ 计数与 gate-flags 常量一致（18 款）", () => {
    expect(html).toContain(`❌ 未通过 ${GATE_FAIL_IDS.size} 款`)
  })

  it("禁用废弃词「推荐席」", () => {
    expect(html).not.toContain("推荐席")
  })
})

/** CF-10 · 原型 06-method.html → /method 的可观察事实。 */
describe("CF-10 · 方法页迁移", () => {
  const html = renderToStaticMarkup(
    <MemoryRouter initialEntries={["/method"]}>
      <MethodPage />
    </MemoryRouter>,
  )

  it("新增 #r-index，且旧锚点 #anchor/#gate/#changelog/#limitations/#sources 一个不少", () => {
    for (const id of [
      "r-index",
      "anchor",
      "gate",
      "changelog",
      "limitations",
      "sources",
    ]) {
      expect(html).toContain(`id="${id}"`)
    }
    // R 指数深链目标与首页链接的锚点名一致。
    expect(html).toContain("04 · R 指数")
    expect(html).toContain(`全榜锚点 ${ANCHOR}`)
  })

  it("三条公式块逐字落地（金色左边线的 .method-formula 容器）", () => {
    expect(html).toContain("method-formula")
    expect(html).toContain("配置密度 = Σ(七维逐项分数 × 维度权重) ÷ 指导价（万元）")
    expect(html).toContain("比同价位 = (实际密度 ÷ 同价位典型密度 − 1) × 100%")
    expect(html).toContain("典型密度 = 指导价 ±15% 价格带内各车密度的局部拟合值")
  })

  it("01 七维卡用 React map 渲染，维度与逐项名来自真源", () => {
    const items = html.match(/class="dim-item"/g) ?? []
    expect(items).toHaveLength(DIM_ORDER.length)
    for (const dim of DIM_ORDER) {
      expect(html).toContain(`权重 ${DIM_WEIGHTS[dim]}%`)
      for (const item of ITEMS_BY_DIM.get(dim) ?? []) {
        expect(html).toContain(item.name)
      }
    }
    expect(html).toContain(`${WEIGHT_ITEMS.length} 项`)
  })

  it("02/03/05 三个分节标题与局部拟合 ±15% 文案都在", () => {
    expect(html).toContain("02 · 为什么不直接按密度排")
    expect(html).toContain("03 · 局部拟合怎么算")
    expect(html).toContain("前后各 15%")
    expect(html).toContain("05 · △ 估算车型")
  })

  it("FAQ 四个原生 details，第一项默认展开，展开/收起图标由 CSS 驱动", () => {
    const opens = html.match(/<details/g) ?? []
    expect(opens).toHaveLength(4)
    expect(html).toContain("<details open=\"\">") // React SSR 输出 open 布尔属性
    expect(html).toContain("这个分数能直接当成购买建议吗？")
    expect(html).toContain("为什么有些车型的配置看起来比分数少/多？")
    expect(html).toContain("「比同价位 +10%」到底是什么意思？")
    expect((html.match(/class="faq-sign"/g) ?? []).length).toBe(4)
    // +/− 不用 React 受控 open 属性，避免水合后图标卡住
    expect(html).not.toContain(">−</span>")
  })

  it("末尾双按钮（去看全榜 / 返回首页）与原有按车系浏览入口并存", () => {
    expect(html).toMatch(/href="\/rankings"[^>]*>去看全榜 →/)
    expect(html).toMatch(/href="\/"[^>]*>返回首页/)
    expect(html).toMatch(/href="\/series"[^>]*>按车系浏览/)
  })

  it("数据来源与版本锚点保留真源派生文案", () => {
    expect(html).toContain(DATA_AS_OF)
    expect(html).toContain(MODEL_VERSION)
    expect(html).toContain(`${SITE_CATALOG.meta.seriesCount} 个车系`)
  })
})

/** CF-07 · 原型 04-series.html → /series 的可观察事实。 */
describe("CF-07 · 车系索引迁移", () => {
  const renderSeries = (entry = "/series") =>
    renderToStaticMarkup(
      <MemoryRouter initialEntries={[entry]}>
        <SeriesIndexPage />
      </MemoryRouter>,
    )

  const html = renderSeries()

  it("按最低价升序渲染自适应卡片网格，卡片链到车系详情", () => {
    expect(html).toContain("series-grid")
    const cards = html.match(/class="series-card/g) ?? []
    expect(cards).toHaveLength(SITE_CATALOG.meta.seriesCount)
    const prices = [...html.matchAll(/class="price[^"]*">([\d.]+) – ([\d.]+) 万/g)].map(
      (m) => Number(m[1]),
    )
    expect(prices).toHaveLength(SITE_CATALOG.meta.seriesCount)
    for (let i = 1; i < prices.length; i++) {
      expect(prices[i]).toBeGreaterThanOrEqual(prices[i - 1])
    }
    expect(html).toContain('class="series-card block')
    expect(html).toContain('href="/series/')
    expect(html).toContain("款在榜")
    expect(html).toContain("最高 R")
  })

  it("桌面 #q、移动 #q-mobile、品牌/车身筛选与命中数都在", () => {
    expect(html).toContain('id="q"')
    expect(html).toContain('id="q-mobile"')
    expect(html).toContain('id="f-brand"')
    expect(html).toContain('id="f-body"')
    expect(html).toContain('id="hit-count"')
    expect(html).toContain(`共 ${SITE_CATALOG.meta.seriesCount} 车系`)
  })

  it("URL ?q= 深链同步进两个搜索框并过滤命中数", () => {
    const hit = renderSeries("/series?q=MG4")
    expect(hit).toContain('id="q"')
    // 两个输入框都回填 URL 的 q（SSR 的 value 属性）。
    expect((hit.match(/value="MG4"/g) ?? []).length).toBe(2)
    expect(hit).not.toContain(`共 ${SITE_CATALOG.meta.seriesCount} 车系`)
    expect(hit).toContain("MG4")
  })

  it("无命中时空态给出「清空筛选」按钮", () => {
    const empty = renderSeries("/series?q=zzzz-no-such-series")
    expect(empty).toContain("没有匹配的车系")
    expect(empty).toContain("清空筛选")
    expect(empty).not.toContain('class="series-card')
  })
})
