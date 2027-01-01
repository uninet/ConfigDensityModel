import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import CarDetailPage from "@/pages/car-detail"
import { CARS, findCar, findCarByName } from "@/lib/data"
import { breakdownForCar } from "@/lib/car-items"
import { gateInfo, shortCarName } from "@/lib/deck-view"
import { peerRankOf } from "@/lib/peer"
import siteCatalogJson from "@/data/site-catalog.json"
import type { Car } from "@/lib/types"

function carByName(name: string): Car {
  const car = findCarByName(name)
  if (!car) throw new Error(`missing car ${name}`)
  return car
}

function renderDetail(carOrPath: Car | string): string {
  const path =
    typeof carOrPath === "string"
      ? carOrPath
      : carOrPath.detailPath ?? `/cars/${carOrPath.seriesSlug}/${carOrPath.semanticSlug}`
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/cars/:seriesSlug/:trimSlug" element={<CarDetailPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

const A05 = carByName("零跑A05 405舒享")

describe("车型详情 · 票根首屏", () => {
  it("展示价格带色带、本站榜单名次、R 档、四个核心指标和对比入口", () => {
    const html = renderDetail(A05)
    expect(html).toContain("detail-hero")
    expect(html).toContain("VM-01 / 05")
    expect(html).toContain(shortCarName(A05.name))
    expect(html).toContain(`本站榜单 #${A05.rank}`)
    expect(html).toContain(A05.rBand ?? "")
    expect(html).toContain("加入对比")
    expect(html).toContain("去对比")
    expect(html).toContain('aria-disabled="true"')
    for (const label of ["官方指导价", "配置当量", "R 指数", "同价位百分位"]) {
      expect(html).toContain(label)
    }
    expect(html).toContain(`同价位 ${A05.bandN} 款内`)
    expect(html).not.toContain("推荐席")
  })

  it("本站榜单名次取 car.rank，不混用同价位排序", () => {
    const car = carByName("MG4 437智趣")
    expect(car.rank).not.toBe(peerRankOf(car))
    const html = renderDetail(car)
    expect(html).toContain(`本站榜单 #${car.rank}`)
    expect(html).not.toContain(`本站榜单 #${peerRankOf(car)}`)
  })

  it("gate 只作为中性智驾资料门槛标注，未提供也不会被写成数据完整度", () => {
    const failCar = findCar("c272")!
    const failHtml = renderDetail(failCar)
    expect(failHtml).toContain(gateInfo(failCar.gateLabel).label)
    expect(failHtml).toContain("智驾资料未达门槛")
    expect(failHtml).toContain("不代表安全或合规认证")
    expect(failHtml).toContain("/method#gate")
    expect(failHtml).not.toContain("推荐席")

    const nullCar = CARS.find((car) => car.gateLabel == null && car.detailPath)!
    const nullHtml = renderDetail(nullCar)
    expect(nullHtml).toContain("未提供智驾资料")
    expect(nullHtml).not.toContain("缺项")
  })
})

describe("车型详情 · 七维与逐项证据", () => {
  it("七维雷达包在响应式容器内，并带同价位均值与图例", () => {
    const html = renderDetail(A05)
    expect(html).toContain('class="radar-wrap"')
    expect(html).toContain(`aria-label="${A05.name} 七维得分图"`)
    expect(html).toContain("同价位平均")
    expect(html).toContain("本车七维")
    expect(html).toContain("/method#weights")
    expect(html).toContain("radar-mobile-bars")
  })

  it("有逐项证据时同时输出 7 组桌面表与移动卡片", () => {
    const html = renderDetail(A05)
    expect(breakdownForCar(A05).source).toBe("evidence")
    expect(html).toContain("items-table-scroll")
    expect(html).toContain("items-mobile-list")
    expect((html.match(/class="item-row--group"/g) ?? []).length).toBe(7)
    expect(html).toContain("权重")
    expect(html).toContain("0–5 分")
    expect(html).toContain('item-ev')
    expect(html).toContain("公开口径")
  })

  it("没有逐项证据的车型显示空态，不按维度比例补造 30 项表", () => {
    const missing = CARS.find((car) => breakdownForCar(car).source !== "evidence")
    expect(missing, "当前 release 应保留 16 款无逐项证据车型").toBeTruthy()
    const html = renderDetail(missing!)
    expect(html).toContain("这辆车没有逐项评分")
    expect(html).toContain("不按维度比例折算")
    expect(html).not.toContain("items-mobile-list")
    expect(html).not.toContain("item-row--group")
  })

  it("数据备注只展示公开字段，并保留公开证据文档入口", () => {
    const html = renderDetail(A05)
    expect(html).toContain("这辆车的数据备注")
    expect(html).toContain("公开备注")
    expect(html).toContain("逐项依据来源")
    expect(html).toContain("公开证据文档")
    expect(html).not.toContain("推荐席")
  })

  it("逐项依据不把内部文件名重复铺进消费者正文", () => {
    const seal = carByName("海豹06 2027款 530KM舒享")
    const html = renderDetail(seal)
    expect(html).not.toContain("依据见：公开证据文档")
    expect(html).not.toContain("依据见：dongchedi-")
    const visible = html.replace(/ title="[^"]*"/g, "")
    expect(visible).not.toContain("data/evidence/")
  })
})

describe("车型详情 · 完整车辆参数", () => {
  it("新增车型可从详情页直接浏览六组完整公开参数与来源", () => {
    const car = findCar("c401")!
    const html = renderDetail(car)
    expect(html).toContain('id="vehicle-specs"')
    expect(html).toContain("车辆参数")
    expect(html).toContain("已收录核心参数")
    expect(html).toContain("汽车之家公开配置页（2027-01-01）")
    expect(html).toContain('href="#vehicle-specs-energy"')
    expect(html).toContain("展开全部")
  })
})

describe("车型详情 · 空态与原始目录契约", () => {
  it("非法 slug 显示明确空态，不静默回退到第一辆车", () => {
    const html = renderDetail("/cars/nope/nope")
    expect(html).toContain("没找到这辆车")
    expect(html).toContain('href="/search"')
    expect(html).toContain('href="/rankings"')
    expect(html).not.toContain("detail-hero")
  })

  it("原始 site-catalog.json 的每个车系都有语义化 detailPath", () => {
    const rawCatalog = siteCatalogJson as unknown as {
      series: { key: string; name: string; detailPath?: string }[]
    }
    expect(rawCatalog.series.length).toBeGreaterThan(0)
    for (const series of rawCatalog.series) {
      expect(series.detailPath, `${series.key} ${series.name}`).toMatch(
        /^\/series\/[a-z0-9][a-z0-9-]*$/,
      )
    }
  })
})
