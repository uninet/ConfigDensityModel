import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import MethodPage from "@/pages/method"
import SeriesIndexPage from "@/pages/series-index"
import {
  ANCHOR,
  DATA_AS_OF,
  DATA_SNAPSHOT_DATE,
  DIM_WEIGHTS,
  K_CLAUSES,
  MODEL_VERSION,
  RELEASE_ID,
  BASELINE_VERSION,
  DATA_SNAPSHOT_VERSION,
  WEIGHT_ITEMS,
  CARS,
} from "@/lib/data"
import { DIM_NAMES, DIM_ORDER } from "@/lib/model"
import { SITE_CATALOG } from "@/lib/site-catalog"

const methodHtml = renderToStaticMarkup(
  <MemoryRouter initialEntries={["/method"]}>
    <MethodPage />
  </MemoryRouter>,
)

describe("方法披露 · 新原型结构", () => {
  it("保留全部站内深链锚点", () => {
    for (const id of [
      "anchor",
      "weights",
      "r-index",
      "k",
      "gate",
      "sources",
      "limitations",
      "faq",
      "changelog",
    ]) {
      expect(methodHtml).toContain(`id="${id}"`)
    }
  })

  it("首屏公式海报和三段公式使用生产口径", () => {
    expect(methodHtml).toContain("formula-poster")
    expect(methodHtml).toContain("三个式子")
    expect(methodHtml).toContain("Σ(w<sub>d</sub> × S<sub>d</sub>) ÷ 100")
    expect(methodHtml).toContain("密度 = E ÷ P₀ × K")
    expect(methodHtml).toContain(`R = 密度 ÷ ${ANCHOR}`)
  })

  it("八步链路完整，K3 明确不进入计算", () => {
    expect((methodHtml.match(/class="step"/g) ?? []).length).toBe(8)
    expect(methodHtml).toContain("逐项配置打分（0–5 分）")
    expect(methodHtml).toContain("配置当量（万元）")
    expect(methodHtml).toContain("修正后密度")
    expect(methodHtml).toContain("同价位百分位（五档价格带）")
    expect(methodHtml).toContain("R 档（直接读发布结果）")
    expect(methodHtml).toContain("K3")
    expect(methodHtml).toContain("未落地")
    expect(methodHtml).toContain("不进入计算")
    expect(methodHtml).not.toContain("星级映射")
  })

  it("七维权重与 30 项清单来自真源", () => {
    expect((methodHtml.match(/class="wbar"/g) ?? []).length).toBe(DIM_ORDER.length)
    expect(methodHtml).toContain("合计 100")
    for (const dim of DIM_ORDER) {
      expect(methodHtml).toContain(DIM_NAMES[dim])
      expect(methodHtml).toContain(`${DIM_WEIGHTS[dim].toFixed(2)}%`)
    }
    expect(methodHtml).toContain(`${WEIGHT_ITEMS.length} 个配置项`)
  })

  it("K 条款区按数据展示 7 条生效与 1 条未落地", () => {
    const activeCount = K_CLAUSES.filter((clause) => clause.id !== "K3").length
    expect(activeCount).toBe(7)
    expect(methodHtml).toContain("生效条款 7")
    expect(methodHtml).toContain("未落地")
    expect(methodHtml).not.toContain("not_landed")
    for (const clause of K_CLAUSES) expect(methodHtml).toContain(clause.id)
  })

  it("智驾资料门槛计数与 release 一致，并说明只标注不改分", () => {
    expect(methodHtml).toContain("只评价上游智驾资料是否达到本站收录要求，不改分")
    expect(methodHtml).toContain("也不是数据完整度")
    expect(methodHtml).toContain("不参与打分、K 修正与排序")
    expect(methodHtml).toContain("不代表车辆通过安全、合规或智驾能力认证")
    const gateCount = (label: string | null) =>
      CARS.filter((car) => (car.gateLabel ?? null) === label).length
    expect(methodHtml).toMatch(
      new RegExp(`✅ 资料符合门槛</span><strong class="num">${gateCount("✅")}</strong>`),
    )
    expect(methodHtml).toMatch(
      new RegExp(`⚠️ 资料待复核</span><strong class="num">${gateCount("⚠️")}</strong>`),
    )
    expect(methodHtml).toMatch(
      new RegExp(`❌ 资料未达门槛</span><strong class="num">${gateCount("❌")}</strong>`),
    )
    expect(methodHtml).toMatch(
      new RegExp(`未提供资料</span><strong class="num">${gateCount(null)}</strong>`),
    )
  })

  it("FAQ 为四条原生 details，第一条默认展开", () => {
    const faqStart = methodHtml.indexOf('class="faq"')
    const faq = methodHtml.slice(faqStart)
    expect((faq.match(/<details/g) ?? []).length).toBe(4)
    expect(faq).toContain('<details open="">')
    expect(faq).toContain("配置当量高，说明这台车更好吗？")
    expect(faq).toContain("智驾资料门槛和数据完整度是一回事吗？")
  })

  it("面向用户展示易懂的数据日期，内部标识只留在开发者折叠区", () => {
    expect(methodHtml).toContain(DATA_AS_OF)
    expect(methodHtml).toContain(MODEL_VERSION)
    expect(methodHtml).toContain(DATA_SNAPSHOT_DATE)
    expect(methodHtml).toContain("uninet/ConfigDensityModel")
    const visible = methodHtml.replace(/<details class="dev-note">[\s\S]*?<\/details>/, "")
    expect(visible).not.toContain(RELEASE_ID)
    expect(visible).not.toContain(BASELINE_VERSION)
    expect(visible).not.toContain(DATA_SNAPSHOT_VERSION)
    const developerNote = methodHtml.slice(methodHtml.indexOf('class="dev-note"'))
    expect(developerNote).toContain(RELEASE_ID)
    expect(developerNote).toContain(BASELINE_VERSION)
    expect(developerNote).toContain(DATA_SNAPSHOT_VERSION)
  })

  it("末尾去全榜、返回首页与按车系浏览入口并存", () => {
    expect(methodHtml).toMatch(/href="\/rankings"[^>]*>去看全榜 →/)
    expect(methodHtml).toMatch(/href="\/"[^>]*>返回首页/)
    expect(methodHtml).toMatch(/href="\/series"[^>]*>按车系浏览/)
  })

  it("清理旧口径与旧品牌文案", () => {
    expect(methodHtml).not.toContain("推荐席")
    expect(methodHtml).not.toContain("340 款")
    expect(methodHtml).not.toContain("星级映射")
    expect(methodHtml).not.toContain("密度选车")
    expect(methodHtml).not.toContain("DensityPick")
  })
})

