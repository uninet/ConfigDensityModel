import { Link, NavLink, useLocation, useNavigate } from "react-router-dom"
import { canonicalUrl, SITE_BASE_URL } from "@/lib/route-manifest.mjs"
import { useEffect, useRef, useState, type ReactNode } from "react"
import {
  ANCHOR,
  CARS,
  DATA_AS_OF,
  DATA_SNAPSHOT_DATE,
  MODEL_VERSION,
  carDetailHref,
  findCar,
} from "@/lib/data"
import { CompareBadge, CompareDock } from "@/components/compare-dock"
import { ToastViewport } from "@/components/toast"
import { findCarByDetailPath } from "@/lib/data"
import {
  PENDING_BY_SLUG,
  SITE_CATALOG,
  trimsForSeries,
  type PendingTrim,
} from "@/lib/site-catalog"
import { specForTrim } from "@/lib/car-spec"
import { alternateEnPath, alternateZhPath } from "@/lib/i18n-paths"
import { Disclaimer } from "@/components/disclaimer"
import { LinkPrefetch } from "@/components/link-prefetch"
import { carHaystack } from "@/lib/search"
import type { Highlight } from "@/lib/types"

/**
 * 主导航（PRD-v4 §2）。
 *
 * 变更理由：`/series` 是「按车系查」的唯一入口却不在导航里；
 * 而 `/model`、`/k-rules` 是方法说明的子页，不是用户任务路径。
 * 二者路由保留（外部链接与旧书签不断），从导航移入 `/method` 内互链。
 */
const NAV = [
  { to: "/rankings", label: "市场对比", end: false },
  { to: "/matrix", label: "配置矩阵", end: false },
  { to: "/compare", label: "配置对比", end: false },
  { to: "/method", label: "方法披露", end: false },
]

const SITE_NAME = "Valuemoto"
const BASE_URL = SITE_BASE_URL

/**
 * t4 / H01-H20：SEO 元信息的单一运行时来源。
 *
 * 只读取 site-catalog.json 的语义化字段（slug / detailPath / englishName），
 * 不依赖数字 ID 进入 URL；canonical / og:url 一律取「解析后的 slug 路径」，
 * legacy ID 路径（/cars/c171、/series/a05、/trim/old-slug）会解析到新 slug
 * 规范地址，配合 public/_redirects 的 301 完成 H15。
 */
type CatalogSeries = {
  key: string
  name: string
  brand: string
  englishName: string
  slug: string
  detailPath: string
  energy: string
  bestSlug: string
  bestDensity: number
  trimSlugs: string[]
}
type CatalogTrim = {
  slug: string
  /** 真实英文车型名（slug-architect t1 产出，逐条唯一）；旧数据无此字段时回退到 slug 派生。 */
  titleEn?: string
  semanticSlug?: string
  series: string
  seriesSlug: string
  seriesEnglishName: string
  englishName: string
  name: string
  detailPath: string
  legacySlug: string
  p0: number
  r: number
  density: number
  highlights?: Highlight[]
  energy: string
}
type CarWithPath = {
  id: string
  name: string
  detailPath?: string
  seriesSlug?: string
  englishName?: string
  p0?: number
  r?: number
  highlights?: Highlight[]
}

/**
 * T2e：不再 `import catalogJson from "@/data/site-catalog.json"`。
 *
 * 那一行让整份 catalog（531KB / gzip 53.9KB）进首屏：本组件是急加载的，
 * 直读原始 JSON 等于把全量数据钉死在首屏入口链上，而且用的只是其中
 * 「版本 → 路径/名称/价格/密度/亮点」这一小撮字段。
 *
 * 现在改为复用 `lib/site-catalog` 已装载好的 `SITE_CATALOG`（同一模块实例，
 * 由 catalog-slim.json 在装载期重建）。三条理由：
 *  1. site-catalog.ts 本来就已进首屏（PENDING_BY_SLUG / trimsForSeries 都从这里来），
 *     复用它不会再拉进第二个模块；
 *  2. 反过来「另建一个只给 app-shell 用的小 JSON」会更贵 —— T17 实测：
 *     rolldown 会把那种只被单处引用的文件内联进 App 块，App 块 37183 → 56256B，
 *     首屏三块净变差 19069B；
 *  3. SITE_CATALOG 的 SiteTrim 是 CatalogTrim 的超集（多了 dims/items/kClause 等
 *     详情页字段），这里按 CatalogTrim 的读法取值，行为不变。
 */
const TRIM_BY_PATH = new Map(
  SITE_CATALOG.trims.map((t) => [t.detailPath as string, t as unknown as CatalogTrim]),
)
const SERIES_BY_SLUG = new Map(
  SITE_CATALOG.series.map((s) => [s.slug as string, s as unknown as CatalogSeries]),
)
const SERIES_BY_KEY = new Map(
  SITE_CATALOG.series.map((s) => [s.key, s as unknown as CatalogSeries]),
)
const TRIM_BY_LEGACY = new Map<string, CatalogTrim>()
for (const t of SITE_CATALOG.trims.map((x) => x as unknown as CatalogTrim)) {
  // legacySlug 在跨品牌间有重名（standard/rwd 等）；无车系上下文时取首条，
  // 带车系上下文的 /series/{slug}/{trim} 由 TRIM_BY_PATH 精确命中。
  if (!TRIM_BY_LEGACY.has(t.legacySlug)) TRIM_BY_LEGACY.set(t.legacySlug, t)
}

