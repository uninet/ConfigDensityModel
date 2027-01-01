import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import SeriesDetailPage from "@/pages/series-detail"

function renderSeries(key: string): string {
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[`/series/${key}`]}>
      <Routes>
        <Route path="/series/:key" element={<SeriesDetailPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe("CF-08 · 原型 05 车系详情的可见结构", () => {
  const html = renderSeries("lafa5")

  it("四数 statbar 落在页面上，四个标签齐全", () => {
    expect(html).toContain('data-statbar="series"')
    for (const label of ["在榜版本", "指导价区间", "最值版本（比同价位）", "最高 R 指数"]) {
      expect(html).toContain(label)
    }
  })

  it("横比表首位是最值★行且 gold-soft 底，整行键盘可达", () => {
    expect(html).toContain("个版本放在一起看")
    expect(html).toContain('class="rank-medal"')
    expect(html).toContain("var(--gold-soft)")
    expect(html).toContain('id="ver-heading"')
    // 最值列 sr-only 表头 + 每行 data-href/tabindex/role
    expect(html).toContain("最值")
    expect(html).toMatch(/data-href="\/cars\//)
    expect(html).toMatch(/role="link"/)
    expect(html).toMatch(/tabindex="0"/)
  })

  it("发散柱状图用 t3 DivergingBar（role=img、±20% 量程），并接入加对比", () => {
    expect(html).toContain("价格与「比同价位」")
    expect(html).toContain('class="diverging-bar"')
    expect(html).toMatch(/量程 ±20%/)
    expect(html).toContain("var(--gold)")
    expect(html).toContain("data-compare=")
    expect(html).toContain("加对比")
  })

  it("返回车系索引用真实 href", () => {
    expect(html).toContain('href="/series"')
    expect(html).toContain("← 返回车系索引")
  })

  it("不存在的车系仍走 404 分支", () => {
    const miss = renderSeries("__no_such_series__")
    expect(miss).toContain("404 · 未收录")
    expect(miss).not.toContain('data-statbar="series"')
  })

  it("新增车系的每个版本都提供参数入口，直达详情页参数面板", () => {
    const html = renderSeries("lumin")
    expect(html).toContain('href="/cars/changan-lumin/2026-205km-76406#vehicle-specs"')
    expect((html.match(/vehicle-spec-link/g) ?? []).length).toBe(4)
    expect(html).toContain("查看 长安Lumin 2026款 宝藏版 205km 纯爱米 国轩 的车辆参数")
  })
})
