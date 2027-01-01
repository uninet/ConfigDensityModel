import type { Car, DimId } from "./types"
import { CARS } from "./data"

/** R 指数五档（票 07：档位唯一来源是发布产物 r_band_id / r_band；站点不再按 r 阈值二次分档）。 */
export type RBandId = "super" | "excellent" | "normal" | "low" | "floor"

export type RBand = {
  id: string
  label: string
  range: string
  reading: string
}

/** 档位说明文案（仅展示用；分类结果只读发布产物）。 */
const R_BAND_COPY: Record<string, { range: string; reading: string }> = {
  super: { range: "R ≥ 1.25", reading: "比 10 万级平均多买 25%+" },
  excellent: { range: "1.10 ≤ R < 1.25", reading: "多买 10~25%" },
  normal: { range: "0.95 ≤ R < 1.10", reading: "市场平均水平" },
  low: { range: "0.80 ≤ R < 0.95", reading: "为品牌/空间/结构付溢价" },
  floor: { range: "R < 0.80", reading: "每万元含金量垫底" },
}

/** 从发布产物聚合出的 R 档列表（按 R 降序首次出现即 super → floor），标签取 r_band。 */
export const R_BANDS: RBand[] = (() => {
  const seen = new Map<string, RBand>()
  for (const car of [...CARS].sort((a, b) => b.r - a.r)) {
    const id = car.rBandId
    if (!id || seen.has(id)) continue
    const copy = R_BAND_COPY[id]
    seen.set(id, { id, label: car.rBand ?? id, range: copy?.range ?? "—", reading: copy?.reading ?? "" })
  }
  return [...seen.values()]
})()

/** 票 07：这台车的 R 档直接读发布产物（r_band_id / r_band），不按 r 阈值重新分类。 */
export function rBandOf(car: Pick<Car, "rBandId" | "rBand">): RBand {
  const id = car.rBandId ?? ""
  const found = R_BANDS.find((band) => band.id === id)
  if (found) return found
  const copy = R_BAND_COPY[id]
  return { id, label: car.rBand ?? id, range: copy?.range ?? "—", reading: copy?.reading ?? "" }
}

/**
 * 全量榜名次：353 款均有正式名次 1..353，无 0、无「—」。
 * 单一来源——详情页名次展示、任何「第 N 名」文案都应消费本函数。
 * 排序口径：数据层 rank 已是纯 R 指数降序（R 相等按 id 字典序破平局），
 * 代码层直接消费 car.rank；亮点仅作展示/筛选属性，不作排序键。
 */
export function seatRankOf(car: Car): number {
  return car.rank
}

/**
 * 评分链路四步公式：全站唯一真源（NFR1/PD-P2-09）。
 * 三处展示（score-chain 组件、overview 评分链路卡、method 页）统一从此处消费，
 * expr 中的 {anchor} 占位符由 chainExpr 在渲染时替换为当前数据锚点。
 */
export type ChainStep = { key: string; label: string; expr: string }
export const CHAIN_STEPS: ChainStep[] = [
  { key: "equivalent", label: "配置当量", expr: "Σ(维度分 × 权重) ÷ 100" },
  { key: "paper", label: "纸面密度", expr: "当量 ÷ P0" },
  { key: "density", label: "修正后密度", expr: "纸面密度 × K" },
  { key: "r", label: "R 指数", expr: "修正后密度 ÷ {anchor}" },
]
export function chainExpr(step: ChainStep, anchor: number): string {
  return step.expr.replace("{anchor}", String(anchor))
}

/**
 * 亮点的 9 个维度（展示/筛选口径，不作排序键）。
 * URL 参数 highlight 取其中之一；非法值在消费端回退 "all"。
 */
export const HIGHLIGHT_DIMENSIONS = [
  "800V",
  "五连杆",
  "轻量化",
  "宁德电池",
  "热泵",
  "前备箱",
  "激光雷达",
  "8295",
  "城市NOA",
] as const
export type HighlightDimension = (typeof HIGHLIGHT_DIMENSIONS)[number]

export const DIM_ORDER: DimId[] = ["S", "D", "A", "C", "T", "P", "F"]

export const DIM_NAMES: Record<DimId, string> = {
  S: "安全",
  D: "驾控底盘",
  A: "智能驾驶",
  C: "三电平台与补能",
  T: "智能座舱",
  P: "空间实用性",
  F: "舒适做工",
}

/* ── 能源类型（t11）────────────────────────────────────────────────────
 * 取值范围与 site-catalog.json 的 trims[].energy 完全一致，不另立别名。
 * 实测 v3.6 库内 353 条版本：纯电 294 / 插混 35 / 增程 24 / 燃油 0。
 * 「燃油」保留在枚举里是因为任务口径要求四档，但库内确实没有车，
 * 消费端必须据实渲染成不可选并标注「暂未收录」，不得伪造数量。
 */
