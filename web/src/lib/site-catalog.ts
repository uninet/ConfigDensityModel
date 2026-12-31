import slimDoc from "@/data/catalog-slim.json"

import { CARS } from "./data"
import type { DimId, Highlight } from "./types"

export type SiteDimId = DimId

export interface SiteTrim {
  slug: string            // legacy (historical pinyin) slug — identity contract
  semanticSlug?: string   // English SEO slug used in /cars/:seriesSlug/:trimSlug
  titleEn?: string        // human-readable English trim label for H06 titles
  legacySlug?: string
  series: string
  seriesSlug: string
  seriesEnglishName?: string
  englishName?: string
  detailPath?: string
  name: string
  energy: string
  rank: number | null
  ref: string
  isNew: boolean
  isNewTrim: boolean
  p0: number | string
  k: number
  highlights: Highlight[]
  dims: Record<DimId, number | string>
  equivalent: number | string
  paperDensity: number
  density: number
  r: number
  /** 发布产物字段（票 07）：R 档与价位档直接读，不再在站点按阈值二次分档。 */
  rBandId?: string
  rBand?: string
  priceBandId?: string
  priceBand?: string
  note: string
  expected: string
  items: Record<string, number> | { dim: DimId; value: number; source: string }[]
  kClause: string | { id: string; name?: string } | null
  evidenceDocs: string[]
  pending: boolean
  source?: string
  itemBasisSource: string
}

export interface SiteKClause {
  id: string
  name: string
  factor: number | null
  molecularDeduction: number[] | null
  trigger: string
  relief: string
  cases: string[]
}

export interface SiteSeries {
  key: string
  name: string
  englishName?: string
  slug?: string
  detailPath?: string
  bestSlug: string            // legacy best slug — identity contract (mg-split/score-intro)
  bestSemanticSlug?: string   // English SEO slug for the best trim
  bestDensity: number
  /** 真正的 R 指数（density / anchor），装载期由 trims 求出；见 SITE_CATALOG 注释 C1。 */
  bestR: number
  trimSlugs: string[]           // legacy slugs — identity contract
  trimSemanticSlugs?: string[]  // English SEO slugs
  pendingSlugs: string[]
  brand: string
  energy: string
  bands: string[]
}

export interface PendingTrim {
  slug: string
  legacySlug?: string
  series?: string
  seriesSlug?: string
  seriesEnglishName?: string
  detailPath?: string | null
  name: string
  note?: string
  source?: string
  reason?: string
  energy?: string
  pending?: boolean
}

type SiteCatalogDoc = {
  meta: {
    carCount: number
    seriesCount: number
    scoredTrimCount: number
    pendingTrimCount: number
    trimCount: number
    totalCount: number
    pageCount: number
    brandCount: number
    modelVersion: string
    anchor: number
    dataAsOf: string
    itemCount: number
    itemBasis: Record<string, string>
  }
  dims: { id: DimId; name: string; weight: number }[]
  items: { id: string; name: string; weight: number; dim: string }[]
  brands: string[]
  kClauses: SiteKClause[]
  evidenceBase: { id: string; text: string; source: string }[]
  series: SiteSeries[]
  trims: SiteTrim[]
  pendingTrims: PendingTrim[]
}

