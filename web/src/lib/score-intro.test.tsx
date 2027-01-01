import { describe, it, expect } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import scoreIntrosJson from "@/data/score-intros.json"
import siteCatalog from "@/data/site-catalog.json"
import carsJson from "@/data/cars.json"
import {
  SCORE_INTROS,
  introForCarId,
  introForTrimSlug,
  normalizeIntroName,
  ScoreIntroSection,
} from "@/lib/score-intro"

/**
 * frontend-dev / A 项：得分介绍前端接入单测。
 * 1) 关联覆盖率：car 全量/全量、trim 全量/全量、series best 全量/全量；
 * 2) 展示语义：SSR 静态标记中含可见文本正文、semantic section/h2/p/a，
 *    正文与数据文件逐字一致（不改写评分、不编造）。
 */
type Intro = {
  id: string
  name: string
  slug: string | null
  text: string
  autohomeUrl: string
}
type Trim = { slug: string; name: string; series: string }
type Car = { id: string; name: string }

const doc = scoreIntrosJson as unknown as { intros: Intro[]; count: number; anchor: number }
const catalog = siteCatalog as unknown as {
  trims: Trim[]
  series: { key: string; bestSlug: string }[]
}
const cars = (carsJson as unknown as { cars: Car[] }).cars

describe("得分介绍前端接入（frontend-dev / A 项）", () => {
  it("car-detail：全量车按 car.id 全部可关联到介绍", () => {
    expect(doc.count).toBe(cars.length)
    for (const car of cars) {
      const intro = introForCarId(car.id)
      expect(intro, `car ${car.id} 缺介绍`).toBeDefined()
      expect(intro!.text.length).toBeGreaterThan(0)
    }
  })

  it("trim-detail：全量 trim 全部可关联（slug 精确 + 唯一化名兜底）", () => {
    let bySlug = 0
    for (const trim of catalog.trims) {
      const intro = introForTrimSlug(trim.slug)
      expect(intro, `trim ${trim.slug} 缺介绍`).toBeDefined()
      if (intro!.slug === trim.slug) bySlug++
    }
    // score-intros 由生成器按 cars.json 1:1 逐车生成，trimSlug 全部精确对齐。
    // 断言按实际条数派生，避免每次同步都要改测试数字。
    expect(bySlug).toBe(catalog.trims.length)
  })

  it("series-detail：全部车系的最优版本可关联", () => {
    expect(catalog.series.length).toBeGreaterThanOrEqual(46)
    for (const series of catalog.series) {
      expect(introForTrimSlug(series.bestSlug), `series ${series.key} 缺介绍`).toBeDefined()
    }
  })

  it("关联精确：未知 slug / 冲突名称一律不返回猜测结果", () => {
    expect(introForTrimSlug("__no_such_trim__")).toBeUndefined()
    expect(introForCarId(undefined)).toBeUndefined()
    for (const name of ["海狮06EV 605旗舰版", "海狮06EV 710远航版", "海狮06EV 710远航旗舰版"]) {
      expect(SCORE_INTROS.filter((i) => normalizeIntroName(i.name) === name).length).toBeGreaterThan(1)
    }
  })

  it("SSR 语义：正文为可见文本，与数据逐字一致，含 linked 汽车之家搜索页", () => {
    const intro = SCORE_INTROS.find((i) => i.id === "c171")!
    const html = renderToStaticMarkup(<ScoreIntroSection intro={intro} />)
    expect(html).toContain("<section")
    expect(html).toContain("<h2")
    expect(html).toContain("<p")
    expect(html).toContain("得分介绍")
    expect(html).toContain(intro.text)
    expect(html).toContain('href="https://www.autohome.com.cn/search/?q=')
    expect(html).toContain('rel="nofollow noopener noreferrer"')
    expect(intro.text).toContain("当量")
    expect(intro.text).toContain("纸面密度")
    expect(intro.text).toContain("K 系数")
    expect(intro.text).toContain("R 指数")
    expect(intro.text).toContain("已核实亮点")
  })

  it("展示防回归：合并名在全部介绍正文与展示中命中数为 0", () => {
    const merged = /MG4\s*\/\s*MG4X|MG4\/MG4X/
    for (const intro of SCORE_INTROS) {
      expect(merged.test(intro.text), `${intro.id} 含合并名`).toBe(false)
      const html = renderToStaticMarkup(<ScoreIntroSection intro={intro} />)
      expect(merged.test(html), `${intro.id} 展示含合并名`).toBe(false)
    }
  })
})
