import carItemsJson from "@/data/car-items.json"
import { CARS, WEIGHT_ITEMS } from "@/lib/data"
import { PRICE_BUCKETS, type PriceBucket } from "@/lib/model"
import { SITE_CATALOG } from "@/lib/site-catalog"
import type { Car } from "@/lib/types"

/**
 * 「比同价位」口径（PRD-v5）· 票 07 起只读取发布产物。
 *
 * 局部基准 v1（log-log 空间核加权线性回归，参数与回退规则见方法页）的实现只在公开仓库
 * scoring/baseline/local_baseline_v1.py 里有一份。
 * 这里不再做任何拟合或复算，只读取 releases/<id>/results.json 已经算好的字段：
 *   k_effective            逐车生效 K（无条款依据按 1）
 *   density                修正后密度
 *   local_typical_density  局部典型密度
 *   vs_same_price          比同价位 = 修正后密度 ÷ 局部典型密度 − 1
 *   price_band_id/r_band_id 发布产物已判定的价位档与 R 档
 */

/** 发布产物里的逐车生效 K（k_effective）。 */
export function effectiveK(car: Car): number {
  return typeof car.kEffective === "number" ? car.kEffective : car.k
}

/** 发布产物里的修正后密度（density），即页面上展示的生效密度。 */
export function effectiveDensity(car: Car): number {
  return car.density
}

/** 这台车所属价位档：直接读发布产物 price_band_id（没有阈值二次分档）。 */
export function bucketOf(car: Pick<Car, "priceBandId">): PriceBucket {
  return (
    PRICE_BUCKETS.find((b) => b.id === car.priceBandId) ??
    PRICE_BUCKETS[PRICE_BUCKETS.length - 1]
  )
}

/** 发布产物里的局部典型密度（local_typical_density）。 */
export function typicalDensity(car: Car): number {
  return typeof car.localTypicalDensity === "number" ? car.localTypicalDensity : effectiveDensity(car)
}

/** 发布产物里的比同价位（vs_same_price，小数：0.154 表示 +15.4%）。 */
export function peerDelta(car: Car): number {
  return typeof car.vsSamePrice === "number" ? car.vsSamePrice : 0
}

/** 配置当量折算成「相当于多少钱的车」：当量 ÷ 该价位典型密度。 */
export function equivalentPrice(car: Car): number {
  const t = typicalDensity(car)
  if (t <= 0) return car.p0
  return car.equivalent / t
}

/** 每台车在「比同价位」口径下的名次（1..276，降序，同值按 slug 破平局）。 */
export const PEER_RANK: Map<string, number> = (() => {
  const key = (car: Car) => car.trimSlug ?? car.id
  const sorted = [...CARS].sort((a, b) => {
    const d = peerDelta(b) - peerDelta(a)
    if (Math.abs(d) > 1e-12) return d
    return key(a).localeCompare(key(b))
  })
  const map = new Map<string, number>()
  sorted.forEach((car, i) => map.set(key(car), i + 1))
  return map
})()

export function peerRankOf(car: Car): number {
  return PEER_RANK.get(car.trimSlug ?? car.id) ?? car.rank
}

/**
 * 档内按密度的名次与档内总数（分档只作筛选与文案标签，不参与打分）。
 *
 * CARS 是静态真源，同一台车的结果每次渲染都相同。详情页单次渲染会调用本函数
 * 两次（detail-sub 文案里各一次），原实现每次都做一遍全量 filter + sort（O(n log n)）。
 * 这里按 id 记忆化：函数体逐字不变，仅首次计算、之后查表 O(1)。
 * 与 TYPICAL_DENSITY / PEER_RANK 的「静态数据预计算」模式一致，不碰任何口径。
 */
const BUCKET_POSITION_CACHE = new Map<string, { position: number; total: number }>()
export function bucketPosition(car: Car): { position: number; total: number } {
  const cached = BUCKET_POSITION_CACHE.get(car.id)
  if (cached) return cached
  const bucket = bucketOf(car)
  const peers = CARS.filter((c) => c.priceBandId === bucket.id).sort(
    (a, b) => effectiveDensity(b) - effectiveDensity(a),
  )
  const idx = peers.findIndex((c) => c.id === car.id)
  const result = { position: idx < 0 ? peers.length : idx + 1, total: peers.length }
  BUCKET_POSITION_CACHE.set(car.id, result)
  return result
}

