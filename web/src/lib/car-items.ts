import carItemsJson from "@/data/car-items.json"
import { CARS, DIM_WEIGHTS, WEIGHT_ITEMS } from "./data"
import { DIM_NAMES, DIM_ORDER } from "./model"
import { TRIM_BY_SLUG } from "./site-catalog"
import type { Car, DimContribution, DimId, Highlight } from "./types"

/**
 * 逐项分（7 维 30 项）展开与归一化。
 *
 * 口径（用户 2026-11-30 拍板）：
 * - 报告基准车（Lafa5 c04）：所有展示值直接沿用 v3.4 终榜，逐项分按证据锚点填写后
 *   按维度加权归一化到报告维度分，只新增「证据分 / 归一分」展示，不改任何红线数字。
 * - 同车系补充版本：逐项分来自证据文档，只用于逐项拆解展示；维度分/密度/R 一律读发布产物。
 * - 无逐项证据的车：按维度分与项权重等比折算，明确标注「非逐项实证」，不虚构证据。
 */

type TrimSource = {
  id: string
  name: string
  p0: number
  k: number
  isBase: boolean
  note: string
  items?: Record<string, number>
}

type SeriesSource = {
  key: string
  name: string
  baseCarId: string
  trims: TrimSource[]
}

type ItemsFile = {
  modelVersion: string
  anchor: number
  normalizationRule: string
  sourceDocs: string[]
  itemBasis: Record<string, string>
  series: SeriesSource[]
}

const itemsFile = carItemsJson as ItemsFile

const ITEM_META = WEIGHT_ITEMS.map((it) => ({
  id: it.id,
  name: it.name,
  weight: it.weight,
  dim: it.id[0] as DimId,
}))

export type ItemRow = {
  id: string
  name: string
  dim: DimId
  weight: number
  raw: number
  score: number
  basis: string
}

/**
 * 逐项实证覆盖率三值（P4-b 文案分级依据）：
 * - evidence：35 行全部有真实逐项依据，可以直说「逐项得分，不是估算」；
 * - partial：只有部分是实证，其余按维度分折算，必须报出实证条数；
 * - proportional：全部按维度分折算，不能说「不是估算」。
 */
export type EvidenceTier = "evidence" | "partial" | "proportional"

export type Breakdown = {
  source: "evidence" | "proportional"
  note: string
  rows: ItemRow[]
  rawDims: Record<DimId, number>
  dims: Record<DimId, number>
  /** 有真实逐项依据的行数（0..35），不含折算兜底串 */
  itemCoveredCount: number
  /** 行总数（= WEIGHT_ITEMS.length） */
  itemTotalCount: number
  /** 三值覆盖率，页面文案只认这个字段，不自行判断 */
  evidenceTier: EvidenceTier
}

const round = (n: number, d = 3) => Number(n.toFixed(d))

/**
 * 缺项中性档。
 *
 * 只在「没有报告维度分可参照」时使用（逐项明细折回维度分）。
 * 有报告维度分的车缺项一律用该维度分补（见 computeBreakdown 的 fallbackOf），
 * 与页面文案「此项无公开逐项证据，得分按维度分等比折算」保持同一口径。
 */
const NEUTRAL_ITEM_SCORE = 3

function dimWeightTotal(dim: DimId) {
  return ITEM_META.filter((m) => m.dim === dim).reduce((s, m) => s + m.weight, 0)
}

/** 项分 → 维度分：Σ(项分×项权重) ÷ 维度项权重之和 */
function rawDimScores(
  items: Record<string, number>,
  fallback: (dim: DimId) => number = () => NEUTRAL_ITEM_SCORE
): Record<DimId, number> {
  const out = {} as Record<DimId, number>
  for (const dim of DIM_ORDER) {
    const meta = ITEM_META.filter((m) => m.dim === dim)
    out[dim] =
      meta.reduce((s, m) => s + itemRawOf(items, m.id, fallback(dim)) * m.weight, 0) /
      (dimWeightTotal(dim) || 1)
  }
  return out
}

/**
 * 单项证据分；缺项（null/undefined/非数值）落调用方给的中性值。
 *
 * 归一化分母与逐项打分必须共用同一个调用方补值：改前 rawDimScores 用 3、
 * computeBreakdown 的 raw 用 dims[dim]，同一维度两套补值，使
 * Σ(score×项权重)÷维度权重 ≠ 报告维度分（实测最大偏差 0.155，683/1932 个
 * 车×维 >0.01）。
 */