/* ────────────────────────────────────────────────────────────────────────────
 * 为什么读 catalog-slim.json 而不是 site-catalog.json（T2e）
 *
 * site-catalog.json（531KB / gzip 53.9KB）曾是首屏入口链的一部分：app-shell.tsx
 * 直接 `import catalogJson from "@/data/site-catalog.json"`，而 AppShell 是急加载。
 * 于是整个 catalog 在首屏必下，占首屏 JS 的四分之一。
 *
 * 现在 bundle 只装 catalog-slim.json（gzip 17.7KB），装载期在下表把每个字段还原。
 * **磁盘真源一字未动**：site-catalog.json 仍是全量、仍是唯一真源，三个冻结单测
 * （score-intros / mg-split / semantic-routing）直接 import 它读全量，投影怎么改
 * 都不影响它们。
 *
 * 能压到一个数量级，靠的是三类手段（每类都在 353 行上验过违例 0 才敢用）：
 *
 *  A. 从 CARS 取回（靠 perm：trims 行号 → cars 行号）。
 *     slug===car.trimSlug、semanticSlug、seriesSlug、series、englishName、
 *     detailPath、legacySlug(===slug) —— 7 个字段 353/353 与 CARS 相等。
 *     titleEn === titleCase(semanticSlug) —— 353/353。
 *     seriesEnglishName === series.englishName —— 353/353（走 series 表）。
 *
 *  B. 从别的字段算回。
 *     equivalent === round4(Σ dims×DIM_WEIGHTS/100) —— 353/353。
 *     dims === round4(car.dims)，6 行例外走 dimsD。
 *     paperDensity === round6(equivalent/p0)，13 行例外走 pdD。
 *     density === round6(paperDensity×k)，18 行例外走 deD。
 *     series.trimSlugs / trimSemanticSlugs / detailPath / bands / pendingSlugs
 *       全部由 trims 分组现算（46/46 顺序一致）。
 *
 *  C. 只存与 CARS 的差量。
 *     name 22 条、note 61 条、p0 2 条、k 12 条 —— 其余直接取 CARS 的值。
 *
 * 为什么这几列不能反过来「用 catalog 顶替 cars」：catalog 的 p0/k/r/dims 与 cars
 * 存在系统性差异（p0 最大差 1.8 万、r 最大差 0.196、dims 差 320/353 行），
 * 两套数是各自独立落库的展示精度，谁也不是谁的舍入；所以差量必须双向保真。
 * ──────────────────────────────────────────────────────────────────────────── */

type SlimDoc = {
  v: number
  perm: number[]
  flags: number[]
  energy: number[]
  ibs: number[]
  /** 票 07 后为空（dims 展示值直接取发布结果四舍五入）；字段保留以兼容旧投影。 */
  dimsD: [number, number[]][]
  nameD: [number, number][]
  noteD: [number, number][]
  ival: number[]
  items: string[]
  itemsOrd: number[]
  itemsKeys: string[][]
  evDocs: string[]
  evCombos: number[][]
  ev: number[]
  kc: number[]
  ex: [number, number, number, number][]
  p0s: [number, number][]
  src: [number, number][]
  series: number[][]
  meta: [string, unknown][]
  dimsMeta: { id: DimId; name: string; weight: number }[]
  itemsMeta: { id: string; name: string; weight: number; dim: string }[]
  kClauses: SiteKClause[]
  evidenceBase: { id: string; text: string; source: string }[]
  brands: string[]
  pendingTrims: PendingTrim[]
  pool: string[]
}

const SLIM = slimDoc as unknown as SlimDoc

/** 单个 items 值 → 一个字符；索引即 `_IVAL` 下标。与生成器的 `item_chars` 同一张表。 */
const _ICH = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/"
const _ICH_INDEX = new Map<string, number>([..._ICH].map((c, i) => [c, i]))

/**
 * 与生成器逐位一致的两位/四位/六位舍入。
 *
 * 必须写成「先乘、再四舍五入、最后除」，不能写成 `Math.pow(10, -n) * Math.round(v * 10 ** n)`：
 * 后者在 4 位时只能对上 18/353 行（前者 347/353 + 6 条例外 = 353），
 * 差的那些恰好落在 .00005 边界上，会让 dimsD 例外表从 6 条涨到 30 条。
 */
function roundTo(value: number, digits: number): number {
  const scale = 10 ** digits
  return Math.round(value * scale) / scale
}

/** 稀疏表 `[[行号, 值], ...]` 的取用；没有例外时返回 undefined（表示「用派生值」）。 */
const _sparseIndexCache = new WeakMap<readonly [number, number][], Map<number, number>>()
function sparseLookup(table: [number, number][], row: number): number | undefined {
  let index = _sparseIndexCache.get(table)
  if (!index) {
    index = new Map<number, number>(table.map(([i, v]) => [i, v]))
    _sparseIndexCache.set(table, index)
  }
  return index.get(row)
}