describe("车系索引 · 既有契约", () => {
  const renderSeries = (entry = "/series") =>
    renderToStaticMarkup(
      <MemoryRouter initialEntries={[entry]}>
        <SeriesIndexPage />
      </MemoryRouter>,
    )

  const html = renderSeries()

  it("按最低价升序渲染车系卡片并链接到详情", () => {
    expect(html).toContain("series-grid")
    expect((html.match(/class="series-card/g) ?? []).length).toBe(
      SITE_CATALOG.meta.seriesCount,
    )
    expect(html).toContain('href="/series/')
    expect(html).toContain("款在榜")
    expect(html).toContain("最高 R")
  })

  it("搜索与筛选控件齐全，命中数来自当前目录", () => {
    expect(html).toContain('id="q"')
    expect(html).toContain('id="q-mobile"')
    expect(html).toContain('id="f-brand"')
    expect(html).toContain('id="f-body"')
    expect(html).toContain('id="hit-count"')
    expect(html).toContain(`共 ${SITE_CATALOG.meta.seriesCount} 车系`)
  })

  it("无结果时给出空态和清除筛选入口", () => {
    const empty = renderSeries("/series?q=zzzz-no-such-series")
    expect(empty).toContain("没有匹配的车系")
    expect(empty).toContain("清空筛选")
  })
})