function normalizePath(pathname: string): string {
  let p = pathname
  try {
    p = decodeURIComponent(p)
  } catch {
    // 非法百分号编码原样处理，避免抛错中断渲染
  }
  p = p.replace(/\/+$/, "")
  return p || "/"
}

/** 路由解析结果：canonicalPath 永远是英文 slug 规范路径。 */
type RouteInfo =
  | { kind: "trim"; path: string; trim: CatalogTrim; series: CatalogSeries | undefined }
  | { kind: "series"; path: string; series: CatalogSeries }
  | { kind: "legacy-car"; path: string; car: CarWithPath }
  | { kind: "pending"; path: string; pending: PendingTrim }
  | { kind: "static"; path: string; key: string }
  | { kind: "missing"; path: string }

const STATIC_META: Record<string, { title: string; description: string }> = {
  "/": {
    title: `${SITE_NAME} · 一档一张头名，把配置放回价格里`,
    description:
      `${SITE_NAME} 用配置当量与同价位残差比较 ${SITE_CATALOG.meta.carCount} 款在售车型。五个价格带各有头名，七维 30 项公开口径，R 指数对照 ${ANCHOR} 市场锚点，口径可复核。`,
  },
  "/rankings": {
    title: `市场对比 · ${SITE_NAME}`,
    description:
      `按五个价格带比较 ${SITE_CATALOG.meta.carCount} 款车型的配置当量、R 指数与同价位表现。支持价位、能源、品牌与关键词筛选，数据来自公开发布结果。`,
  },
  "/matrix": {
    title: `配置矩阵 · ${SITE_NAME}`,
    description:
      `逐项比较 ${SITE_CATALOG.meta.carCount} 款车型的 30 项配置得分。支持按配置维度、价格带、能源和关键词筛选；缺少逐项证据的车型明确显示为空值。`,
  },
  "/search": {
    title: `搜索车型 · ${SITE_NAME}`,
    description:
      `在 ${SITE_CATALOG.meta.carCount} 款车型中搜索品牌、车系、中文车名或英文版本名，并按能源、价格档与本站榜单名次筛选。`,
  },
  "/series": {
    title: `车系目录 · ${SITE_NAME}`,
    description:
      `按品牌浏览 ${SITE_CATALOG.meta.seriesCount} 个车系与 ${SITE_CATALOG.meta.trimCount} 个版本。每个车系页汇总在售版本密度、R 指数与已核实亮点，附公开证据链。`,
  },
  "/compare": {
    title: `配置对比 · ${SITE_NAME}`,
    description:
      `把最多 4 台车并排横比：七维配置当量、密度（每万元买到多少）、同价位残差与 R 指数逐项对照，最优值金色高亮。基于 ${SITE_CATALOG.meta.carCount} 款车、7 维 30 项公开口径复算，可查每台车的七维详情。`,
  },
  "/model": {
    title: `模型权重 · ${SITE_NAME}`,
    description:
      "配置密度模型的维度权重、当量公式、纸面密度、K 系数修正与 R 指数基准锚完整披露，全部公开可复算、可证伪。",
  },
  "/k-rules": {
    title: `K 系数规则 · ${SITE_NAME}`,
    description:
      "K 系数触发与豁免规则，用于把纸面密度修正为可比较的兑现后密度，下限 0.80，逐条给出证据来源与申诉方式。",
  },
  "/method": {
    title: `方法披露 · ${SITE_NAME}`,
    description:
      "从配置当量到 R 指数的四步计算方法、市场基准锚、数据边界与证据分级，附十项局限与可复算说明。",
  },
}