/** dims 例外表的值是整行 7 个数，单独取一次即可。 */
function dimsException(row: number): number[] | undefined {
  const hit = SLIM.dimsD.find((entry) => entry[0] === row)
  return hit ? hit[1] : undefined
}

function poolAt(index: number): string | null {
  return index < 0 ? null : SLIM.pool[index]
}

/** `englishTrimLabel` 的同一套规则：按 `-` 切词，数字开头的词原样保留。 */
function titleFromSemanticSlug(semanticSlug: string): string {
  return semanticSlug
    .split("-")
    .filter(Boolean)
    .map((word) => (/^\d/.test(word) ? word : word[0].toUpperCase() + word.slice(1)))
    .join(" ")
}

/** 证据文档池里剥过 `data/evidence/2026-11/` 前缀的，用 `~` 打头标记。 */
const _EVIDENCE_PREFIX = "data/evidence/2026-11/"
function evidenceDocAt(index: number): string {
  const stored = SLIM.evDocs[index] ?? ""
  return stored.startsWith("~") ? _EVIDENCE_PREFIX + stored.slice(1) : stored
}

/**
 * site-catalog.json 本身不带 highlights（数据真源在 cars.json，由 detailPath 关联）。
 * 这里在装载期把每款已评分版本的已核实/未核实亮点挂到 SiteTrim 上，
 * 供车系列表/详情页展示与筛选；找不到对应车时诚实置空，不编造。
 */
