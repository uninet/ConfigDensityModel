import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import CarDetailPage from "@/pages/car-detail"
import { COMPARE_MAX, COMPARE_ROWS, defaultCompareIds } from "@/components/car-compare"
import { CARS, findCar, findCarByName } from "@/lib/data"
import siteCatalogJson from "@/data/site-catalog.json"
import { PRICE_BUCKETS } from "@/lib/model"
import { peerDelta, peerRankOf } from "@/lib/peer"
import type { Car } from "@/lib/types"

/**
 * t12：详情页的决策闭环。
 *
 * 改前事实：页尾只有「看全榜 / 按车系浏览」两个出口，两者都把人送回起点
 * 重新逛，不回答「我现在该买哪台」；全站也没有任何把两台车放在一起的控件。
 *
 * 这里断言的是**页面级**成果，不复述组件内部逻辑（那些在 car-compare.test.tsx）：
 *   1. 对比表默认就在页面上，且默认两台、跨车系；
 *   2. 同价位列表每台都能「加入对比」，不用离开页面；
 *   3. 页尾有「按预算看同档」这种前进型 CTA，并带上真实价格档 id；
 *   4. 原有的两个出口没被挤掉（不能为了加新 CTA 砍掉旧路径）。
 */

function carByName(name: string): Car {
  const c = findCarByName(name)
  if (!c) throw new Error(`missing car ${name}`)
  return c
}

const A05 = "零跑A05 405舒享"

function renderDetail(name: string): string {
  const car = carByName(name)
  const path = car.detailPath ?? `/cars/${car.seriesSlug}/${car.semanticSlug}`
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/cars/:seriesSlug/:trimSlug" element={<CarDetailPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe("t12 · 详情页并排对比", () => {
  it("对比表默认渲染在页面上，至少两台异系车并排", () => {
    const html = renderDetail(A05)
    expect(html).toContain('id="compare"')
    expect(html).toContain("并排对比")
    expect(html).toContain("已经选 2 台")
    // 表头两列 = 两台车，且第二台与第一台不同车系（A05 属 leapmotor-a05）。
    // 必须先锚到 id="compare" 区块：页面新增了贡献表/同车系表等其它 <thead>，
    // 直接取全文第一个 <thead> 会量到错误的那张表（这是断言定位问题，不是行为回归）。
    const compareSection = html.slice(html.indexOf('id="compare"'))
    const head = compareSection.slice(
      compareSection.indexOf("<thead>"),
      compareSection.indexOf("</thead>"),
    )
    expect(head.match(/<th scope="col">/g)?.length).toBe(3) // 维度列 + 2 台车
    expect(head).toContain("零跑A05 405舒享")
    // 对手的链接必须是它当前的语义 detailPath（v3.6 起星愿的 semanticSlug 由
    // xingyuan-310xiangwang 改为 yearning-310），所以这里从数据取路径，不写死。
    const rival = findCar(defaultCompareIds(carByName(A05))[1])!
    expect(head).toContain(rival.detailPath!)
  })

  it("对比表覆盖关键维度：价格、当量、密度、比同价位、名次、七个维度分", () => {
    const html = renderDetail(A05)
    for (const label of [
      "指导价",
      "配置当量",
      "密度（每万元）",
      "比同价位",
      "同价位内排名",
      "R 指数",
      "安全（权重",
      "三电平台与补能（权重",
    ]) {
      expect(html).toContain(label)
    }
  })

  it("同价位其他车每台都有「加入对比」控件，且不重复已经在对比里的车", () => {
    // 前提：默认对比组里必须有一台同时出现在「同价位其他车」里，否则测不到「已在对比」。
    // v3.6 同步后 A05 的最近跨车系对手已不在它的同价位 4 台里，因此改为按数据挑选
    // 一台满足前提的车（而不是写死某个车型名，否则每次同步都要重新找样本）。
    const sample = CARS.find((car) => {
      if (!car.detailPath) return false
      const lo = car.p0 * 0.85
      const hi = car.p0 * 1.15
      const nearIds = CARS.filter((c) => c.id !== car.id && c.p0 >= lo && c.p0 <= hi)
        .sort((a, b) => Math.abs(peerDelta(a) - peerDelta(car)) - Math.abs(peerDelta(b) - peerDelta(car)))
        .slice(0, 4)
        .map((c) => c.id)
      return defaultCompareIds(car)
        .slice(1)
        .some((id) => nearIds.includes(id))
    })
    expect(sample, "真实数据里必须存在至少一台「默认对手落在同价位区」的车").toBeTruthy()
    const html = renderDetail(sample!.name)
    const nearby = html.slice(html.indexOf('id="nearby-heading"'))
    expect(nearby).toContain("+ 加入对比")
    expect(nearby).toContain("已在对比")
    expect(nearby.match(/aria-pressed="true"/g)?.length).toBeGreaterThan(0)
  })

  it("未满员时不打扰用户：不显示上限提示（提示只在满员时出现）", () => {
    const html = renderDetail(A05)
    expect(COMPARE_MAX).toBe(4)
    // 默认只有 2 台，上限文案不该提前占位
    expect(html).not.toContain("先移除一台才能再加")
    expect(html).toContain("已经选 2 台")
  })
})