export const ENERGY_TYPES = ["纯电", "插混", "增程", "燃油"] as const
export type EnergyType = (typeof ENERGY_TYPES)[number]

/** 价格分档（票 07：档位唯一来源是发布产物 price_band_id / price_band）。 */
export type PriceBucket = {
  id: string
  label: string
}

/**
 * 五档价位：从发布结果聚合（按档内最低指导价升序），标签取发布行 price_band。
 * 站点不再持有任何价位阈值去二次分档；每台车的档位直接读 car.priceBandId。
 */
export const PRICE_BUCKETS: PriceBucket[] = (() => {
  const groups = new Map<string, { id: string; label: string; minP0: number }>()
  for (const car of CARS) {
    const id = car.priceBandId
    if (!id) continue
    const prev = groups.get(id)
    if (prev) {
      if (car.p0 < prev.minP0) prev.minP0 = car.p0
    } else {
      groups.set(id, { id, label: car.priceBand ?? id, minP0: car.p0 })
    }
  }
  return [...groups.values()].sort((a, b) => a.minP0 - b.minP0).map(({ id, label }) => ({ id, label }))
})()

/* ── 用车场景（t11）────────────────────────────────────────────────────
 * 三个场景各是一组「维度分不得低于阈值」的合取条件，阈值取自 v3.6 全量 353 款
 * 的维度分中位数（S 3.74 / D 3.36 / A 4.20 / C 3.25 / T 3.49 / P 3.53 / F 3.27），
 * 向上取整到 0.1，保证每条判据都能用一句话说清、且不带小数尾巴：
 *
 *   家庭 → 空间 P ≥ 3.5（中位数以上）+ 安全 S ≥ 3.7（中位数以上）      命中 94 款
 *   通勤 → 智驾 A ≥ 4.2 + 补能 C ≥ 3.3 + 座舱 T ≥ 3.5（三项都过中位数）命中 66 款
 *   长途 → 舒适 F ≥ 3.5（中位数以上）+ 安全 S ≥ 3.5（中位数以上）      命中 55 款
 *
 * 场景**只做筛选，不改排序**：排序键仍是用户选的那个，与价位档、能源档同级。
 * 三个场景可以同时选（取交集），所以是多选合取组，不是互斥单选。
 *
 * 选阈值时除了「过中位数」，还查了一件容易漏的事：**判据不能结构性排除某种动力形式**。
 * 长途最初写成「补能 C ≥ 3.5 + 舒适 F ≥ 3.3」，结果 43 款里插混 0 款——因为 C 的高分
 * 只给大电池快充的纯电（库内插混 C 上限 3.31）。那等于把最不依赖沿途补能的动力
 * 从「长途」里筛掉，语义筛反了。改判据后才对。剩下两个场景仍轻微偏纯电
 * （家庭 76%、通勤 89% 纯电），这是数据本身的重心（全库 79% 纯电），不是判据写错，
 * 但通勤场景插混只剩 2 款，界面上不该暗示「插混不适合通勤」。
 */
export type SceneId = "family" | "commute" | "roadtrip"

/**
 * 维度简称，只用于场景判据上屏（DIM_NAMES 是全称，一行里排三个全称会挤爆）。
 * 与 DIM_NAMES 共用同一套 DimId 键，所以不可能出现「少了某个维度」。
 */
export const DIM_SHORT_NAMES: Record<DimId, string> = {
  S: "安全",
  D: "驾控",
  A: "智驾",
  C: "补能",
  T: "座舱",
  P: "空间",
  F: "舒适",
}

export type Scene = {
  id: SceneId
  label: string
  /** 判据原文，**由 requires 派生**（见 scene()），所以不存在文案与判据漂移 */
  basis: string
  requires: { dim: DimId; min: number }[]
}

/**
 * 场景构造器：basis 一律从 requires 拼出来，任何人都没法只改判据不改文案。
 * 拼法固定为「简称 维度码 ≥ 阈值」，多个条件用「且」连接。
 */
function scene(id: SceneId, label: string, requires: Scene["requires"]): Scene {
  const basis = requires
    .map((r) => `${DIM_SHORT_NAMES[r.dim]} ${r.dim} ≥ ${r.min}`)
    .join(" 且 ")
  return { id, label, basis, requires }
}

