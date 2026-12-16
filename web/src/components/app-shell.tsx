import { Link, NavLink, useLocation, useNavigate } from "react-router-dom"
import { canonicalUrl, SITE_BASE_URL } from "@/lib/route-manifest.mjs"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { ANCHOR, BASELINE_VERSION, DATA_AS_OF, DATA_SNAPSHOT_VERSION, MODEL_VERSION, RELEASE_ID, findCar } from "@/lib/data"
import { CompareBadge, CompareDock } from "@/components/compare-dock"
import { ThemeToggle } from "@/components/theme-toggle"
import { ToastViewport } from "@/components/toast"
import { findCarByDetailPath } from "@/lib/data"
import {
  PENDING_BY_SLUG,
  SITE_CATALOG,
  trimsForSeries,
  type PendingTrim,
} from "@/lib/site-catalog"
import { specForTrim } from "@/lib/car-spec"
import { Disclaimer } from "@/components/disclaimer"
import { LinkPrefetch } from "@/components/link-prefetch"
import type { Highlight } from "@/lib/types"

/**
 * 主导航（PRD-v4 §2）。
 *
 * 变更理由：`/series` 是「按车系查」的唯一入口却不在导航里；
 * 而 `/model`、`/k-rules` 是方法说明的子页，不是用户任务路径。
 * 二者路由保留（外部链接与旧书签不断），从导航移入 `/method` 内互链。
 */
const NAV = [
  { to: "/", label: "总览", end: true },
  { to: "/rankings", label: "排行榜", end: false },
  { to: "/series", label: "车系目录", end: false },
  { to: "/compare", label: "对比台", end: false },
  { to: "/method", label: "方法与口径", end: false },
]

const SITE_NAME = "密度选车 DensityPick"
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
    title: `${SITE_NAME} · 用密度这把尺子选车`,
    description:
      `密度选车 DensityPick：用密度这把尺子选车。把「每万元买到多少配置当量」折算成单一可比数值，用 R 指数对照 ${ANCHOR} 市场锚点，直读比市场平均多买或少买多少。收录 ${SITE_CATALOG.meta.carCount} 款车、${SITE_CATALOG.meta.seriesCount} 个车系、7 维 30 项（${MODEL_VERSION}）。`,
  },
  "/rankings": {
    title: `排行榜 · ${SITE_NAME}`,
    description:
      `按「比同价位多买多少」排列的主流新能源车型排行榜：10 万以下、10–15 万、15–20 万、20–30 万、30 万以上五档，基于 ${SITE_CATALOG.meta.carCount} 款车、7 维 30 项公开口径逐项复算。`,
  },
  "/series": {
    title: `车系目录 · ${SITE_NAME}`,
    description:
      `按品牌浏览 ${SITE_CATALOG.meta.seriesCount} 个车系与 ${SITE_CATALOG.meta.trimCount} 个版本。每个车系页汇总在售版本密度、R 指数与已核实亮点，附公开证据链。`,
  },
  "/compare": {
    title: `对比台 · ${SITE_NAME}`,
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
    title: `方法与口径 · ${SITE_NAME}`,
    description:
      "从配置当量到 R 指数的四步计算方法、市场基准锚、数据边界与证据分级，附十项局限与可复算说明。",
  },
}