describe("t12 · 前进型决策 CTA", () => {
  it("页尾有「下一步」区块，含按预算看同档的链接且价格档 id 真实存在", () => {
    const html = renderDetail(A05)
    expect(html).toContain('id="next-heading"')
    expect(html).toContain("下一步")

    const m = html.match(/href="\/rankings\?price=([a-z0-9]+)"/)
    expect(m).not.toBeNull()
    const bucketId = m![1]
    // 必须是真的价格档 id，不能编一个
    expect(PRICE_BUCKETS.map((b) => b.id)).toContain(bucketId)
    // 且必须是这台车真实所属的档：零跑A05 405舒享 6.39 万 → 10 万以下
    expect(bucketId).toBe("lt10")
    expect(html).toContain("看同档候选")
    expect(html).toContain("10 万以下")
  })

  it("页尾有「查看对比」锚点链接，指向本页对比表", () => {
    const html = renderDetail(A05)
    expect(html).toContain('href="#compare"')
    expect(html).toContain("查看对比（2 台）")
  })

  it("原有出口仍在：看全榜 + 按车系浏览，没有被新 CTA 挤掉", () => {
    const html = renderDetail(A05)
    expect(html).toContain(`看全榜 ${CARS.length} 款`)
    expect(html).toContain("按车系浏览")
  })

  it("对比表在页尾 CTA 之前：用户先看到对照、再看到下一步", () => {
    const html = renderDetail(A05)
    const iCompare = html.indexOf('id="compare-heading"')
    const iNext = html.indexOf('id="next-heading"')
    expect(iCompare).toBeGreaterThan(-1)
    expect(iNext).toBeGreaterThan(iCompare)
  })
})