export function resolveRoute(pathname: string): RouteInfo {
  const p = normalizePath(pathname)
  if (p === "/en" || p === "/en/rankings" || p === "/en/method") {
    return { kind: "static", path: p, key: p }
  }
  if (p.startsWith("/en/cars/")) {
    const trim = TRIM_BY_PATH.get(p.slice(3))
    if (trim) {
      return { kind: "en-trim", path: p, trim, series: SERIES_BY_SLUG.get(trim.seriesSlug) } as unknown as RouteInfo
    }
    return { kind: "missing", path: p }
  }

  // ① 新语义详情：/cars/{seriesSlug}/{trimSlug}
  const trim = TRIM_BY_PATH.get(p)
  if (trim) {
    return { kind: "trim", path: p, trim, series: SERIES_BY_SLUG.get(trim.seriesSlug) }
  }

  // ② 新车系页：/series/{seriesSlug}
  if (p.startsWith("/series/")) {
    const slug = p.slice("/series/".length)
    const series = SERIES_BY_SLUG.get(slug)
    if (series) return { kind: "series", path: series.detailPath || p, series }
    // legacy /series/{key}
    const byKey = SERIES_BY_KEY.get(slug)
    if (byKey) return { kind: "series", path: byKey.detailPath || p, series: byKey }
    return { kind: "missing", path: p }
  }

  // ③ legacy 详情 ID：/cars/{id}（数字 ID 仅作内部 lookup，canonical 指向 slug）
  if (p.startsWith("/cars/")) {
    const id = p.slice("/cars/".length)
    if (!id.includes("/")) {
      const car = findCar(id) as CarWithPath | undefined
      if (car?.detailPath) return { kind: "legacy-car", path: car.detailPath, car }
      return { kind: "missing", path: p }
    }
  }

  // ④ legacy 版本页：/trim/{legacySlug}
  if (p.startsWith("/trim/")) {
    const slug = p.slice("/trim/".length)
    const byLegacy = TRIM_BY_LEGACY.get(slug)
    if (byLegacy) {
      return {
        kind: "trim",
        path: byLegacy.detailPath,
        trim: byLegacy,
        series: SERIES_BY_SLUG.get(byLegacy.seriesSlug),
      }
    }
    // T07-F1：13 个待补版本只有 legacySlug、detailPath 为 null，不在 trims 里。
    // 漏查本表会让 /trim/{pendingSlug} 走 missing 分支，head 全写成 404 的值
    // （实测 title=「页面未找到」/robots=noindex,follow/canonical=站点根），
    // 与预渲染产物（title=「… 待补版本」/noindex,nofollow/自指 canonical）分裂。
    const byPending = PENDING_BY_SLUG.get(slug)
    if (byPending) {
      return { kind: "pending", path: p, pending: byPending }
    }
    return { kind: "missing", path: p }
  }

  if (p in STATIC_META) return { kind: "static", path: p, key: p }
  return { kind: "missing", path: p }
}

/**
 * 车型英文名：优先用 site-catalog.json 的 `titleEn`（slug-architect t1 产出，
 * 逐条唯一，如 "Comfort 405" / "Facelift Composed 437 2026"）；
 * 旧数据无此字段时从 semanticSlug/slug 派生（comfort-405 → Comfort 405），
 * 保证 264 条详情 title 唯一（H06）。
 */
function englishTrimLabel(t: CatalogTrim): string {
  if (t.titleEn) return t.titleEn
  const slug = t.semanticSlug ?? t.slug
  return slug
    .split("-")
    .filter(Boolean)
    .map((w) => (/^\d/.test(w) ? w : w[0].toUpperCase() + w.slice(1)))
    .join(" ")
}

function trimTitle(t: CatalogTrim): string {
  return `${t.seriesEnglishName} ${englishTrimLabel(t)} · 配置密度 · ${SITE_NAME}`
}

function verifiedHighlightCount(highlights: Highlight[] | undefined): number {
  return (highlights ?? []).filter((h) => h.verified).length
}

/**
 * 参数 → schema.org PropertyValue（PRD-v4 §6.2 S4）。
 *
 * 只映射 schema.org 有明确属性名的项，其余走 additionalProperty 自定义名。
 * 缺值不生成条目——避免 JSON-LD 里出现 null，那会被结构化数据校验器判为错误。
 */
function specPropertyValues(trimSlug: string): Array<Record<string, unknown>> {
  const spec = specForTrim(trimSlug)
  if (!spec) return []
  const out: Array<Record<string, unknown>> = []
  const add = (name: string, value: string | number | null) => {
    if (value === null || value === undefined || value === "") return
    out.push({ "@type": "PropertyValue", name, value })
  }
  add("CLTC 续航（km）", spec.range)
  add("电池容量（kWh）", spec.batteryKwh)
  add("电机功率（kW）", spec.motorKw)
  add("轴距（mm）", spec.wheelbase)
  add("快充 30→80%（分钟）", spec.chargeMin)
  add("座位数", spec.seats)
  add("后备箱容积（L）", spec.trunkL)
  add("座舱芯片", spec.chip)
  return out
}

/**
 * Vehicle 的 schema.org 标准属性（PRD-v4 §6.2 S4）。
 * 有对应标准属性就用标准属性，让搜索结果能直接展示续航等关键数字。
 */
function vehicleSpecProps(trimSlug: string): Record<string, unknown> {
  const spec = specForTrim(trimSlug)
  if (!spec) return {}
  const out: Record<string, unknown> = {}
  if (spec.range) {
    out.vehicleEngine = {
      "@type": "EngineConfiguration",
      name: spec.energy ?? undefined,
      engineDisplacement: spec.motorKw ? `${spec.motorKw} kW` : undefined,
    }
    // 续航用 schema.org 的 fuelEfficiency 语义最近似表达
    out.fuelEfficiency = { "@type": "QuantitativeValue", value: spec.range, unitText: "km" }
  }
  if (spec.seats) out.vehicleSeatingCapacity = spec.seats
  if (spec.wheelbase) out.vehicleConfiguration = `轴距 ${spec.wheelbase} mm`
  return out
}

