import slimJson from "@/data/cars-slim.json"
import releaseResults from "@/data/release.results.json"
import {
  baseline_version as MANIFEST_BASELINE_VERSION,
  data_snapshot_version as MANIFEST_DATA_SNAPSHOT_VERSION,
  generator_version as MANIFEST_GENERATOR_VERSION,
  model_version as MANIFEST_MODEL_VERSION,
  price_check_date as MANIFEST_PRICE_CHECK_DATE,
  release_id as MANIFEST_RELEASE_ID,
} from "@/data/release.manifest.json"
import weightsJson from "@/data/weights.json"
import kRulesJson from "@/data/k-rules.json"
import type { Car, CarsFile, DimContribution, DimId, Highlight, KClause, KInUse, KProbation } from "./types"

/**
 * 运行时数据层（票 07）：只消费公开仓库发布的版本化结果 JSON + manifest。
 *
 * 数值来源唯一是 release.results.json（与 release.manifest.json 的 results_sha256 绑定，
 * 由 scripts/sync_release.mjs 校验并原样拷入）。本文件不再从 dims/p0/k 复算任何密度链，
 * 也不再维护 fixR 之类的派生修正表。
 *
 * cars-slim.json 只提供非评分的展示元数据（名称、备注、亮点、slug、车身类别……）；
 * 它的评分数值列已被发布结果覆盖，不参与计算。
 */

type Pools = { dv: string[]; url: string[]; note: string[] }

type CarsSlimDoc = {
  v: number
  modelVersion: string
  anchor: number
  dataAsOf: string
  redlines: unknown
  provenance: unknown
  fields: string[]
  dims: DimId[]
  highlightFields: string[]
  pools: Pools
  rows: unknown[][]
}

type ReleaseRow = {
  id: string
  trim_slug: string
  series_slug: string
  name: string
  p0: number
  k: number
  k3: number
  gate: string | null
  k_clause: string | null
  k_effective: number
  dims: Record<DimId, number>
  equivalent: number
  paper_density: number
  density: number
  r: number
  price_band: string
  price_band_id: string
  r_band_id: string
  r_band: string
  rank: number
  pct: number
  band_n: number
  local_typical_density: number
  vs_same_price: number
}

const SLIM = slimJson as unknown as CarsSlimDoc
const RELEASE = releaseResults as unknown as {
  release_id: string
  model_version: string
  baseline_version: string
  data_snapshot_version: string
  results: ReleaseRow[]
}
const RELEASE_BY_ID = new Map(RELEASE.results.map((r) => [r.id, r]))

const COL = Object.fromEntries(SLIM.fields.map((f, i) => [f, i])) as Record<string, number>
const DIMS = SLIM.dims

/** 版本标识全部来自发布 manifest。 */
export const MODEL_VERSION = MANIFEST_MODEL_VERSION
export const BASELINE_VERSION = MANIFEST_BASELINE_VERSION
export const DATA_SNAPSHOT_VERSION = MANIFEST_DATA_SNAPSHOT_VERSION
export const RELEASE_ID = MANIFEST_RELEASE_ID
export const GENERATOR_VERSION = MANIFEST_GENERATOR_VERSION
export const PRICE_CHECK_DATE = MANIFEST_PRICE_CHECK_DATE
export const ANCHOR = SLIM.anchor
export const DATA_AS_OF_MONTH = SLIM.dataAsOf
export const DATA_SNAPSHOT_DATE =
  DATA_SNAPSHOT_VERSION.match(/\d{4}-\d{2}-\d{2}/)?.[0] ?? DATA_AS_OF_MONTH
export const PROVENANCE = SLIM.provenance as CarsFile["provenance"]

export const DIMENSIONS = weightsJson.dimensions as {
  id: DimId
  name: string
  weight: number
  short?: string
  description?: string
}[]
export const WEIGHT_ITEMS = weightsJson.items as {
  id: DimId
  name: string
  weight: number
  formula?: string
}[]

export const DIM_WEIGHTS: Record<DimId, number> = Object.fromEntries(
  weightsJson.dimensions.map((d) => [d.id, d.weight]),
) as Record<DimId, number>

const DIM_NAMES: Record<DimId, string> = Object.fromEntries(
  weightsJson.dimensions.map((d) => [d.id, d.name]),
) as Record<DimId, string>

/** 从 "/cars/{seriesSlug}/{semanticSlug}" 拆出两段 slug；异常路径返回 null。 */
function splitDetailPath(path: string | null | undefined): {
  seriesSlug: string | null
  semanticSlug: string | null
} {
  if (!path) return { seriesSlug: null, semanticSlug: null }
  const parts = path.split("/").filter(Boolean)
  if (parts.length !== 3 || parts[0] !== "cars") return { seriesSlug: null, semanticSlug: null }
  return { seriesSlug: parts[1], semanticSlug: parts[2] }
}

function buildHighlights(tuples: unknown[][], pools: Pools): Highlight[] {
  return tuples.map((tuple) => {
    const [dvIdx, verifiedFlag, urlIdx, noteIdx] = tuple as [number, number, number, number]
    const dv = pools.dv[dvIdx] ?? ""
    const sep = dv.indexOf("|")
    return {
      dimension: sep >= 0 ? dv.slice(0, sep) : dv,
      value: sep >= 0 ? dv.slice(sep + 1) : dv,
      verified: verifiedFlag === 1,
      sourceUrl: pools.url[urlIdx] ?? "",
      note: pools.note[noteIdx] ?? "",
    }
  })
}