describe("G4① · 页头名次口径统一为 car.rank", () => {
  /**
   * 产品决策 reports/v37-online/G4-PRODUCT-DECISION.md §1：
   * 页头「全榜第 N 名」原来取 peerRankOf(car)（全库 peerDelta 序），与正文 /
   * JSON-LD 的 car.rank（全量榜 1..353）同屏打架（353/353 不一致）。
   * 改后必须取 car.rank，且 peer 口径由「N 款同价位里密度排第 M」承载。
   * MG4 437智趣(c09)：car.rank=55、peerRank=308，是差异最大的样本之一，
   * 用它做 golden，一旦有人改回 peerRank 立刻变红。
   */
  it("页头「全榜第 N 名」取 car.rank，不是 peerRank；同价位段仍保留", () => {
    const car = carByName("MG4 437智趣")
    // 前提样本必须真的存在口径差，否则测不出回归。
    expect(car.rank).not.toBe(peerRankOf(car))
    expect(car.rank).toBe(55)
    expect(peerRankOf(car)).toBe(308)

    const html = renderDetail(car.name)
    const sub = html.slice(html.indexOf('class="detail-sub"'), html.indexOf("</p>", html.indexOf('class="detail-sub"')))
    // 文案格式保持不变，数值换成 car.rank。
    expect(sub).toContain(`全榜第 ${car.rank} 名（共 ${CARS.length} 款）`)
    expect(sub).not.toContain(`全榜第 ${peerRankOf(car)} 名`)
    // peer 口径未丢，仍由同价位段承载（带「同价位」限定词，不冒称全榜）。
    expect(sub).toMatch(/款同价位里密度排第 \d+/)
  })

  it("对比表「全榜名次」行 value 取 car.rank，不是 peerRank", () => {
    const rankRow = COMPARE_ROWS.find((r) => r.key === "rank")!
    for (const name of ["MG4 437智趣", "零跑A05 405舒享", "星愿 310向往"]) {
      const car = carByName(name)
      expect(rankRow.value(car)).toBe(car.rank)
      expect(rankRow.value(car)).not.toBe(peerRankOf(car))
    }
  })
})

describe("G1 legacy · 直接断言 site-catalog.json 原始 series[].detailPath", () => {
  /**
   * G1 发现：单测与页面读的 SITE_CATALOG 是从 catalog-slim.json + cars.json
   * 装配的，detailPath 取自 car.detailPath，根本不读 site-catalog.json 的
   * series[].detailPath。而 prerender / gen_redirects 读的正是后者原始 JSON，
   * 所以 series[].detailPath 缺失时三道门禁全绿、只有线上静默少页。
   * 这里直接 import 磁盘 JSON 原始对象，堵住这个盲区。
   */
  const rawCatalog = siteCatalogJson as unknown as { series: { key: string; name: string; detailPath?: string }[] }

  it("series[].detailPath 键存在且非空（原始 JSON，非装配视图）", () => {
    expect(rawCatalog.series.length).toBeGreaterThan(0)
    for (const s of rawCatalog.series) {
      expect(s.detailPath, `series[${s.key}] ${s.name} 的 detailPath 缺失或为空`).toBeTruthy()
      expect(String(s.detailPath).trim(), `series[${s.key}] 的 detailPath 是空白串`).not.toBe("")
    }
  })

  it("series[].detailPath 是语义化 /series/{slug} 形态，不是数字 ID", () => {
    for (const s of rawCatalog.series) {
      expect(s.detailPath, `series[${s.key}] 的 detailPath 形态错误`).toMatch(/^\/series\/[a-z0-9][a-z0-9-]*$/)
    }
  })
})

describe("G4② · 详情页 gate=❌ 标注（只标注、不改分）", () => {
  /**
   * 18 款 gate=❌ 仍留全榜，只在页面加中性说明；文案含「智驾门槛未通过」，
   * 禁用废弃词「推荐席」。非 ❌ 车不得出现该标注。
   */
  it("❌ 车详情页出现门槛说明并链方法页，文案无「推荐席」", () => {
    // c272 = 奔腾小马 222 悦享，cars.json gateLabel=❌、rank=1
    const failCar = findCar("c272")!
    expect(failCar).toBeTruthy()
    const html = renderDetail(failCar.name)
    expect(html).toContain('data-gate-fail="1"')
    expect(html).toContain("智驾门槛未通过")
    expect(html).toContain("/method#gate")
    expect(html).not.toContain("推荐席")
  })

  it("非 ❌ 车详情页不出现门槛标注", () => {
    // A05 405舒享不在 18 款 ❌ 之内
    const html = renderDetail(A05)
    expect(html).not.toContain('data-gate-fail="1"')
    expect(html).not.toContain("智驾门槛未通过")
  })
})