function itemRawOf(items: Record<string, number>, id: string, fallback: number): number {
  const v = (items as Record<string, number | null | undefined>)[id]
  return typeof v === "number" && Number.isFinite(v) ? v : fallback
}

/** 该项是否确有数值证据分（用于覆盖率统计，缺项不算实证）。 */
function hasNumericItem(items: Record<string, number>, id: string): boolean {
  const v = (items as Record<string, number | null | undefined>)[id]
  return typeof v === "number" && Number.isFinite(v)
}

/**
 * C6 修复（PRD-v4 §4.1）：判定依据必须**逐车**取，不能全局共用一份。
 *
 * 原实现对所有带 items 的车都读 `carItemsJson.itemBasis[m.id]`——那是零跑 Lafa5 /
 * MG4 三个车系的专项文案（如 S1「9横7纵笼式车身/高强钢77.5%…」）。结果领克、比亚迪、
 * 深蓝等 200+ 款车的详情页都在展示零跑的车身描述，直接摧毁可信度。
 *
 * 现按 `site-catalog.trims[].itemBasisSource` 分三档：
 * 1. `car-items`（23 款，零跑/MG 专项）→ 沿用原文案，这是它的合法归属；
 * 2. 其余有 evidenceDocs（240 款）→ 只写「依据见：<首份证据文档>」，不编造具体数值；
 * 3. 无证据 → 明确写「无公开逐项证据」，不借用他车文案。
 */
/** 从证据路径里取一个可读标签：「data/evidence/2026-11/lingke20-unified-spec.md」→「lingke20-unified-spec」 */
function docLabel(path: string): string {
  const file = path.split("/").pop() ?? path
  return file.replace(/\.md$/i, "").replace(/^\d{8}-/, "")
}

function basisFor(trimSlug: string | undefined, itemId: string, hasItems: boolean): string {
  // 先判本车系是否真有逐项分：site-catalog 里有 trims[].itemBasisSource==="car-items"
  // 但 items 为空的车系（c09/c11 及其补充版本）实际走的是等比折算，
  // 若先读 itemBasis 会把「按维度分折算」的行标成有实证，属于过度宣称。
  if (!hasItems) return "按维度分等比折算（无逐项实证）"
  const site = trimSlug ? TRIM_BY_SLUG.get(trimSlug) : undefined
  if (site?.itemBasisSource === "car-items") {
    // itemBasis 只有 30 键（v3.6 新增的 A4/S4/C8/C9/T4 没有逐项文案），
    // 这 5 项不编造依据串，留给 title 缺省（页面另有覆盖率文案兜底）。
    return itemsFile.itemBasis[itemId] ?? ""
  }

  const docs = site?.evidenceDocs ?? []
  // 优先车型专属证据（data/evidence/…），其次才退到通用口径文档
  const specific = docs.filter((d) => d.includes("data/evidence/"))
  if (specific.length > 0) return `依据见：${docLabel(specific[0])}`
  if (docs.length > 0) {
    const label = docs[0].split(" · ")[1]?.replace(/（[^）]*）/g, "").trim()
    if (label) return `依据见：${label}`
  }
  return "该车型此项无公开逐项证据，得分按维度分等比折算"
}

/** 单项展示上限：页面条长与数值都按 5 分制画，越界值会画出超过满格的条。 */
const MAX_ITEM_SCORE = 5

/**
 * 维度内归一化 + 越界收口（C4）。
 *
 * 原实现 score = raw × factor（factor = 报告维度分 / 证据维度分）会把满分 5 的项放大成
 * 5×factor，现网 9660 格里有 273 格 >5.00（最高 5.60）。单纯 clamp 到 5 会破坏
 * Σ(score×项权重)÷维度权重 = 报告维度分 的自洽，所以：
 * 1. 先把 >5 的格压到 5，记下被压掉的加权缺口 deficit；
 * 2. 缺口按「离 5 分还剩多少加权空间」等比摊给同维未封顶的格（ratio ≤ 1 时每格都不会再越界）；
 * 3. 摊完后 Σ(score×权重) 仍等于该维报告分×权重和。
 *
 * 只有当该维报告分本身 > 5（所有格填满 5 也补不回缺口）时才会残留，
 * 此时如实保留缺口，不做静默造数。
 */
