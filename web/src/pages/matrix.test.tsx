import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import MatrixPage from "@/pages/matrix"
import { CARS } from "@/lib/data"
import { DIM_ORDER } from "@/lib/model"
import { SITE_CATALOG } from "@/lib/site-catalog"

function render(entry: string): string {
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[entry]}>
      <MatrixPage />
    </MemoryRouter>,
  )
}

describe("配置矩阵 · 原型页面契约", () => {
  it("默认渲染全部 30 项、10 列车，并提供 7 维 tabs 与移动单车视图", () => {
    const html = render("/matrix")
    expect(html).toContain("<strong>30</strong> 个配置项 × <strong>10</strong> 款车型")
    expect((html.match(/class="matrix-col"/g) ?? []).length).toBe(10)
    expect((html.match(/class="tab"/g) ?? []).length).toBe(DIM_ORDER.length + 1)
    expect(html).toContain("matrix-mobile")
    expect(html).toContain("matrix-filter-details")
    expect(html).toContain("价格 / 能源 / 搜索 / 排序")
  })

  it("维度 URL 状态只保留该类配置项", () => {
    const html = render("/matrix?cat=C")
    expect(html).toContain("<strong>7</strong> 个配置项 × <strong>10</strong> 款车型")
    expect(html).toContain("C · 三电平台与补能（7 项）")
    expect(html).not.toContain("S · 安全（3 项）")
  })

  it("缺逐项证据的车型整列显示 —，不按维度比例补造", () => {
    const missing = SITE_CATALOG.trims.find(
      (trim) =>
        !Array.isArray(trim.items) &&
        Object.keys(trim.items).length === 0 &&
        Boolean(CARS.find((car) => car.trimSlug === trim.slug)),
    )
    expect(missing, "当前 release 应保留 16 款缺逐项证据车型").toBeTruthy()
    const html = render(`/matrix?q=${encodeURIComponent(missing!.name)}`)
    expect(html).toContain("无逐项证据")
    expect(html).toContain("matrix-cell--none")
    expect(html).not.toContain("matrix-cell--score")
    expect(html).toContain("不按维度比例补造")
  })

  it("gate 为空的车型显示未标注，不写成缺项", () => {
    const missingGate = CARS.find((car) => car.gateLabel == null && car.trimSlug)
    expect(missingGate).toBeTruthy()
    const trim = SITE_CATALOG.trims.find((item) => item.slug === missingGate!.trimSlug)!
    const html = render(`/matrix?q=${encodeURIComponent(trim.name)}`)
    expect(html).toContain(">未标注<")
    expect(html).not.toContain(">缺项<")
  })

  it("列数上限为 20，筛选为空时给出统一空态", () => {
    expect((render("/matrix?shown=50").match(/class="matrix-col"/g) ?? []).length).toBe(20)
    const empty = render("/matrix?q=zzzz-no-such-car")
    expect(empty).toContain("没有符合条件的车型")
    expect(empty).toContain("放宽一下价格档、能源类型或关键词试试")
  })

  it("图例明确智驾门槛与缺项语义，不出现旧口径", () => {
    const html = render("/matrix")
    expect(html).toContain("智驾准入门槛")
    expect(html).toContain("未标注")
    expect(html).toContain("「—」= 无逐项证据")
    expect(html).not.toContain("340 款")
    expect(html).not.toContain("推荐席")
    expect(html).not.toContain("数据完整度")
    expect(html).not.toContain("证据等级")
  })
})