export const SITE_CATALOG: SiteCatalogDoc = (() => {
  const itemIds = SLIM.itemsMeta.map((item) => item.id)
  const emptyItemsRow = ".".repeat(itemIds.length)

  const seriesRows = SLIM.series.map((row) => ({
    key: poolAt(row[0]) ?? "",
    slug: poolAt(row[1]),
    brand: poolAt(row[2]) ?? "",
    energy: poolAt(row[3]) ?? "",
    name: poolAt(row[4]) ?? "",
    englishName: poolAt(row[5]),
    bestDensity: row[6],
    bestIndex: row[7],
  }))
  const seriesEnglishName = new Map(seriesRows.map((s) => [s.key, s.englishName]))

  const trims = SLIM.perm.map((carIndex, row) => {
    const car = CARS[carIndex]
    const flags = SLIM.flags[row]

    const overrideDims = dimsException(row)
    const dims = {} as Record<DimId, number>
    for (let i = 0; i < SLIM.dimsMeta.length; i++) {
      const dim = SLIM.dimsMeta[i].id
      dims[dim] = overrideDims ? overrideDims[i] : roundTo(Number(car.dims[dim]), 4)
    }

    // 票 07：p0 / k / 密度链四步一律读发布产物（data.ts 已按发布 results.json 装配），
    // 这里不再做任何评分或稀疏覆盖复算。
    const p0 = Number(car.p0)
    const k = Number(car.k)
    const equivalent = Number(car.equivalent)
    const paperDensity = Number(car.paperDensity)
    const density = Number(car.density)

    const nameIndex = sparseLookup(SLIM.nameD, row)
    const noteIndex = sparseLookup(SLIM.noteD, row)

    const values: Record<string, number> = {}
    const encodedRow = SLIM.items[row]
    if (encodedRow !== emptyItemsRow) {
      for (let i = 0; i < itemIds.length; i++) {
        const ch = encodedRow[i]
        if (ch !== ".") values[itemIds[i]] = SLIM.ival[_ICH_INDEX.get(ch) ?? 0]
      }
    }
    // items 的键顺序按真源还原：只影响 Object.keys 的遍历序，取值语义相同，
    // 但「逐字段比对」要求字节序也一致，所以照样存了变体表。
    const items: Record<string, number> = {}
    for (const key of SLIM.itemsKeys[SLIM.itemsOrd[row]]) items[key] = values[key]

    const kClauseIndex = SLIM.kc[row]
    const kClauseSource = kClauseIndex < 0 ? null : SLIM.kClauses[kClauseIndex]
    // 真源里 trim.kClause 是 kClauses 表同 id 条目的 5 键子集（8/8 完全同值），
    // 这里照样还原 5 个键，而不是只留 id —— 少还原就等于改数据。
    const kClause = kClauseSource
      ? {
          id: kClauseSource.id,
          name: kClauseSource.name,
          factor: kClauseSource.factor,
          trigger: kClauseSource.trigger,
          relief: kClauseSource.relief,
        }
      : null

    const expectedHit = SLIM.ex.find((entry) => entry[0] === row)
    const expected = expectedHit
      ? { equivalent: expectedHit[1], density: expectedHit[2], r: expectedHit[3] }
      : ({} as Record<string, number>)

    const p0StatusIndex = sparseLookup(SLIM.p0s, row)
    const sourcesIndex = sparseLookup(SLIM.src, row)

    const trim = {
      slug: car.trimSlug as string,
      series: car.series as string,
      name: nameIndex !== undefined ? (poolAt(nameIndex) as string) : car.name,
      energy: poolAt(SLIM.energy[row]) as string,
      rank: car.rank,
      ref: Boolean(flags & 8),
      isNew: Boolean(flags & 1),
      isNewTrim: Boolean(flags & 2),
      p0,
      k,
      dims,
      equivalent,
      paperDensity,
      density,
      r: car.r,
      rBandId: car.rBandId,
      rBand: car.rBand,
      priceBandId: car.priceBandId,
      priceBand: car.priceBand,
      note: noteIndex !== undefined ? (poolAt(noteIndex) as string) : car.note,
      expected,
      items,
      kClause,
      evidenceDocs: (SLIM.evCombos[SLIM.ev[row]] ?? []).map(evidenceDocAt),
      pending: Boolean(flags & 4),
      itemBasisSource: poolAt(SLIM.ibs[row]) as string,
      seriesSlug: car.seriesSlug as string,
      seriesEnglishName: seriesEnglishName.get(car.series as string) ?? undefined,
      legacySlug: car.trimSlug as string,
      semanticSlug: car.semanticSlug as string,
      titleEn: titleFromSemanticSlug(car.semanticSlug as string),
      englishName: car.englishName,
      detailPath: car.detailPath as string,
      ...(p0StatusIndex !== undefined ? { p0_status: poolAt(p0StatusIndex) } : {}),
      ...(sourcesIndex !== undefined
        ? { sources: JSON.parse(poolAt(sourcesIndex) as string) as unknown[] }
        : {}),
    }

    const highlightCar = car.detailPath ? car : undefined
    return {
      ...(trim as unknown as Omit<SiteTrim, "highlights">),
      highlights: highlightCar?.highlights ?? [],
    } as SiteTrim
  })

  /**
   * C1 修复（PRD-v4 §4.1）：`series.bestDensity` 存的是**纸面密度**（equivalent/p0），
   * 不是 R 指数（density/anchor）。两者相差约 3.7 倍（1/0.27），导致 46 个车系页
   * 把 1.77 的 R 显示成 0.48，与同站车系详情页、车型详情页自相矛盾。
   *
   * 这里在装载期按 slug 从 trims 求出真正的 R（bestR），并保留 bestDensity 原值
   * （它仍被 score-intro / mg-split 的 identity 契约引用，不能删）。
   * 已实测：bestSlug 与 argmax(r) 在 46/46 车系上完全一致，故纯字段补充，
   * 不改变「哪个版本是最优」的判定。
   */
  const series = seriesRows.map((s) => {
    const own = trims.filter((t) => t.series === s.key)
    const bestR = own.length ? Math.max(...own.map((t) => t.r)) : s.bestDensity
    const best = own[s.bestIndex]
    return {
      key: s.key,
      name: s.name,
      brand: s.brand,
      energy: s.energy,
      bands: [] as string[],
      bestSlug: best.slug,
      bestDensity: s.bestDensity,
      bestR,
      trimSlugs: own.map((t) => t.slug),
      pendingSlugs: [] as string[],
      englishName: s.englishName ?? undefined,
      slug: s.slug ?? undefined,
      detailPath: s.slug ? `/series/${s.slug}` : undefined,
      bestSemanticSlug: best.semanticSlug,
      trimSemanticSlugs: own.map((t) => t.semanticSlug as string),
    } as SiteSeries
  })

  // meta 在 slim 里是 [键, 值] 对（保住真源键顺序），itemBasis 换成了按 items 序的数组。
  const meta: Record<string, unknown> = {}
  for (const [key, value] of SLIM.meta) {
    meta[key] =
      key === "itemBasis" ? Object.fromEntries(itemIds.map((id, i) => [id, (value as string[])[i]])) : value
  }
  // 旧瘦身投影仍可能保留历史 pageCount；以路由口径重算，避免首屏壳层与预渲染清单漂移。
  meta.pageCount = 9 + series.length + trims.length

  return {
    meta: meta as SiteCatalogDoc["meta"],
    dims: SLIM.dimsMeta,
    items: SLIM.itemsMeta,
    brands: SLIM.brands,
    kClauses: SLIM.kClauses,
    evidenceBase: SLIM.evidenceBase,
    series,
    trims,
    pendingTrims: SLIM.pendingTrims,
  }
})()