/** 按「比同价位」降序排好的全站列表（排行榜与首页前八共用一份顺序）。 */
export const CARS_BY_PEER: Car[] = [...CARS].sort((a, b) => {
  const d = peerDelta(b) - peerDelta(a)
  if (Math.abs(d) > 1e-12) return d
  return (a.trimSlug ?? a.id).localeCompare(b.trimSlug ?? b.id)
})

/** 每档里「比同价位」最高的那台，用于首页五档表。 */
export const BUCKET_BEST: Record<string, Car | undefined> = (() => {
  const out: Record<string, Car | undefined> = {}
  for (const bucket of PRICE_BUCKETS) {
    out[bucket.id] = CARS_BY_PEER.find((c) => c.priceBandId === bucket.id)
  }
  return out
})()

/**
 * 首页「前八」用的跨档榜单：先每档取最优（保证五个价位都有代表），
 * 再从剩余里按 delta 补足到 8 台。
 *
 * 为什么不是直接取全局前八：10–15 万有 136 款、30 万以上只有 10 款，样本量差 13.6 倍，
 * 全局前八会被 10–15 万占掉 6 席（实测），标题写「跨五个价位」就名不副实。
 * 配额不参与打分，只决定首页展示哪八台；排行榜仍是完整的全站顺序。
 */
export const TOP_SPREAD: Car[] = (() => {
  const picked: Car[] = []
  const seen = new Set<string>()
  for (const bucket of PRICE_BUCKETS) {
    const best = BUCKET_BEST[bucket.id]
    if (best && !seen.has(best.id)) {
      picked.push(best)
      seen.add(best.id)
    }
  }
  for (const car of CARS_BY_PEER) {
    if (picked.length >= 8) break
    if (seen.has(car.id)) continue
    picked.push(car)
    seen.add(car.id)
  }
  return picked.sort((a, b) => peerDelta(b) - peerDelta(a))
})()

/** 格式化：+15% / −2%（负号用 U+2212，与设计稿一致）。 */
export function formatDelta(delta: number, digits = 0): string {
  const pct = delta * 100
  const rounded = digits === 0 ? Math.round(pct) : Number(pct.toFixed(digits))
  if (rounded > 0) return `+${rounded.toFixed(digits)}%`
  if (rounded < 0) return `−${Math.abs(rounded).toFixed(digits)}%`
  return "0%"
}

/** 这台车的 K 是否被本层忽略（有 k≠1 但无条款依据）。 */
export function kIgnored(car: Car): boolean {
  return Math.abs(car.k - 1) > 1e-9 && effectiveK(car) === 1
}

/* ── 逐项明细覆盖口径（t10 · R1/R2，全站唯一答案） ───────────────────────────
 *
 * 「这台车有没有 30 项逐项明细」以前有三处各算一份，于是同一个事实出现三个数：
 * 首页「完整度」214、方法页「62 款没明细」、车系页说 Lafa5 515Max「缺逐项明细」，
 * 而它的详情页照常渲染 35 行「逐项得分，不是估算」。
 *
 * 详情页 `breakdownForCar` 的真实判据是**两个源取并集**，但两边匹配键不同：
 *   1. `car-items.json`（零跑 / MG 专项 3 车系）按 **`car.id`** 匹配（c04 …）；
 *   2. `site-catalog.trims`（批次 YAML 那 240 款）按 **`car.trimSlug`** 匹配（lafa5-515max …）。
 * Lafa5 515Max（`c04`）在 car-items 里是满 30 项、在 site-catalog 里只有 7 项，
 * 只查后者就把它误判成「缺明细」——那正是 R2 跨页矛盾的根。
 *
 * 两张集合同一对判据（逐项数 == WEIGHT_ITEMS.length，不写字面量 35 也写死不了 30），
 * 装载期各算一次，overview / method / 车系页 / 榜单页全部复用下面这一份结果。
 */

type CarItemsFile = {
  series: { key: string; name: string; baseCarId: string; trims: { id: string; items?: Record<string, number> }[] }[]
}