function trimDescription(t: CatalogTrim): string {
  const car = t.detailPath ? findCarByDetailPath(t.detailPath) : undefined
  const highlights = t.highlights ?? car?.highlights ?? []
  const verified = verifiedHighlightCount(highlights)
  // 参数摘要进 description：让「<车名> 续航/轴距」这类真实长尾词有可抓取的着陆文本
  const spec = specForTrim(t.slug)
  const specBits = [
    spec?.range ? `CLTC ${spec.range}km` : null,
    spec?.batteryKwh ? `${spec.batteryKwh}kWh` : null,
    spec?.wheelbase ? `轴距 ${spec.wheelbase}mm` : null,
    spec?.motorKw ? `${spec.motorKw}kW` : null,
    spec?.chargeMin ? `快充 ${spec.chargeMin} 分钟` : null,
  ].filter(Boolean)
  const specText = specBits.length ? `${specBits.join("，")}；` : ""
  return (
    `${t.seriesEnglishName} ${englishTrimLabel(t)}（${t.name}）配置密度：官方指导价 ${t.p0.toFixed(2)} 万元，` +
    `${specText}` +
    `修正密度 ${t.density.toFixed(3)}，R 指数 ${t.r.toFixed(2)}，有 ${verified} 项已核实亮点；` +
    `按 ${ANCHOR} 市场锚点与 7 维 30 项公开参数评分，口径公开、可核查。`
  )
}

function seriesTitle(s: CatalogSeries): string {
  return `${s.englishName} 车系配置密度 · ${SITE_NAME}`
}

function seriesDescription(s: CatalogSeries): string {
  const trims = trimsForSeries(s.key)
  const withVerified = trims.filter((t) => verifiedHighlightCount(t.highlights) > 0).length
  return (
    `${s.englishName}（${s.name}）车系共 ${s.trimSlugs.length} 个在售版本，最优修正密度 ${s.bestDensity.toFixed(3)}；` +
    `${withVerified} 个版本有已核实亮点。逐版本密度与 R 指数按统一口径复算，附公开证据链。`
  )
}


/**
 * C2/t37：把得分介绍正文并入 JSON-LD 的 description + articleBody。
 * 仅当调用方传入 introText（预渲染场景，已加载 score-intro）时生效；
 * 不传时原样返回，保证运行时 metaFor 与既有测试行为不变。
 * 与旧 prerender.mjs 的 withScoreIntro 语义逐字一致（可见正文 = 结构化数据）。
 */
function withIntro(jsonld: object | null, introText?: string): object | null {
  if (!jsonld || !introText) return jsonld
  return { ...jsonld, description: introText, articleBody: introText }
}

/**
 * 每页唯一的 title / description / canonical，供 DOM 写入与 JSON-LD 复用。
 * C2/t37：导出为静态预渲染与运行时共享的单一真源——prerender.mjs 通过
 * ssrLoadModule 消费本函数生成静态 <head>，运行时 applySeoMetadata 亦调用之，
 * 两处 title/description 从此逐路由逐字一致，消除双生成器漂移。
 * 本函数保持纯净（只读 catalog，不依赖 DOM/useEffect），SSR 安全。
 * @param introText 可选：得分介绍正文。仅预渲染时由调用方（已加载 score-intro）
 *   以纯字符串传入，用于把 articleBody 并入 JSON-LD；运行时不传。这样 app-shell
 *   不 import score-intro，避免把 300KB 数据拉进首屏主 chunk（C4 分段目标）。
 */