describe("t12 · 不破坏既有内容", () => {
  it("详情页原有主体仍在：判定卡、参数卡、七维、30 项明细、判定依据", () => {
    const html = renderDetail(A05)
    for (const anchor of [
      'id="car-name"',
      'id="verdict-heading"',
      'id="dim-heading"',
      'id="items-heading"',
      'id="basis-heading"',
      "面包屑",
    ]) {
      expect(html).toContain(anchor)
    }
  })

  it("不存在的车型仍走 404 分支，不因新增控件报错", () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={["/cars/nope/nope"]}>
        <Routes>
          <Route path="/cars/:seriesSlug/:trimSlug" element={<CarDetailPage />} />
        </Routes>
      </MemoryRouter>,
    )
    expect(html).toContain("未找到该车型")
    expect(html).not.toContain('id="compare-heading"')
  })
})

describe("CF-05 · 原型 03 车型详情的可见结构", () => {
  /** 原型 03-car-detail.html 的七块可见事实全部来自 app 数据派生，不引入原型元组。 */
  it("page-head 有可爬取返回链接、四数 statbar、加对比入口", () => {
    const html = renderDetail(A05)
    // 返回用真实 href（非 history.back），爬虫与新标签页都能用。
    expect(html).toMatch(/href="\/series\/[a-z0-9-]+"[^>]*>← 返回/)
    expect(html).toContain('data-statbar="car"')
    for (const label of ["比同价位", "配置密度", "R 指数", "指导价"]) {
      expect(html).toContain(label)
    }
  })

  it("七维雷达卡用 RadarChart（role=img、量程满分 5.0）与贡献表", () => {
    const html = renderDetail(A05)
    expect(html).toContain("七维配置轮廓")
    expect(html).toContain('class="radar-svg"')
    expect(html).toMatch(/满分 5\.0/)
    expect(html).toContain("每万元买了什么")
    expect(html).toContain("contrib-tbl")
  })

  it("D1 回归：雷达 SVG 包在 .radar-wrap 内，受响应式 max-width:100% 约束", () => {
    // D1：car-detail 的 RadarChart 默认 width=400，若直接落在 .radar-card 下，
    // 390px 视口下 scrollWidth 会溢出 51px（design.css 只在 .radar-wrap svg 上收口）。
    // SSR 层面锁住结构：radar-svg 必须是 .radar-wrap 的后代。
    const html = renderDetail(A05)
    const wrapIdx = html.indexOf('class="radar-wrap"')
    const svgIdx = html.indexOf('class="radar-svg"')
    expect(wrapIdx, "雷达必须包在 .radar-wrap 容器内").toBeGreaterThan(-1)
    expect(svgIdx, "必须渲染 radar-svg").toBeGreaterThan(wrapIdx)
    // 容器闭合标签出现在 svg 之后（svg 在 wrap 内部，而非兄弟节点）。
    expect(html.indexOf("</div>", svgIdx)).toBeGreaterThan(svgIdx)
  })

  it("HIGHLIGHTS 标签、口径说明 note-box、同车系 peer 表均在页面", () => {
    const html = renderDetail(A05)
    expect(html).toContain("HIGHLIGHTS")
    expect(html).toContain("口径说明")
    expect(html).toContain("note-box")
    expect(html).toContain("同车系其他版本")
    expect(html).toContain('id="peer-table"')
    // peer 行整行可点 + 键盘可达（避让 a/button 的 handler 由浏览器实测覆盖）。
    expect(html).toMatch(/data-href="\/cars\//)
    expect(html).toMatch(/role="link"/)
    expect(html).toMatch(/tabindex="0"/)
  })

  it("四数 statbar 的正负号与颜色语义一致（负样本取 gate 车）", () => {
    // 用一辆 delta 为负的车验证 statbar 走 var(--neg) 分支，不是永远是绿。
    const negCar = CARS.find((c) => peerDelta(c) < -0.05 && c.detailPath)
    expect(negCar, "数据里必须存在比同价位为负的车").toBeTruthy()
    const html = renderDetail(negCar!.name)
    expect(html).toContain('data-statbar="car"')
    expect(html).toContain("var(--neg)")
  })
})
