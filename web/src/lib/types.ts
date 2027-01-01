export type DimId = "S" | "D" | "A" | "C" | "T" | "P" | "F"

export type DimContribution = {
  dim: DimId
  name: string
  score: number
  weight: number
  contribution: number
}

/** 已核实/未核实亮点条目。verified=true 时 sourceUrl 为公开证据链。 */
export type Highlight = {
  dimension: string
  value: string
  verified: boolean
  sourceUrl: string
  note: string
}

export type Car = {
  id: string
  /** 全量连续正式名次 1..353（唯一、无 0）。按 R 指数降序（R 相等按 id 字典序破平局）。 */
  rank: number
  /** 旧 v3.4 报告名次（原 47 席），仅数据层溯源，前端禁止当名次展示。 */
  reportRank: number | null
  /** 规范化车系 slug（mg4 / mg4x / lafa5 …），车系拆分的唯一数据层依据。 */
  series: string | null
  /** 上游版本 slug（mg4-437congrong …）。 */
  trimSlug: string | null
  /** 中文名对应的英文展示名（用于语义化 URL 与英文车系展示）。 */
  englishName?: string
  /** 车系官方英文 slug（leapmotor-a05 / mg-mg4 …）。 */
  seriesSlug?: string
  /** 语义化详情路径 /cars/{seriesSlug}/{semanticSlug}。 */
  detailPath?: string
  /** 英文语义版本 slug（用于 URL 第二段）；trimSlug 保留旧版值以兼容既有契约。 */
  semanticSlug?: string
  /** 旧版版本 slug，仅供 legacy 301 映射使用。 */
  legacyTrimSlug?: string
  name: string
  p0: number
  k: number
  highlights: Highlight[]
  dims: Record<DimId, number>
  dimContributions: Record<DimId, DimContribution>
  equivalent: number
  paperDensity: number
  density: number
  r: number
  note: string
  /** v3.6 车型类别（两厢车/三厢车/掀背轿车/SUV/轿跑SUV/轿跑/MPV 共 7 类；车系级，同车系各版本共用）。 */
  bodyType?: string
  /** v3.6 掀背大开口后备箱标记（P 维空间实用性已加 +0.05 当量）。 */
  liftbackFlag?: boolean
  /** 发布产物（releases/<id>/results.json）字段：官网只读，不复算。 */
  gateLabel?: string | null
  kEffective?: number
  localTypicalDensity?: number
  vsSamePrice?: number
  priceBand?: string
  priceBandId?: string
  rBand?: string
  rBandId?: string
  /** 发布产物同价位百分位（0–100，仅展示，不参与排序/分档）。 */
  pct?: number
  /** 发布产物该车所在价位档总数。 */
  bandN?: number
}

/** 红线声明（数据真源 cars.json.redlines），前端与构建期断言共用同一类型契约 */
export type Redlines = {
  dimensionWeights: Record<string, number>
  itemWeights: Record<string, number>
  dimensionCount: number
  itemCount: number
  seatCount: number
  seatRankAsc: number[]
  seatIds: string[]
  disclaimer: string[]
  source: string
  dataPoint: string
}

/** 数据溯源（cars.json.provenance） */
export type Provenance = {
  source: string
  modelVersion: string
  dataPoint: string
  baseCars: number
  itemsDerivedCars: number
  dimsKeptCars: number
}

export type CarsFile = {
  modelVersion: string
  baselineVersion?: string
  dataSnapshotVersion?: string
  releaseId?: string
  generatorVersion?: string
  priceCheckDate?: string
  anchor: number
  dataAsOf: string
  count: number
  cars: Car[]
  redlines: Redlines
  provenance: Provenance
}

export type Dimension = {
  id: DimId
  name: string
  weight: number
}

export type WeightItem = {
  id: string
  name: string
  weight: number
}

export type WeightsFile = {
  modelVersion: string
  anchor: number
  dimensions: Dimension[]
  items: WeightItem[]
}

export type KClause = {
  id: string
  name: string
  factor: number | null
  molecularDeduction: number[] | null
  trigger: string
  relief: string
  cases: string[]
}

export type KInUse = {
  car: string
  clause: string | null
  factor: number | null
  reason: string
}

export type KProbation = {
  car: string
  clause: string | null
  pending: string
}

export type KRulesFile = {
  clauses: KClause[]
  inUse: KInUse[]
  onProbation: KProbation[]
}