export function metaFor(info: RouteInfo, introText?: string): {
  title: string
  description: string
  canonical: string
  jsonld: object | null
  /**
   * T09：仅在需要偏离默认值时给出。404 必须 noindex，否则软 404 会被索引；
   * 其余路由省略此字段，由 applySeoMetadata 统一写 index,follow。
   */
  robots?: string
} {
  const canonical = canonicalUrl(info.path)
  if (info.path === "/en" || info.path === "/en/rankings" || info.path === "/en/method") {
    const EN_STATIC: Record<string, { title: string; description: string }> = {
      "/en": {
        title: `Valuemoto · Car Configuration Value Rankings in China (${SITE_CATALOG.meta.carCount} Models)`,
        description: `Compare ${SITE_CATALOG.meta.carCount} on-sale car versions in China by equipment density and R index. Transparent 7-dimension, 30-item methodology with RMB official prices.`,
      },
      "/en/rankings": {
        title: `Car Value Rankings in China (English) · ${SITE_NAME}`,
        description: `Rankings of ${SITE_CATALOG.meta.carCount} car versions sold in China by R index and configuration density across five RMB price bands.`,
      },
      "/en/method": {
        title: `Methodology & Formula Disclosure (English) · ${SITE_NAME}`,
        description: `How Valuemoto calculates equipment-equivalent value, adjusted density, K correction and the R index against the ${ANCHOR} market anchor.`,
      },
    }
    const m = EN_STATIC[info.path]
    return {
      title: m.title,
      description: m.description,
      canonical,
      jsonld: { "@context": "https://schema.org", "@type": "WebPage", name: m.title, description: m.description, url: canonical, inLanguage: "en" },
    }
  }
  if ((info as unknown as { kind: string }).kind === "en-trim") {
    const et = (info as unknown as { trim: CatalogTrim }).trim
    const label = `${et.seriesEnglishName} ${englishTrimLabel(et)}`
    const priceCny = Math.round(et.p0 * 10000).toLocaleString("en-US")
    const desc = `${label} (Chinese: ${et.name}) — official MSRP ¥${priceCny} CNY, configuration density ${et.density.toFixed(3)}, R index ${et.r.toFixed(2)}. Based on the locked ${MODEL_VERSION} release.`
    return {
      title: `${label} · Configuration Density & Price · ${SITE_NAME}`,
      description: desc,
      canonical,
      jsonld: {
        "@context": "https://schema.org",
        "@type": "Vehicle",
        name: label,
        alternateName: et.name,
        model: et.seriesEnglishName,
        inLanguage: "en",
        url: canonical,
        offers: { "@type": "Offer", price: Math.round(et.p0 * 10000), priceCurrency: "CNY" },
      },
    }
  }
  const org = { "@type": "Organization", name: SITE_NAME, url: BASE_URL }
  const breadcrumb = (items: Array<{ name: string; path: string }>) => ({
    "@type": "BreadcrumbList",
    itemListElement: items.map((it, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: it.name,
      item: `${BASE_URL}${it.path}`,
    })),
  })

  if (info.kind === "trim") {
    const { trim: t, series: s } = info
    return {
      title: trimTitle(t),
      description: trimDescription(t),
      canonical,
      jsonld: withIntro({
        "@context": "https://schema.org",
        "@graph": [
          {
            "@type": "Vehicle",
            name: `${t.seriesEnglishName} ${englishTrimLabel(t)}`,
            alternateName: t.name,
            brand: { "@type": "Brand", name: s?.brand ?? "" },
            model: t.seriesEnglishName,
            vehicleEngine: { "@type": "EngineConfiguration", name: t.energy },
            description: trimDescription(t),
            url: canonical,
            ...vehicleSpecProps(t.slug),
          },
          {
            "@type": "Product",
            name: `${t.seriesEnglishName} ${englishTrimLabel(t)}`,
            description: trimDescription(t),
            category: t.energy,
            brand: { "@type": "Brand", name: s?.brand ?? "" },
            url: canonical,
            additionalProperty: [
              { "@type": "PropertyValue", name: "官方指导价（万元）", value: t.p0 },
              { "@type": "PropertyValue", name: "修正配置密度", value: t.density },
              { "@type": "PropertyValue", name: "R 指数", value: t.r },
              ...specPropertyValues(t.slug),
            ],
          },
          breadcrumb([
            { name: "总览", path: "/" },
            { name: "车系目录", path: "/series" },
            ...(s ? [{ name: `${s.englishName} 车系`, path: s.detailPath }] : []),
            { name: `${t.seriesEnglishName} ${englishTrimLabel(t)}`, path: info.path },
          ]),
          org,
        ],
      }, introText),
    }
  }

  // T07-F1：待补版本 /trim/{pendingSlug}。必须与 scripts/prerender.mjs:222-228
  // 的 ⑤ 分支逐字段同源，否则预渲染 head 与水合后 head 分裂（爬虫与用户看到两套）。
  // canonical 与 prerender 的 canonPath() 一致带尾斜杠；robots 用 noindex,nofollow。
  if (info.kind === "pending") {
    const t = info.pending
    return {
      title: `${t.name} 待补版本 · ${SITE_NAME}`,
      description:
        `${t.name}为待补版本，参数尚未完全披露，暂不参与评分与排名，来源为${(t.source ?? "").replace(/[△▲]/g, "")}。`,
      canonical: canonical,
      jsonld: null,
      robots: "noindex,nofollow",
    }
  }

  if (info.kind === "series" || info.kind === "legacy-car") {
    if (info.kind === "series") {
      const s = info.series
      return {
        title: seriesTitle(s),
        description: seriesDescription(s),
        canonical,
        jsonld: withIntro({
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "Product",
              name: `${s.englishName} 车系`,
              alternateName: s.name,
              brand: { "@type": "Brand", name: s.brand },
              category: s.energy,
              description: seriesDescription(s),
              url: canonical,
            },
            breadcrumb([
              { name: "总览", path: "/" },
              { name: "车系目录", path: "/series" },
              { name: `${s.englishName} 车系`, path: info.path },
            ]),
            org,
          ],
        }, introText),
      }
    }
    // legacy-car：/cars/:id → canonical 指向新 slug，标题同样用英文 slug 派生名（H06）
    const c = info.car
    const pathSlug = c.detailPath?.split("/").filter(Boolean).at(-1) ?? ""
    const label = pathSlug
      ? pathSlug
          .split("-")
          .filter(Boolean)
          .map((w) => (/^\d/.test(w) ? w : w[0].toUpperCase() + w.slice(1)))
          .join(" ")
      : c.englishName || c.name
    return {
      title: `${label} · 配置密度 · ${SITE_NAME}`,
      description:
        `${label}（${c.name}）配置密度：指导价 ${c.p0 ?? "—"} 万元，R 指数 ${typeof c.r === "number" ? c.r.toFixed(2) : "—"}，` +
        `有 ${verifiedHighlightCount(c.highlights)} 项已核实亮点，含 7 维 30 项逐项拆解与证据链。按 ${ANCHOR} 市场锚点评分，口径公开。`,
      canonical,
      jsonld: {
        "@context": "https://schema.org",
        "@graph": [
          breadcrumb([
            { name: "总览", path: "/" },
            { name: "市场对比", path: "/rankings" },
            { name: `${label} 车型详情`, path: info.path },
          ]),
          org,
        ],
      },
    }
  }

  if (info.kind === "static") {
    const m = STATIC_META[info.key]
    return {
      title: m.title,
      description: m.description,
      canonical,
      jsonld: {
        "@context": "https://schema.org",
        "@graph": [
          breadcrumb([{ name: m.title.split(" · ")[0], path: info.path }]),
          org,
        ],
      },
    }
  }

  // 404 不声明 canonical / og:url，避免把错误地址或站点根误当成规范内容。
  return {
    title: `页面未找到 · ${SITE_NAME}`,
    description: `${SITE_NAME}：该页面不存在或已迁移。请返回首页、市场对比或车系目录继续浏览。`,
    canonical: "",
    jsonld: null,
    robots: "noindex,follow",
  }
}