export const SCENES: Scene[] = [
  scene("family", "家庭", [
    { dim: "P", min: 3.5 },
    { dim: "S", min: 3.7 },
  ]),
  scene("commute", "通勤", [
    { dim: "A", min: 4.2 },
    { dim: "C", min: 3.3 },
    { dim: "T", min: 3.5 },
  ]),
  // 长途判据**刻意不用 C（三电平台与补能）**：该维度的高分只给大电池快充的纯电，
  // 库内 35 台插混的 C 上限只有 3.31，任何 C ≥ 3.3 的阈值都会把插混整体排除，
  // 而插混恰恰是最不依赖沿途补能的动力形式——那个判据会把语义筛反。
  // 改用「舒适 F + 安全 S」：长途真正付出的是乘坐疲劳与高速风险，两者都不偏动力形式。
  // 实测命中 55 款（纯电 36 / 插混 9 / 增程 10），三种动力的占比 65/16/18%，
  // 相对全库 79/13/9% 只是轻微偏向插混/增程，符合「长途更常考虑非纯电」的直觉，且无结构性排除。
  scene("roadtrip", "长途", [
    { dim: "F", min: 3.5 },
    { dim: "S", min: 3.5 },
  ]),
]

export const SCENE_IDS = SCENES.map((s) => s.id)

/** 一台车是否满足某个场景的全部维度阈值。阈值与判据同源，均由 SCENES 派生。 */
export function matchesScene(car: Pick<Car, "dims">, scene: Scene): boolean {
  return scene.requires.every((r) => car.dims[r.dim] >= r.min)
}

/**
 * 多场景取交集：空数组表示不筛（而不是「筛掉所有车」）。
 * 这是消费端唯一该用的入口，避免各处各写一遍 every/some 造成口径分叉。
 */
export function matchesScenes(car: Pick<Car, "dims">, sceneIds: SceneId[]): boolean {
  if (sceneIds.length === 0) return true
  return sceneIds.every((id) => {
    const scene = SCENES.find((s) => s.id === id)
    // 未知 id（URL 手工改写）一律视为不筛，宁可放开也不要静默清空结果。
    return scene ? matchesScene(car, scene) : true
  })
}

export type SortKey =
  | "rank"
  | "peer"
  | "name"
  | "p0"
  | "k"
  | "equivalent"
  | "density"
  | "r"
  | DimId

export const SORT_OPTIONS: { key: SortKey; label: string }[] = [
  { key: "rank", label: "终榜排名" },
  { key: "peer", label: "比同价位" },
  { key: "r", label: "R 指数" },
  { key: "density", label: "修正后密度" },
  { key: "equivalent", label: "配置当量" },
  { key: "p0", label: "指导价 P0" },
  { key: "k", label: "K 系数" },
  { key: "name", label: "车型名称" },
]

export type SortDirection = "asc" | "desc"

/** 名次比较：全量连续名次 1..353，直接按 rank 升序/降序比较 */
function compareRank(a: Car, b: Car, dir: SortDirection): number {
  return (dir === "asc" ? 1 : -1) * (a.rank - b.rank)
}

/** 搜索命中排序：rank 升序 → R 降序（全量名次，同名次时按 R 降序） */
export function compareSearchHits(a: Car, b: Car): number {
  if (a.rank !== b.rank) return a.rank - b.rank
  return b.r - a.r
}

export function sortCars(cars: Car[], key: SortKey, dir: SortDirection): Car[] {
  const sign = dir === "asc" ? 1 : -1
  return [...cars].sort((a, b) => {
    let av: number | string
    let bv: number | string
    switch (key) {
      case "name":
        av = a.name
        bv = b.name
        break
      case "rank":
        // 全量名次：rank 升序 / 降序直接比较（数据层已保证 1..353 连续）
        return compareRank(a, b, dir)
      case "peer":
        // 「比同价位」的排序在 rankings.tsx 里用 peer.ts 的顺序表处理，
        // 这里返回 0 只是兜底（避免落到 default 分支按 dims 取值）。
        return 0
      case "p0":
        av = a.p0
        bv = b.p0
        break
      case "k":
        av = a.k
        bv = b.k
        break
      case "equivalent":
        av = a.equivalent
        bv = b.equivalent
        break
      case "density":
        av = a.density
        bv = b.density
        break
      case "r":
        av = a.r
        bv = b.r
        break
      default:
        av = a.dims[key]
        bv = b.dims[key]
    }
    if (typeof av === "string" && typeof bv === "string") {
      return sign * av.localeCompare(bv, "zh-Hans-CN")
    }
    return sign * ((av as number) - (bv as number))
  })
}

export function formatNumber(value: number, digits = 3): string {
  return value.toFixed(digits)
}

export function formatPrice(p0: number): string {
  return `${p0.toFixed(2)} 万`
}


/**
 * 票 07：评分链路（当量/纸面密度/修正后密度/R）的公式实现只在公开仓库（scoring/engine 与
 * scoring/baseline）里有一份；站点不再保留 recompute 之类的复算函数，只消费发布产物。
 */
