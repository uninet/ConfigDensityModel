import { describe, expect, it } from "vitest"
import { existsSync, readdirSync, readFileSync } from "node:fs"
import { resolve } from "node:path"

import carsJson from "@/data/cars.json"
import siteCatalogJson from "@/data/site-catalog.json"
import { findCar, findCarByDetailPath, findCarByLegacyId, findCarBySemanticPath } from "./data"
import {
  buildCarDetailPath,
  findSiteSeriesBySlug,
  findSiteTrimByLegacySlug,
  findSiteTrimByPath,
  SITE_CATALOG,
} from "./site-catalog"
import type { Car } from "./types"

type SeriesRow = { key: string; englishName: string; slug: string }
type TrimRow = { slug: string; semanticSlug: string; titleEn: string; series: string; englishName: string; seriesSlug: string; detailPath: string }
type Catalog = { series: SeriesRow[]; trims: TrimRow[] }
type CarRow = Car & { englishName: string; seriesSlug: string; semanticSlug: string; detailPath: string }

const catalog = siteCatalogJson as unknown as Catalog
const cars = carsJson.cars as CarRow[]

describe("semantic routing data contract", () => {
  it("gives every series an English name and official slug without pinyin model names", () => {
    expect(catalog.series.length).toBeGreaterThanOrEqual(46)
    for (const series of catalog.series) {
      expect(series.englishName).toBeTruthy()
      expect(series.slug).toMatch(/^[a-z0-9]+(?:-[a-z0-9+]+)*$/)
      expect(series.slug).not.toMatch(/haibao|haishi|haitun|lingke|shenlan|xingyuan|datang|zhounian|shuxiang|zizai|jiguang/)
    }
    const mg4 = catalog.series.find((s) => s.key === "mg4")
    expect(mg4?.englishName).toBe("MG4")
    expect(mg4?.slug).toBe("mg-mg4")
  })

  it("gives every trim an English name, seriesSlug and semantic detailPath", () => {
    expect(catalog.trims.length).toBeGreaterThanOrEqual(276)
    const seen = new Set<string>()
    for (const trim of catalog.trims) {
      expect(trim.englishName).toBeTruthy()
      expect(trim.titleEn).toBeTruthy()
      expect(trim.seriesSlug).toBe(catalog.series.find((s) => s.key === trim.series)?.slug)
      expect(trim.detailPath).toBe(`/cars/${trim.seriesSlug}/${trim.semanticSlug}`)
      expect(trim.semanticSlug).not.toMatch(/[\u4e00-\u9fff]/)
      expect(seen.has(trim.detailPath)).toBe(false)
      seen.add(trim.detailPath)
    }
    const anniversary = catalog.trims.find((t) => t.semanticSlug === "mg4-530-anniversary-limited-edition-2026")
    expect(anniversary?.seriesSlug).toBe("mg-mg4")
    expect(anniversary?.detailPath).toBe("/cars/mg-mg4/mg4-530-anniversary-limited-edition-2026")
    expect(catalog.trims.some((t) => t.semanticSlug === "mg4-530zhounian")).toBe(false)
  })

  it("backfills every car so no series is null", () => {
    const nullSeries = cars.filter((c) => c.series === null)
    expect(nullSeries).toHaveLength(0)
    for (const car of cars) {
      expect(car.series).toBeTruthy()
      expect(catalog.series.some((s) => s.key === car.series)).toBe(true)
      expect(car.seriesSlug).toBe(catalog.series.find((s) => s.key === car.series)?.slug)
      expect(car.detailPath).toMatch(/^\/cars\/[a-z0-9-]+\/[a-z0-9+-]+$/)
    }
    expect(findCar("c05")?.series).toBe("lingke20")
    expect(findCar("c26")?.seriesSlug).toBe("volkswagen-id-aura-t6")
  })

  it("resolves semantic paths and redirects legacy ids and legacy trim slugs", () => {
    const path = "/cars/mg-mg4/mg4-530-anniversary-limited-edition-2026"
    expect(buildCarDetailPath("mg-mg4", "mg4-530-anniversary-limited-edition-2026")).toBe(path)
    expect(findCarByDetailPath(path)?.id).toBe("c171")
    expect(findCarBySemanticPath("mg-mg4", "mg4-530-anniversary-limited-edition-2026")?.id).toBe("c171")
    expect(findCarByLegacyId("c171")?.detailPath).toBe(path)
    expect(findSiteTrimByPath("mg-mg4", "mg4-530-anniversary-limited-edition-2026")?.semanticSlug).toBe(
      "mg4-530-anniversary-limited-edition-2026"
    )
    expect(findSiteTrimByLegacySlug("mg4-530zhounian")?.detailPath).toBe(path)
    expect(findSiteSeriesBySlug("mg-mg4")?.key).toBe("mg4")
    expect(findSiteSeriesBySlug("byd-qin-plus")?.key).toBe("qinplus")
    expect(SITE_CATALOG.series.every((s) => Boolean(s.slug))).toBe(true)
  })

  it("routes and all page links emit semantic slugs, never /cars/:id", () => {
    const app = readFileSync(resolve(__dirname, "..", "App.tsx"), "utf8")
    expect(app).toMatch(/path="\/cars\/:seriesSlug\/:trimSlug"/)
    expect(app).toMatch(/<Navigate to=\{to\} replace \/>/) // legacy 301 redirect

    // Every TSX/TS source file must be free of numeric-ID detail link generation.
    const sources = [
      "App.tsx",
      "components/car-search.tsx",
      "components/sales-leaderboard.tsx",
      "pages/overview.tsx",
      "pages/rankings.tsx",
      "pages/k-rules.tsx",
      "pages/car-detail.tsx",
      "pages/series-index.tsx",
      "pages/series-detail.tsx",
      "pages/trim-detail.tsx",
    ]
    for (const rel of sources) {
      const src = readFileSync(resolve(__dirname, "..", rel), "utf8")
      expect(src, `${rel} must not generate numeric-ID detail links`).not.toMatch(
        /(?:to|navigate)\s*=?\(?\s*[`"]\/cars\/\$\{car\.id\}/,
      )
    }
  })

  /**
   * 判据修正（原断言盯实现字面量，已失效）：
   * 旧断言读 scripts/prerender.mjs 源码，要求里面出现
   * `path="/cars/:seriesSlug/:trimSlug"` 这串字面量。T1 把 prerender 重写成
   * 复用 App.tsx 的 AppTree 之后字面量消失，行为却仍然正确——测试因此误报。
   * 现在改为盯**数据契约 + 解析行为 + 预渲染产物**三件事：
   *   ① 每条 detailPath 都是 /cars/{seriesSlug}/{semanticSlug} 的语义形态；
   *   ② 语义路径能被解析回车型，而旧数字 ID 路径 /cars/c171 解析不到；
   *   ③ 产物目录里没有 /cars/c<数字>/ 形态的详情页，sitemap 里也没有。
   * 覆盖强度不降：detailPath 一旦回归数字 ID，①②③ 任一都会红（见文件末尾注释的反向验证记录）。
   */
  it("treats semantic detail paths as canonical and rejects legacy /cars/c<digits>", () => {
    const LEGACY_ID_DETAIL = /^\/cars\/c\d+(?:\/|$)/
    const SEMANTIC_DETAIL = /^\/cars\/[a-z0-9][a-z0-9+.-]*\/[a-z0-9][a-z0-9+.-]*$/

    // ① 数据契约：每条 detailPath 都由 seriesSlug / semanticSlug 拼出，且不是数字 ID。
    expect(catalog.trims.length).toBeGreaterThanOrEqual(276)
    for (const trim of catalog.trims) {
      expect(trim.detailPath, `${trim.series}/${trim.slug} 的 detailPath 不是语义形态`).toMatch(
        SEMANTIC_DETAIL,
      )
      expect(trim.detailPath, `${trim.series}/${trim.slug} 的 detailPath 是旧数字 ID 形态`).not.toMatch(
        LEGACY_ID_DETAIL,
      )
      expect(trim.detailPath).toBe(`/cars/${trim.seriesSlug}/${trim.semanticSlug}`)
    }

    // ② 解析行为：语义路径可解析，数字 ID 路径不可解析（否则预渲染会把 /cars/c171 写成正文）。
    for (const trim of catalog.trims) {
      expect(findCarByDetailPath(trim.detailPath), `${trim.detailPath} 解析不到车型`).toBeTruthy()
    }
    expect(findCarByDetailPath("/cars/c171")).toBeUndefined()
    expect(findCarByDetailPath("/cars/c01")).toBeUndefined()
    // 旧数字 ID 仍能按 id 查到车型，并被 301 到语义路径（不是被预渲染成正文）。
    expect(findCarByLegacyId("c171")?.detailPath).toBe(
      "/cars/mg-mg4/mg4-530-anniversary-limited-edition-2026",
    )
    expect(findCarByLegacyId("c01")?.detailPath).toMatch(SEMANTIC_DETAIL)

    // ③ 预渲染产物：dist-prerender 是构建产物（npm run build && node scripts/prerender.mjs），
    //    不在源码树里。存在时逐条核对，缺产物时这一段不参与判定（由 build 后的门禁覆盖）。
    const prerenderRoot = resolve(__dirname, "..", "..", "dist-prerender")
    const carsRoot = resolve(prerenderRoot, "cars")
    if (existsSync(carsRoot)) {
      const seriesDirs = readdirSync(carsRoot, { withFileTypes: true }).filter((d) => d.isDirectory())
      expect(seriesDirs.length).toBeGreaterThan(0)
      let detailPages = 0
      for (const seriesDir of seriesDirs) {
        expect(seriesDir.name, `/cars/${seriesDir.name}/ 是数字 ID 车系目录`).not.toMatch(/^c\d+$/)
        expect(seriesDir.name).toMatch(/^[a-z0-9][a-z0-9+.-]*$/)
        const trimDirs = readdirSync(resolve(carsRoot, seriesDir.name), { withFileTypes: true }).filter(
          (d) => d.isDirectory(),
        )
        for (const trimDir of trimDirs) {
          detailPages += 1
          const rel = `/cars/${seriesDir.name}/${trimDir.name}/`
          expect(rel, `${rel} 是旧数字 ID 形态的详情页`).not.toMatch(LEGACY_ID_DETAIL)
          expect(rel).toMatch(/^\/cars\/[a-z0-9][a-z0-9+.-]*\/[a-z0-9][a-z0-9+.-]*\/$/)
        }
      }
      expect(detailPages, "预渲染详情页数量应等于打分版本数").toBe(catalog.trims.length)

      const sitemapPath = resolve(prerenderRoot, "sitemap.xml")
      if (existsSync(sitemapPath)) {
        const locs = [...readFileSync(sitemapPath, "utf8").matchAll(/<loc>([^<]+)<\/loc>/g)].map(
          (m) => m[1],
        )
        expect(locs.length).toBeGreaterThan(0)
        const numericDetailLocs = locs.filter((loc) => /\/cars\/c\d+(?:\/|$)/.test(loc))
        expect(numericDetailLocs, "sitemap 里出现了数字 ID 详情页").toEqual([])
        const detailLocs = locs.filter((loc) => /\/cars\//.test(loc) && !loc.includes("/en/cars/"))
        expect(detailLocs.length, "sitemap 详情页条数应等于打分版本数").toBe(catalog.trims.length)
      }
    }
  })

  /**
   * 反向验证记录（2026-12-05，本机实测，非推断）。每次注入后恢复 site-catalog.json
   * 至 sha256 f62b8aea…，四条负向样本都让上面这条用例变红：
   *   ① trims[0].detailPath = "/cars/c01"                     → 红：detailPath 不是语义形态
   *   ② detailPath = "/cars/leapmotor-a05/c01"（semanticSlug 同步）
   *                                                          → 红：/cars/leapmotor-a05/c01 解析不到车型
   *   ③ dist-prerender/cars/ 下造一个 c02/foo/ 目录            → 红：/cars/c02/ 是数字 ID 车系目录
   *   ④ 移除全部 detailPath（模拟语义回填层被冲掉）            → 红：解析不到、拼接不上
   * 因此这条断言盯的是「detailPath 回归数字 ID / 语义层缺失」这类真实回归，
   * 不再依赖 prerender.mjs 的源码写法，换实现不会误报。
   */
})