const CAR_ITEMS_FILE = carItemsJson as CarItemsFile

/** car-items.json 里逐项满项的车型 id（c04 这种「专项表才有全项」的车靠它兜底）。 */
const FULL_ITEMS_CAR_IDS = new Set(
  CAR_ITEMS_FILE.series
    .flatMap((s) => s.trims)
    .filter((t) => Object.keys(t.items ?? {}).length === WEIGHT_ITEMS.length)
    .map((t) => t.id),
)

/** site-catalog 里逐项满项的 slug（与详情页同一条判据）。 */
const FULL_ITEMS_SLUGS = new Set(
  SITE_CATALOG.trims
    .filter((t) => Object.keys(t.items ?? {}).length === WEIGHT_ITEMS.length)
    .map((t) => t.slug),
)

/**
 * 这台车是否有完整的逐项明细 —— 与详情页 `breakdownForCar` 同一口径：
 * car-items 按 id 命中**或** site-catalog 按 slug 命中，任一成立即为「有」。
 */
export function hasFullItems(car: Car): boolean {
  if (FULL_ITEMS_CAR_IDS.has(car.id)) return true
  return Boolean(car.trimSlug && FULL_ITEMS_SLUGS.has(car.trimSlug))
}

/**
 * 有完整逐项明细的款数（首页「完整度」与方法页「覆盖率」共用）。
 * 只在这里算一次：任何页面再自己 filter 一遍，就会重新长出 214 / 215 两套数字。
 */
export const ITEMS_COVERED = CARS.filter(hasFullItems).length

/** 缺逐项明细 = hasFullItems 的补集（判据仍是一条，不再有独立的 30 阈值）。 */
export function lacksItems(car: Car): boolean {
  return !hasFullItems(car)
}

/* ── 「比同价位」口径的统计真源（t7 · 全站唯一一份） ─────────────────────────
 *
 * 相关系数、高亮款数、aria-label、图例文案以前各算一份：
 * 首页散点图 aria-label 写死「6 款高出 10% 以上」，方法页自己 toFixed(2) 拼
 * 「−0.89」，图例再写一遍阈值 10%。同一个事实三处实现，改一处另外两处就假了。
 *
 * 现在装载期只算一次 PEER_STATS，其余导出（PRICE_BUCKET_STATS / BUCKET_COUNTS /
 * BUCKET_TYPICAL_MEDIAN / PEARSON_PRICE_R / PEARSON_PRICE_DELTA）全部从它派生，
 * 页面只读，不得再 filter 一遍。新增口径也加在这里，别加在页面。
 */

/** 皮尔逊相关系数（装载期用，不对外：对外统一走 PEER_STATS.pearson*）。 */
function pearson(xs: number[], ys: number[]): number {
  const n = xs.length
  if (n < 3) return 0
  const mx = xs.reduce((a, b) => a + b, 0) / n
  const my = ys.reduce((a, b) => a + b, 0) / n
  let num = 0
  let dx2 = 0
  let dy2 = 0
  for (let i = 0; i < n; i += 1) {
    const dx = xs[i] - mx
    const dy = ys[i] - my
    num += dx * dy
    dx2 += dx * dx
    dy2 += dy * dy
  }
  return num / Math.sqrt(dx2 * dy2)
}

/** 「比同价位高出一截」的判定阈值。散点图高亮点、图例、aria-label 共用这一个数。 */
export const HIGH_DELTA_THRESHOLD = 0.1

/** 单档统计：款数 / 典型密度中位 / 档内最优 / 档内相关系数。 */
export interface PriceBucketStat {
  id: string
  label: string
  count: number
  /** 档内典型密度中位数（不是均值：长尾会被少数极值拖走）。 */
  typical: number
  /** 档内 pearson(价格, 比同价位)：归一化后仍残留的档内偏差。 */
  inner: number
  /** 档内最高的那台车的 delta 与其名。 */
  bestDelta: number
  bestName: string
}