export const SERIES_BY_BRAND = new Map<string, SiteSeries[]>()
for (const s of SITE_CATALOG.series) {
  const list = SERIES_BY_BRAND.get(s.brand) ?? []
  list.push(s)
  SERIES_BY_BRAND.set(s.brand, list)
}

export const SERIES_BY_KEY = new Map(SITE_CATALOG.series.map((s) => [s.key, s]))
export const SERIES_BY_SLUG = new Map(
  SITE_CATALOG.series.filter((s) => Boolean(s.slug)).map((s) => [s.slug as string, s]),
)
export const SITE_SERIES_BY_SLUG = SERIES_BY_SLUG

export const TRIM_BY_SLUG = new Map(SITE_CATALOG.trims.map((t) => [t.slug, t]))
export const TRIM_BY_SEMANTIC_SLUG = new Map(
  SITE_CATALOG.trims.filter((t) => Boolean(t.semanticSlug)).map((t) => [t.semanticSlug as string, t]),
)
export const TRIM_BY_LEGACY_SLUG = new Map(
  SITE_CATALOG.trims.filter((t) => Boolean(t.legacySlug)).map((t) => [t.legacySlug as string, t]),
)
export const TRIM_BY_DETAIL_PATH = new Map(
  SITE_CATALOG.trims.filter((t) => Boolean(t.detailPath)).map((t) => [t.detailPath as string, t]),
)
export const PENDING_BY_SLUG = new Map(SITE_CATALOG.pendingTrims.map((p) => [p.slug, p]))

/**
 * C3 修复（PRD-v4 §4.1）：首页 KPI 原写「276 = 50 基准 + 213 派生」，三项对不上
 * （50+213=263，缺 13）。缺失的 13 款是 `itemBasisSource === "research-pending-scores"`
 * 的参数待补版本——它们已在榜内（rank 连续 1–353）、有价格与 R，但配置项未完全披露。
 * 这里按真实来源切出第三类，供首页算式使用；不再让 276 与 263 同屏。
 */
export const PENDING_SCORE_TRIMS = SITE_CATALOG.trims.filter(
  (t) => t.itemBasisSource === "research-pending-scores",
)
export const PENDING_SCORE_COUNT = PENDING_SCORE_TRIMS.length
export const K_BY_ID = new Map(SITE_CATALOG.kClauses.map((k) => [k.id, k]))
export const ITEMS_BY_DIM = new Map<DimId, { id: string; name: string; weight: number; dim: string }[]>()
for (const item of SITE_CATALOG.items) {
  const dim = item.dim as DimId
  const list = ITEMS_BY_DIM.get(dim) ?? []
  list.push(item)
  ITEMS_BY_DIM.set(dim, list)
}
export const DIM_META: Record<DimId, { id: DimId; name: string; weight: number }> =
  Object.fromEntries(SITE_CATALOG.dims.map((d) => [d.id, d])) as Record<
    DimId,
    { id: DimId; name: string; weight: number }
  >

export function trimsForSeries(key: string): SiteTrim[] {
  return SITE_CATALOG.trims.filter((t) => t.series === key)
}