export function resolveRoute(pathname: string): RouteInfo {
  const p = normalizePath(pathname)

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
            { name: "排行榜", path: "/rankings" },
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

  // T09：404 页。原实现返回 index,follow + canonical 自指（实测 canonical 为
  // https://cdm.lessgo.top/__no_such_page__），叠加 nginx SPA fallback 一律 200，
  // 构成典型软 404：任意拼错路径都会被搜索引擎收录。
  // 改为 noindex,follow（follow 保留，让爬虫仍能沿站内链离开），
  // canonical 指回站点根，避免把不存在的路径声明成规范地址。
  return {
    title: `页面未找到 · ${SITE_NAME}`,
    description: `密度选车 DensityPick：该页面不存在或已迁移。请返回总览或车系目录浏览 ${SITE_CATALOG.meta.trimCount} 个版本的配置密度评分。`,
    canonical: canonicalUrl("/"),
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

/**
 * 应用运行时统一写入 SEO 元数据（H04/H06/H07/H08/H09/H12/H15）。
 * SSR/预渲染入口由 scripts/prerender.mjs 自行生成 head，useEffect 不在服务端执行，
 * 两条交付链不会互相覆盖。
 */
function applySeoMetadata(pathname: string): void {
  const info = resolveRoute(pathname)
  const m = metaFor(info)

  document.title = m.title
  // T09：逐路由写 robots，防止从 404 导航回正常页时不复原（SPA 不复位 head）
  upsertMeta("name", "robots", m.robots ?? "index,follow")
  upsertMeta("name", "description", m.description)
  upsertMeta("property", "og:title", m.title)
  upsertMeta("property", "og:description", m.description)
  upsertMeta("property", "og:url", m.canonical)
  upsertMeta("name", "twitter:image:alt", `${m.title} · 配置密度对比图`)

  upsertLink("canonical", m.canonical)
  // H12：单语站点做自指 hreflang + x-default，避免多语歧义
  upsertLink("alternate", m.canonical, "zh-CN")
  upsertLink("alternate", m.canonical, "x-default")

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

  return (
    <div className="flex min-h-dvh flex-col">
      {/* t3 / T3：全局意图预取（挂在 document 上，站内所有链接自动生效）。
          只预取指针指向/键盘聚焦的那一个路由，每页最多 2 个，不预热整站。 */}
      <LinkPrefetch />

      <a href="#main" className="skip-link">
        跳到主内容
      </a>

      {/* 顶栏：品牌标 + 常驻搜索 + 导航 + 对比台入口 + 主题切换 + 移动菜单按钮。
          CF-13/14/15：外壳交互在原型 site.js 里有对应实现，这里用 React 状态重写。 */}
      <header className="site-nav">
        <div className="wrap">
          <NavLink className="brand" to="/">
            <svg className="brand-mark" viewBox="0 0 18 18" aria-hidden="true" fill="none">
              <rect x="0.75" y="0.75" width="16.5" height="16.5" stroke="currentColor" strokeWidth="1.5" />
              <path d="M4 13.2V4.8M4 9h10M14 13.2V4.8" stroke="currentColor" strokeWidth="1.5" />
            </svg>
            <span className="brand-name">密度选车</span>
            <span className="brand-en">DensityPick</span>
          </NavLink>

          <NavSearch />

          <nav
            ref={navRef}
            id="site-nav"
            className={menuOpen ? "nav-links open" : "nav-links"}
            aria-label="主导航"
          >
            {NAV.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end}>
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="header-actions">
            <ThemeToggle />
            <Link className="compare-link" to="/compare">
              对比台 <CompareBadge />
            </Link>
            <button
              ref={menuBtnRef}
              type="button"
              className="menu-toggle"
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

      <main id="main" ref={mainRef} tabIndex={-1} className="flex-1 focus:outline-none">
        {children}
      </main>

      <footer className="site-foot">
        <div className="wrap foot-grid">
          <div className="foot-main">
            <p className="foot-note">
              <b>独立数据项目，不做导购、不接厂商。</b>
              分数由公开资料逐项复算，无法核实的项按中性档计分并在车型页标注 △。
            </p>
            <p className="foot-meta">
              <span>数据 {MODEL_VERSION}</span>
              <span>基准 {BASELINE_VERSION}</span>
              <span>数据快照 {DATA_SNAPSHOT_VERSION}</span>
              <span>发布 {RELEASE_ID}</span>
              <span>价格核对至 {DATA_AS_OF}</span>
              <span>持续迭代（重算锚点）</span>
            </p>
          </div>
          <div className="foot-links">
            <Link to="/method">方法与口径</Link>
            <Link to="/method#changelog">更新日志</Link>
            <Link to="/method#limitations">已知局限</Link>
            <Link to="/method#sources">数据来源</Link>
            <Link to="/series">车系目录</Link>
            <Link to="/">回到总览</Link>
          </div>
        </div>
        {/* 口径红线：免责声明必须每页可见（verify_redlines.py 红线 4 与
            tests/02-disclaimer-visible.spec.mjs 都断言它在每个路由上恰好一份）。
            它单独占一行、不挤在 foot-grid 里——四条规定正文排成两列网格后
            只占 86px，和左侧品牌说明并排会把那一行撑到 200px 以上。 */}
        <div className="wrap foot-disclaimer">
          <Disclaimer />
        </div>
      </footer>

      {/* CF-14 吸底对比条 + CF-15 toast：全站各一份，跨页持久化。 */}
      <CompareDock />
      <ToastViewport />
    </div>
  )
}

/**
 * 顶栏搜索：站内唯一的「按名字找车」入口。
 *
 * 提交后跳到 /rankings?q=...，由排行榜页负责解析与高亮；
 * 这里不维护候选列表，避免和排行榜的筛选逻辑出现两份真源。
 */
function NavSearch() {
  const navigate = useNavigate()
  return (
    <form
      className="nav-search"
      role="search"
      onSubmit={(e) => {
        e.preventDefault()
        const value = new FormData(e.currentTarget).get("q")
        const q = typeof value === "string" ? value.trim() : ""
        navigate(q ? `/rankings?q=${encodeURIComponent(q)}` : "/rankings")
      }}
    >
      <svg className="nav-search-icon" viewBox="0 0 16 16" aria-hidden="true" fill="none">
        <circle cx="7" cy="7" r="4.6" stroke="currentColor" strokeWidth="1.4" />
        <path d="M10.4 10.4 14 14" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      </svg>
      {/* 用 aria-label 而不是 sr-only 的 <label>：sr-only 是 position:absolute 的
          1px 裁剪盒，check_design 会把它判成「文字被截断」。 */}
      <input
        id="site-q"
        name="q"
        type="text"
        inputMode="search"
        aria-label="搜索车型或品牌"
        placeholder="搜车型或品牌，如「领克20」「零跑」"
        autoComplete="off"
      />
    </form>
  )
}

export { titleFor }