function settleDimScores(
  raws: { raw: number; weight: number }[],
  factor: number
): { scores: number[]; residual: number } {
  const scores = raws.map((r) => r.raw * factor)
  let deficit = 0
  for (let i = 0; i < scores.length; i++) {
    if (scores[i] > MAX_ITEM_SCORE) {
      deficit += (scores[i] - MAX_ITEM_SCORE) * raws[i].weight
      scores[i] = MAX_ITEM_SCORE
    }
  }
  if (deficit > 1e-9) {
    const headroom = raws.map((r, i) => Math.max(0, MAX_ITEM_SCORE - scores[i]) * r.weight)
    const totalHeadroom = headroom.reduce((s, h) => s + h, 0)
    if (totalHeadroom > 1e-9) {
      const ratio = Math.min(1, deficit / totalHeadroom)
      for (let i = 0; i < scores.length; i++) {
        scores[i] += (headroom[i] / raws[i].weight) * ratio
      }
      deficit -= totalHeadroom * ratio
    }
  }
  return { scores, residual: Math.max(0, deficit) }
}

/**
 * 生成 30 项明细。
 * 当 dims 是报告维度分且提供逐项证据分时，逐项分数整体按维度归一化：
 * score = raw × (报告维度分 / 证据维度分)，使 Σ(score×项权重)÷维度权重 = 报告维度分；
 * 逐维再做一次越界收口（见 settleDimScores），保证每格 ≤ 5.00。
 */
function computeBreakdown(
  dims: Record<DimId, number>,
  items?: Record<string, number>,
  trimSlug?: string
): Breakdown {
  // 缺项补值与页面文案一致：「此项无公开逐项证据，得分按维度分等比折算」，
  // 即缺项取该维报告分；归一化分母与逐项打分共用这一套补值（见 itemRawOf 注释）。
  const fallbackOf = (dim: DimId) => dims[dim]
  const rawDims = items ? rawDimScores(items, fallbackOf) : { ...dims }
  const scoresById = new Map<string, number>()
  for (const dim of DIM_ORDER) {
    const meta = ITEM_META.filter((m) => m.dim === dim)
    const factor = items && rawDims[dim] > 0 ? dims[dim] / rawDims[dim] : 1
    const raws = meta.map((m) => ({
      raw: items ? itemRawOf(items, m.id, fallbackOf(dim)) : dims[dim],
      weight: m.weight,
    }))
    const { scores } = settleDimScores(raws, factor)
    meta.forEach((m, i) => scoresById.set(m.id, scores[i]))
  }
  const rows: ItemRow[] = ITEM_META.map((m) => {
    const raw = items ? itemRawOf(items, m.id, fallbackOf(m.dim)) : dims[m.dim]
    return {
      id: m.id,
      name: m.name,
      dim: m.dim,
      weight: m.weight,
      raw: round(raw, 2),
      score: round(scoresById.get(m.id) ?? raw, 2),
      basis: basisFor(trimSlug, m.id, Boolean(items)),
    }
  })
  const itemTotalCount = rows.length
  // 逐项实证 = 该项确有数值证据分（分数由证据分归一化而来，不是维度分折算）。
  // 口径按「分数来源」判定而非按「有没有依据串」：car-items.json 的 itemBasis 只有
  // 30 键，若按依据串数，会把 10 款有 A4/S4/C8/C9/T4 数值的零跑/MG 车算成 30/35；
  // 若再叠加依据串，215 款车会全部落 partial，evidence 态永不可达。
  const itemCoveredCount = items
    ? rows.filter((r) => hasNumericItem(items, r.id)).length
    : 0
  return {
    source: items ? "evidence" : "proportional",
    note: items
      ? itemsFile.normalizationRule
      : "该车无逐项证据，30 项按维度分与项权重等比折算，仅供结构展开，不作为独立实证。",
    rows,
    rawDims,
    dims,
    itemCoveredCount,
    itemTotalCount,
    evidenceTier: tierOf(itemCoveredCount, itemTotalCount),
  }
}

/** 折算兜底串（basisFor 的三种非实证表述），其余 basis 视为真实逐项依据。 */
const FALLBACK_BASIS = [
  "按维度分等比折算（无逐项实证）",
  "该车型此项无公开逐项证据，得分按维度分等比折算",
]

