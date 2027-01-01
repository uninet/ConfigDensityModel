import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import MatrixPage, { MatrixEvidenceLegend } from "@/pages/matrix"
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
    expect(html).toContain('id="matrix-mobile-vehicle"')
    expect(html).toContain("切换车型")
    expect(html).toContain("matrix-filter-details")
    expect(html).toContain("价格 / 能源 / 搜索 / 排序")
  })

  it("列头车型名不重复版本词（与搜索、榜单共用规范化短名）", () => {
    const html = render(`/matrix?q=${encodeURIComponent("奔腾小马五门版")}`)
    expect(html).toContain("奔腾小马五门版 222km 悦享")
    expect(html).not.toContain("五门版 五门版")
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

  it("矩阵不在每列重复资料门槛徽章，缺项仍只表示逐项证据缺失", () => {
    const missingGate = CARS.find((car) => car.gateLabel == null && car.trimSlug)
    expect(missingGate).toBeTruthy()
    const trim = SITE_CATALOG.trims.find((item) => item.slug === missingGate!.trimSlug)!
    const html = render(`/matrix?q=${encodeURIComponent(trim.name)}`)
    expect(html).not.toContain(">未提供智驾资料<")
    expect(html).not.toContain(">缺项<")
  })

  it("列数上限为 20，筛选为空时给出统一空态", () => {
    expect((render("/matrix?shown=50").match(/class="matrix-col"/g) ?? []).length).toBe(20)
    const empty = render("/matrix?q=zzzz-no-such-car")
    expect(empty).toContain("没有符合条件的车型")
    expect(empty).toContain("放宽一下价格档、能源类型或关键词试试")
  })

  it("图例明确智驾资料门槛与缺项语义，不出现旧口径", () => {
    const html = render("/matrix")
    expect(html).toContain("只评价上游智驾资料是否达到本站收录门槛")
    expect(html).toContain("「—」= 无逐项证据")
    expect(html).not.toContain("340 款")
    expect(html).not.toContain("推荐席")
    expect(html).not.toContain("数据完整度")
  })

  it("证据等级图例在客户端增强后说明等级只展示、不改分", () => {
    const legend = renderToStaticMarkup(
      <MemoryRouter>
        <MatrixEvidenceLegend />
      </MemoryRouter>,
    )
    expect(legend).toContain("每格证据：")
    expect(legend).toContain("强证据")
    expect(legend).toContain("弱或未披露")
    expect(legend).toContain("只说明依据强弱、不改分数")
    expect(legend).toContain("/method#evidence")
  })
})