function buildCar(row: unknown[], pools: Pools): Car {
  const id = row[COL.id] as string
  const rel = RELEASE_BY_ID.get(id)
  if (!rel) throw new Error(`数据层：${id} 不在发布结果 ${RELEASE.release_id} 中`)

  const dims = {} as Record<DimId, number>
  for (const d of DIMS) dims[d] = rel.dims[d]

  // 展示用贡献拆解：维度分 × 权重 ÷ 100（页面展示层，不产出任何发布数值）
  const dimContributions = {} as Record<DimId, DimContribution>
  for (const d of DIMS) {
    const score = dims[d]
    const weight = DIM_WEIGHTS[d]
    dimContributions[d] = { dim: d, name: DIM_NAMES[d], score, weight, contribution: (score * weight) / 100 }
  }

  const detailPath = (row[COL.detailPath] as string | null) ?? null
  const { seriesSlug, semanticSlug } = splitDetailPath(detailPath)
  const trimSlug = (row[COL.trimSlug] as string | null) ?? rel.trim_slug ?? null

  return {
    id,
    rank: rel.rank,
    name: row[COL.name] as string,
    p0: rel.p0,
    k: rel.k,
    kEffective: rel.k_effective,
    dims,
    dimContributions,
    equivalent: rel.equivalent,
    paperDensity: rel.paper_density,
    density: rel.density,
    r: rel.r,
    note: (row[COL.note] as string) ?? "",
    reportRank: (row[COL.reportRank] as number | null) ?? null,
    series: (row[COL.series] as string | null) ?? null,
    trimSlug,
    englishName: (row[COL.englishName] as string) ?? "",
    detailPath,
    seriesSlug,
    semanticSlug,
    legacyTrimSlug: trimSlug,
    highlights: buildHighlights(row[COL.highlights] as unknown[][], pools),
    bodyType: (row[COL.bodyType] as string | undefined) ?? "未核实",
    liftbackFlag: Boolean(row[COL.liftbackFlag]),
    gateLabel: rel.gate,
    localTypicalDensity: rel.local_typical_density,
    vsSamePrice: rel.vs_same_price,
    priceBand: rel.price_band,
    priceBandId: rel.price_band_id,
    rBand: rel.r_band,
    rBandId: rel.r_band_id,
    pct: rel.pct,
    bandN: rel.band_n,
  } as Car
}

export const CARS: Car[] = SLIM.rows.map((row) => buildCar(row, SLIM.pools))

export const REDLINES = {
  ...(SLIM.redlines as CarsFile["redlines"]),
  seatIds: CARS.map((c) => c.id),
  seatRankAsc: CARS.map((_, i) => i + 1),
} as CarsFile["redlines"]

export const CARS_FILE: CarsFile = {
  modelVersion: MODEL_VERSION,
  anchor: ANCHOR,
  dataAsOf: DATA_AS_OF_MONTH,
  count: CARS.length,
  cars: CARS,
  redlines: REDLINES,
  provenance: PROVENANCE,
  releaseId: RELEASE_ID,
  baselineVersion: BASELINE_VERSION,
  dataSnapshotVersion: DATA_SNAPSHOT_VERSION,
  generatorVersion: GENERATOR_VERSION,
  priceCheckDate: PRICE_CHECK_DATE,
}

/** 价格核对日：来自发布 manifest。 */
export const DATA_AS_OF = PRICE_CHECK_DATE

export const CAR_COUNT = CARS_FILE.count

export const K_CLAUSES = kRulesJson.clauses as KClause[]
export const K_IN_USE = kRulesJson.inUse as KInUse[]
export const K_ON_PROBATION = kRulesJson.onProbation as KProbation[]

export const CAR_BY_ID = new Map(CARS.map((c) => [c.id, c] as const))
export const CAR_BY_DETAIL_PATH = new Map(
  CARS.filter((c) => Boolean(c.detailPath)).map((c) => [c.detailPath as string, c] as const),
)
export const CAR_BY_SEMANTIC_KEY = new Map(
  CARS.filter((c) => Boolean(c.seriesSlug && c.semanticSlug)).map(
    (c) => [`${c.seriesSlug}/${c.semanticSlug}`, c] as const,
  ),
)

export function carDetailHref(car: Pick<Car, "id" | "detailPath">): string {
  return car.detailPath ?? "/series"
}

export function findCar(id: string | undefined): Car | undefined {
  return id ? CAR_BY_ID.get(id) : undefined
}

export function findCarByDetailPath(path: string | undefined): Car | undefined {
  return path ? CAR_BY_DETAIL_PATH.get(path) : undefined
}

export function findCarBySemanticPath(seriesSlug: string | undefined, trimSlug: string | undefined): Car | undefined {
  if (!seriesSlug || !trimSlug) return undefined
  return CAR_BY_SEMANTIC_KEY.get(`${seriesSlug}/${trimSlug}`)
}

export function findCarByLegacyId(id: string | undefined): Car | undefined {
  return findCar(id)
}

function normalize(name: string): string {
  return name.toLowerCase().replace(/[\s（）()·・\-]/g, "")
}

export function findCarByName(name: string): Car | undefined {
  const exact = CARS.find((c) => c.name === name)
  if (exact) return exact
  const normalized = normalize(name)
  const matches = CARS.filter((c) => normalize(c.name) === normalized)
  return matches.length === 1 ? matches[0] : undefined
}