export function isEmpiricalBasis(basis: string): boolean {
  const t = basis.trim()
  if (!t) return false
  return !FALLBACK_BASIS.some((f) => t === f)
}

function tierOf(covered: number, total: number): EvidenceTier {
  if (covered <= 0) return "proportional"
  return covered >= total ? "evidence" : "partial"
}

function contributionsOf(
  dims: Record<DimId, number>,
  base?: Car
): Record<DimId, DimContribution> {
  return Object.fromEntries(
    DIM_ORDER.map((dim) => [
      dim,
      {
        dim,
        name: base?.dimContributions[dim]?.name ?? DIM_NAMES[dim],
        score: dims[dim],
        weight: DIM_WEIGHTS[dim],
        contribution: round((dims[dim] * DIM_WEIGHTS[dim]) / 100, 4),
      },
    ])
  ) as Record<DimId, DimContribution>
}

export type TrimDetail = Car & {
  isBase: boolean
  breakdown: Breakdown
  rawDims: Record<DimId, number>
}

function buildTrim(trim: TrimSource): TrimDetail {
  // 票 07：所有版本（含同车系补充版本）的评分数值都取自发布产物；按 legacy id 或 trim_slug 定位。
  const base = CARS.find((c) => c.id === trim.id || c.trimSlug === trim.id)
  if (!base) throw new Error(`car-items：${trim.id} 不在发布结果中`)
  const dims = { ...base.dims }
  const contributions = contributionsOf(dims, base)
  return {
    ...base,
    id: trim.id,
    rank: base.rank,
    reportRank: base.reportRank ?? null,
    series: base.series ?? null,
    trimSlug: base.trimSlug ?? trim.id,
    name: base.name ?? trim.name,
    p0: base.p0,
    k: base.k,
    highlights: (base.highlights ?? []) as Highlight[],
    dims,
    dimContributions: contributions,
    equivalent: base.equivalent,
    paperDensity: base.paperDensity,
    density: base.density,
    r: base.r,
    note: trim.note,
    isBase: trim.isBase,
    breakdown: computeBreakdown(dims, trim.items, base.trimSlug ?? trim.id),
    rawDims: trim.items ? rawDimScores(trim.items, (d) => dims[d]) : { ...dims },
  }
}

export const SERIES = itemsFile.series.map((s) => ({
  key: s.key,
  name: s.name,
  trims: s.trims.map(buildTrim),
}))

export function seriesForCar(carId: string) {
  return SERIES.find((s) => s.trims.some((t) => t.id === carId))
}

/** 非基准补充版本（如 Lafa5 515Plus）：在 car-items 里带逐项证据，评分同样取自发布产物。 */
export function findTrim(id: string | undefined): TrimDetail | undefined {
  return id ? SERIES.flatMap((s) => s.trims).find((t) => t.id === id && !t.isBase) : undefined
}

/**
 * 三级查找（PRD-v4 §5.4）：让 215 款有逐项分的车真正用上逐项证据。
 *
 * 原实现只查 `SERIES`（car-items.json，仅 3 车系 19 版），其余 200+ 款一律走
 * `computeBreakdown(car.dims)` 的等比折算——但 `site-catalog.trims[].items`
 * 实际有 **215 款**的 30 项分，等于把已有证据扔掉了。
 *
 * 1. car-items.json（零跑/MG 专项，含完整 basis）→ 直接返回；
 * 2. site-catalog items（215 款）→ 用逐项分归一化，basis 按 basisFor 分档；
 * 3. 都没有（61 款）→ 等比折算并明示「无逐项实证」。
 */
export function breakdownForCar(car: Car): Breakdown {
  const trim = SERIES.flatMap((s) => s.trims).find((t) => t.id === car.id)
  if (trim) return trim.breakdown

  const site = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
  const items = site?.items
  if (items && !Array.isArray(items) && Object.keys(items).length === ITEM_META.length) {
    return computeBreakdown(car.dims, items as Record<string, number>, car.trimSlug ?? undefined)
  }
  return computeBreakdown(car.dims, undefined, car.trimSlug ?? undefined)
}

export const ITEM_SOURCE_DOCS = itemsFile.sourceDocs