/** 把 head 中的标签更新到目标值；不存在则创建（兼容任意入口 HTML）。 */
function upsertMeta(attr: "name" | "property", key: string, content: string): void {
  const head = document.head
  let el = head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`)
  if (!el) {
    el = document.createElement("meta")
    el.setAttribute(attr, key)
    head.appendChild(el)
  }
  el.setAttribute("content", content)
}

function upsertLink(rel: string, href: string, hreflang?: string): void {
  const head = document.head
  const selector = hreflang
    ? `link[rel="${rel}"][hreflang="${hreflang}"]`
    : `link[rel="${rel}"]:not([hreflang])`
  let el = head.querySelector<HTMLLinkElement>(selector)
  if (!el) {
    el = document.createElement("link")
    el.setAttribute("rel", rel)
    if (hreflang) el.setAttribute("hreflang", hreflang)
    head.appendChild(el)
  }
  el.setAttribute("href", href)
}

function removeLink(rel: string, hreflang?: string): void {
  const selector = hreflang
    ? `link[rel="${rel}"][hreflang="${hreflang}"]`
    : `link[rel="${rel}"]:not([hreflang])`
  for (const el of document.head.querySelectorAll(selector)) el.remove()
}

function removeMeta(attr: "name" | "property", key: string): void {
  for (const el of document.head.querySelectorAll(`meta[${attr}="${key}"]`)) el.remove()
}

/**
 * 应用运行时统一写入 SEO 元数据（H04/H06/H07/H08/H09/H12/H15）。
 * SSR/预渲染入口由 scripts/prerender.mjs 自行生成 head，useEffect 不在服务端执行，
 * 两条交付链不会互相覆盖。
 */
function applySeoMetadata(pathname: string): void {
  const info = resolveRoute(pathname)
  const m = metaFor(info)

  document.title = m.title
  document.documentElement.lang = pathname === "/en" || pathname.startsWith("/en/") ? "en" : "zh-CN"
  // T09：逐路由写 robots，防止从 404 导航回正常页时不复原（SPA 不复位 head）
  upsertMeta("name", "robots", m.robots ?? "index,follow")
  upsertMeta("name", "description", m.description)
  upsertMeta("property", "og:title", m.title)
  upsertMeta("property", "og:description", m.description)
  upsertMeta("name", "twitter:image:alt", `${m.title} · 配置密度对比图`)

  if (m.canonical) {
    upsertMeta("property", "og:url", m.canonical)
    upsertLink("canonical", m.canonical)
    const isEn = pathname === "/en" || pathname.startsWith("/en/")
    upsertLink("alternate", canonicalUrl(alternateZhPath(pathname)), "zh-CN")
    upsertLink("alternate", canonicalUrl(alternateEnPath(pathname)), "en")
    upsertLink("alternate", canonicalUrl(alternateZhPath(pathname)), "x-default")
    void isEn
  } else {
    removeMeta("property", "og:url")
    removeLink("canonical")
    removeLink("alternate", "zh-CN")
    removeLink("alternate", "en")
    removeLink("alternate", "x-default")
  }

  let ld = document.head.querySelector<HTMLScriptElement>('script[data-dsh-seo="jsonld"]')
  if (!ld) {
    ld = document.createElement("script")
    ld.type = "application/ld+json"
    ld.setAttribute("data-dsh-seo", "jsonld")
    document.head.appendChild(ld)
  }
  // 防止 JSON 中的 </script> 提前闭合标签
  ld.textContent = m.jsonld ? JSON.stringify(m.jsonld).replace(/</g, "\\u003c") : ""
}

/** 根据路径计算文档标题（PD-P2-09 / UX-08 / SL-03）——保留给预渲染/测试复用。 */
function titleFor(pathname: string): string {
  return metaFor(resolveRoute(pathname)).title
}

export function AppShell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  const mainRef = useRef<HTMLElement>(null)
  const firstRender = useRef(true)
  const navRef = useRef<HTMLElement>(null)
  const menuBtnRef = useRef<HTMLButtonElement>(null)
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    applySeoMetadata(pathname)
    // 首次加载不抢焦点，保留 skip-link 与浏览器默认聚焦行为；仅路由切换时重置到 main
    if (firstRender.current) {
      firstRender.current = false
      return
    }
    mainRef.current?.focus()
  }, [pathname])

  // 路由切换时一律收起移动菜单（原型点导航后也要收起）。
  useEffect(() => {
    setMenuOpen(false)
  }, [pathname])

  // CF-15 移动菜单：点外关闭 + Escape 关闭并把焦点还给按钮。
  useEffect(() => {
    if (!menuOpen) return
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as Node
      if (navRef.current?.contains(target) || menuBtnRef.current?.contains(target)) return
      setMenuOpen(false)
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return
      setMenuOpen(false)
      menuBtnRef.current?.focus()
    }
    document.addEventListener("pointerdown", onPointerDown)
    document.addEventListener("keydown", onKeyDown)
    return () => {
      document.removeEventListener("pointerdown", onPointerDown)
      document.removeEventListener("keydown", onKeyDown)
    }
  }, [menuOpen])

  const isEn = pathname === "/en" || pathname.startsWith("/en/")
  const langSwitchTarget = isEn ? alternateZhPath(pathname) : alternateEnPath(pathname)
  const navItems = isEn
    ? [{ to: "/en/rankings", label: "Rankings", end: false }, { to: "/en/method", label: "Method", end: false }]
    : NAV
  const isHome = pathname === "/"
  const isSearchPage = pathname === "/search" || pathname.startsWith("/search/")

  // WebKit 26 在首页的 tabindex="-1" main 前会跳过隐式可聚焦的 <a>，
  // 使键盘焦点在 #pick-input 与 BODY 之间循环；显式 tabindex="0" 可恢复顺序导航。
  useEffect(() => {
    if (pathname !== "/") return
    document.querySelectorAll<HTMLAnchorElement>("a[href]").forEach((link) => {
      link.tabIndex = 0
    })
  }, [pathname])

  return (
    <div className={isHome ? "vm-shell home-deck" : "vm-shell"} data-ui="deck">
      {/* t3 / T3：全局意图预取（挂在 document 上，站内所有链接自动生效）。
          只预取指针指向/键盘聚焦的那一个路由，每页最多 2 个，不预热整站。 */}
      <LinkPrefetch />

      <a href="#main" className="skip-link">
        {isEn ? "Skip to main content" : "跳到主内容"}
      </a>

      <header className="topbar">
        <div className="topbar__inner">
          <NavLink className="brand" to={isEn ? "/en" : "/"}>
            <svg className="brand__mark" viewBox="0 0 28 28" aria-hidden="true" fill="none">
              <rect x="2" y="2" width="24" height="24" rx="5" fill="var(--vm-ink)" />
              <path d="M7 18.8 11.5 9l3.2 6.1L16.4 9 21 18.8" stroke="var(--vm-cream)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              <circle cx="21" cy="8" r="2.2" fill="var(--vm-cobalt)" />
            </svg>
            <span className="brand__name">Valuemoto</span>
          </NavLink>

          {!isHome && !isSearchPage && !isEn ? <NavSearch /> : null}

          <nav
            ref={navRef}
            id="site-nav"
            className={menuOpen ? "nav is-open" : "nav"}
            aria-label={isEn ? "Primary navigation" : "主导航"}
          >
            {navItems.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end} className="nav__link">
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="topbar__tools">
            <Link className="compare-link" to={langSwitchTarget} hrefLang={isEn ? "zh-CN" : "en"} lang={isEn ? "zh-CN" : "en"}>
              {isEn ? "中文" : "EN"}
            </Link>
            {!isEn ? (
            <Link className="compare-link" data-compare-link to="/compare">
              配置对比 <CompareBadge />
            </Link>
            ) : null}
            <button
              ref={menuBtnRef}
              type="button"
              className="nav-toggle"
              aria-controls="site-nav"
              aria-expanded={menuOpen}
              aria-label={menuOpen ? "关闭菜单" : "打开菜单"}
              onClick={() => setMenuOpen((v) => !v)}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                {menuOpen ? <path d="M5 5l14 14M19 5L5 19" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
              </svg>
            </button>
          </div>
        </div>
      </header>

      <main id="main" ref={mainRef} tabIndex={-1} className="vm-shell__main page">
        {children}
      </main>

      <footer className="footer">
        <div className="container container--wide">
          <div className="footer__grid">
            <div>
              <NavLink className="brand" to={isEn ? "/en" : "/"}>
                <svg className="brand__mark" viewBox="0 0 28 28" aria-hidden="true" fill="none">
                  <rect x="2" y="2" width="24" height="24" rx="5" fill="var(--vm-ink)" />
                  <path d="M7 18.8 11.5 9l3.2 6.1L16.4 9 21 18.8" stroke="var(--vm-cream)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                  <circle cx="21" cy="8" r="2.2" fill="var(--vm-cobalt)" />
                </svg>
                <span className="brand__name">Valuemoto</span>
              </NavLink>
              <p className="footer__about">
                把一辆车的配置折算成万元，再和官方指导价、同价位的车放在一起比。独立数据项目，不做导购、不接厂商。
              </p>
            </div>
            <div>
              <h2 className="footer__title">产品</h2>
              <ul className="footer__list">
                <li><Link to="/rankings">市场对比</Link></li>
                <li><Link to="/matrix">配置矩阵</Link></li>
                <li><Link to="/compare">配置对比</Link></li>
                <li><Link to="/search">搜索车型</Link></li>
                <li><Link to="/series">车系目录</Link></li>
              </ul>
            </div>
            <div>
              <h2 className="footer__title">方法</h2>
              <ul className="footer__list">
                <li><Link to="/method">方法披露</Link></li>
                <li><Link to="/method#weights">七维权重</Link></li>
                <li><Link to="/method#limitations">已知局限</Link></li>
                <li><Link to="/method#sources">数据来源</Link></li>
                <li><Link to="/method#faq">常见问题</Link></li>
              </ul>
            </div>
            <div>
              <h2 className="footer__title">数据</h2>
              <ul className="footer__list">
                <li><Link to="/model">模型权重</Link></li>
                <li><Link to="/k-rules">K 系数规则</Link></li>
                <li><Link to="/method#changelog">更新日志</Link></li>
              </ul>
            </div>
          </div>
          <div className="footer__bottom">
            <span>模型 {MODEL_VERSION} · 数据日期 {DATA_SNAPSHOT_DATE}</span>
            <span>价格核对至 {DATA_AS_OF}</span>
          </div>
          <div className="footer__legal">
            <Disclaimer />
          </div>
        </div>
      </footer>

      {/* CF-14 吸底对比条 + CF-15 toast：全站各一份，跨页持久化。 */}
      {!pathname.startsWith("/compare") ? <CompareDock /> : null}
      <ToastViewport />
    </div>
  )
}

/**
 * 顶栏搜索：站内唯一的「按名字找车」入口。
 *
 * 输入时展示前 6 个直达建议；Enter 无选中项时进入全量搜索页。
 */
function NavSearch() {
  const navigate = useNavigate()
  const [query, setQuery] = useState("")
  const [open, setOpen] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const inputRef = useRef<HTMLInputElement>(null)
  const needle = query.trim().toLowerCase()
  const matches = needle
    ? CARS.filter((car) => carHaystack(car).includes(needle)).sort((a, b) => a.rank - b.rank).slice(0, 6)
    : []

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return
      const target = event.target as HTMLElement | null
      if (target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return
      event.preventDefault()
      inputRef.current?.focus()
    }
    document.addEventListener("keydown", onKeyDown)
    return () => document.removeEventListener("keydown", onKeyDown)
  }, [])

  function go() {
    const selected = matches[activeIndex]
    if (selected) navigate(carDetailHref(selected))
    else navigate(query.trim() ? `/search?q=${encodeURIComponent(query.trim())}` : "/search")
    setOpen(false)
  }

  return (
    <form
      className="search"
      role="search"
      onSubmit={(e) => {
        e.preventDefault()
        go()
      }}
    >
      <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" fill="none">
        <circle cx="7" cy="7" r="4.6" stroke="currentColor" strokeWidth="1.4" />
        <path d="M10.4 10.4 14 14" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      </svg>
      <input
        ref={inputRef}
        id="site-q"
        name="q"
        type="search"
        inputMode="search"
        aria-label="搜索车型或品牌"
        placeholder="搜车型或品牌"
        autoComplete="off"
        role="combobox"
        aria-expanded={open && Boolean(needle)}
        aria-controls="vm-search-listbox"
        aria-autocomplete="list"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value)
          setOpen(true)
          setActiveIndex(-1)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            setOpen(false)
            setActiveIndex(-1)
          } else if (event.key === "ArrowDown" && matches.length) {
            event.preventDefault()
            setActiveIndex((index) => (index + 1) % matches.length)
          } else if (event.key === "ArrowUp" && matches.length) {
            event.preventDefault()
            setActiveIndex((index) => (index <= 0 ? matches.length - 1 : index - 1))
          }
        }}
      />
      {open && needle ? (
        <div className="search__results" id="vm-search-listbox" role="listbox" aria-label="车型搜索建议">
          {matches.length ? (
            matches.map((car, index) => (
              <Link
                key={car.id}
                id={`vm-search-opt-${index}`}
                className={index === activeIndex ? "search__item is-active" : "search__item"}
                role="option"
                aria-selected={index === activeIndex}
                to={carDetailHref(car)}
                onMouseEnter={() => setActiveIndex(index)}
                onClick={() => setOpen(false)}
              >
                <span>{car.name}</span>
                <small>¥{car.p0} 万 · #{car.rank}</small>
              </Link>
            ))
          ) : (
            <div className="search__empty">
              没有匹配「{query.trim()}」。按 Enter 进入搜索页查看全部筛选。
            </div>
          )}
        </div>
      ) : null}
    </form>
  )
}

export { titleFor }