export interface PeerStats {
  /** 全站款数（= cars.json 行数，页面文案里的「276 款」来自这里）。 */
  carCount: number
  /** 有 30 项逐项明细的款数（口径见下方 hasFullItems）。 */
  itemsCovered: number
  /** 缺逐项明细的款数 = carCount − itemsCovered。 */
  itemsMissing: number
  /** 价格 vs 原始 R 的相关系数（旧口径，用来说明「越贵越少」）。 */
  pearsonPriceR: number
  /** 价格 vs「比同价位」的相关系数（归一化后应接近 0）。 */
  pearsonPriceDelta: number
  /** 高亮阈值与命中款数、命中车名（散点图图例与 aria-label 共用）。 */
  highDeltaThreshold: number
  highDeltaCount: number
  highDeltaNames: string[]
  /** 全站 delta 的取值区间（文案里的「−19% ~ +13%」）。 */
  deltaMin: number
  deltaMax: number
  /** 五档统计（顺序即 PRICE_BUCKETS 顺序）。 */
  buckets: PriceBucketStat[]
}

export const PEER_STATS: PeerStats = (() => {
  const deltas = CARS.map((c) => peerDelta(c))

  const buckets = PRICE_BUCKETS.map((bucket) => {
    const rows = CARS.filter((c) => c.priceBandId === bucket.id)
    const best = rows.length ? rows.reduce((a, b) => (peerDelta(b) > peerDelta(a) ? b : a)) : undefined
    const typicals = rows.map((c) => typicalDensity(c)).sort((a, b) => a - b)
    const n = typicals.length
    const typical =
      n === 0 ? 0 : n % 2 === 1 ? typicals[(n - 1) / 2] : (typicals[n / 2 - 1] + typicals[n / 2]) / 2
    return {
      id: bucket.id,
      label: bucket.label,
      count: rows.length,
      typical,
      inner: pearson(
        rows.map((c) => c.p0),
        rows.map((c) => peerDelta(c)),
      ),
      bestDelta: best ? peerDelta(best) : 0,
      bestName: best?.name ?? "",
    }
  })

  const highs = CARS.filter((c) => peerDelta(c) >= HIGH_DELTA_THRESHOLD)
  const covered = CARS.filter(hasFullItems).length

  return {
    carCount: CARS.length,
    itemsCovered: covered,
    itemsMissing: CARS.length - covered,
    pearsonPriceR: pearson(
      CARS.map((c) => c.p0),
      CARS.map((c) => c.r),
    ),
    pearsonPriceDelta: pearson(
      CARS.map((c) => c.p0),
      deltas,
    ),
    highDeltaThreshold: HIGH_DELTA_THRESHOLD,
    highDeltaCount: highs.length,
    highDeltaNames: highs.map((c) => c.name),
    deltaMin: deltas.length ? Math.min(...deltas) : 0,
    deltaMax: deltas.length ? Math.max(...deltas) : 0,
    buckets,
  }
})()

/** 五档统计（旧名保留，值来自 PEER_STATS.buckets，不再单独计算）。 */
export const PRICE_BUCKET_STATS: PriceBucketStat[] = PEER_STATS.buckets
/** 每档款数（首页五档行用）。 */
export const BUCKET_COUNTS: Record<string, number> = Object.fromEntries(
  PEER_STATS.buckets.map((b) => [b.id, b.count]),
)
/** 每档典型密度中位（首页五档行副标题用）。 */
export const BUCKET_TYPICAL_MEDIAN: Record<string, number> = Object.fromEntries(
  PEER_STATS.buckets.map((b) => [b.id, b.typical]),
)
/** 价格 vs 原始 R 的相关系数（负值，页面按 abs 显示）。 */
export const PEARSON_PRICE_R = PEER_STATS.pearsonPriceR
/** 价格 vs「比同价位」的相关系数（归一化后应接近 0）。 */
export const PEARSON_PRICE_DELTA = PEER_STATS.pearsonPriceDelta

/** 相关系数格式化：−0.89 / +0.01（负号 U+2212，与 formatDelta 同一约定）。 */
export function formatCorrelation(value: number, digits = 2): string {
  const rounded = Number(value.toFixed(digits))
  if (rounded > 0) return `+${rounded.toFixed(digits)}`
  if (rounded < 0) return `−${Math.abs(rounded).toFixed(digits)}`
  return (0).toFixed(digits)
}