export function pendingForSeries(key: string): PendingTrim[] {
  return SITE_CATALOG.pendingTrims.filter((p) => p.series === key)
}

/**
 * 按 slug 查版本详情。**含 13 个待补版本**（`pendingTrims`）。
 *
 * T07：原实现只查 `trims`（263 个已评分版本），导致 13 个待补版本 URL 在浏览器里
 * 落到 `<NotFoundPage />`——而它们**预渲染产物是有效的**（`dist-prerender/trim/
 * xingyuan-310xiangwang/index.html` 有正确 title 与 noindex），
 * 形成「爬虫看到有效页、用户看到 404」的分裂（实测 h1=「页面不存在」、
 * mainTextLen=49、robots=index,follow）。
 * `PENDING_BY_SLUG` 早已在 :134 建好却无人使用，`trim-detail.tsx` 的「待补版本」
 * 渲染分支因此是死代码。
 *
 * 待补条目与 `SiteTrim` 不同形（缺 dims/p0/r/items 等 20 余字段），调用方必须先用
 * `isScoredTrim()` 分流；两条记录集互斥（`trims` 里 pending 标记 0 条），
 * 故此处并集不会覆盖已评分版本。
 */
export function findSiteTrim(slug: string): SiteTrim | PendingTrim | undefined {
  return (
    TRIM_BY_SLUG.get(slug) ??
    TRIM_BY_LEGACY_SLUG.get(slug) ??
    TRIM_BY_SEMANTIC_SLUG.get(slug) ??
    PENDING_BY_SLUG.get(slug)
  )
}

/** 只查已评分版本；需要区分待补版本时用它而非 `findSiteTrim`。 */
export function findScoredTrim(slug: string): SiteTrim | undefined {
  return TRIM_BY_SLUG.get(slug) ?? TRIM_BY_LEGACY_SLUG.get(slug) ?? TRIM_BY_SEMANTIC_SLUG.get(slug)
}

export function findSiteTrimByLegacySlug(slug: string): SiteTrim | undefined {
  return TRIM_BY_LEGACY_SLUG.get(slug)
}

export function findSiteTrimByPath(seriesSlug: string, trimSlug: string): SiteTrim | undefined {
  const path = buildCarDetailPath(seriesSlug, trimSlug)
  return TRIM_BY_DETAIL_PATH.get(path)
}

export function findSiteSeriesBySlug(slug: string): SiteSeries | undefined {
  return SERIES_BY_SLUG.get(slug)
}

export function buildCarDetailPath(seriesSlug: string, trimSlug: string): string {
  return `/cars/${seriesSlug}/${trimSlug}`
}

/** Canonical series URL — always the official English slug, never a pinyin key. */
export function seriesHref(s: Pick<SiteSeries, "key" | "slug" | "detailPath">): string {
  return s.detailPath ?? `/series/${s.slug ?? s.key}`
}

/**
 * Canonical trim URL. Scored trims use their English `detailPath`; pending
 * trims have no English slug yet, so they fall back to the legacy /trim/ route
 * (which 301-redirects once a semantic slug is assigned).
 */
export function trimHref(
  t: {
    legacySlug?: string
    semanticSlug?: string
    seriesSlug?: string
    detailPath?: string | null
    pending?: boolean
  },
): string {
  if (t.detailPath) return t.detailPath
  if (t.semanticSlug && t.seriesSlug) return buildCarDetailPath(t.seriesSlug, t.semanticSlug)
  return `/trim/${t.legacySlug ?? ""}`
}

/** 类型守卫：区分已评分版本与待补版本（T07 后 `findSiteTrim` 可能返回两者）。 */
export function isScoredTrim(t: SiteTrim | PendingTrim): t is SiteTrim {
  return t.pending !== true
}

export function cleanDisplay(s: string | null | undefined): string {
  return (s ?? "").replace(/（[^）]*）|\([^)]*\)/g, "").trim()
}

/** Some legacy data fields are serialized as numeric strings; format either. */
export function toFixed(value: number | string | null | undefined, digits: number): string {
  const n = typeof value === "number" ? value : Number(value)
  return Number.isFinite(n) ? n.toFixed(digits) : "—"
}
